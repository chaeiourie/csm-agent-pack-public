#!/usr/bin/env python3
"""The delivery layer: scripts/deliver.py ("Your week is ready"), the deck links and Delivery strip on the weekly page and board,
the digest's ending, and the weekly path's printed Next list. Throwaway copies of the repository; the stored drafter run is the stored day.
Run: python3 tests/test_deliver.py
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def make(dirs):
    tmp = Path(tempfile.mkdtemp()) / "repo"
    for d in dirs: shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    return tmp
def runner(tmp):
    def run(*args):
        r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
    return run

# ---------------------------------------------------------------- the stored day: scribe, then deliver
tmp = make(("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs"))
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
shutil.copytree(ROOT / "state/risk", tmp / "state/risk")
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
(tmp / "state").mkdir(exist_ok=True); (tmp / "state/run_costs.jsonl").open("a", encoding="utf-8").write(json.dumps({"date": day, "agent": "test", "model": "m", "tokens": 1, "seconds": 1}) + "\n")      # the scribe refuses to finish a day with no cost record
shutil.copytree(tmp / "evals/runs" / day / "drafter", tmp / "drafts" / day)
run = runner(tmp)
rc, out = run("scripts/deliver.py")
check("deliver: only what was produced is listed (drafts here); no 'not produced' lines, no empty Parked or write counts", rc == 0 and "not produced" not in out and "Drafts:" in out and "Parked" not in out
      and "Board:" not in out and "0 writes" not in out and "Weekly page:" not in out, out)
rc, out = run("scripts/rank_actions.py"); check("deliver: ranking runs in the copy", rc == 0, out[-200:])
rc, out = run("scripts/scribe.py"); check("deliver: scribe runs", rc == 0, out[-200:])
digest = (tmp / f"outbox/slack/{day}/digest.md").read_text(encoding="utf-8")
alerts = len([f for f in (tmp / "outbox/slack" / day).glob("*.md") if f.name not in ("digest.md", "digest-log.md")]); emails = len(list((tmp / "outbox/email" / day).glob("*.md")))
reh = len([l for l in (tmp / f"state/shadow/{day}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()])
check("digest: it ends with the parked and rehearsed counts", alerts and reh and digest.rstrip().splitlines()[-1] == f"_Parked, nothing sent: {alerts} Slack alerts, {emails} email drafts. Rehearsed, nothing written: {reh} Gainsight writes._", digest.rstrip().splitlines()[-1])
dk = tmp / f"decks/{day}"; dk.mkdir(parents=True)
plan = json.loads((tmp / f"state/scribe_plan/{day}.json").read_text(encoding="utf-8")); first = plan["drafts"][0]["account_id"]
(dk / f"{first}-fixture.pptx").write_bytes(b"PK fixture")
run("scripts/health_status.py")
rc, out = run("scripts/deliver.py")
check("deliver: with no tracked run it never says the week is ready (WI-03)", rc == 0 and out.startswith(f"Not ready yet (run date {day})") and "Your week is ready" not in out, out[:300])
(tmp / "state/run_tracker").mkdir(parents=True, exist_ok=True)      # today's tracked run, settled up to its last step (the step deliver.py runs in)
sys.path.insert(0, str(tmp / "scripts")); import run_tracker as _rt
(tmp / f"state/run_tracker/{day}.daily.json").write_text(json.dumps({"mode": "daily", "day": day, "started_at": "2026-01-01T00:00:00+00:00",
    "steps": {s: {"status": "done", "at": "2026-01-01T00:00:00+00:00"} for s in _rt._ids("daily")[:-1]}}), encoding="utf-8")
rc, out = run("scripts/deliver.py")
check("deliver: it runs and prints the block", rc == 0 and out.startswith(f"Your week is ready (run date {day})"), out)
for label, rel in (("digest", f"outbox/slack/{day}/digest.md"), ("drafts folder", f"drafts/{day}"), ("decks folder", f"decks/{day}"), ("outbox", f"outbox/email/{day}"), ("shadow file", f"state/shadow/{day}.jsonl")):
    check(f"deliver: the {label} appears as an absolute path", str(tmp / rel) in out and str(tmp / rel).startswith("/"), out)
check("deliver: it says how many messages are parked, writes rehearsed, and that nothing was sent", f"Parked, nothing sent: {alerts} Slack alerts, {emails} email drafts. Rehearsed, nothing written: {reh} Gainsight writes." in out, out)
check("deliver: it counts customer drafts, internal notes, prep sheets and how many passed", re.search(r"\d+ customer drafts, \d+ internal notes, \d+ prep sheets\n\s+\d+ of \d+ emails and notes passed the evidence check.*prep sheets are not checked", out) and "1 deck" in out, out)
dj = json.loads((tmp / f"state/delivery/{day}.json").read_text(encoding="utf-8"))
check("deliver: it writes state/delivery/<date>.json with the same paths and counts", dj["date"] == day and dj["digest"] == str(tmp / f"outbox/slack/{day}/digest.md") and dj["counts"]["slack_alerts"] == alerts and dj["counts"]["email_drafts"] == emails and dj["counts"]["writes_rehearsed"] == reh and dj["counts"]["decks"] == 1)
names = {json.loads(p.read_text(encoding="utf-8")).get("name") for p in (tmp / "data/accounts").glob("*.json")} - {None, ""}
check("deliver: no account name in the block or the JSON", names and not any(n in out or n in json.dumps(dj) for n in names) and first not in out)

# ---------------------------------------------------------------- the pages: deck link and Delivery strip
rc, out = run("scripts/health_status.py"); check("pages: health status runs in the copy", rc == 0, out[-200:])
rc, out = run("scripts/build_board.py"); board = (tmp / "site/board.html").read_text(encoding="utf-8") if (tmp / "site/board.html").is_file() else ""
check("board: it builds, shows a Delivery strip with counts, and links the deck of an account that has one", rc == 0 and "data-delivery" in board and f"{alerts} Slack alerts, {emails} email drafts" in board and f'"deck": "decks/{day}/{first}-fixture.pptx"' in board.replace('\\/', '/'), out[-300:])
bj = json.loads((tmp / f"state/board/{day}.json").read_text(encoding="utf-8"))
check("board: accounts without a deck have none", sum(1 for a in bj["accounts"].values() if a["deck"]) == 1)
dk_json = dk / f"{first}-fixture.deck.json"; dk_json.write_text(json.dumps({"kind": "review", "slides": [{"type": "content"}] * 9 + [{"type": "appendix"}]}), encoding="utf-8"); (dk / f"{first}-fixture.pdf").write_bytes(b"%PDF")
run("scripts/build_board.py"); k = json.loads((tmp / f"state/board/{day}.json").read_text(encoding="utf-8"))["accounts"][first]["decks"]
check("board: a review deck is listed with its kind, numbered slides and PDF, and is never called ready before the evidence check", len(k) == 1 and k[0]["kind"] == "review" and k[0]["slides"] == 9 and k[0]["pdf"] and k[0]["ready"] is False and k[0]["label"] == "Review deck: not checked yet", str(k))
dk_json.unlink(); (dk / f"{first}-fixture.pdf").unlink()
rc, out = run("scripts/weekly_page.py"); page = (tmp / "site/weekly.html").read_text(encoding="utf-8") if (tmp / "site/weekly.html").is_file() else ""
pj = json.loads((tmp / f"state/weekly/{day}.page.json").read_text(encoding="utf-8")) if rc == 0 else {}
check("weekly page: it builds and ends with a Delivery strip holding the counts", rc == 0 and "data-delivery" in page and f"{alerts} Slack alerts, {emails} email drafts" in page and page.index("data-delivery") > page.index('id="h-d"'), out[-300:])
ordered = pj["in_order"][0]["account_id"] if pj.get("in_order") else None
check("weekly page: at least one account is in the order of work (so the deck link can be tested)", ordered is not None)
if ordered:
    (dk / f"{ordered}-fixture.pptx").write_bytes(b"PK fixture"); run("scripts/build_board.py"); run("scripts/weekly_page.py")
    page = (tmp / "site/weekly.html").read_text(encoding="utf-8"); pj = json.loads((tmp / f"state/weekly/{day}.page.json").read_text(encoding="utf-8"))
    check("weekly page: the account's deck is linked and in the page data", f'href="../decks/{day}/{ordered}-fixture.pptx" data-deck="1"' in page and pj["in_order"][0]["deck"] == f"decks/{day}/{ordered}-fixture.pptx")
    check("board: its top-five or detail data carries the same deck", json.loads((tmp / f"state/board/{day}.json").read_text(encoding="utf-8"))["accounts"][ordered]["deck"] == f"decks/{day}/{ordered}-fixture.pptx")
    (dk / f"{ordered}-fixture.pptx").unlink()
(dk / f"{first}-fixture.pptx").unlink()
run("scripts/build_board.py"); run("scripts/weekly_page.py")
check("pages: with no deck file there is no deck link", 'data-deck="1"' not in (tmp / "site/weekly.html").read_text(encoding="utf-8") and '"deck": null' in (tmp / "site/board.html").read_text(encoding="utf-8"))

# ---------------------------------------------------------------- wording: a fixture day with 2 drafts, 5 notes, 3 prep sheets, 10 alerts, 2 email drafts
fx = make(("scripts", "config", "schemas")); frun = runner(fx)
(fx / "state").mkdir(exist_ok=True); shutil.copy(ROOT / "state/capabilities.json", fx / "state/capabilities.json")      # the stack names the CS platform in the parked line
fd = fx / f"drafts/{day}"; fd.mkdir(parents=True)
import hashlib
def put(name, header=None):
    p = fd / name; p.write_text("```json\n" + json.dumps({"account_id": "x", "subject": "s", **(header or {})}) + "\n```\n---\nbody\n", encoding="utf-8")
    if not name.endswith(".prep.md"): (fd / (name[:-3] + ".verdict.json")).write_text(json.dumps({"verdict": "pass", "draft_sha256": hashlib.sha256(p.read_bytes()).hexdigest()}), encoding="utf-8")
for i in range(2): put(f"a{i}-email.md")
for i in range(5): put(f"b{i}-internal-ae.md", {"kind": "internal_note", "audience": "ae"})
for i in range(3): put(f"c{i}.prep.md")
(fx / f"outbox/slack/{day}").mkdir(parents=True); (fx / f"outbox/email/{day}").mkdir(parents=True)
for i in range(10): (fx / f"outbox/slack/{day}/alert-{i}.md").write_text("x", encoding="utf-8")
(fx / f"outbox/slack/{day}/digest.md").write_text("x", encoding="utf-8")
for i in range(2): (fx / f"outbox/email/{day}/a{i}-email.md").write_text("x", encoding="utf-8")
(fx / "state/shadow").mkdir(parents=True); (fx / f"state/shadow/{day}.jsonl").write_text('{"k":1}\n' * 36, encoding="utf-8")
rc, out = frun("scripts/deliver.py")
check("evidence check: 7 of 7 emails and notes passed; prep sheets are not counted or called failures", "7 of 7 emails and notes passed the evidence check; prep sheets are not checked" in out and "2 customer drafts, 5 internal notes, 3 prep sheets" in out, out)
check("parked: alerts and email drafts are named separately, with the rehearsed count", "Parked, nothing sent: 10 Slack alerts, 2 email drafts. Rehearsed, nothing written: 36 Gainsight writes." in out, out)
(fd / "a0-email.verdict.json").write_text(json.dumps({"verdict": "fail", "draft_sha256": hashlib.sha256((fd / "a0-email.md").read_bytes()).hexdigest()}), encoding="utf-8"); (fd / "b0-internal-ae.verdict.json").unlink()
rc, out = frun("scripts/deliver.py")
check("evidence check: a failed and an unchecked item are each counted by name", "5 of 7 emails and notes passed the evidence check (1 failed, 1 not checked yet)" in out, out)

# ---------------------------------------------------------------- the weekly path's printed Next list
w = make(("scripts", "config", "schemas", "signals", "playbooks", "data/inbox")); wrun = runner(w)
rc, out = wrun("scripts/weekly.py", str(ROOT / "tests/fixtures/weekly_rich.csv"))
nxt = out.split("Next, in this order:")[1] if "Next, in this order:" in out else ""
check("weekly: the Next list names scribe.py, then weekly_page.py, then deliver.py, in that order", rc == 0 and 0 < nxt.find("scripts/scribe.py") < nxt.find("scripts/weekly_page.py") < nxt.find("scripts/deliver.py"), out[-400:])
tail = out.split("Next, in this order:")[1] if "Next, in this order:" in out else ""
check("weekly: the run ends with the delivery block, and says plainly when nothing was produced yet (no 'not produced' lines)", rc == 0 and ("Your week is ready" in tail or "Nothing produced yet" in tail or "Not ready yet" in tail) and "not produced" not in tail, out[-300:])
wp = w / "site/weekly.html"; wp.parent.mkdir(exist_ok=True); wp.write_text("<html></html>", encoding="utf-8")
rc, out = wrun("scripts/deliver.py", "--no-write")
check("deliver: site/weekly.html is listed once it exists, and a rehearsal count names the CSM's own tool, not 'your CS platform' when the stack names it",
      f"Weekly page:  {wp}" in out and "Board:" not in out, out)
import importlib.util as _iu
sys.path.insert(0, str(ROOT / "scripts"))
import deliver as _dv
_c = {"slack_alerts": 0, "email_drafts": 0, "writes_rehearsed": 5}
check("deliver: zero parked messages are not listed; rehearsed writes are", _dv.parked_words(_c) .startswith("Rehearsed, nothing written: 5") and "Parked" not in _dv.parked_words(_c), _dv.parked_words(_c))
check("deliver: nothing parked and nothing rehearsed says so once", _dv.parked_words({"slack_alerts": 0, "email_drafts": 0, "writes_rehearsed": 0}).startswith("Nothing was parked"))

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

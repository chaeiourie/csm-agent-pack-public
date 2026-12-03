#!/usr/bin/env python3
"""The morning view (scripts/today.py): one page, in the order a CSM looks, built only from what the last run left.
Run in a throwaway copy (needs today's signals, queue and status; the repository itself is not written).
Run: python3 tests/test_today.py
"""
import hashlib, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
for d in ("risk", "health", "risk_register"):
    if (ROOT / "state" / d).is_dir(): shutil.copytree(ROOT / "state" / d, tmp / "state" / d)
DAY = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
def unwrap(out):
    """today.py wraps long lines at about 100 characters (WI-25): join each continuation line (indented two spaces, no bullet) back onto its bullet."""
    res = []
    for l in out.split("\n"):
        if l.startswith("  ") and not l.startswith("  - ") and res and res[-1].startswith(("- ", "  ")): res[-1] += " " + l.strip()
        else: res.append(l)
    return "\n".join(res)

def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True)
    return r.returncode, (unwrap(r.stdout) + r.stderr if "scripts/today.py" in args else r.stdout + r.stderr)

rc, out = run("scripts/rank_actions.py"); check("ranking runs in the copy", rc == 0, out[-300:])
rc, out = run("scripts/health_status.py"); check("status runs in the copy", rc == 0, out[-300:])
rc, out = run("scripts/risk_register.py"); check("the register builds in the copy", rc == 0, out[-300:])
queue = json.loads((tmp / "actions/queue.json").read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256((tmp / p).read_bytes()).hexdigest()
before = {p: sha(p) for p in (f"state/health/{DAY}.json", "actions/queue.json")}

rc, out = run("scripts/today.py")
check("it runs and prints a morning view for the run date", rc == 0 and out.startswith(f"# Stuey · This morning, {DAY}"), out[:300])
heads = re.findall(r"^## (\d+)\. (.+)$", out, re.M)
check("thirteen sections, numbered in order", [n for n, _ in heads] == [str(i) for i in range(1, 14)], heads)
want = ["Before anything else", "Since your last run", "Waiting on you or due today", "Accounts that need you", "Renewals in the next 30, 60 and 90 days", "Today's actions", "Drafts and decks", "Held messages", "Renewal risk register", "Good news", "Possible injected", "What could not be checked", "Where everything is"]
check("the sections come in the order a CSM looks", all(h.startswith(w) for (_, h), w in zip(heads, want)), heads)
check("it is written to state/today/<date>.md and not to site/", unwrap((tmp / f"state/today/{DAY}.md").read_text(encoding="utf-8")) == out and not list((tmp / "site").glob("today*")) if (tmp / "site").exists() else unwrap((tmp / f"state/today/{DAY}.md").read_text(encoding="utf-8")) == out)

def section(n, text=out):
    m = re.search(rf"^## {n}\. .*?\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""
acts = sorted([a for a in queue["actions"] if a["state"] == "open" and a.get("in_digest")], key=lambda a: a["rank"])
s3 = section(6)
check("every open action in today's digest is listed", all(a["account_name"] in s3 for a in acts) and s3.count("\n- #") + (1 if s3.startswith("- #") else 0) == len(acts), s3[:300])
ranks = [int(x) for x in re.findall(r"^- #(\d+) ", s3, re.M)]
check("the actions are in rank order", ranks == sorted(ranks) and ranks == [a["rank"] for a in acts], ranks)
check("section 1 says nothing is stopped when nothing is", "No tracked run was opened" in section(1) or "Nothing is stopped" in section(1), section(1))
check("possible injected instructions are listed, and said not to be followed", "not followed" in section(11) or "None found" in section(11), section(11))
check("what could not be checked is not hidden", "state/capabilities.md" in section(12) or "capabilities.md was not found" in section(12), section(12))
check("it changed no status and no ranked action", before == {p: sha(p) for p in before})
src = (ROOT / "scripts/today.py").read_text(encoding="utf-8")
check("it calls no outside system and no model (no subprocess, network or connector name in the script)", not re.search(r"subprocess|requests|urllib|mcp__|anthropic", src))

# stop-the-line items come first
(tmp / "state/KILL_SWITCH").write_text("x", encoding="utf-8"); (tmp / "state/SEND_PAUSE").write_text("a message bounced\n", encoding="utf-8")
rc, out2 = run("scripts/today.py", "--no-write")
s1 = section(1, out2)
check("the kill switch and the send pause are the first lines", s1.strip().splitlines()[0].startswith("- The kill switch") and "a message bounced" in s1, s1)
(tmp / "state/KILL_SWITCH").unlink(); (tmp / "state/SEND_PAUSE").unlink()

# a run that stopped is said, and how to resume
rc, o = run("scripts/run_tracker.py", "start", "daily"); rc, o = run("scripts/run_tracker.py", "done", "data")
rc, out3 = run("scripts/today.py", "--no-write")
check("a run with a step recorded minutes ago is in progress, not stopped (WI-03, UI-065)", "is in progress" in section(1, out3) and "stopped before" not in section(1, out3), section(1, out3))
trk = tmp / f"state/run_tracker/{DAY}.daily.json"; tj = json.loads(trk.read_text(encoding="utf-8"))
tj["started_at"] = "2020-01-01T00:00:00+00:00"; tj["steps"]["data"]["at"] = "2020-01-01T00:00:00+00:00"; trk.write_text(json.dumps(tj), encoding="utf-8")
rc, out3 = run("scripts/today.py", "--no-write")
check("a stopped run is reported with where it stopped and how to resume", "stopped before 'watch'" in section(1, out3) and "say /scan in this chat to resume" in section(1, out3).lower(), section(1, out3))
sys.path.insert(0, str(tmp / "scripts")); import run_tracker as rt
cfgp = tmp / "config/company.json"
for s in rt._ids("daily"):
    if s == "data": continue
    r1 = run("scripts/run_tracker.py", "done", s)[0]
    if r1: run("scripts/run_tracker.py", "skip", s, "--reason", "test")
rc, out4 = run("scripts/today.py", "--no-write")
check("a finished run raises no stop line", "stopped before" not in section(1, out4), section(1, out4))

# drafts: checked first, a draft that is not ready is flagged
(tmp / f"drafts/{DAY}").mkdir(parents=True)
hdr = {"account_id": "001TR00010000DUMMY", "kind": "email", "segment": "white_glove", "play": "feature-adoption", "subject": "x", "to": ["a@example.com"]}
(tmp / f"drafts/{DAY}/001TR00010000DUMMY-feature-adoption.md").write_text("```json\n" + json.dumps(hdr) + "\n```\n---\nHello.\n", encoding="utf-8")
(tmp / f"drafts/{DAY}/001TR00010000DUMMY.prep.md").write_text("# prep\n", encoding="utf-8")
rc, out5 = run("scripts/today.py", "--no-write"); s4 = section(7, out5)
check("a draft with no passing verdict is listed as not ready, never as ready", "not ready" in s4 and "not checked yet" in s4, s4)
check("the prep sheet is listed", "Prep sheet" in s4)
check("paths are absolute", str(tmp) in s4, s4)

# held messages: waiting ones only
(tmp / "state/review_ledger.jsonl").write_text(json.dumps({"at": "x", "ticket": "abcd1234abcd1234", "gatekeeper_verdict": "hold", "class_key": "service/x", "flags": ["P3 country missing"], "csm_decision": None}) + "\n"
    + json.dumps({"at": "x", "ticket": "ffff0000ffff0000", "gatekeeper_verdict": "hold", "class_key": "service/x", "flags": [], "csm_decision": "sent_unchanged"}) + "\n", encoding="utf-8")
rc, out6 = run("scripts/today.py", "--no-write"); s5 = section(8, out6)
check("a held message waiting for the CSM is listed with what to say in chat to record the decision (WI-28)", "abcd1234abcd1234" in s5 and 'say "ticket abcd1234abcd1234 discarded"' in s5 and "python3" not in s5, s5)
check("a held message the CSM already decided is not listed", "ffff0000ffff0000" not in s5)

# a missing source is said, not skipped
(tmp / "actions/queue.json").unlink()
rc, out7 = run("scripts/today.py", "--no-write")
check("with no ranked actions the view says so in section 1 and keeps going", rc == 0 and "No ranked actions" in section(1, out7) and len(re.findall(r"^## ", out7, re.M)) == 13, section(1, out7))

# the commands
cmd = (ROOT / ".claude/commands/today.md").read_text(encoding="utf-8"); scan = (ROOT / ".claude/commands/scan.md").read_text(encoding="utf-8")
check("/today runs the script and adds nothing of its own", "scripts/today.py" in cmd and "You add nothing of your own" in cmd and "Never send" in cmd)
check("/scan reaches /today", "today.md" in scan)
check("the command reference lists today.py", "scripts/today.py" in (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8"))
shutil.rmtree(tmp.parent)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""The board and the status history, over two run days in a throwaway copy of the repository.
Run: python3 tests/test_board.py   (the repository itself is not written)
History gains one entry per run and never two for a day; a status change between two runs appears under movement with
both states; the page holds every account once; a status profile that renames a state changes the word on the page.
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/inbox", "playbooks"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def js(rel): p = tmp / rel; return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
cfgp = tmp / "config/company.json"; D1 = json.loads(cfgp.read_text(encoding="utf-8"))["today_override"]; D2 = "2026-11-15"
rc, out = run("scripts/ingest.py"); rc2, out2 = run("scripts/compute_metrics.py"); rc3, out3 = run("scripts/compute_risk.py", "score")
check("day 1: ingest, metrics and risk score run in the copy", rc == rc2 == rc3 == 0, (out + out2 + out3)[-300:])

rc, out = run("scripts/build_board.py")
check("the board stops with the reason when today's status file is missing", rc != 0 and "health_status.py" in out, out[-200:])
rc, out = run("scripts/health_status.py"); h1 = js(f"state/health/{D1}.json")
check("health_status still writes its day file and prints its counts line", rc == 0 and set(h1) == {"date", "counts", "notes", "accounts"} and "status counts:" in out.splitlines()[-1 if "note:" not in out else -2], out[-300:])
hist = js("state/health/history.json"); n = len(h1["accounts"])
check("history: one entry per account after the first run", hist and len(hist) == n and all(len(v["runs"]) == 1 for v in hist.values()))
e = next(iter(hist.values()))["runs"][0]
check("history entry: date, status, reasons, score, points, sources (WI-02: what each status rested on)", set(e) == {"date", "status", "reasons", "score", "points", "sources"} and e["date"] == D1)
run("scripts/health_status.py"); hist = js("state/health/history.json")
check("history: a second run on the same day adds nothing", all(len(v["runs"]) == 1 for v in hist.values()))
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("first day: the board says there is no earlier run instead of inventing movement", rc == 0 and "No earlier run on record" in page and "data-move=" not in page, out)

# an older history: the account moved green -> red on day-13 (outside seven days) and red -> its day-1 state on day 1 (inside)
acc = h1["accounts"]; aid_old = sorted(acc)[0]
hist[aid_old]["runs"] = [{"date": "2026-11-01", "status": "green", "reasons": [], "score": 0, "points": 0}, {"date": "2026-11-05", "status": "red", "reasons": ["risk"], "score": 60, "points": 0}] + hist[aid_old]["runs"]
if hist[aid_old]["runs"][-1]["status"] == "red": hist[aid_old]["runs"][-1]["status"] = "yellow"
(tmp / "state/health/history.json").write_text(json.dumps(hist), encoding="utf-8")

# day 2: the same reviewed signals, one yellow account's band raised to red and one green account's to yellow
cfgp.write_text(cfgp.read_text(encoding="utf-8").replace(f'"today_override": "{D1}"', f'"today_override": "{D2}"'), encoding="utf-8")
for p in list((tmp / "signals").rglob(f"{D1}*")): shutil.copy(p, p.with_name(p.name.replace(D1, D2)))
run("scripts/compute_metrics.py"); rc, out = run("scripts/compute_risk.py", "score")
risk = js(f"state/risk/{D2}.json")
up = sorted(a for a, v in acc.items() if v["status"] == "yellow" and v["reasons"] == ["risk"] and a != aid_old)[0]
gr = sorted(a for a, v in acc.items() if v["status"] == "green" and a != aid_old)[0]
risk["accounts"][up].update(band="red", pending_band=None); risk["accounts"][gr].update(band="yellow", pending_band=None)
(tmp / f"state/risk/{D2}.json").write_text(json.dumps(risk), encoding="utf-8")
rc, out = run("scripts/health_status.py"); h2 = js(f"state/health/{D2}.json"); hist = js("state/health/history.json")
check("day 2: the changed accounts change state", rc == 0 and h2["accounts"][up]["status"] == "red" and h2["accounts"][gr]["status"] == "yellow", out[-300:])
check("history: one more entry per account on the second day, in date order", all([r["date"] for r in v["runs"]][-2:] == [D1, D2] for v in hist.values()) and len(hist[gr]["runs"]) == 2)
run("scripts/health_status.py")
check("history: never two entries for one day", all(len({r["date"] for r in v["runs"]}) == len(v["runs"]) for v in js("state/health/history.json").values()))

rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("the board builds", rc == 0, out)
moves = {(m.group(1), m.group(2)): m for m in re.finditer(r'<li data-move="(since|week)" data-account="([^"]+)" data-from="([^"]*)" data-to="([^"]*)">(.*?)</li>', page)}
lab = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S).group(1))["labels"]
m = moves.get(("since", up))
check("since the last run: Yellow -> Red, with both state words", m and m.group(3) == "yellow" and m.group(4) == "red" and f">{lab['yellow']}<" in m.group(5) and f">{lab['red']}<" in m.group(5) and acc[up]["account_name"] in m.group(5))
check("since the last run: Green -> Yellow, and only the accounts that changed", ("since", gr) in moves and {a for k, a in moves if k == "since"} == {up, gr}, str([a for k, a in moves if k == "since"]))
week = [(m.group(2), m.group(3), m.group(4)) for m in re.finditer(r'<li data-move="(week)" data-account="([^"]+)" data-from="([^"]*)" data-to="([^"]*)">', page)]
check("last 7 days: the day-2 changes and the day-1 change are listed; the older green -> red is not",
      {up, gr} <= {a for a, _, _ in week} and [(f, t) for a, f, t in week if a == aid_old] == [("red", hist[aid_old]["runs"][2]["status"])] and len(week) == 3, str(week))
items = re.findall(r'<button class="item" type="button" data-account="([^"]+)"', page)
check("the page holds every account once", sorted(items) == sorted(h2["accounts"]) and len(items) == len(set(items)), f"{len(items)} items for {len(h2['accounts'])} accounts")
check("each account's row shows its state as a word", all(re.search(rf'data-account="{a}"[^>]*>.*?<span class="badge [a-z]+">{re.escape(lab[v["status"]])}</span>', page) for a, v in h2["accounts"].items()))
y = [a for a, v in h2["accounts"].items() if v["status"] == "yellow"]
check("yellow is grouped by reason with counts", all(f'data-set-reason="{r}">' in page for r in ("risk", "risk-pending", "support", "adoption"))
      and re.search(rf'data-set-reason="risk">Risk <b>{sum("risk" in h2["accounts"][a]["reasons"] for a in y)}</b>', page))
check("one self-contained file: no external script or stylesheet but the fonts", not re.search(r"<script[^>]+src=", page) and all("fonts.googleapis.com" in l or re.search(r'rel="icon" href="data:image/svg\+xml,', l) for l in re.findall(r"<link[^>]+>", page)))
check("the embedded data cannot close its script tag", page.count("</script>") == 2)
check("calls: the page never says a call is recorded; it says 'Not saved yet: n calls waiting' in a sticky bar with 'Copy for Claude'", "Not saved yet: " in page and "Copy for Claude" in page and 'id="callbar"' in page and "position:fixed" in page and not re.search(r"[Rr]ecorded below|your call recorded|Copy commands", page))
check("calls: the lines are /feedback <account> is <status> because <reason>, and the dropdown starts on 'It should be...' with Disagree disabled until chosen",
      "`/feedback ${clean(a.name)} is ${L[to]}`" in page and "' because '" in page and '<option value="">It should be...</option>' in page and 'id="dis" disabled>Disagree</button>' in page and "'Disagree: record ' + L[v]" in page and 'class="btn primary" type="button" id="dis"' not in page)
rc, out = run("scripts/feedback_text.py", "--dry", f"{acc[up]['account_name']} is red because they asked for the contract")
check("the line the board builds is one /feedback accepts", rc == 0 and "would record" in out and "red" in out, out)
rc, out = run("scripts/status_feedback.py", up, "agree")
check("status_feedback.py without --confirm records nothing: it says what it would record", rc == 0 and "Would record" in out and "recorded:" not in out, out)
rc, out = run("scripts/status_feedback.py", up, "agree", "--confirm")
check("status_feedback.py records an agree once the CSM confirms", rc == 0 and "recorded" in out, out)


# top five, renewal context, plain words, next step, glossary, the JSON behind the page (rank_actions run on day 2)
rc, out = run("scripts/rank_actions.py"); q = js("actions/queue.json")
check("rank_actions runs in the copy", rc == 0 and q and q["date"] == D2, out[-200:])
allq = sorted((a for a in q["actions"] if a["state"] == "open" and a["in_digest"]), key=lambda a: a["rank"])
reg7 = [a["action_id"] for a in allq if not a.get("budget_exempt")][:7]      # WI-06: the daily limit's 7, plus every action outside the limit (budget_exempt)
allq = [a for a in allq if a["action_id"] in reg7 or a.get("budget_exempt")]; n_ex = sum(1 for a in allq if a.get("budget_exempt"))
openq = []
for a_ in allq:      # the top 5 lists ACCOUNTS, each led by its highest-ranked action
    if a_["account_id"] not in [x["account_id"] for x in openq]: openq.append(a_)
openq = openq[:7 + n_ex]      # config ranking.daily_digest: the same number as the digest, plus the exempt ones
first = openq[0]; (tmp / f"drafts/{D2}").mkdir(parents=True, exist_ok=True)
(tmp / f"drafts/{D2}/{first['account_id']}-reminder.md").write_text("x", encoding="utf-8"); (tmp / f"drafts/{D2}/{openq[1]['account_id']}.prep.md").write_text("INTERNAL", encoding="utf-8")
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8"); bj = js(f"state/board/{D2}.json")
check("the board also writes state/board/<day>.json with the top five, accounts and glossary", rc == 0 and bj and bj["day"] == D2 and {"top5", "accounts", "glossary", "movement", "counts"} <= set(bj), out[-200:])
top = bj["top5"]; sec = re.search(r'<ol class="top5">(.*?)</ol>', page, re.S)
check("top list: up to daily_digest (7) accounts, each once, in the order of their top open in-digest action; each account's other actions are short lines under it", [t["account_id"] for t in top] == [a["account_id"] for a in openq] and sec and sec.group(1).count("<li ") == len(openq) <= 7 + n_ex and all(len(t["also"]) == sum(x["account_id"] == t["account_id"] for x in allq) - 1 for t in top)
      and sec.group(1).count('class="t-also') == sum(len(t["also"]) for t in top), str([t["rank"] for t in top]))
check("top 5 appears before the state tiles", page.index('id="h-top"') < page.index('id="h-states"'))
check("top 5 line: verb phrase, account, reason, renewal date and days read from the record",
      all(t["step"] and t["reason"] and t["account_name"] in sec.group(1) and (t["renewal_date_text"] is None or (t["renewal_date_text"] in t["renewal"] and f"in {int(t['days_to_renewal'])} days" in t["renewal"])) for t in top)
      and all(js(f"data/metrics/{t['account_id']}.json")["days_to_renewal"] == t["days_to_renewal"] for t in top if t["days_to_renewal"] is not None))
li = re.findall(r'<li data-top="[^"]+">(.*?)</li>', page, re.S)
check("top 5 line: a link to the draft or prep sheet when the file exists, 'no draft yet' when not",
      f'href="../drafts/{D2}/{first["account_id"]}-reminder.md"' in li[0] and f'href="../drafts/{D2}/{openq[1]["account_id"]}.prep.md"' in li[1] and all("no draft yet" in x for x in li[2:]) and "no draft yet" not in li[0], str(li[0])[-300:])
# labels by kind, verdict beside a draft or note
nd = tmp / f"drafts/{D2}"; a0, a1 = first["account_id"], openq[1]["account_id"]
hdr = lambda kind_fields: "```json\n" + json.dumps({"account_id": "x", "subject": "s", **kind_fields}) + "\n```\n---\nbody\n"
(nd / f"{a0}-reminder.md").write_text(hdr({"to": "a@b.example", "message_class": "m/v1/en"}), encoding="utf-8")
(nd / f"{a1}-internal-competitive-defence.md").write_text(hdr({"kind": "internal_note", "audience": "ae"}), encoding="utf-8")
import hashlib
for nm, vd in ((f"{a0}-reminder", "pass"), (f"{a1}-internal-competitive-defence", "fail")):
    (nd / f"{nm}.verdict.json").write_text(json.dumps({"verdict": vd, "draft_sha256": hashlib.sha256((nd / f"{nm}.md").read_bytes()).hexdigest()}), encoding="utf-8")
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8"); li = re.findall(r'<li data-top="[^"]+">(.*?)</li>', page, re.S)
check("top 5 labels a draft by kind: 'Draft email' for a customer email, 'Internal note (for the AE)' for a note", ">Draft email</a>" in li[0] and ">Internal note (for the AE)</a>" in li[1] and "Prep sheet" not in li[0], li[0][-300:] + li[1][-300:])
check("top 5 shows the verifier's verdict next to a draft or note: checked, failed check", 'data-verdict="checked">(checked)' in li[0] and 'data-verdict="failed check">(failed check)' in li[1])
(nd / f"{a0}-reminder.md").write_text(hdr({"to": "a@b.example", "message_class": "m/v1/en"}) + "edited", encoding="utf-8")
rc, out = run("scripts/build_board.py"); li = re.findall(r'<li data-top="[^"]+">(.*?)</li>', (tmp / "site/board.html").read_text(encoding="utf-8"), re.S)
check("a draft edited after its check reads 'not checked yet'", 'data-verdict="not checked yet">(not checked yet)' in li[0])
for aud, word in (("support", "for support"), ("self", "for you")):
    (nd / f"{a1}-internal-competitive-defence.md").write_text(hdr({"kind": "internal_note", "audience": aud}), encoding="utf-8")
    rc, out = run("scripts/build_board.py"); check(f"an internal note for audience {aud} reads 'Internal note ({word})'", f">Internal note ({word})</a>" in (tmp / "site/board.html").read_text(encoding="utf-8"))
(nd / f"{a1}-internal-competitive-defence.md").unlink(); (nd / f"{a1}-internal-competitive-defence.verdict.json").unlink()
(nd / f"{a0}-reminder.md").write_text("x", encoding="utf-8"); (nd / f"{a0}-reminder.verdict.json").unlink()
rc, out = run("scripts/build_board.py")
plain_text = lambda x: re.sub(r"<[^>]+>", " ", re.sub(r"<span class=\"tag\"[^>]*>.*?</span>", "", x))
check("top 5 sentences carry no trigger codes; the code is only a small tag", all(not re.search(r"\b[ARE]-\d\d\b", plain_text(x)) for x in li) and all('class="tag"' in x for x in li))
sigs = [s for a in bj["accounts"].values() for s in a["signals"]]
check("every signal line carries renewal context", sigs and all(s["renewal"] and any(w in s["renewal"] for w in ("Renews", "not available", "Contract anniversary", "Renewal or anniversary")) for s in sigs))
check("a call or ticket signal carries that record's date", any(any(d.startswith("Call on 20") for d in s["evidence_dates"]) for s in sigs) and any(any(d.startswith("Ticket ") and " on 20" in d for d in s["evidence_dates"]) for s in sigs))
check("signal text and why lines have no trigger codes and no decimal scores in CSM-facing wording",
      all(not re.search(r"\b[ARE]-\d\d\b|Score \d|\(score", s["plain"]) for s in sigs) and all(not re.search(r"\b[ARE]-\d\d\b|\(score|threshold", w) for a in bj["accounts"].values() for w in a["why"]))
check("the risk band shows as a word; the score is only a tooltip and in the JSON", 'Risk score' not in page and all("risk_score" in a for a in bj["accounts"].values()) and "title=\"${a.risk_score" in page)
byid = {t["account_id"] for t in openq}
check("each account row has a Next step: its top open action, or 'Nothing needed'",
      all(a["next_step"] for a in bj["accounts"].values()) and any(a["next_step"] == "Nothing needed" for a in bj["accounts"].values()) and page.count('class="next"') == len(bj["accounts"])
      and all(bj["accounts"][t["account_id"]]["next_step"] == t["step"] for t in top if t["rank"] == min(x["rank"] for x in q["actions"] if x["account_id"] == t["account_id"] and x["state"] == "open")))
check("footer glossary names every state and both segments", all(w in page.split('aria-label="Glossary"')[1] for w in (lab["red"], lab["yellow"], lab["green"], lab["green_expansion"], "White glove", "Scale")))
check("on a narrow screen the account list scrolls with the page, not in its own box", re.search(r"@media \(max-width:760px\)\{.*?\.pick>\.list\{[^}]*max-height:none;overflow:visible", page))
sys.path.insert(0, str(tmp / "scripts")); import plain as P
check("plain.summary strips codes and scores", P.summary("Risk band is yellow (was none (first run)). Score 40.9: R-01+R-12 28.1; R-07 12.8.") == "Risk band is yellow (first run, no earlier band)."
      and P.summary("X has two open high-severity adoption signals A-02 and A-15: activation is 39.3% at day 62.") == "X has two open high-severity adoption signals: activation is 39.3% at day 62."
      and P.summary("one open signal, A-04: activation fell 13.0 points") == "one open signal: activation fell 13.0 points")
check("plain.renewal_text says 'not available' for a missing record", P.renewal_text({"date": None, "date_text": None, "days": None}) == "renewal date not available" and P.verb("nope") == "Review this signal")

(tmp / "config/status_profile.json").write_text(json.dumps({"settings": {"health": {"labels": {"yellow": "Watch", "green_expansion": "Grow now"}}}}), encoding="utf-8")
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("a status profile that renames a state: the page uses the new word everywhere", rc == 0 and '<span class="badge warn">Watch</span>' in page and ">Yellow<" not in page and ">Green + expansion<" not in page and ">Grow now<" in page
      and '<option value="yellow">Watch</option>' in page and "Watch · Risk" in page)
m = re.search(rf'<li data-move="since" data-account="{up}".*?</li>', page)
check("movement uses the renamed word too", m and ">Watch<" in m.group(0))
shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

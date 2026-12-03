#!/usr/bin/env python3
"""The CSM's own status call (WI-10): recorded once, read by one helper (scripts/status_override.py), shown beside the computed
status on /why, the morning view, the digest, the writer's context, the board and the risk register; it expires on the next
material change, on its --until date, or when the CSM agrees; it never changes the computed status.
Run: python3 tests/test_status_override.py   (throwaway copy of the repository; the repository itself is not written)
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "playbooks", "data/inbox", "evals/runs"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
for s in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"]):
    rc, out = run(*s)
    if rc: check("setup " + " ".join(s), False, out[-300:]); sys.exit(1)
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
h = json.loads((tmp / f"state/health/{day}.json").read_text(encoding="utf-8"))
yel = sorted(((k, v["account_name"]) for k, v in h["accounts"].items() if v["status"] == "yellow"), key=lambda x: x[1])
(aid, name), (aid2, name2) = yel[0], yel[1]
LOG = tmp / "reviews/status_feedback.jsonl"
D = re.sub(r"^0", "", f"{int(day[8:])} ") + __import__("datetime").date.fromisoformat(day).strftime("%b")        # '14 Nov'
BESIDE = f"Yellow (computed) · Red (your call, {D})"

# nothing recorded: nothing shown
rc, out = run("scripts/why.py", name)
check("no call recorded: /why shows no 'your call' line", rc == 0 and "your call" not in out.lower(), out[:300])

# record a call that differs from the computed status
rc, out = run("scripts/status_feedback.py", aid, "red", "they asked for the contract copy", "--confirm")
check("recording a differing call says how it will be shown", rc == 0 and BESIDE in out, out)
rc, out = run("scripts/why.py", name)
check("/why: 'Yellow (computed) · Red (your call, <date>)' with the reason; the computed status line is unchanged", rc == 0 and BESIDE in out and "they asked for the contract copy" in out and f"{name} (" in out and ") is Yellow on" in out, out[:500])
rc, out = run("scripts/today.py", "--no-write")
check("/today shows the call beside the computed status", rc == 0 and BESIDE in " ".join(out.split()) and name in out,      # long lines wrap (WI-25)
       out[:300])
rc, out = run("scripts/risk_register.py", "--md")
check("risk register: the account is enrolled on the CSM's Red call and shows both", rc == 0 and f"## {name}" in out and BESIDE in out, out[:200])
rc, out = run("scripts/build_board.py")
page = (tmp / "site/board.html").read_text(encoding="utf-8")
data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S).group(1))
check("board: the data holds the call and the list shows it beside the state", rc == 0 and data["accounts"][aid]["call"]["status"] == "red" and BESIDE in page and 'data-your-call="1"' in page, out[-200:])
check("board: the computed state is still the account's state", data["accounts"][aid]["status"] == "yellow")
rc, out = run("-c", "import sys; sys.path.insert(0,'scripts'); import briefing; print(briefing.context_text())")
check("the briefing-writer's context carries the call as the CSM's own", rc == 0 and BESIDE in out and "CSM's own status call" in out, out[-300:])
(tmp / "state").mkdir(exist_ok=True); (tmp / "state/run_costs.jsonl").open("a", encoding="utf-8").write(json.dumps({"date": day, "agent": "test", "model": "m", "tokens": 1, "seconds": 1}) + "\n")
shutil.copytree(tmp / "evals/runs" / day / "drafter", tmp / "drafts" / day, dirs_exist_ok=True)
rc, out = run("scripts/scribe.py")
dg = (tmp / f"outbox/slack/{day}/digest.md").read_text(encoding="utf-8") if rc == 0 else out
check("the digest lists 'Your status calls' with both statuses", rc == 0 and "Your status calls" in dg and BESIDE in dg, dg[-300:] if rc else "")

# it still counts for tuning
rc, out = run("scripts/tune_status.py")
check("the call still counts for tuning", rc == 0 and "1 account(s) with a recorded CSM call" in out, out[:300])

# expiry: a past --until date
rc, out = run("scripts/status_feedback.py", aid2, "red", "watch this one", "--until", "2026-01-01", "--confirm")
rc, out = run("scripts/why.py", name2)
check("a call past its --until date is no longer shown", rc == 0 and "your call" not in out.lower(), out[:300])
rc, out = run("scripts/status_feedback.py", aid2, "red", "x", "--until", "next week")
check("--until must be a date", rc != 0 and "YYYY-MM-DD" in out, out)
rc, out = run("scripts/status_feedback.py", aid2, "red", "watch this one", "--until", "2026-12-31", "--confirm")
rc, out = run("scripts/why.py", name2)
check("a call before its --until date is shown and says when it holds until", BESIDE in out and "until 31 Dec" in out, out[:400])

# the next material change: the computed status moves
rows = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines()]
rows[0]["script_status"] = "green"; LOG.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")      # as if it was Green when the call was made
rc, out = run("scripts/why.py", name)
check("the computed status moved since the call: the override has expired", rc == 0 and "your call" not in out.lower(), out[:300])
rows[0]["script_status"] = "yellow"; LOG.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

# a call the CSM takes back (withdraw, WI-08) is no longer shown
rc, out = run("scripts/status_feedback.py", aid2, "withdraw", "--confirm")
rc2, out2 = run("scripts/why.py", name2)
check("a withdrawn call is no longer shown beside the computed status", rc == 0 and "taken back" in out and "your call" not in out2.lower() and "withdrawn" not in out2.lower(), out + out2[:300])
rc, out = run("scripts/status_feedback.py", aid2, "red", "not confirmed yet")
rc2, out2 = run("scripts/why.py", name2)
check("a call without --confirm is only proposed: nothing is shown", rc == 0 and "Would record" in out and "your call" not in out2.lower(), out + out2[:300])

# agree ends it
rc, out = run("scripts/status_feedback.py", aid, "agree", "--confirm")
rc, out = run("scripts/why.py", name)
check("recording 'agree' ends the override", rc == 0 and "your call" not in out.lower(), out[:300])
rc, out = run("scripts/status_feedback.py", aid, "yellow", "same as computed", "--confirm")
rc, out = run("scripts/why.py", name)
check("a call equal to the computed status is not an override", rc == 0 and "your call" not in out.lower())

print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

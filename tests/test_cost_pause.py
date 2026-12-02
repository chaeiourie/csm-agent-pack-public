#!/usr/bin/env python3
"""WI-27: cost visible before money is spent, and a pause that really pauses (scan_plan --gate, --accounts, run_prices, /pause, /resume,
run_tracker refusal, doctor and selfcheck lines, zero-token rows, the scribe cap, default profile, command files, the setup cap question).
Run: python3 tests/test_cost_pause.py   (throwaway copies; writes nothing in the repository)
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "playbooks", "data/inbox"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
def run(*args, env=None):
    e = {k: v for k, v in os.environ.items() if k not in ("CSM_IGNORE_PERSONAL", "CSM_RUN_PROFILE", "CSM_UNATTENDED")}; e.update(env or {})
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env=e); return r.returncode, r.stdout + r.stderr
def read(rel): return (ROOT / rel).read_text(encoding="utf-8")

# price table and the estimate without an ingest
pr = json.loads(read("config/run_prices.json"))
check("price table is labelled assumed, dated, and says the plan may differ", pr["status"] == "assumed" and re.match(r"\d{4}-\d\d-\d\d", pr["taken_on"]) and "plan may" in pr["_about"].replace("\n", " "))
rc, out = run("scripts/scan_plan.py", "--accounts", "80", "--white-glove", "10")
check("scan_plan --accounts works with no ingest and prints dollars, minutes and a week", rc == 0 and "$" in out and "(estimated)" in out and "minutes" in out and "Cost of a week" in out, out[-400:])
check("the dollar line names the price date and that dollars are assumed", "assumed" in out and pr["taken_on"] in out)
rc, out = run("scripts/scan_plan.py", "--gate", "--accounts", "80", "--white-glove", "10")
check("--gate prints the question with calls, dollars and minutes", rc == 0 and re.search(r"Run it\? \(about \d+ to \d+ agent calls, about \$[\d.,]+ to \$[\d.,]+, about \d+ to \d+ minutes\)", out), out)
check("a 150-account book defaults to lite, an 80-account book to standard", "Profile lite" in run("scripts/scan_plan.py", "--gate", "--accounts", "150")[1] and "Profile standard" in out)
rc, out = run("scripts/scan_plan.py", "--gate", "--accounts", "50", env={"CSM_UNATTENDED": "1"})
check("an unattended run without a cap refuses", rc == 2 and "no spending cap" in out, out)
run("scripts/run_profile.py", "cap", "--usd", "10")
rc, out = run("scripts/scan_plan.py", "--gate", "--accounts", "50", "--unattended")
check("an unattended run with a cap goes on without a question", rc == 0 and "Run it?" not in out and "cap is set" in out, out)
check("the --command line marks the run unattended", "CSM_UNATTENDED=1 claude -p" in read("scripts/scan_plan.py"))

# default profile
P = json.loads(read("config/run_profiles.json"))
check("default is standard, and lite above 100 accounts", P["default_when_unset"] == "standard" and P["lite_above_accounts"] == 100)
rc, out = run("-c", "import sys; sys.path.insert(0,'scripts'); import common, json; c=common.company(); print(json.dumps(c.get('account_review')))")
check("with no choice made the standard caps apply (10 accounts reviewed)", json.loads(out.strip().splitlines()[-1]).get("max_accounts") == 10, out)

# pause
rc, out = run("scripts/pause.py", "pause", "until", "2026-12-20", "--reason", "on leave")
check("pause until a date writes state/SCAN_PAUSE", rc == 0 and (tmp / "state/SCAN_PAUSE").is_file() and "paused until 2026-12-20" in out, out)
rc, out = run("scripts/run_tracker.py", "start", "daily"); check("a paused run does not start", rc != 0 and "paused" in out and not (tmp / "state/run_tracker").exists(), out)
rc, out = run("scripts/scan_plan.py", "--gate", "--accounts", "5"); check("the cost gate refuses while paused", rc == 2 and "paused" in out, out)
rc, out = run("scripts/doctor.py"); check("doctor reports the pause and does not say nothing blocks a run", "paused" in out and "Nothing blocks a run" not in out, out[-300:])
rc, out = run("scripts/pause.py", "status"); check("status says paused", "paused until 2026-12-20" in out, out)
check("today's view carries the pause", "Scans are paused" in run("-c", "import sys; sys.path.insert(0,'scripts'); import today, pause; print(pause.line())")[1])
rc, out = run("scripts/pause.py", "resume"); check("resume removes the pause", rc == 0 and not (tmp / "state/SCAN_PAUSE").exists())
rc, out = run("scripts/pause.py", "pause", "until", "2000-01-01"); check("a date in the past is refused", rc != 0 and "not after today" in out, out)
run("scripts/pause.py", "pause"); rc, out = run("scripts/run_tracker.py", "start", "daily"); check("pause with no date holds until /resume", rc != 0 and "until you say /resume" in out)
run("scripts/pause.py", "resume")
(tmp / "state/KILL_SWITCH").write_text("x", encoding="utf-8")
rc, out = run("scripts/doctor.py"); check("kill switch on: doctor says it blocks and not 'Nothing blocks a run'", rc == 1 and "kill switch" in out and "Nothing blocks a run" not in out, out[-300:])
rc, out = run("scripts/selfcheck.py"); check("selfcheck names the kill switch", "kill switch" in out.lower(), out[-300:])
(tmp / "state/KILL_SWITCH").unlink()

# zero-token rows
day = "2026-11-12"
rc, out = run("scripts/run_cost.py", "record", "--agent", "x", "--model", "m", "--tokens", "0", "--seconds", "1", "--day", day)
check("a 0-token row is flagged", rc == 0 and "WARNING" in out and '"zero_tokens": true' in (tmp / "state/run_costs.jsonl").read_text(encoding="utf-8"))
rc, out = run("scripts/run_cost.py", "summary", "--day", day); check("a 0-token row is not counted as a recorded run", "nothing recorded" in out and "1 row(s)" in out, out)
run("scripts/run_cost.py", "record", "--agent", "x", "--model", "m", "--tokens", "500", "--seconds", "1", "--day", day)
run("scripts/run_profile.py", "cap", "--tokens", "100")
rc, out = run("-c", "import sys; sys.path.insert(0,'scripts'); import run_cost; print(run_cost.cap_status('%s')['exceeded'])" % day)
check("cap_status lists an exceeded cap (the scribe refuses on it)", "500 tokens" in out, out)
check("the scribe checks the cap and no longer says to record 0", "cap_status" in read("scripts/scribe.py") and "record 0" not in read("scripts/scribe.py"))

# command files and wording
scan = read(".claude/commands/scan.md")
check("scan.md maps today/morning/view to the view and daily/now/run to a scan after a question", "`today`, `morning` or `view`" in scan and "daily`, `now` or `run`" in scan and "Run it?" in scan)
for c in ("daily-scan", "weekly-plan", "renewal-review"):
    check(f"{c} asks the cost question before anything starts", "scan_plan.py --gate" in read(f".claude/commands/{c}.md"))
check("/pause and /resume exist, and 'on leave' maps to /pause", "on leave" in read(".claude/commands/pause.md") and (ROOT / ".claude/commands/resume.md").is_file() and "/pause" in read("CLAUDE.md"))
check("prep and qbr-prep say how many agents and minutes before the chain", "this starts about" in read(".claude/commands/prep.md") and "this starts about" in read(".claude/commands/qbr-prep.md"))
si = read("scripts/setup_interview.py")
check("the greeting suggests /today and /why, not /scan", "/today (the morning view) and /why" in si and "explore the demo, with /scan" not in si)
check("set-up asks for a spending cap", 'Q("spend_cap"' in si)
check("README says what a scan costs", "What a scan costs" in read("README.md"))

print("\n" + ("ALL PASS" if not fails else f"{fails} FAILED")); sys.exit(1 if fails else 0)

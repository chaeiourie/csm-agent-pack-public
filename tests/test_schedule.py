#!/usr/bin/env python3
"""The scheduled rhythm (WI-56): /schedule prints the runs in the CSM's time zone, refuses an unattended recipe without a dollar cap,
every scheduled line starts with the preflight, nothing is installed, /today opens with how old the last scan is, and the brief reaches
a folder without git. Run in a throwaway copy; the repository's own state is not touched.
Run: python3 tests/test_schedule.py
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
DAY = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
ENV = {k: v for k, v in os.environ.items() if k not in ("CSM_IGNORE_PERSONAL", "CSM_RUN_PROFILE", "CSM_TODAY")}
def run(*a, env=None):
    r = subprocess.run([sys.executable, *a], cwd=tmp, capture_output=True, text=True, env=env or ENV)
    return r.returncode, r.stdout + r.stderr

# 1. show: every run, in the CSM's time zone; not ready without a cap
rc, out = run("scripts/schedule.py", "show")
tz = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["csm"]["timezone"]
check("show names the CSM's time zone and says nothing runs until scheduled", rc == 0 and tz in out and "Nothing runs unless you schedule it" in out, out)
for words in ("weekdays 05:20", "weekdays 06:40", "Friday 16:10", "1st of the month", "weekly"):
    check(f"show lists {words}", words in out, out)
check("show says unattended runs are NOT READY without a cap", "NOT READY" in out and "run_profile.py cap --usd" in out, out)

# 2. no cap: every recipe is refused, and the preflight stops a scheduled line
for cmd in ("cron", "task", "write"):
    rc, out = run("scripts/schedule.py", cmd)
    check(f"{cmd} is refused without a dollar cap", rc == 2 and "STOP" in out and "--usd" in out, out)
check("nothing was written without a cap", not (tmp / "state/schedule").exists())
rc, out = run("scripts/schedule.py", "preflight", "daily"); check("preflight stops a scheduled run without a cap (exit 2)", rc == 2 and "STOP" in out, out)
rc, out = run("scripts/run_profile.py", "cap", "--tokens", "500000"); check("a token-only cap is set", rc == 0, out)
rc, out = run("scripts/schedule.py", "cron"); check("a token-only cap is not enough: the dollar cap is the hard stop", rc == 2 and "cannot stop a run on its own" in out, out)

# 3. with a dollar cap: the recipes
rc, out = run("scripts/run_profile.py", "cap", "--usd", "12"); check("a dollar cap is set", rc == 0, out)
rc, cron = run("scripts/schedule.py", "cron")
check("cron prints with a cap", rc == 0, cron)
lines = [l for l in cron.splitlines() if l and not l.startswith("#")]
check("cron sets CRON_TZ to the CSM's time zone", f"CRON_TZ={tz}" in lines, cron)
jobs = [l for l in lines if not l.startswith("CRON_TZ")]
check("six scheduled lines (maintain, daily, brief, weekly, review, renewals)", len(jobs) == 6, jobs)
check("every line runs the preflight first", all("scripts/schedule.py preflight" in l.split("&&")[2] for l in jobs), jobs)
check("the daily scan is weekdays 06:40", any(l.startswith("40 6 * * 1-5 ") and "/scan daily" in l for l in jobs), jobs)
check("the maintain run is weekdays 05:20", any(l.startswith("20 5 * * 1-5 ") and "/maintain" in l for l in jobs), jobs)
check("the Friday review is 16:10 on day 5", any(l.startswith("10 16 * * 5 ") and "/learn-from-reviews" in l for l in jobs), jobs)
check("the renewal review is the 1st of the month", any(l.split()[2] == "1" and "/scan renewals" in l for l in jobs), jobs)
check("every model run carries the dollar cap", all("--max-budget-usd 12" in l for l in jobs if "claude -p" in l) and sum("claude -p" in l for l in jobs) == 5, jobs)
check("the brief line builds the brief locally, with no git and no Claude session", any("apps/sentinel/run.py --check-only --live" in l and "claude -p" not in l and "git " not in l for l in jobs), jobs)
check("the recipe never touches a guarded file or crontab itself", "settings.json" not in "\n".join(jobs) and "permissions.json" not in "\n".join(jobs))
import re as _re, shlex as _sh
def grants(line):
    """The tool rules a printed claude -p line grants: every argument after --allowedTools up to the next shell redirect."""
    if "--allowedTools" not in line: return []
    return _sh.split(line[line.index("--allowedTools"):].split(">>")[0])[1:]
model_jobs = [l for l in jobs if "claude -p" in l]
allowed = [g for l in model_jobs for g in grants(l)]
writes = [g for g in allowed if _re.match(r"(Write|Edit|MultiEdit|NotebookEdit)\b", g)]
check("the recipe grants no plain Write or Edit (every write rule names a folder)", writes and all(_re.fullmatch(r"(Write|Edit)\([a-z]+/\*\*\)", g) for g in writes), writes)
bad = [g for g in writes if _re.search(r"\((\.claude|config|scripts|schemas|playbooks|tests|evals)(/|\*|\))", g) or "*" == g[g.find("(") + 1:g.find("(") + 2]]
check("the recipe grants no write to .claude/, config/ or scripts/ (or any other code or guard folder)", not bad and all(g[g.find("(") + 1:].split("/")[0] in ("signals", "state", "drafts", "decks", "actions") for g in writes), writes)
other = [g for l in model_jobs if "/maintain" not in l for g in grants(l)]; mnt = [g for l in model_jobs if "/maintain" in l for g in grants(l)]
check("Bash is granted only for the pack's own scripts (every run but /maintain)", {g for g in other if g.startswith("Bash")} == {"Bash(python3 scripts/*)"}, other)
check("/maintain gets WI-13's maintainer rules too (tests and evals), nothing wider", {g for g in mnt if g.startswith("Bash")} == {"Bash(python3 scripts/*)", "Bash(python3 tests/*)", "Bash(python3 evals/*)"}, mnt)
sys.path.insert(0, str(tmp / "scripts")); import unattended as _U
check("the recipe's Bash rules are the one allow-list (scripts/unattended.py) the command-reference names",
      set(_U.ALLOW) | set(_U.MAINTAINER) == {g for g in allowed if g.startswith("Bash")} and all(r in (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8") for r in _U.ALLOW + _U.MAINTAINER))
rc, out = run("scripts/schedule.py", "show")
check("show says the allow-list in .claude/settings.json is missing when there is none", "Allow-list for unattended runs" in out and "missing Bash(python3 scripts/*)" in out, out)
(tmp / ".claude").mkdir(exist_ok=True); shutil.copy(ROOT / ".claude/settings.json", tmp / ".claude/settings.json")
shipped = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["allow"]
rc, out = run("scripts/schedule.py", "show")
exp_missing = [r for r in _U.ALLOW + _U.MAINTAINER if r not in shipped]
check("show names exactly the rules the shipped settings lack (a guarded edit for a person)", ("missing " + ", ".join(exp_missing)) in out if exp_missing else "complete" in out, out)
shutil.rmtree(tmp / ".claude")
check("the weekly line runs with CSM_RUN=weekly, so its cost rows and digest are tagged explicitly", any("/scan weekly" in l and "CSM_RUN=weekly claude -p" in l for l in jobs) and not any("/scan daily" in l and "CSM_RUN" in l for l in jobs), jobs)

# the weekly slot follows config/market.json brief.delivery, converted to the CSM's time zone
m = json.loads((tmp / "config/market.json").read_text(encoding="utf-8")); m["brief"]["delivery"] = {"day": "tuesday", "time": "09:15", "timezone": tz}
(tmp / "config/market.json").write_text(json.dumps(m), encoding="utf-8")
rc, cron = run("scripts/schedule.py", "cron")
check("the weekly plan follows brief.delivery (Tuesday 09:15)", any(l.startswith("15 9 * * 2 ") and "/scan weekly" in l for l in cron.splitlines()), cron)
check("the brief build is one hour before it", any(l.startswith("15 8 * * 2 ") and "apps/sentinel/run.py" in l for l in cron.splitlines()), cron)
m["brief"]["delivery"] = {"day": "monday", "time": "07:30", "timezone": "Asia/Tokyo"}; (tmp / "config/market.json").write_text(json.dumps(m), encoding="utf-8")
rc, out = run("scripts/schedule.py", "show")
check("a delivery in another time zone is converted and the conversion is said", "Asia/Tokyo" in out and f"in {tz} this week" in out, out)

rc, task = run("scripts/schedule.py", "task")
check("task prints one entry per model run, each starting with the preflight", rc == 0 and task.count("preflight") >= 5 and "WI-13" in task, task)
check("the task recipe names the same narrow write rules, never plain Write", "Write(signals/**)" in task and ", Write," not in task and ", Edit," not in task, task)
# arguments: --help before anything, unknown arguments and run ids refused, nothing written
rc, out = run("scripts/schedule.py", "preflight", "--help"); check("preflight --help prints help, not OK", rc == 0 and not out.startswith("OK") and "Usage" in out, out[:200])
shutil.rmtree(tmp / "state/schedule", ignore_errors=True)
rc, out = run("scripts/schedule.py", "write", "--help"); check("write --help writes nothing", rc == 0 and not (tmp / "state/schedule").exists(), out[:200])
rc, out = run("scripts/schedule.py", "preflight", "nonsense"); check("an unknown run id is refused", rc == 1 and "STOP" in out and "maintain" in out, out)
rc, out = run("scripts/schedule.py", "preflight"); check("preflight with no run id is refused", rc == 1 and "STOP" in out, out)
rc, out = run("scripts/schedule.py", "write", "extra"); check("an unknown extra argument is refused and nothing is written", rc == 1 and not (tmp / "state/schedule").exists(), out)
rc, out = run("scripts/schedule.py", "bogus"); check("an unknown command is refused", rc == 1 and "STOP" in out, out)
rc, out = run("scripts/schedule.py", "write")
check("write saves both recipes under state/schedule/ and installs nothing", rc == 0 and (tmp / "state/schedule/crontab.txt").is_file() and (tmp / "state/schedule/tasks.md").is_file() and "Nothing is installed" in out, out)
rc, out = run("scripts/schedule.py", "preflight", "daily"); check("preflight is OK with a cap", rc == 0 and out.startswith("OK"), out)
(tmp / "state/KILL_SWITCH").write_text("x", encoding="utf-8")
rc, out = run("scripts/schedule.py", "preflight", "daily"); check("preflight stops on the kill switch (exit 1)", rc == 1 and "KILL_SWITCH" in out, out)
(tmp / "state/KILL_SWITCH").unlink()

# 4. last scan: N days ago, counted by the script from the newest finished daily run
sys.path.insert(0, str(tmp / "scripts")); os.chdir(tmp)
import run_tracker, schedule
rc, out = run("scripts/schedule.py", "last"); check("no finished scan: said plainly", rc == 0 and "no" in out and "daily scan" in out, out)
from datetime import date, timedelta
d0 = (date.fromisoformat(DAY) - timedelta(days=3)).isoformat()
done = {"mode": "daily", "day": d0, "started_at": "x", "steps": {s: {"status": "done"} for s in run_tracker._ids("daily")}}
(tmp / "state/run_tracker").mkdir(parents=True, exist_ok=True); (tmp / f"state/run_tracker/{d0}.daily.json").write_text(json.dumps(done), encoding="utf-8")
d1 = (date.fromisoformat(DAY) - timedelta(days=1)).isoformat()      # a newer run that stopped does not count as a scan
(tmp / f"state/run_tracker/{d1}.daily.json").write_text(json.dumps({"mode": "daily", "day": d1, "started_at": "x", "steps": {"data": {"status": "done"}}}), encoding="utf-8")
rc, out = run("scripts/schedule.py", "last")
check("the last finished daily scan, 3 days ago (a stopped later run does not count)", f"Last scan: {d0} (3 days ago)" in out, out)
for d in ("data/accounts", "data/metrics"):
    (tmp / d).mkdir(parents=True, exist_ok=True)
rc, out = run("scripts/today.py", "--no-write")
first = [l for l in out.splitlines() if l.strip()][:5]      # the run-date line wraps over two lines (WI-25)
check("/today opens with the last-scan line, right under its title and the run-date line", any(l.startswith(f"Last scan: {d0} (3 days ago)") for l in first) and first[0].startswith("# Stuey · This morning"), out[:400])

# 5. the brief without git: no git program -> no crash, the local build is read
import fetch_brief
old = os.environ.get("PATH"); os.environ["PATH"] = "/nonexistent"
try: r = fetch_brief.git("status")
finally: os.environ["PATH"] = old
check("fetch_brief.git() with no git program reads as 'no branch', not a crash", r.returncode != 0)

# 6. wiring: the command, the doc, the reference, and the routes in
cmd = (ROOT / ".claude/commands/schedule.md").read_text(encoding="utf-8")
check("/schedule exists, runs the script, refuses without a cap, never runs crontab or edits a guarded file itself",
      "scripts/schedule.py show" in cmd and "NOT READY" in cmd and "Never run crontab yourself" in cmd and "never edit .claude/settings.json" in cmd)
check("/scan schedule and /setup route to it", ".claude/commands/schedule.md" in (ROOT / ".claude/commands/scan.md").read_text(encoding="utf-8")
      and ".claude/commands/schedule.md" in (ROOT / ".claude/commands/setup.md").read_text(encoding="utf-8"))
check("docs/SCHEDULING.md exists and HOW_IT_WORKS says nothing runs until scheduled", (ROOT / "docs/SCHEDULING.md").is_file()
      and "Nothing runs on its own until you schedule it" in (ROOT / "docs/HOW_IT_WORKS.md").read_text(encoding="utf-8"))
check("the command reference lists schedule.py", "scripts/schedule.py" in (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8"))

shutil.rmtree(tmp.parent, ignore_errors=True)
print("all passed" if not fails else f"\n{len(fails)} failed"); sys.exit(1 if fails else 0)

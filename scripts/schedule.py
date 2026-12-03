#!/usr/bin/env python3
"""The scheduled rhythm, made real: what runs when, and the exact recipe to schedule it on this computer. No model.

Usage: python3 scripts/schedule.py [show]              the rhythm in your time zone, and whether an unattended run may start
       python3 scripts/schedule.py cron                the crontab lines (Linux, macOS cron); refuses without a spending cap
       python3 scripts/schedule.py task                the same runs as Claude Code scheduled tasks; refuses without a spending cap
       python3 scripts/schedule.py write               both recipes -> state/schedule/crontab.txt and state/schedule/tasks.md; refuses without a cap
       python3 scripts/schedule.py preflight <run>     the gate every scheduled line runs first: exit 0 OK, 1 kill switch, 2 no spending cap
       python3 scripts/schedule.py last                one line: when the last full daily scan finished, and how many days ago

Nothing here installs anything: it prints, or writes the recipe under state/schedule/ (git-ignored), and the CSM installs it
(`crontab state/schedule/crontab.txt`, or a scheduled task in Claude Code). It never edits a guarded file (.claude/settings.json,
config/permissions.json). The recipe grants an unattended session only: running the pack's own scripts, reading, and writing or editing
the run-output folders a scan writes (RUN_OUTPUT: signals/, state/, drafts/, decks/, actions/). Its Bash rules are the unattended allow-list
(WI-13, scripts/unattended.py): Bash(python3 scripts/*) for every run, and Bash(python3 tests/*) and Bash(python3 evals/*) for /maintain only;
`show` and `task` say which of them .claude/settings.json carries (a scheduled task uses that file). It grants no write to .claude/, config/,
scripts/ or any other folder, so an unattended run cannot change the pack's code, settings or guardrails even where the path-guard
hook is not active. (A scheduled /maintain therefore cannot change code: that stays a person's, in a session they watch.)

Every time is in config/company.json csm.timezone. The weekly plan's slot is the brief delivery (config/market.json brief.delivery),
converted to that time zone by this script. Nothing runs unless the CSM schedules it: before that, every time in the pack is a label.
An unattended run is refused without a dollar spending cap (python3 scripts/run_profile.py cap --usd N): that cap is the hard stop
`claude -p --max-budget-usd` enforces; the token and call cap (scripts/run_cost.py check) is checked by the orchestrator after each call.
"""
import json, os, shlex, sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from common import ROOT, company, today, load_json, run_choice

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
CRON_DOW = {d: (i + 1) % 7 for i, d in enumerate(DAYS)}      # cron: 0 = Sunday
# The tools an unattended `claude -p` session is allowed without asking. The Bash rules are WI-13's allow-list (scripts/unattended.py, the
# one place they are named, also read by doctor.py): the pack's scripts for every run, plus tests and evals for the scheduled /maintain.
# Where a scan writes run output (the path guard's own hint: signals/, state/, drafts/, decks/, actions/). Write and Edit are granted
# only there: never .claude/, config/, scripts/ or anything else.
import unattended
RUN_OUTPUT = ("signals", "state", "drafts", "decks", "actions")
OTHER_TOOLS = ["Read", "Glob", "Grep", "Task"] + [f"{tool}({d}/**)" for tool in ("Write", "Edit") for d in RUN_OUTPUT]
ALLOWED_TOOLS = [unattended.SCRIPTS] + OTHER_TOOLS      # every run; tools_for() adds the maintainer's tests and evals to /maintain

def tools_for(run_id):
    return unattended.bash_rules(run_id) + OTHER_TOOLS
RUN_IDS = ("maintain", "daily", "brief", "weekly", "review", "renewals")

def _tz():
    tz = ((company() or {}).get("csm") or {}).get("timezone") or "UTC"
    try: ZoneInfo(tz); return tz
    except Exception: return "UTC"

def weekly_slot(tz):
    """(day name, 'HH:MM', note) for the weekly plan in the CSM's time zone, from config/market.json brief.delivery.
    The delivery may name its own time zone: it is converted to the CSM's on the next delivery date (a daylight-saving change can move it an hour)."""
    d = ((load_json("config/market.json") or {}).get("brief") or {}).get("delivery") or {}
    day = str(d.get("day") or "monday").lower(); hhmm = str(d.get("time") or "07:30"); src = d.get("timezone") or tz
    if day not in DAYS: day = "monday"
    try: hh, mm = map(int, hhmm.split(":"))
    except ValueError: hh, mm = 7, 30
    try: ZoneInfo(src)
    except Exception: src = tz
    if src == tz: return day, f"{hh:02d}:{mm:02d}", f"your brief delivery (config/market.json brief.delivery: {day.title()} {hh:02d}:{mm:02d})"
    ref = today(); ref = ref + timedelta(days=(DAYS.index(day) - ref.weekday()) % 7)
    local = datetime(ref.year, ref.month, ref.day, hh, mm, tzinfo=ZoneInfo(src)).astimezone(ZoneInfo(tz))
    return DAYS[local.weekday()], f"{local.hour:02d}:{local.minute:02d}", (f"your brief delivery, {day.title()} {hh:02d}:{mm:02d} {src} (config/market.json brief.delivery), "
                                                                             f"which is {DAYS[local.weekday()].title()} {local.hour:02d}:{local.minute:02d} in {tz} this week")

def one_hour_before(day, hhmm):
    hh, mm = map(int, hhmm.split(":")); t = datetime(2026, 1, 5 + DAYS.index(day), hh, mm) - timedelta(hours=1)      # 5 Jan 2026 is a Monday
    return DAYS[t.weekday()], f"{t.hour:02d}:{t.minute:02d}"

def runs():
    """The rhythm: one dict per scheduled run. `prompt` is what a Claude session is started with; `shell` (the local brief build) needs no model."""
    tz = _tz(); wday, wtime, wnote = weekly_slot(tz); bday, btime = one_hour_before(wday, wtime)
    wk = ["monday", "tuesday", "wednesday", "thursday", "friday"]
    return tz, [
        {"id": "maintain", "what": "Health check by the system-maintainer", "days": wk, "time": "05:20", "prompt": "/maintain", "model": True},
        {"id": "daily", "what": "Daily scan", "days": wk, "time": "06:40", "prompt": "/scan daily", "model": True},
        {"id": "brief", "what": "Build this week's market brief on this computer (no git needed; no Claude session)", "days": [bday], "time": btime,
         "shell": "python3 apps/sentinel/run.py --check-only --live", "model": False,
         "note": "one hour before the weekly plan. Skip it if the GitHub workflow builds your brief (then: git fetch origin sentinel-state)."},
        {"id": "weekly", "what": "Weekly plan (reuses that morning's daily scan, adds the brief matches, renewals at each gate and queued work)", "days": [wday], "time": wtime,
         "prompt": "/scan weekly", "model": True, "note": wnote},
        {"id": "review", "what": "Friday learning review", "days": ["friday"], "time": "16:10", "prompt": "/learn-from-reviews", "model": True},
        {"id": "renewals", "what": "Monthly renewal review", "days": "1st of the month", "time": "08:30", "prompt": "/scan renewals", "model": True,
         "note": "after the 06:40 daily scan has had time to finish"},
    ]

def when(r):
    d = r["days"]
    if isinstance(d, str): return f"{d}, {r['time']}"
    if d == ["monday", "tuesday", "wednesday", "thursday", "friday"]: return f"weekdays {r['time']}"
    return f"{', '.join(x.title() for x in d)} {r['time']}"

def cron_when(r):
    hh, mm = map(int, r["time"].split(":"))
    if isinstance(r["days"], str): return f"{mm} {hh} 1 * *"
    dows = sorted(CRON_DOW[x] for x in r["days"])
    dow = "1-5" if dows == [1, 2, 3, 4, 5] else ",".join(map(str, dows))
    return f"{mm} {hh} * * {dow}"

def cap_problem():
    """None when an unattended run may start; else the plain reason (no dollar cap)."""
    cap = run_choice()["cap"]
    if not cap.get("max_usd"):
        have = ", ".join(f"{k} {v}" for k, v in cap.items())
        return ("no dollar spending cap is set" + (f" (you have {have}, which the orchestrator checks after each call but which cannot stop a run on its own)" if have else "")
                + ". An unattended run could spend without limit, so nothing is scheduled. Set one first: python3 scripts/run_profile.py cap --usd N"
                  " (see python3 scripts/scan_plan.py --all for what a scan uses).")
    return None

def claude_line(r, usd):
    tools = " ".join(shlex.quote(x) for x in tools_for(r["id"]))
    env = "CSM_RUN=weekly " if r["id"] == "weekly" else ""      # the weekly's own cost rows and digest are tagged explicitly (scribe.py, run_cost.py)
    return f'{env}claude -p {shlex.quote(r["prompt"])} --max-budget-usd {usd} --allowedTools {tools}'

def cron_text():
    tz, rs = runs(); usd = run_choice()["cap"]["max_usd"]; root = shlex.quote(str(ROOT))
    L = ["# CSM agent pack: the scheduled rhythm (python3 scripts/schedule.py cron). Install: crontab state/schedule/crontab.txt",
         "# (that REPLACES your crontab; to keep other lines, run crontab -e and paste these below them).",
         f"# Times are in {tz}. CRON_TZ works with cronie and systemd cron; macOS cron ignores it and uses the computer's own clock,",
         f"# so on a Mac set the computer to {tz} or change the hours. Each line first runs the preflight: it stops on the kill switch or without a cap.",
         f"CRON_TZ={tz}"]
    for r in rs:
        log = f"state/schedule/logs/{r['id']}.log"
        body = r["shell"] if not r["model"] else claude_line(r, usd)
        L.append(f"# {r['what']}: {when(r)}" + (f" ({r['note']})" if r.get("note") else ""))
        L.append(f"{cron_when(r)} cd {root} && mkdir -p state/schedule/logs && python3 scripts/schedule.py preflight {r['id']} >> {log} 2>&1 && {body} >> {log} 2>&1")
    return "\n".join(L) + "\n"

def task_text():
    tz, rs = runs(); usd = run_choice()["cap"]["max_usd"]
    L = ["# The rhythm as Claude Code scheduled tasks", "",
         f"Create one scheduled task per row, each opened in this folder ({ROOT}), at the time shown in {tz}.",
         "A scheduled session has no memory of earlier ones and nobody to answer a question: a permission prompt or a capability in `approve` mode stalls it.",
         f"Give it these tools without asking: {', '.join(ALLOWED_TOOLS)}; the /maintain task also {', '.join(unattended.bash_rules('maintain')[1:])}.",
         "These Bash rules are the unattended allow-list (WI-13; the command-reference skill, Unattended runs). A scheduled task uses the project's",
         ".claude/settings.json, a guarded file this script never edits. " + unattended.line(ROOT),
         f"Set the task's spending limit to your cap, {usd} US dollars, or run it as the `claude -p` line shown (the dollar cap is `--max-budget-usd`).",
         "Start every task's prompt with the preflight line, exactly as below; it stops on the kill switch or a missing cap.", ""]
    for r in rs:
        if not r["model"]:
            L += [f"## {r['id']}: {r['what']}", f"- When: {when(r)} ({tz})" + (f"; {r['note']}" if r.get("note") else ""),
                  f"- Not a Claude task: schedule the shell line `{r['shell']}` in cron (python3 scripts/schedule.py cron), or skip it if the GitHub workflow builds your brief.", ""]
            continue
        L += [f"## {r['id']}: {r['what']}", f"- When: {when(r)} ({tz})" + (f"; {r['note']}" if r.get("note") else ""),
              f"- Prompt: Run `python3 scripts/schedule.py preflight {r['id']}`. If it does not print OK, stop and report what it printed. Otherwise run {r['prompt']}.",
              f"- Or from a terminal: `{claude_line(r, usd)}`", ""]
    L += ["Nothing sends on its own: a scheduled run files drafts and a digest only. Lessons and graduations are never accepted from a scheduled session."]
    return "\n".join(L) + "\n"

def last_scan(day=None):
    """(date or None, days ago or None): the newest daily scan whose tracker shows every step settled; falls back to a scribe row in state/runs.jsonl
    (a run done by hand without the tracker). The run date is today() (CLAUDE.md Always 9)."""
    day = date.fromisoformat(day) if isinstance(day, str) else (day or today())
    best = None
    d = ROOT / "state/run_tracker"
    if d.is_dir():
        try:
            import run_tracker
            for p in d.glob("*.daily.json"):
                run = load_json(str(p.relative_to(ROOT)))
                if not run or run_tracker.next_step(run) is not None: continue
                try: dd = date.fromisoformat(run["day"])
                except (KeyError, ValueError): continue
                if dd <= day and (best is None or dd > best): best = dd
        except Exception: pass
    p = ROOT / "state/runs.jsonl"
    if best is None and p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            try: r = json.loads(line)
            except ValueError: continue
            if r.get("step") != "scribe" or r.get("run", "daily") != "daily": continue
            try: dd = date.fromisoformat(r["date"])
            except (KeyError, ValueError): continue
            if dd <= day and (best is None or dd > best): best = dd
    return (best, (day - best).days) if best else (None, None)

def last_scan_line(day=None):
    d, n = last_scan(day)
    if d is None:
        q = (load_json("actions/queue.json") or {}).get("date")
        try:
            qd = date.fromisoformat(q); ref = date.fromisoformat(day) if isinstance(day, str) else (day or today()); k = (ref - qd).days
            older = "today" if k == 0 else ("1 day ago" if k == 1 else f"{k} days ago")
            return f"Last scan: no tracked daily scan has finished in this folder; the newest ranked actions are from {q} ({older}). /scan runs one; /schedule sets them to run on their own."
        except (TypeError, ValueError): pass
        return "Last scan: no daily scan has finished in this folder yet (/scan runs one; /schedule sets them to run on their own)."
    ago = "today" if n == 0 else ("1 day ago" if n == 1 else f"{n} days ago")
    return f"Last scan: {d.isoformat()} ({ago})." + ("" if n <= 1 else " Anything that changed since then is not in this view yet: run /scan, or /schedule so it runs each weekday.")

def show():
    tz, rs = runs(); cap = cap_problem()
    print(f"The scheduled rhythm, in your time zone ({tz}, config/company.json csm.timezone). Nothing runs unless you schedule it.")
    for r in rs: print(f"  {when(r):<26} {r['id']:<9} {r['what']}" + (f" [{r['note']}]" if r.get("note") else ""))
    print("  " + last_scan_line())
    if cap: print(f"Unattended runs: NOT READY: {cap}")
    else: print(f"Unattended runs: ready (dollar cap {run_choice()['cap']['max_usd']}). Recipe: python3 scripts/schedule.py cron | task | write")
    print(unattended.line(ROOT))
    print("The weekly brief reaches you without git: the 'brief' line builds it on this computer, and scripts/fetch_brief.py reads that output.")
    return 0

def preflight(which):
    if (ROOT / "state/KILL_SWITCH").exists(): print(f"STOP: state/KILL_SWITCH exists. The scheduled {which} run did not start."); return 1
    c = cap_problem()
    if c: print(f"STOP: {c}"); return 2
    print(f"OK: the scheduled {which} run may start (dollar cap {run_choice()['cap']['max_usd']}). {last_scan_line()}"); return 0

USAGE = "usage: schedule.py [show] | cron | task | write | preflight <" + "|".join(RUN_IDS) + "> | last   (--help for more)"

def main(a):
    if any(x in ("-h", "--help") for x in a): print(__doc__); return 0      # before anything runs or is written
    cmd = a[0] if a else "show"
    want = 2 if cmd == "preflight" else 1
    if cmd not in ("show", "last", "preflight", "cron", "task", "write") or len(a) > want or (a and a[-1].startswith("-") and cmd != "show"):
        print(f"STOP: {' '.join(a)!r} is not understood. Nothing was run or written.\n{USAGE}"); return 1
    if cmd == "show": return show()
    if cmd == "last": print(last_scan_line()); return 0
    if cmd == "preflight":
        if len(a) < 2 or a[1] not in RUN_IDS: print(f"STOP: preflight needs one of {', '.join(RUN_IDS)}. Nothing was started.\n{USAGE}"); return 1
        return preflight(a[1])
    if cmd in ("cron", "task", "write"):
        c = cap_problem()
        if c: print(f"STOP: {c}"); return 2
        if cmd == "cron": print(cron_text(), end=""); return 0
        if cmd == "task": print(task_text(), end=""); return 0
        d = ROOT / "state/schedule"; d.mkdir(parents=True, exist_ok=True)
        (d / "crontab.txt").write_text(cron_text(), encoding="utf-8"); (d / "tasks.md").write_text(task_text(), encoding="utf-8")
        print(f"wrote {d / 'crontab.txt'} and {d / 'tasks.md'}. Nothing is installed: install one of them yourself (the first line of each says how).")
        return 0
    print(USAGE); return 1

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

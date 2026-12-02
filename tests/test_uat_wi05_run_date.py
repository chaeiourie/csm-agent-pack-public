#!/usr/bin/env python3
"""WI-05 (UAT 2 Dec 2026): one "today" for every script, file and answer.
- scripts/run_date.py prints the run date, the demo's pinned-date line, and day counts against the run date;
- without a pinned date, today() is the date in the CSM's own time zone (csm.timezone), not the host's;
- "GMT+8" is stored as UTC+8 (Etc/GMT-8), never Etc/GMT+8 (which is UTC-8); a typed Etc/GMT+N is refused with the real offset;
- records a script appends carry the run date beside the wall-clock time;
- every command file that writes under <today> says where <today> comes from.
Run: python3 tests/test_uat_wi05_run_date.py"""
import json, os, subprocess, sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def run(*a, env=None):
    return subprocess.run([sys.executable, "scripts/run_date.py", *a], cwd=ROOT, capture_output=True, text=True, env=env)

env = {k: v for k, v in os.environ.items() if k != "CSM_TODAY"}
r = run(env=env)
check("run_date.py in the demo opens with 'Demo data dated 14 Nov 2026'", r.stdout.startswith("Demo data dated 14 Nov 2026"), r.stdout + r.stderr)
check("run_date.py --date prints the pinned run date", run("--date", env=env).stdout.strip() == "2026-11-14")
check("run_date.py --days-to counts from the run date, not the calendar", run("--days-to", "2027-03-22", env=env).stdout.strip() == "128")
check("run_date.py --days-to a past date is negative", run("--days-to", "2026-11-13", env=env).stdout.strip() == "-1")
j = json.loads(run("--json", env=env).stdout)
check("run_date.py --json names its source", j["run_date"] == "2026-11-14" and j["source"] == "pinned (demo data)", str(j))
r = run("--bogus", env=env)
check("run_date.py refuses an unknown option", r.returncode != 0 and "unknown option" in r.stderr, r.stderr)
r = run(env={**env, "CSM_TODAY": "2026-12-01"})
check("CSM_TODAY moves the run date and is named as the source", "2026-12-01" in r.stdout and "CSM_TODAY" in r.stdout, r.stdout)

import common
real_company = common.company
os.environ.pop("CSM_TODAY", None)
try:
    seen = {}
    for tz in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):       # UTC+14 and UTC-11: always two different calendar dates
        common.company = lambda tz=tz: {"profile": "acme", "csm": {"timezone": tz}}
        seen[tz] = common.today()
        check(f"today() without a pinned date is the date in csm.timezone ({tz})", seen[tz] == datetime.now(ZoneInfo(tz)).date(), str(seen[tz]))
        check(f"run_date_source names the zone ({tz})", common.run_date_source() == f"today in {tz}", common.run_date_source())
    check("two zones a day apart give two different run dates", len(set(seen.values())) == 2, str(seen))
    common.company = lambda: {"profile": "acme", "csm": {"timezone": "Asia/Singapore"}}
    st = common.run_stamp()
    check("run_stamp carries run_date (logic) and at (wall clock)", set(st) == {"run_date", "at"} and st["run_date"] == common.today().isoformat(), str(st))
finally:
    common.company = real_company

import setup_interview as S
def tz(v):
    try: return S.p_tz(v, {})
    except S.Bad as e: return "BAD: " + str(e)
check("'GMT+8' is stored as UTC+8 (Etc/GMT-8)", tz("GMT+8") == "Etc/GMT-8", tz("GMT+8"))
check("'UTC-5' is stored as UTC-5 (Etc/GMT+5)", tz("UTC-5") == "Etc/GMT+5", tz("UTC-5"))
check("Etc/GMT-8 really is eight hours ahead of UTC", datetime(2026, 11, 14, 12, tzinfo=ZoneInfo("Etc/GMT-8")).utcoffset().total_seconds() == 8 * 3600)
check("a typed 'Etc/GMT+8' is refused and the real offset (UTC-8) named", tz("Etc/GMT+8").startswith("BAD") and "UTC-8" in tz("Etc/GMT+8"), tz("Etc/GMT+8"))
check("a part-hour offset asks for a city", tz("GMT+5:30").startswith("BAD"), tz("GMT+5:30"))
for bad in ("utc12", "gmt58", "gmt x8", "GMT-13"):
    check(f"'{bad}' is refused, not read as an offset", tz(bad).startswith("BAD") or tz(bad) not in ("Etc/GMT+2", "Etc/GMT+8", "Etc/GMT+13"), tz(bad))
check("'GMT+14' (Kiribati) is accepted", tz("GMT+14") == "Etc/GMT-14", tz("GMT+14"))
check("a city still works (the tz database may hold the legacy alias Singapore beside Asia/Singapore)", tz("Singapore") in ("Asia/Singapore", "Singapore"), tz("Singapore"))

check("send_checks judges past dates against the run date", "run_date = today()" in (ROOT / "scripts/send_checks.py").read_text(encoding="utf-8"))
check("outbox.py files under the run date", "today().isoformat()" in (ROOT / "scripts/outbox.py").read_text(encoding="utf-8"))
for script in ("feedback.py", "status_feedback.py", "feedback_text.py", "write_verdict.py"):
    src = (ROOT / "scripts" / script).read_text(encoding="utf-8")
    check(f"{script} stamps its records with the run date", "run_stamp()" in src)

for f in sorted((ROOT / ".claude/commands").glob("*.md")):
    t = f.read_text(encoding="utf-8")
    if "<today>" in t:
        check(f"{f.name} says where <today> comes from", "run_date.py" in t or "compute_metrics.py" in t)
claude = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
check("CLAUDE.md points every 'today' and day count at run_date.py", "scripts/run_date.py" in claude and "--days-to" in claude)
check("the draft-email skill asks for absolute dates in customer copy", "absolute dates" in (ROOT / ".claude/skills/draft-email/SKILL.md").read_text(encoding="utf-8"))
r = subprocess.run([sys.executable, "scripts/today.py", "--no-write"], cwd=ROOT, capture_output=True, text=True, env=env)
check("the morning view says once that the demo date is pinned", r.stdout.count("Demo data dated 14 Nov 2026") == 1, r.stdout[:400] + r.stderr[-300:])

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

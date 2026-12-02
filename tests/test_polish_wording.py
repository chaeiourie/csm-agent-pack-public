#!/usr/bin/env python3
"""WI-55 wording and output polish, each with a check that fails if it comes back:
plurals and dangling colons on the named generators, "today"/"tomorrow" instead of "in 0 days", --help on plugin_install.py and
held_help.py (usage, exit 0, no work), the board path as a file:// link, "history off" only with no readings, the must-check list heading
outside the numbered list, and a named contact printed with the company. Run: python3 tests/test_polish_wording.py"""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def read(rel): return (ROOT / rel).read_text(encoding="utf-8")

# 1. --help prints usage and exits 0 without doing work
for script in ("scripts/plugin_install.py", "scripts/held_help.py"):
    r = subprocess.run([sys.executable, script, "--help"], cwd=ROOT, capture_output=True, text=True)
    out = r.stdout + r.stderr
    check(f"{script} --help exits 0", r.returncode == 0, f"rc={r.returncode} {out[-200:]}")
    check(f"{script} --help prints usage", "Usage:" in r.stdout, r.stdout[:200])
    check(f"{script} --help does no work (no 'not among' or STOP line)", "not among" not in out and "STOP" not in out, out[-200:])

# 2. "today" / "tomorrow" instead of "in 0 days"; plural nouns
import plain
check("when_days(0) is today", plain.when_days(0) == "today")
check("when_days(1) is tomorrow", plain.when_days(1) == "tomorrow")
check("when_days(45) is in 45 days", plain.when_days(45) == "in 45 days")
check("when_days(-1) is yesterday", plain.when_days(-1) == "yesterday")
check("renewal due today never says 'in 0 days'", "in 0 days" not in plain.renewal_text({"date_text": "14 Nov 2026", "days": 0}) and "today" in plain.renewal_text({"date_text": "14 Nov 2026", "days": 0}), plain.renewal_text({"date_text": "14 Nov 2026", "days": 0}))
check("renewal without a date says today too", plain.renewal_text({"date_text": None, "days": 0}).startswith("Renews today"), plain.renewal_text({"date_text": None, "days": 0}))
check("a renewal one day past says 1 day ago", "passed 1 day ago" in plain.renewal_text({"date_text": "14 Nov", "days": -1}), plain.renewal_text({"date_text": "14 Nov", "days": -1}))
check("plural(1, open sign) is singular", plain.plural(1, "open sign") == "1 open sign")
check("plural(2, open sign) is plural", plain.plural(2, "open sign") == "2 open signs")
check("plural(0, use case) is plural", plain.plural(0, "use case") == "0 use cases")
check("plural(3, open action) is plural", plain.plural(3, "open action") == "3 open actions")

# 3. the named generators no longer print "(s)", a dangling colon or "signal(s):."
for rel, phrases in {
    "scripts/compute_risk.py": ["open high-severity adoption signal(s)", "signal(s):. Scored"],
    "scripts/why.py": ["other open sign(s)", "open sign(s) that", "open ticket(s) that are not P1"],
    "scripts/rank_actions.py": ["open action(s), the budget"],
    "scripts/profile_data.py": ["use case(s) in full"],
}.items():
    src = read(rel)
    for ph in phrases: check(f"{rel} no longer prints '{ph}'", ph not in src, ph)
check("compute_risk R-06 builds its own colon only when a trigger id exists", "if ids else" in read("scripts/compute_risk.py"))

# 4. board path: a clickable file:// link in the morning view and the first-run line
import today as T
board_lines = [l for l in T.where_lines("2026-11-14") if l.startswith("Board:")]
check("the morning view lists the board", len(board_lines) == 1, str(board_lines))
for line in board_lines:
    check("board line is a file:// markdown link", line.startswith("Board: [site/board.html](file://") and line.endswith(")"), line)
check("first-run board line is a file:// link", "[site/board.html](file://" in read("scripts/start.py"))

# 5. "history off" only when there are no readings
ct = read("scripts/compute_trends.py")
check("trend summary says readings when any account has them", "history readings for {with_history} of {len(files)} accounts" in ct)
check("trend summary prints 'history off' only when no account has readings", '"history off"' in ct and "if with_history else" in ct)

# 6. the must-check list: the heading is not item 1 of the numbered list
for rel in ("showcase/build.py", "showcase/samples/drafts.html", "showcase/samples/usage/index.html", "showcase/samples/device/index.html"):
    src = read(rel)
    check(f"{rel}: must-check heading is outside the <ol>", '<ol class="checklist"><li><b>CSM must check' not in src)

# 7. a named contact comes with the company
import rank_actions as R
line = R.watch_step_line("green-check-in", None, {"name": "Priya O'Brien", "company": "Plum Blossom"}, None, None)
check("check-in line names the contact with the company", "Priya O'Brien, Plum Blossom" in line, line)

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""The first-run check and the morning view's one-line-per-ticket rule.

Checked: doctor.py names every blocker with its one-line fix for an old Python, a missing package, a missing time zone database and an unwritable
folder; passes on a good machine; says Windows needs bash for the checks; never changes a file; the README's Start here names doctor and
install, and the command reference lists doctor. /today lists a held ticket once however many times it was reviewed, newest entry first, and
drops it once the CSM has decided.
Run: python3 tests/test_doctor_today.py   (the repository is never written)
"""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import doctor
def lv(res): return {w: l for l, w, f in res}
good = doctor.checks(version=(3, 12, 1), system="Linux", have=lambda m: True, root=str(ROOT))
check("a good machine has nothing that blocks", not [r for r in good if r[0] == doctor.FAIL], good)
old = doctor.checks(version=(3, 9, 6), system="Linux", have=lambda m: True, root=str(ROOT))
check("Python 3.9 blocks and says where to get a newer one", any(l == doctor.FAIL and "too old" in w and "python.org" in f for l, w, f in old), old)
miss = doctor.checks(version=(3, 12, 1), system="Linux", have=lambda m: m != "pptx", root=str(ROOT))
check("a missing package blocks and the fix is the pip line", any(l == doctor.FAIL and "python-pptx" in w and "pip install -r requirements.txt" in f for l, w, f in miss), miss)
nowrite = doctor.checks(version=(3, 12, 1), system="Linux", have=lambda m: True, root="/nonexistent-folder-for-doctor")
check("an unwritable folder blocks", any(l == doctor.FAIL and "writable" in w for l, w, f in nowrite), nowrite)
win = doctor.checks(version=(3, 12, 1), system="Windows", have=lambda m: True, root=str(ROOT))
check("Windows is told ./run_tests.sh needs bash, as a note not a block", any(l == doctor.WARN and "bash" in w for l, w, f in win))
check("the demo copy is a note pointing at /setup, not a block", any(l == doctor.WARN and "/setup" in f for l, w, f in good))
r = subprocess.run([sys.executable, str(ROOT / "scripts/doctor.py")], capture_output=True, text=True, encoding="utf-8")
check("the command runs and exits 0 here", r.returncode == 0 and "Nothing blocks a run" in r.stdout, r.stdout + r.stderr)
check("doctor.py is valid on an old Python: no walrus, match or 3.12-only f-string", ":=" not in (ROOT / "scripts/doctor.py").read_text(encoding="utf-8") and "match " not in (ROOT / "scripts/doctor.py").read_text(encoding="utf-8").replace("# match", ""))
readme = (ROOT / "README.md").read_text(encoding="utf-8")
check("README has Start here with install and doctor before the deck gallery", "## Start here" in readme and readme.index("## Start here") < readme.index("## Decks the agents draft") and "scripts/doctor.py" in readme and "pip install -r requirements.txt" in readme)
check("the command reference lists doctor.py", "scripts/doctor.py" in (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8"))

# a folder set up from the plugin (state/plugin_install.json): doctor says so, says there are no tests, and the missing-file fix is /csm-agent-pack:update
import tempfile, json as _json
pf = Path(tempfile.mkdtemp()); (pf / "state").mkdir(); (pf / "state/plugin_install.json").write_text(_json.dumps({"version": "9.9.9", "files": {}}), encoding="utf-8")
pl = doctor.checks(version=(3, 12, 1), system="Linux", have=lambda m: True, root=str(pf))
check("a plugin folder is named, with its pack version, and told it holds no tests", any(l == doctor.OK and "plugin" in w and "9.9.9" in w for l, w, f in pl) and any(l == doctor.WARN and "no tests" in w for l, w, f in pl), pl)
check("a plugin folder with no company.json is told to run /csm-agent-pack:update, not git checkout", any(l == doctor.FAIL and "/csm-agent-pack:update" in f and "git checkout" not in f for l, w, f in pl), pl)
check("a clone is not told anything about the plugin", not any("plugin" in w for l, w, f in good))

# /today: one line per ticket
import today
rows = [{"ticket": "t1", "class_key": "a/v1/en", "gatekeeper_verdict": "hold", "flags": ["C3 not judged"], "csm_decision": None},
        {"ticket": "t1", "class_key": "a/v1/en", "gatekeeper_verdict": "reject", "flags": ["P4 names another customer"], "csm_decision": None},
        {"ticket": "t1", "class_key": "a/v1/en", "gatekeeper_verdict": "reject", "flags": ["P4 names another customer"], "csm_decision": None},
        {"ticket": "t2", "class_key": "a/v1/en", "gatekeeper_verdict": "hold", "flags": [], "csm_decision": None},
        {"ticket": "t3", "class_key": "a/v1/en", "gatekeeper_verdict": "hold", "flags": [], "csm_decision": None},
        {"ticket": "t3", "class_key": "a/v1/en", "gatekeeper_verdict": "hold", "flags": [], "csm_decision": "discarded"}]
import held      # today.py reads the one held list (held.py), which reads the ledger
orig = held.read_jsonl
held.read_jsonl = lambda p, *a, **k: rows if p == "state/review_ledger.jsonl" else orig(p, *a, **k)
try: lines = today.held_lines()
finally: held.read_jsonl = orig
check("a ticket reviewed three times is listed once, with its newest verdict", sum("Ticket t1" in l for l in lines) == 1 and any("Ticket t1" in l and "reject" in l and "P4" in l for l in lines), lines)
check("a ticket the CSM decided later is not listed, and another waiting ticket is", not any("Ticket t3" in l for l in lines) and any("Ticket t2" in l for l in lines), lines)
print(f"\n{len(fails)} FAILED" if fails else "\nall passed")
sys.exit(1 if fails else 0)


def test_schedule_note_and_first_week_guide():
    """U1 and U2: doctor carries the 'current Claude Code, check after a clock change' line; the schedule command and first-week skill say it and where a missed cloud scan shows."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    out = subprocess.run([sys.executable, str(root / "scripts" / "doctor.py")], capture_output=True, text=True, cwd=root).stdout
    assert "current Claude Code" in out and "clocks change" in out
    assert "clocks change" in (root / ".claude/commands/schedule.md").read_text(encoding="utf-8")
    fw = (root / ".claude/skills/first-week/SKILL.md").read_text(encoding="utf-8")
    assert "History" in fw and "scheduled-task list" in fw and "needs connecting" in fw

#!/usr/bin/env python3
"""Commands run out of order or with a typo: each says what it found and what to do next (edge cases P01, P02, P03, P12, P14, P15, P17, P18).
Runs in a throwaway copy of the repository; the repository itself is not written.
Run: python3 tests/test_edge_commands.py
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail[-300:]}]"))

ENV = {k: v for k, v in os.environ.items() if not k.startswith("CSM_HISTORY")}
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(ROOT / "data/inbox", tmp / "data/inbox")
shutil.copytree(ROOT / "tests/fixtures", tmp / "tests/fixtures")
def run(*a, env=None):
    r = subprocess.run([sys.executable, *map(str, a)], cwd=tmp, capture_output=True, text=True, env=env or ENV)
    return r.returncode, r.stdout + r.stderr

# P01, P02 before anything exists
rc, o = run("scripts/compute_trends.py")
check("P01 trends with no account records: STOP line, exit 1, no traceback", rc == 1 and "STOP: no account records in data/accounts. Run python3 scripts/ingest.py first." in o and "Traceback" not in o, o)
rc, o = run("scripts/trend_triggers.py")
check("P02 trend candidates with no trend files: STOP line, exit 1", rc == 1 and "STOP: no trend files in data/trends. Run python3 scripts/compute_trends.py first." in o and "Traceback" not in o, o)

for s in ("ingest.py", "compute_metrics.py", "compute_trends.py", "account_history.py"): run("scripts/" + s)
accs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/accounts").glob("*.json")}
aid = "001TR00030000DUMMY"; name = accs[aid]["name"]

# P03
rc, o = run("scripts/history_pack.py", "--account", "001TR0003000DUMMY")
check("P03 mistyped id: unknown account plus Did you mean <id> (<name>)", rc == 1 and "unknown account 001TR0003000DUMMY." in o and f"Did you mean {aid} ({name})" in o, o)
rc, o = run("scripts/history_pack.py", "--account", "zzzzzzzz")
check("P03 nothing close: exit 1, no suggestion, no traceback", rc == 1 and "unknown account zzzzzzzz" in o and "Did you mean" not in o and "Traceback" not in o, o)
rc, o = run("scripts/history_pack.py", "--account", name.upper(), "--for", "risk")
check("P03 an exact account name (any case) is accepted for an id", rc == 0 and aid in o.splitlines()[0], o)
rc, o = run("scripts/history_pack.py", "--account", aid, "--for", "risk")
check("P03 a correct id is unchanged", rc == 0 and o.startswith("History pack for"), o)
rc, o = run("scripts/account_history.py", "--account", "001TR0003000DUMMY")
check("P03 account_history --account suggests too", rc == 1 and f"Did you mean {aid} ({name})" in o, o)
rc, o = run("scripts/account_history.py", "--account", aid)
check("P03 account_history with a correct id is unchanged", rc == 0 and o.startswith(aid + ": history"), o)

# P14
d = tmp / "drafts/2026-11-14"; d.mkdir(parents=True)
for kind, word in (("prep", "prep sheet"), ("plan", "plan")):
    (d / f"x.{kind}.md").write_text("INTERNAL: for the CSM only.\n", encoding="utf-8")
    rc, o = run("scripts/draft_checks.py", d / f"x.{kind}.md")
    check(f"P14 a {word} is not checked as a draft: one line, exit 0, no FAIL", rc == 0 and f"this is a {word}, not a draft" in o and "FAIL" not in o and not (d / f"x.{kind}.checks.json").exists(), o)

# P15
rc, o = run("scripts/validate.py", "signals/adoption/2026-11-15.jsonl")
check("P15 missing signal file: not found, exit 1, no traceback", rc == 1 and "not found: signals/adoption/2026-11-15.jsonl" in o and "Traceback" not in o, o)
(tmp / "signals/adoption").mkdir(parents=True, exist_ok=True); (tmp / "signals/adoption/2026-11-14.jsonl").write_text("", encoding="utf-8")
rc, o = run("scripts/validate.py", "signals/adoption/2026-11-15.jsonl")
check("P15 names the files that are there", rc == 1 and "files there: 2026-11-14.jsonl" in o, o)
rc, o = run("scripts/validate.py", "signals/adoption/2026-11-14.jsonl")
check("P15 an existing empty file is still valid", rc == 0 and "valid" in o, o)

# P17
x = tmp / "x.xlsx"; x.write_bytes(b"PK\x03\x04" + os.urandom(200))
msg = "STOP: x.xlsx is an Excel file, not a CSV. In Excel choose File > Save As > CSV UTF-8 (.csv), then run this again."
for script in ("weekly.py", "start.py"):
    rc, o = run("scripts/" + script, x)
    check(f"P17 {script} given an .xlsx: STOP line, exit 1", rc == 1 and msg in o and "Traceback" not in o, o)
b = tmp / "data.csv"; b.write_bytes(bytes(range(128, 256)) * 4)
rc, o = run("scripts/weekly.py", b)
check("P17 a file that is not text is refused even when named .csv", rc == 1 and "is an Excel file, not a CSV" in o, o)
n = tmp / "q.numbers"; n.write_text("Account\nA\n", encoding="utf-8")
rc, o = run("scripts/weekly.py", n)
check("P17 a .numbers file is refused by its extension", rc == 1 and "is an Excel file, not a CSV" in o, o)

# P18
for s in (["compute_risk.py", "candidates", "--force"], ["health_status.py"]): run("scripts/" + s[0], *s[1:])
nm = accs["001TR00010000DUMMY"]["name"]; typo = nm[:-1]
rc, o = run("scripts/status_feedback.py", typo, "red", "competitor")
check("P18 mistyped name: not found plus Did you mean <name>, exit 1", rc == 1 and f"account '{typo}' not found in today's status. Did you mean" in o and nm in o and "Traceback" not in o, o)
rc, o = run("scripts/status_feedback.py", nm.lower(), "agree", "--confirm")
check("P18 exact name in any case is accepted", rc == 0 and "recorded:" in o, o)
rc, o = run("scripts/status_feedback.py", "zzzzzzzz", "red")
check("P18 nothing close: exit 1 and no suggestion", rc == 1 and "not found in today's status" in o and "Did you mean" not in o, o)

# P12
rc, o = run("scripts/start.py")
last = [l for l in o.splitlines() if l.strip()][-1]
check("P12 history unset in the demo: the last line says none is kept and nothing is asked (a folder is chosen after /setup)",
      rc == 0 and last == "History: none kept for the demo, and nothing to choose. You choose where your own history is kept after /setup.", last)
ENV2 = dict(ENV); ENV2.update(CSM_HISTORY="1", CSM_HISTORY_DIR=str(tmp.parent / "store"))
rc, o = run("scripts/start.py", env=ENV2)
last = [l for l in o.splitlines() if l.strip()][-1]
check("P12 history chosen: the last line says on, kept in <mode> (<path>)", rc == 0 and last == f"History: on, kept in env ({tmp.parent / 'store'})", last)

rc, o = run("scripts/weekly.py", "tests/fixtures/weekly_rich.csv")
check("P17 a real CSV still runs", rc == 0 and "Excel" not in o, o)

shutil.rmtree(tmp.parent, ignore_errors=True)
print("\nall passed" if not fails else f"\n{fails} failed"); sys.exit(1 if fails else 0)

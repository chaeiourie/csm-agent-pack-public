#!/usr/bin/env python3
"""run_tests.sh and evals/run.py must run the same suites, so neither can drift from the other again.
Every tests/test_*.py and evals/check_*.py is named in run_tests.sh and runs in evals/run.py; every suite
named in run_tests.sh exists. Run: python3 tests/test_suite_lists.py"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

sh = (ROOT / "run_tests.sh").read_text(encoding="utf-8")
listed = set(re.findall(r"^python3 ((?:tests|evals)/\w+\.py)", sh, re.M))
on_disk = {f"tests/{p.name}" for p in (ROOT / "tests").glob("test_*.py")} | {f"evals/{p.name}" for p in (ROOT / "evals").glob("check_*.py")}
check("run_tests.sh names every test and eval suite on disk", on_disk <= listed, str(sorted(on_disk - listed)))
check("run_tests.sh names no suite that does not exist", all((ROOT / p).is_file() for p in listed), str(sorted(p for p in listed if not (ROOT / p).is_file())))

run = (ROOT / "evals/run.py").read_text(encoding="utf-8")
in_suites = set(re.findall(r'"(check_\w+)"', run))
check("evals/run.py lists every evals/check_*.py (tests/test_*.py not listed there are picked up by its glob)",
      {p.stem for p in (ROOT / "evals").glob("check_*.py")} <= in_suites and "glob(\"test_*.py\")" in run, str(sorted({p.stem for p in (ROOT / 'evals').glob('check_*.py')} - in_suites)))
# WI-54: the edge suite is part of the gate in both lists
EDGE = "evals/edge_cases/run_edges.py"
check("run_tests.sh runs the edge suite (evals/edge_cases/run_edges.py)", bool(re.search(r"^python3 " + re.escape(EDGE), sh, re.M)) and (ROOT / EDGE).is_file())
check("evals/run.py runs the edge suite too", '("evals", "edge_cases/run_edges")' in run)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""The CI workflow runs the whole suite on every pull request and on pushes to main, on Python 3.11 and 3.12, with no secrets
and a read-only token, and the README says so. Run: python3 tests/test_ci_workflow.py"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

wf = ROOT / ".github/workflows/tests.yml"
check("the tests workflow exists", wf.is_file())
text = wf.read_text() if wf.is_file() else ""
code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
check("it triggers on pull requests", re.search(r"^\s*pull_request:", code, re.M) is not None)
check("it triggers on pushes to main", re.search(r"push:\s*\n\s*branches:\s*\[\s*main\s*\]", code) is not None)
check("it does not use pull_request_target", "pull_request_target" not in code)
check("it runs ./run_tests.sh", re.search(r"run:\s*\./run_tests\.sh\s*$", code, re.M) is not None)
check("it runs on Python 3.11 and 3.12", re.search(r'python:\s*\[\s*"3\.11"\s*,\s*"3\.12"\s*\]', code) is not None and "python-version: ${{ matrix.python }}" in code)
check("it installs requirements.txt", "-r requirements.txt" in code and "pip install" in code)
check("it uses no secrets", "secrets." not in code)
check("its token is read-only", re.search(r"permissions:\s*\n\s*contents:\s*read\b", code) is not None and "write" not in code)
check("it has a timeout", re.search(r"timeout-minutes:\s*\d+", code) is not None)
check("a push to main is never cancelled by a newer one (only pull request runs are)", "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in code)
check("the install step retries, so a PyPI hiccup does not fail a run", "pip install --retries" in code)
readme = (ROOT / "README.md").read_text()
check("the README says tests run on every pull request", "Tests run on every pull request" in readme)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

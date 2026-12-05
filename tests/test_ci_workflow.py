#!/usr/bin/env python3
"""The CI workflow runs the whole suite on every pull request and on pushes to main, on Python 3.11 and 3.12, with one secret
(NO_TRACE_TERMS, the owner's no-trace terms for tests/test_no_trace.py) and a read-only token, and the README says so. Run: python3 tests/test_ci_workflow.py"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

wf = ROOT / ".github/workflows/tests.yml"
check("the tests workflow exists", wf.is_file())
text = wf.read_text(encoding="utf-8") if wf.is_file() else ""
code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
check("it triggers on pull requests", re.search(r"^\s*pull_request:", code, re.M) is not None)
check("it triggers on pushes to main", re.search(r"push:\s*\n\s*branches:\s*\[\s*main\s*\]", code) is not None)
check("it does not use pull_request_target", "pull_request_target" not in code)
check("it runs ./run_tests.sh", re.search(r"run:\s*\./run_tests\.sh\s*$", code, re.M) is not None)
check("a push to main runs on Python 3.11 and 3.12; a pull request on 3.11 only (saves Actions minutes)", """'["3.11"]' || '["3.11","3.12"]'""" in code and "github.event_name == 'pull_request' &&" in code and "python-version: ${{ matrix.python }}" in code)
tm = re.search(r"timeout-minutes:\s*(\d+)", code)
check("the timeout leaves room for the suite (at least 35 minutes: 3.12 took over 25 on 3 Dec 2026) and is at most 45, so a hung run cannot use up the allowance", tm is not None and 35 <= int(tm.group(1)) <= 45)
allwf = "\n".join(f.read_text(encoding="utf-8") for f in (ROOT / ".github/workflows").glob("*.yml"))
check("no workflow uses Packages, Git LFS, Codespaces or Copilot (the budgets are $0)", not re.search(r"ghcr\.io|packages:\s*write|lfs:\s*true|codespaces|copilot", allwf, re.I) and not (ROOT / ".devcontainer").exists() and not (ROOT / ".gitattributes").exists())
check("the only schedule is the weekly sentinel run", len(re.findall(r"^\s*- cron:", allwf, re.M)) == 1)
check("it installs from the hash-locked requirements.lock", "--require-hashes -r requirements.lock" in code and "pip install" in code)
check("every action is pinned to a full commit id", all(re.search(r"uses:\s*\S+@[0-9a-f]{40}\b", l) for l in allwf.splitlines() if re.search(r"^\s*-?\s*uses:", l)))
check("it uses no secret but NO_TRACE_TERMS, passed only as CSM_NO_TRACE_TERMS to the suite (the owner's no-trace terms, kept out of the public repository)",
      re.findall(r"secrets\.\w+", code) == ["secrets.NO_TRACE_TERMS"] and "CSM_NO_TRACE_TERMS: ${{ secrets.NO_TRACE_TERMS }}" in code)
check("its token is read-only", re.search(r"permissions:\s*\n\s*contents:\s*read\b", code) is not None and "write" not in code)
check("it has a timeout", re.search(r"timeout-minutes:\s*\d+", code) is not None)
check("a push to main is never cancelled by a newer one (only pull request runs are)", "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in code)
check("the install step retries, so a PyPI hiccup does not fail a run", "pip install --retries" in code)
readme = (ROOT / "README.md").read_text(encoding="utf-8")
check("the README says tests run on every pull request", "Tests run on every pull request" in readme)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

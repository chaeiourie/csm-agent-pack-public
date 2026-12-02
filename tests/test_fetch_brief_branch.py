#!/usr/bin/env python3
"""This pack reads the brief from the sentinel-state branch (scripts/fetch_brief.py, branch_weeks).
Run: python3 tests/test_fetch_brief_branch.py

Checks: only CSM week files are read from the branch; manager pages are never matched or copied; a branch with no
week returns nothing; the real branch, when present, yields a week file and its Markdown.
"""
import shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_brief as fb  # noqa: E402

fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

# 1. the name filter
good = ["week-of-2026-11-16.week.json", "week-of-2026-11-16.md", "weeks.json"]
bad = ["manager/2026-11-16.html", "manager/meetings.html", "week-of-2026-11-16.json", "week-of-2026-11-16-manager.html",
       "HISTORY.txt", "week-of-2026-11-16.week.json.bak", "dist/index.html"]
check("CSM week names are matched", all(fb.CSM_FILE.fullmatch(n) or n == "weeks.json" for n in good), str(good))
check("manager pages and other files are not matched", not any(fb.CSM_FILE.fullmatch(n) or n == "weeks.json" for n in bad),
      str([n for n in bad if fb.CSM_FILE.fullmatch(n)]))

# 2. a branch that does not exist yields nothing
spec = {"state_branch": {"ref": "origin/no-such-branch-for-test", "fetch": "no-such-branch-for-test", "dir": "apps/sentinel/state/store"}}
check("a missing branch yields no brief", fb.branch_weeks(spec, fetch=False) is None)

# 3. the real branch, if this session has it: week files and Markdown only, no manager pages
real = {"state_branch": {"ref": "origin/sentinel-state", "fetch": "sentinel-state", "dir": "apps/sentinel/state/store"}}
has_branch = subprocess.run(["git", "rev-parse", "--verify", "-q", "origin/sentinel-state"], cwd=ROOT, capture_output=True).returncode == 0
# The branch can exist without any published week yet (the weekly run has state but no store/ folder): that is a skip with a
# reason, not a failure, so the gate does not depend on what the weekly workflow happened to publish.
has_weeks = has_branch and subprocess.run(["git", "ls-tree", "--name-only", "origin/sentinel-state", real["state_branch"]["dir"] + "/"],
                                          cwd=ROOT, capture_output=True, text=True).stdout.strip() != ""
if has_branch and not has_weeks:
    print("SKIP  the sentinel-state branch has no published week yet (" + real["state_branch"]["dir"] + " is empty there)")
elif has_branch:
    tmp = fb.branch_weeks(real, fetch=False)
    names = sorted(p.name for p in tmp.iterdir()) if tmp else []
    check("the branch yields a week file", any(n.endswith(".week.json") for n in names), str(names))
    check("the branch yields the week's Markdown", any(n.endswith(".md") and n.startswith("week-of-") for n in names), str(names))
    check("no manager page is copied from the branch", not any("manager" in n for n in names), str(names))
    check("every copied file is a CSM file", all(fb.CSM_FILE.fullmatch(n) or n == "weeks.json" for n in names), str(names))
    if tmp: shutil.rmtree(tmp, ignore_errors=True)
else:
    print("SKIP  the real sentinel-state branch is not in this clone (fetch it to test)")

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

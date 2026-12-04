#!/usr/bin/env python3
"""WI-43 and WI-56, approved by the CSM on 3 Dec 2026: the tool-level rules in .claude/settings.json.

  - agents cannot read evals/ or showcase/ with the Read tool: those hold fixtures and sample customers, never a real account's history
  - the scheduled /maintain may run the pack's own eval scripts (python3 evals/*) without stopping at a permission prompt
  - scripts/unattended.py then reports the unattended allow-list as complete
  - git add / git commit are not allowed without asking; the daily scan commits through scripts/commit_run.py (approved by the owner, Dec 2026)
"""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
fails = 0
def check(name, ok, detail=""):
    global fails
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    fails += 0 if ok else 1

perm = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8")).get("permissions", {})
deny, allow = perm.get("deny", []), perm.get("allow", [])
check("Read of evals/ is denied", "Read(evals/**)" in deny, deny)
check("Read of showcase/ is denied", "Read(showcase/**)" in deny, deny)
check("python3 evals/* is allowed for the scheduled /maintain", "Bash(python3 evals/*)" in allow, allow)
check("git add / git commit are not allowed without asking (step 9 uses scripts/commit_run.py)", not any(a.startswith(("Bash(git add", "Bash(git commit")) for a in allow), allow)
check("git status / git diff stay allowed", "Bash(git status*)" in allow and "Bash(git diff*)" in allow, allow)
check("nothing broader than the eval scripts was allowed", not any(a in allow for a in ("Bash(*)", "Bash(python3*)", "Bash(python3 *)")), allow)
r = subprocess.run([sys.executable, "scripts/unattended.py"], cwd=ROOT, capture_output=True, text=True)
check("unattended.py reports the allow-list complete", r.returncode == 0 and "complete" in r.stdout, r.stdout + r.stderr)
print("all passed" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)

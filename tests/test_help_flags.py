#!/usr/bin/env python3
"""--help / -h on every script with a __main__: prints usage, exits 0, does no work and writes nothing.
Runs each scripts/*.py that has a __main__ block with --help and with -h (each with a timeout) and checks exit 0,
some output, and that `git status --porcelain` is the same before and after (when the folder is a git checkout).
Run: python3 tests/test_help_flags.py   (reads the repository; nothing is written)"""
import re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def porcelain():
    r = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None

before = porcelain()
ran = skipped = 0
for p in sorted((ROOT / "scripts").glob("*.py")):
    if not re.search(r"""__name__\s*==\s*["']__main__["']""", p.read_text(encoding="utf-8", errors="replace")):
        skipped += 1; continue
    for flagname in ("--help", "-h"):
        try:
            r = subprocess.run([sys.executable, str(p), flagname], cwd=ROOT, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
            out = r.stdout + r.stderr; ok = r.returncode == 0 and bool(out.strip()) and "Traceback" not in out; detail = f"exit {r.returncode}: {out.strip()[-150:]}"
        except subprocess.TimeoutExpired: ok, detail = False, "timed out"
        check(f"{p.name} {flagname}: usage, exit 0", ok, detail)
    ran += 1
check(f"{ran} scripts with a __main__ were run ({skipped} modules without one skipped)", ran > 50)
after = porcelain()
check("no file was created or changed by any --help run (git status unchanged)", before is None or before == after, "")
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

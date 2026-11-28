#!/usr/bin/env python3
"""A script that takes a draft path prints its usage for --help (found in the 28 Nov rehearsal: make_send_request.py raised a traceback),
and the briefing refusal for a moved action says that the actions it pushes down need a reason too. Run: python3 tests/test_help_flags.py"""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
r = subprocess.run([sys.executable, "scripts/make_send_request.py", "--help"], cwd=ROOT, capture_output=True, text=True)
check("make_send_request.py --help prints its usage and no traceback", "Usage:" in (r.stdout + r.stderr) and "Traceback" not in r.stderr, r.stderr[-300:])
check("the briefing refusal explains knock-on moves", "pushes down a place" in (ROOT / "scripts/briefing.py").read_text(encoding="utf-8"))
sys.exit(1 if fails else 0)

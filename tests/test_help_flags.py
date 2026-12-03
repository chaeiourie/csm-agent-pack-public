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
import shutil, tempfile
# WI-21: --help and an unknown flag run nothing in the scripts that write (start.py ran the whole first-day pipeline for --help)
tmp = Path(tempfile.mkdtemp()) / "repo"
shutil.copytree(ROOT, tmp, ignore=shutil.ignore_patterns(".git", "__pycache__", "worktrees"))
def snap(): return {str(p.relative_to(tmp)): p.read_bytes() for p in tmp.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
for sc in ("start.py", "adoption_triggers.py", "health_status.py", "brief_match.py", "weekly_page.py", "generate_dummy_data.py", "gatekeeper_keygen.py", "setup_guide.py"):
    b = snap(); r = subprocess.run([sys.executable, f"scripts/{sc}", "--help"], cwd=tmp, capture_output=True, text=True)
    check(f"{sc} --help prints usage and writes nothing", r.returncode == 0 and snap() == b and len(r.stdout.strip()) > 10, r.stdout[-200:] + r.stderr[-200:])
b = snap(); r = subprocess.run([sys.executable, "scripts/start.py", "--bogus"], cwd=tmp, capture_output=True, text=True)
check("start.py --bogus stops with exit 2 before anything runs", r.returncode == 2 and snap() == b, r.stderr[-200:])
sys.exit(1 if fails else 0)

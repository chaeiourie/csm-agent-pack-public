#!/usr/bin/env python3
"""WI-36: the install a non-engineer can follow.

Checked: the README Start here has a "What you need" box, one copy-paste block with the real clone URL, venv create and activate (macOS/Linux and Windows),
pip install, then claude, every line labelled "in your terminal" or "in Claude Code", and says the venv must be active when Claude Code starts;
INSTALL.md says the same; the lock and fork checks sit in a "copy from someone else" note, not in step 1. doctor.py on an externally-managed Python prints the
venv recipe instead of the bare pip line, and notes when claude or git is not on PATH (a note, never a block).
Run: python3 tests/test_install_doc.py   (the repository is never written)
"""
import re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

readme = (ROOT / "README.md").read_text(encoding="utf-8"); inst = (ROOT / "docs/INSTALL.md").read_text(encoding="utf-8")
start = readme[readme.index("## Start here"):readme.index("\n## ", readme.index("## Start here") + 5)]
url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
check("README has a What you need box", "What you need" in start and "Claude Code" in start and "Python 3.11" in start and "terminal" in start.lower())
check("README gives the real clone URL, not a placeholder", "git clone https://github.com/chaeiourie/csm-agent-pack-public.git" in start and "<owner>" not in start.split("Other ways in")[0])
block = re.search(r"```\n(.*?)```", start, re.S).group(1)
lines = [l for l in block.splitlines() if l.strip()]
check("every line of the block is labelled in your terminal or in Claude Code", lines and all(re.search(r"# in (your terminal|Claude Code)", l) for l in lines), lines)
order = [block.index(k) for k in ("git clone", "cd ", "-m venv", "activate", "pip install -r requirements.txt", "claude   ", "/setup")]
check("the block runs in order: clone, cd, venv, activate, pip, claude, /setup", order == sorted(order), order)
check("Windows is covered for both venv lines", ".venv\\Scripts\\activate" in block and "Windows" in block)
check("README says the venv must be active where claude is started (hooks call python3)", "same terminal where you type `claude`" in start and "python3" in start)
check("the lock and the fork check are not in the main block", "requirements.lock" not in block and "clone_check" not in block and "copy someone else gave you" in start and "requirements.lock" in start)
check("INSTALL.md carries the same block and a copy-from-someone-else note", "python3 -m venv .venv" in inst and "# in your terminal" in inst and "### A copy from someone else" in inst and inst.index("-m venv") < inst.index("requirements.lock"))
check("the remote in this checkout is the URL the docs name", not url or "chaeiourie/csm-agent-pack-public" in url, url)

import doctor
def res(**kw): return doctor.checks(version=(3, 12, 1), system="Linux", have=lambda m: m != "pptx", root=str(ROOT), **kw)
plain = res(managed=False, which=lambda t: "/bin/" + t)
check("plain Python: the missing package's fix is the pip line", any(l == doctor.FAIL and "pip install -r requirements.txt" in f and "venv" not in f for l, w, f in plain), plain)
mg = res(managed=True, which=lambda t: "/bin/" + t)
fix = [f for l, w, f in mg if l == doctor.FAIL and "python-pptx" in w]
check("externally managed Python: the fix is the venv recipe, ending with starting claude from that terminal", fix and "-m venv .venv" in fix[0] and "activate" in fix[0] and "claude" in fix[0], fix)
check("externally managed Python: the bare pip command is not the whole fix", fix and not fix[0].startswith("run: python3 -m pip"), fix)
nt = res(managed=False, which=lambda t: None)
check("no claude and no git on PATH: two notes, no block added", sum(1 for l, w, f in nt if l == doctor.WARN and ("claude" in w or "git" in w)) == 2 and len([r for r in nt if r[0] == doctor.FAIL]) == len([r for r in plain if r[0] == doctor.FAIL]), nt)
check("claude and git found: two ok lines", sum(1 for l, w, f in res(managed=False, which=lambda t: "/x/" + t) if l == doctor.OK and w in ("claude found", "git found")) == 2)
check("externally_managed looks for the EXTERNALLY-MANAGED marker", "EXTERNALLY-MANAGED" in (doctor.externally_managed.__doc__ or ""))
print("\n%d failed" % len(fails) if fails else "\nall passed"); sys.exit(1 if fails else 0)

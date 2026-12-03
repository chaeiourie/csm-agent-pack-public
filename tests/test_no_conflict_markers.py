#!/usr/bin/env python3
"""No tracked text file holds a leftover git merge-conflict marker (a line starting <<<<<<<, ======= alone, or >>>>>>>).
A marker left in a command file breaks its front matter silently (found on the WI-27 branch, .claude/commands/log.md).
Run: python3 tests/test_no_conflict_markers.py"""
import re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
MARK = re.compile(r"^(<{7} |>{7} |={7}$)", re.M)
def scan(files, root):
    bad = []
    for f in files:
        p = root / f
        if p.suffix.lower() not in (".md", ".py", ".json", ".jsonl", ".sh", ".yml", ".yaml", ".html", ".txt", ".csv", ".css", ".js", ".toml") or not p.is_file(): continue
        try: t = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError): continue
        if MARK.search(t): bad.append(f)
    return bad
r = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
files = r.stdout.splitlines() if r.returncode == 0 else [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if ".git" not in p.parts]
bad = scan(files, ROOT)
check("no tracked text file holds a merge-conflict marker", not bad, bad)
import tempfile
tmp = Path(tempfile.mkdtemp()); (tmp / "x.md").write_text("---\n" + "<" * 7 + " HEAD\na\n" + "=" * 7 + "\nb\n" + ">" * 7 + " other\n---\n", encoding="utf-8")
check("the check finds a planted marker (it can fail)", scan(["x.md"], tmp) == ["x.md"])
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

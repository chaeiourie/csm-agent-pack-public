#!/usr/bin/env python3
"""Every .py file in the pack must compile on Python 3.11, the oldest version the pack supports. Python 3.12 accepts
f-strings that 3.11 rejects (the outer quote or a backslash inside {...}); such a line passes on a developer's machine
and crashes on a stock one. This reads the tokens, so it finds them when run on 3.12 or later; when a python3.11 is
installed it also compiles every file with it. Run: python3 tests/test_py311_syntax.py"""
import io, shutil, subprocess, sys, tokenize
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

SKIP = {".git", "node_modules", "__pycache__"}
def py_files():
    return sorted(p for p in ROOT.rglob("*.py") if not SKIP & set(p.relative_to(ROOT).parts))

def quote_of(s):
    s = s.lstrip("rRbBfFuU")
    return s[:3] if s[:3] in ('"""', "'''") else s[:1]

def only_312(source):
    """Lines where an f-string uses syntax that Python 3.11 cannot read. Needs a tokenizer that has f-string tokens (3.12+)."""
    bad = []
    stack = []        # the opening quote of each f-string we are inside
    for t in tokenize.generate_tokens(io.StringIO(source).readline):
        if t.type == tokenize.FSTRING_START:
            if stack and quote_of(t.string) == stack[-1]: bad.append(t.start[0])
            stack.append(quote_of(t.string))
        elif t.type == tokenize.FSTRING_END:
            stack.pop()
        elif stack and "\\" in t.string and (len(stack) > 1 or t.type != tokenize.FSTRING_MIDDLE):
            bad.append(t.start[0])
        elif stack and t.type == tokenize.STRING and quote_of(t.string) == stack[-1]:
            bad.append(t.start[0])
        elif stack and t.type == tokenize.COMMENT:
            bad.append(t.start[0])
    return sorted(set(bad))

if hasattr(tokenize, "FSTRING_START"):
    # the checker itself: each of these is 3.12-only and must be found; the 3.11-safe forms must not be
    check("finds the outer quote reused inside an f-string", only_312("x = f\"{a['k'] or \"z\"}\"\n") == [1])
    check("finds a backslash inside {...}", only_312("x = f'{\"\\n\".join(a)}'\n") == [1])
    check("finds an f-string nested with the same quote", only_312("x = f'{\"\".join(f'<{q}>' for q in a)}'\n") == [1])
    check("leaves a backslash in the literal part alone", only_312("x = f'a\\n{b}'\n") == [])
    check("leaves a different inner quote alone", only_312("x = f'{a[\"k\"]}' + f\"{a['k']}\"\n") == [])
    found = {}
    for p in py_files():
        try: lines = only_312(p.read_text(encoding="utf-8"))
        except (tokenize.TokenError, SyntaxError, UnicodeDecodeError): continue
        if lines: found[str(p.relative_to(ROOT))] = lines
    check("no file uses an f-string form that only Python 3.12 accepts", not found, str(found))
else:
    print("INFO  this Python is older than 3.12: f-strings are checked by compiling instead")

py311 = shutil.which("python3.11") or (sys.executable if sys.version_info[:2] == (3, 11) else None)
if py311:
    code = ("import sys\nfrom pathlib import Path\nbad = []\n"
            "for f in sys.argv[1:]:\n"
            "    try: compile(Path(f).read_text(encoding='utf-8'), f, 'exec')\n"
            "    except SyntaxError as e: bad.append(f'{f}:{e.lineno} {e.msg}')\n"
            "print('\\n'.join(bad)); sys.exit(1 if bad else 0)\n")
    r = subprocess.run([py311, "-c", code] + [str(p) for p in py_files()], capture_output=True, text=True)
    check("every .py file compiles on Python 3.11", r.returncode == 0, r.stdout.strip()[:600])
else:
    print("INFO  python3.11 is not installed here: the compile check is left to CI")
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

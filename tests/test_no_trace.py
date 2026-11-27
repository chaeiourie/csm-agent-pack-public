#!/usr/bin/env python3
"""No trace of terms the owner wants kept out of this repository.

The pack ships no list of such terms: a list in a public repository (even a hashed one) tells a reader what it guards against.
Each owner keeps their own list in `config/no_trace_terms.local.txt`: one word or phrase per line, `#` starts a comment,
case is ignored. That file is git-ignored and never committed. This test checks every tracked file's path and text (slides and
notes inside Office files, text of PDFs) against it. With no such file it checks only that the file stays untracked, and says so.

A term matches whole words (or a run of words joined by a space, hyphen or underscore), so "map" does not match "mapping".
To see what matched, the failure prints the file and the terms.
Run: python3 tests/test_no_trace.py
"""
import re, subprocess, sys, tempfile, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
LOCAL = "config/no_trace_terms.local.txt"

def files():
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        names = [n for n in out.split("\0") if n]
    except Exception:
        names = []
    if not names:   # not a git checkout (a packaged copy): walk the tree
        names = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and ".git/" not in str(p) and "__pycache__" not in str(p)]
    return names

def texts(p, name):
    """The text to check: a text file as it is; an Office file's slide, notes and document parts (not its format boilerplate)."""
    if p.suffix.lower() == ".png": return ""   # a picture has no text; its compressed bytes can spell any short word by chance (its path is still checked)
    if p.suffix.lower() == ".pdf":      # a PDF's streams are compressed: its raw bytes can spell any short word by chance (a footer change did), and hide real words. Read the text it shows; with no pdftotext only its path is checked
        import shutil
        if not shutil.which("pdftotext"): return ""
        return subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True).stdout
    raw = p.read_bytes()
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            return "\n".join(z.read(m).decode("utf-8", "replace") for m in z.namelist()
                             if re.search(r"(slides|notesSlides|word)/[^/]+\.xml$|sharedStrings\.xml$|\.(txt|md|json|csv|html)$", m))
    try: return raw.decode("utf-8")
    except UnicodeDecodeError: return re.sub(rb"[^\x20-\x7e]+", b"\n", raw).decode("ascii")

def load_terms(path):
    if not path.is_file(): return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip().lower()
        if line: out.append(re.sub(r"[ _-]+", " ", line))
    return out

def hits(text, terms):
    """Terms found in text, as whole words or word runs (joined by one space, hyphen or underscore)."""
    low = text.lower()
    found = set()
    runs = [re.split(r"[ _-]", r) for r in re.findall(r"[a-z0-9]+(?:[ _-][a-z0-9]+)*", low)]
    grams = set()
    for words in runs:
        for n in range(1, 7):
            for i in range(len(words) - n + 1): grams.add(" ".join(words[i:i + n]))
    for t in terms:
        if t in grams: found.add(t)
    return found

def tracked(name):
    r = subprocess.run(["git", "ls-files", "--error-unmatch", name], cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0

def self_test():
    """The matcher itself: a whole word and a hyphenated phrase are found, a word that only contains the term is not."""
    t = ["alpha beta", "gamma"]
    return (hits("An Alpha-Beta test, and GAMMA.", t) == {"alpha beta", "gamma"} and hits("gammas and alphabet", t) == set())

def main():
    fails = []
    def check(name, ok):
        print(("PASS  " if ok else "FAIL  ") + name)
        if not ok: fails.append(name)
    check("the matcher finds whole words and phrases and not look-alikes", self_test())
    check("the local term list is git-ignored", "no_trace_terms.local.txt" in (ROOT / ".gitignore").read_text(encoding="utf-8"))
    check("the local term list is not tracked", not tracked(LOCAL))
    terms = load_terms(ROOT / LOCAL)
    if not terms:
        print("NOTE  no config/no_trace_terms.local.txt: no terms to check (add your own, one per line; the file is never committed)")
    else:
        bad = []
        for name in files():
            p = ROOT / name
            if not p.is_file(): continue
            for where, text in (("path", name), ("text", None)):
                if text is None: text = texts(p, name)
                f = hits(text, terms)
                if f: bad.append((name, where, sorted(f)[:6]))
        for name, where, f in bad[:40]: print(f"FAIL  {name} ({where}): {', '.join(f)}")
        check(f"no tracked path or file carries one of your {len(terms)} terms", not bad)
    print(f"\n{len(fails)} failed" if fails else "\nall passed")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()

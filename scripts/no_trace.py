#!/usr/bin/env python3
"""Terms the owner wants kept out of the pack, its site and everything it writes ("no trace" terms).

  python3 scripts/no_trace.py count               how many terms are set, and where from (never the terms)
  python3 scripts/no_trace.py check <file> ...    exit 1 when a file (a draft, a deck spec, a page) carries a term
  python3 scripts/no_trace.py scan                every tracked file's path and text (tests/test_no_trace.py does the same)

The pack ships no list of such terms: a list in a public repository, even an encoded or hashed one, tells a reader what it
guards against. The terms come from two places, both outside the repository:
  config/no_trace_terms.local.txt   one word or phrase per line, # starts a comment (git-ignored, never committed)
  CSM_NO_TRACE_TERMS                an environment variable, one term per line or comma-separated: the CI suite gets it
                                    from the repository secret NO_TRACE_TERMS (GitHub masks it in every log)
Case is ignored. A term matches a whole word, or a run of words joined by a space, hyphen, underscore or dot, also inside
a web address or a glued product name ("term.com", "app.term.io", "TermPro"), but never inside another word, so "map"
does not match "sitemap" or "mapping". Full-width letters are folded first (NFKC), and zero-width characters are dropped.

A hit is reported as "no-trace term 2" (its place in the list), never as the term, so no report, log or file repeats it.
Used by the draft checks (D11, scripts/draft_lib.py), the send checks (C4), the brief mirror (scripts/mirror_brief.py)
and the brief engine's publish check (apps/sentinel/src/safe_publish.py). Standard library only; no network, no model.
"""
import os, re, shutil, subprocess, sys, unicodedata, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "config" / "no_trace_terms.local.txt"
ENV = "CSM_NO_TRACE_TERMS"
ZERO_WIDTH = re.compile("[​‌‍⁠﻿­]")
SEP = r"[ _.\-]"


def fold(text):
    return ZERO_WIDTH.sub("", unicodedata.normalize("NFKC", str(text or ""))).casefold()


def _clean(line):
    return re.sub(r"[ _\-]+", " ", fold(line.split("#", 1)[0]).strip())


def terms(local=None, env=None):
    """The terms, folded, from the local file and the environment. For matching only: never print them."""
    p = Path(local) if local else LOCAL
    out = []
    if p.is_file():
        out += [_clean(l) for l in p.read_text(encoding="utf-8").splitlines()]
    raw = os.environ.get(ENV, "") if env is None else env
    out += [_clean(x) for x in re.split(r"[\n,]", raw)]
    seen, res = set(), []
    for t in out:
        if t and t not in seen: seen.add(t); res.append(t)
    return res


def _pattern(t):
    body = (SEP + "+").join(re.escape(w) for w in t.split(" "))
    # The term itself in any case; on the left no letter or digit; on the right no lower-case letter or digit. So
    # "Term", "TERM", "term.com", "TermPro" and "Term-Pro" match, and "terms", "mapping" (for "map") and "sitemap" do not.
    return re.compile(r"(?<![A-Za-z0-9])(?i:" + body + r")(?![a-z0-9])")


def found(text, ts=None):
    """1-based places in the list of every term found in text (empty when clean)."""
    ts = terms() if ts is None else ts
    t = ZERO_WIDTH.sub("", unicodedata.normalize("NFKC", str(text or "")))
    return [i for i, term in enumerate(ts, 1) if term and _pattern(term).search(t)]


def hits(text, ts=None):
    """Labels ("no-trace term 2") for every term found in text: what a check prints."""
    return [f"no-trace term {i}" for i in found(text, ts)]


def file_text(p):
    """The text a reader sees in one file: a text file as it is; the slide, notes and document parts of an Office file;
    a PDF's text through pdftotext when it is installed (its compressed bytes can spell any short word by chance, so they
    are not read raw); nothing for a picture (its path is still checked)."""
    p = Path(p)
    suf = p.suffix.lower()
    if suf in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2", ".ttf", ".otf"): return ""
    if suf == ".pdf":
        if not shutil.which("pdftotext"): return ""
        return subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True).stdout
    try: raw = p.read_bytes()
    except OSError: return ""
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            return "\n".join(z.read(m).decode("utf-8", "replace") for m in z.namelist()
                             if re.search(r"(slides|notesSlides|word)/[^/]+\.xml$|sharedStrings\.xml$|\.(txt|md|json|csv|html)$", m))
    try: return raw.decode("utf-8")
    except UnicodeDecodeError: return re.sub(rb"[^\x20-\x7e]+", b"\n", raw).decode("ascii")


def tracked_files():
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        names = [n for n in out.split("\0") if n]
    except (OSError, subprocess.CalledProcessError):
        names = []
    if not names:   # not a git checkout (a packaged copy): walk the tree
        names = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts]
    return names


def scan(names=None, ts=None):
    """[(path, where, [places])] for every tracked file whose path or text carries a term."""
    ts = terms() if ts is None else ts
    bad = []
    if not ts: return bad
    for name in (names if names is not None else tracked_files()):
        p = ROOT / name
        if not p.is_file(): continue
        for where, text in (("path", name), ("text", None)):
            f = found(file_text(p) if text is None else text, ts)
            if f: bad.append((name, where, f))
    return bad


def _mask(s, ts):
    for t in ts:
        s = _pattern(t).sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), s)
    return s


def _n(k, word): return f"{k} {word}" + ("" if k == 1 else "s")


def main(argv):
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__.strip()); return 0
    if not argv or argv[0] not in ("count", "check", "scan"):
        print(__doc__.strip()); return 2
    ts = terms()
    if argv[0] == "count":
        n_local = len(terms(env="")); n_env = len(terms(local=ROOT / "-none-"))
        print(f"{_n(len(ts), 'no-trace term')}: {n_local} from config/no_trace_terms.local.txt, {n_env} from {ENV}"); return 0
    if not ts:
        print("no terms set: add them to config/no_trace_terms.local.txt (one per line, never committed). Nothing was checked."); return 0
    if argv[0] == "check":
        if len(argv) < 2: print("usage: no_trace.py check <file> ..."); return 2
        bad = []
        for f in argv[1:]:
            h = sorted(set(found(f, ts)) | set(found(file_text(f), ts)))
            if h: bad.append((f, h))
        for f, h in bad: print(f"FOUND: {_mask(f, ts)}: " + ", ".join(f"no-trace term {i}" for i in h))
    else:
        bad = [(f"{n} ({w})", h) for n, w, h in scan(ts=ts)]
        for f, h in bad[:60]: print(f"FOUND: {_mask(f, ts)}: " + ", ".join(f"no-trace term {i}" for i in h))
    print("clean: no no-trace term" if not bad else f"{_n(len(bad), 'hit')}: this is a fail")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

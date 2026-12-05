#!/usr/bin/env python3
"""No trace of terms the owner wants kept out of this repository.

The pack ships no list of such terms: a list in a public repository (even a hashed one) tells a reader what it guards against.
Each owner keeps their own list in `config/no_trace_terms.local.txt`: one word or phrase per line, `#` starts a comment,
case is ignored. That file is git-ignored and never committed. CI reads the same list from the repository secret
NO_TRACE_TERMS (as the environment variable CSM_NO_TRACE_TERMS). This test checks every tracked file's path and text (slides
and notes inside Office files, text of PDFs) against it. With no terms it checks only that the file stays untracked, and says so.
It also checks that drafts, the send review, the brief mirror and the brief engine run the same matcher (scripts/no_trace.py).

A term matches whole words (or a run of words joined by a space, hyphen, underscore or dot), also in a web address or a glued
name ("term.com", "TermPro"), so "map" does not match "mapping". A failure prints the file and the term's place in the list,
never the term itself.
Run: python3 tests/test_no_trace.py
"""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import no_trace as NT
LOCAL = "config/no_trace_terms.local.txt"

def tracked(name):
    r = subprocess.run(["git", "ls-files", "--error-unmatch", name], cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0

def self_test():
    """The matcher itself: whole words, phrases, web addresses and glued names are found; a word that only contains the
    term is not; a hit is reported by its place, never by the term."""
    t = NT.terms(local=ROOT / "-none-", env="alpha beta, gamma\nacme")
    return (NT.found("An Alpha-Beta test, and GAMMA.", t) == [1, 2] and NT.found("gammas and alphabet", t) == []
            and NT.found("see acme.com, app.acme.io and AcmePro", t) == [3] and NT.found("myacme acmes", t) == []
            and NT.found("Ａｃｍｅ and ac\u200bme", t) == [3] and NT.hits("ACME", t) == ["no-trace term 3"])

def wiring():
    """Every place that publishes or writes for a customer runs the check: drafts, send review, brief mirror, brief engine."""
    need = {"scripts/draft_lib.py": "no_trace", "scripts/send_checks.py": "no_trace", "scripts/mirror_brief.py": "no_trace",
            "scripts/scribe.py": "no_trace", "apps/sentinel/src/safe_publish.py": "no_trace", ".github/workflows/tests.yml": "secrets.NO_TRACE_TERMS"}
    return [f for f, w in need.items() if w not in (ROOT / f).read_text(encoding="utf-8")]

def outputs():
    """A draft body and a brief page with a term are caught by the shared matcher the checks call (term from the env)."""
    env = dict(os.environ, CSM_NO_TRACE_TERMS="zqxwidget")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "draft.md"; f.write_text("Hello,\nWe saw ZqxWidget.com in your notes.\n", encoding="utf-8")
        g = Path(d) / "clean.md"; g.write_text("Hello,\nnothing here\n", encoding="utf-8")
        run = lambda x: subprocess.run([sys.executable, str(ROOT / "scripts/no_trace.py"), "check", str(x)], capture_output=True, text=True, env=env)
        a, b = run(f), run(g)
        cli = a.returncode == 1 and "no-trace term 1" in a.stdout and "zqxwidget" not in a.stdout.lower() and b.returncode == 0
        import draft_lib
        old = os.environ.get(NT.ENV); os.environ[NT.ENV] = "zqxwidget"
        try:
            got, none = [], []
            draft_lib.no_trace_check(f, {}, lambda *r: got.append(r)); draft_lib.no_trace_check(g, {}, lambda *r: none.append(r))
        finally:
            if old is None: os.environ.pop(NT.ENV, None)
            else: os.environ[NT.ENV] = old
        d11 = len(got) == 1 and got[0][0].startswith("D11 ") and got[0][1] == "fail" and "no-trace term 1" in got[0][2] and "zqxwidget" not in got[0][2].lower() and not none
        return cli and d11

def main():
    fails = []
    def check(name, ok):
        print(("PASS  " if ok else "FAIL  ") + name)
        if not ok: fails.append(name)
    check("the matcher finds whole words and phrases and not look-alikes", self_test())
    check("the local term list is git-ignored", "no_trace_terms.local.txt" in (ROOT / ".gitignore").read_text(encoding="utf-8"))
    check("the local term list is not tracked", not tracked(LOCAL))
    check("the check is wired into drafts, send review, the brief mirror, the brief engine and CI", not wiring())
    check("a draft carrying a term fails the check, and the report names its place, not the term", outputs())
    terms = NT.terms()
    if not terms:
        print("NOTE  no config/no_trace_terms.local.txt and no CSM_NO_TRACE_TERMS: no terms to check (add your own, one per line; the file is never committed)")
    else:
        bad = NT.scan(ts=terms)
        for name, where, f in bad[:40]: print(f"FAIL  {NT._mask(name, terms)} ({where}): " + ", ".join(f"no-trace term {i}" for i in f))
        check(f"no tracked path or file carries one of your {len(terms)} terms", not bad)
    print(f"\n{len(fails)} failed" if fails else "\nall passed")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()

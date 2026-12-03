#!/usr/bin/env python3
"""WI-51: no broken relative link in the pages a CSM reads.

Checks every markdown link and <img src> in README.md, CAVEATS.md, docs/**/*.md and .claude/skills/*/SKILL.md: a link that is not http(s), mailto or a bare
#anchor must point at a file or folder that exists (the part after # is ignored). Links inside code fences and inline code are examples, not links.
Run: python3 tests/test_doc_links.py   (the repository is never written)
"""
import re, sys, tempfile
from pathlib import Path
from urllib.parse import unquote
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:1500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def pages():
    out = [ROOT / "README.md", ROOT / "CAVEATS.md"]
    out += sorted((ROOT / "docs").rglob("*.md"))
    out += sorted((ROOT / ".claude/skills").glob("*/SKILL.md"))
    return [p for p in out if p.is_file()]

LINK = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)|<img[^>]+src=\"([^\"]+)\"")

def links(text):
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
    for m in LINK.finditer(text):
        yield m.group(1) or m.group(2)

def broken(page, root=ROOT):
    bad = []
    for l in links(page.read_text(encoding="utf-8")):
        if re.match(r"^([a-z][a-z0-9+.-]*:|//|#)", l, re.I): continue
        path = unquote(l.split("#", 1)[0].split("?", 1)[0])
        if not path: continue
        target = (root / path.lstrip("/")) if path.startswith("/") else (page.parent / path)
        if not target.exists(): bad.append(f"{page.relative_to(root)} -> {l}")
    return bad

ps = pages()
check("the pages to check were found", len(ps) > 30, len(ps))
allbad = [b for p in ps for b in broken(p)]
check("no relative link in README, CAVEATS, docs or the skills is broken", not allbad, "; ".join(allbad))

# the checker itself must fail on a broken link (a sandbox page; nothing is written to the repository)
with tempfile.TemporaryDirectory() as t:
    p = Path(t) / "x.md"
    p.write_text("see [gone](nope/missing.md#a) and [ok](x.md) and `[code](zzz.md)`\n```\n[fence](yyy.md)\n```\n", encoding="utf-8")
    b = broken(p, Path(t))
    check("a broken link is reported; an existing one, inline code and a fenced example are not", len(b) == 1 and "nope/missing.md" in b[0], b)
print("FAIL: " + ", ".join(fails) if fails else "all passed"); sys.exit(1 if fails else 0)

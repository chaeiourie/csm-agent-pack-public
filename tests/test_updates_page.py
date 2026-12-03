#!/usr/bin/env python3
"""The "Newest updates" page: one source (docs/UPDATES.md) for the README's link and the site's Updates page.
Checked: docs/UPDATES.md exists and is written for the CSM (no work-item ids, no PR numbers); the README has a Newest updates
section that links it and points to it from the top; showcase/updates.html is exactly what build.py renders from the file
(so the two never drift); every site page's main nav links Updates and none still labels improvements.html "What's new";
the Get started page says doctor.py is typed in a terminal, not in Claude Code.
Run: python3 tests/test_updates_page.py   (reads the repository, writes nothing)
"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

md = (ROOT / "docs/UPDATES.md").read_text(encoding="utf-8") if (ROOT / "docs/UPDATES.md").is_file() else ""
check("docs/UPDATES.md exists with a dated update", md.startswith("# Newest updates") and re.search(r"^## [A-Z][a-z]+ \d{4}", md, re.M))
check("the updates speak to the CSM, not in work-item or PR numbers", not re.search(r"\bWI-\d|#\d{2}\b|\bPR\b", md), re.findall(r"\bWI-\d+|#\d{2}\b|\bPR\b", md)[:5])
cmds = set(re.findall(r"`/([a-z-]+)", md)) - {"prep", "feedback"}   # /feedback is named only as the old name of /tell
check("every command the updates name exists", all((ROOT / f".claude/commands/{c}.md").is_file() for c in cmds), sorted(c for c in cmds if not (ROOT / f".claude/commands/{c}.md").is_file()))

readme = (ROOT / "README.md").read_text(encoding="utf-8")
check("README has a Newest updates section that links docs/UPDATES.md", "## Newest updates" in readme and "](docs/UPDATES.md)" in readme)
check("README points to the updates within its first 10 lines", "#newest-updates" in "\n".join(readme.splitlines()[:10]))

sys.path.insert(0, str(ROOT / "showcase"))
import build
page = ROOT / "showcase/updates.html"
check("showcase/updates.html is what build.py renders from docs/UPDATES.md (run python3 showcase/build.py --static-only)",
      page.is_file() and page.read_text(encoding="utf-8") == build.updates_page())
check("the updates page carries the Stuey title and the Get started link", page.is_file() and "<title>Newest updates · Stuey</title>" in page.read_text(encoding="utf-8") and 'href="start.html"' in page.read_text(encoding="utf-8"))

bad_nav, old_label = [], []
for f in sorted((ROOT / "showcase").rglob("*.html")):
    t = f.read_text(encoding="utf-8"); nav = re.search(r'<nav class="nav" aria-label="Main">(.*?)</nav>', t, re.S)
    if nav and "updates.html\"" not in nav.group(1) and "updates.html\" aria-current" not in nav.group(1): bad_nav.append(str(f.relative_to(ROOT)))
    if re.search(r"improvements\.html\"[^>]*>What's new<", t): old_label.append(str(f.relative_to(ROOT)))
check("every site page's main nav links the Updates page", not bad_nav, bad_nav[:5])
check("no page still labels the parts page \"What's new\"", not old_label, old_label[:5])

start = (ROOT / "showcase/start.html").read_text(encoding="utf-8")
first = start[start.index("Your first command"):][:900]
check("Get started says doctor.py is typed in a terminal, not in Claude Code", "doctor.py" in first and "in a terminal" in first and "in Claude Code, then run this" not in first, first[:300])

print("all passed" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)

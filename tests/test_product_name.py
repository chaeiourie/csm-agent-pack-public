#!/usr/bin/env python3
"""UI-114 (WI-55): the pack has one name, Stuey, and it is never the name of the CSM's own company or product.
Cherie, 2026-12-03: "Stuey is the name of this repo, app, but not the name of the product or company that other CSMs work for."
Static checks of the sources that name the pack, so a page or description that drops the name, or an agent that could put it in
customer copy, fails here. Run: python3 tests/test_product_name.py
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def read(rel): return (ROOT / rel).read_text(encoding="utf-8")

check("the README says once what Stuey is", read("README.md").count("Stuey is a CSM agent pack") == 1)
board = read("scripts/build_board.py")
check("board page title reads 'Account board · Stuey'", "<title>Account board · Stuey</title>" in board)
check("board header reads 'Stuey · Account board'", "<h1>Stuey · Account board</h1>" in board)
check("weekly page title reads 'This week · Stuey'", "<title>This week · Stuey</title>" in read("scripts/weekly_page.py"))
check("/today opens with 'Stuey · This morning'", 'f"# Stuey · This morning, {day}"' in read("scripts/today.py"))
check("brief pages end their title with the pack name", re.search(r'PRODUCT = "Stuey"', read("apps/sentinel/src/build_site.py")) is not None)
titles = {p.name: (re.search(r"<title>(.*?)</title>", p.read_text(encoding="utf-8")) or [None, ""])[1] for p in (ROOT / "showcase").glob("*.html")}
check("every showcase page title names Stuey", titles and all("Stuey" in t for t in titles.values()), titles)
for f in (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"):
    j = json.loads(read(f)); descs = [j.get("description")] + [p.get("description") for p in j.get("plugins") or []]
    check(f"{f}: every description starts 'Stuey:'", all(d and d.startswith("Stuey: ") for d in descs if d is not None), descs)
for f in sorted((ROOT / "plugin/commands").glob("*.md")):
    m = re.search(r"^description: (.*)$", f.read_text(encoding="utf-8"), re.M)
    check(f"plugin command {f.name}: description starts 'Stuey:'", bool(m) and m.group(1).startswith("Stuey: "), m and m.group(1))

# Stuey is the tool, never the CSM's employer or product
comp = json.loads(read("config/company.json"))
named = [comp.get("company"), comp.get("core_product"), *((comp.get("products") or {}).get("addons") or []), *((comp.get("products") or {}).get("bundles") or [])]
check("the shipped company and products are not called Stuey", not any(n and "stuey" in str(n).lower() for n in named), named)
leaks = [str(p.relative_to(ROOT)) for d in (".claude/agents", ".claude/skills", ".claude/commands", "playbooks", "templates") if (ROOT / d).is_dir()
         for p in (ROOT / d).rglob("*") if p.is_file() and p.suffix in (".md", ".json", ".txt", ".j2", ".html") and "stuey" in p.read_text(encoding="utf-8", errors="ignore").lower()]
check("no agent, skill, command, playbook or template names Stuey, so customer drafts never carry it", not leaks, leaks)
setup = read("scripts/setup_interview.py")
check("set-up never writes Stuey as the company or product", not re.search(r"stuey", setup, re.I))

print("\nall passed" if not fails else f"\n{len(fails)} failed"); sys.exit(1 if fails else 0)

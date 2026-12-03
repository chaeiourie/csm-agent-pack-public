#!/usr/bin/env python3
"""WI-51: docs a CSM can read.

Checked: the README reaches install and the first command (/setup) before any background, and "Set it up" comes before the sample decks;
its command table carries every entry-point command (the menu's list, /today and /connect included); "white-glove" is defined where it first
appears; there is one first-week guide (the skill) and the README links to it instead of repeating steps; CAVEATS.md opens with a five-line admin
box that cites real files; one true sentence about sending is used in the README and HOW_IT_WORKS, and no page says the pack "sends no email"
without that qualifier; docs/GLOSSARY.md defines the first terms; set-up's apply regenerates docs/SETUP_GUIDE.md and a failure there is one line.
Run: python3 tests/test_docs_readable.py   (reads the repository only)
"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
rd = lambda p: (ROOT / p).read_text(encoding="utf-8")
readme = rd("README.md"); lines = readme.split("\n")

# 1. order: the first command inside the first screen
first_cmd = next(i for i, l in enumerate(lines) if l.strip().startswith("/setup"))
check("README: the /setup line of the install block is within the first 40 lines", first_cmd < 40, first_cmd)
heads = [l for l in lines if l.startswith("## ")]
order = {h[3:]: i for i, h in enumerate(heads)}
check("README: Start here is the first section and Set it up comes before the background and the sample decks",
      heads[0] == "## Start here" and order["Set it up for your company (about 30 minutes)"] < order["What it does"] < order["Decks the agents draft"], heads[:6])

# the command table lists every entry-point command from the menu test, /today and /connect included
ENTRY = {"setup", "scan", "prep", "review", "feedback", "today", "why", "start", "profile", "connect"}
table = readme[readme.index("## The commands"):]; table = table[:table.index("\n## ", 5)]
listed = set(re.findall(r"^\| `/([a-z-]+)", table, re.M))
check("README command table lists every entry-point command, /today and /connect included", ENTRY <= listed and all((ROOT / f".claude/commands/{c}.md").is_file() for c in listed), sorted(ENTRY - listed))

# 3. glossary and first use
first = min(m.start() for m in re.finditer(r"white[- ]glove", readme, re.I))
check("README defines white-glove where it first appears", "handle by hand" in readme[first:first + 160], readme[first:first + 160])
g = rd("docs/GLOSSARY.md").lower()
check("docs/GLOSSARY.md defines the first terms", all(f"**{t}" in g for t in ("white-glove", "scale", "signal", "status", "digest", "board", "brief", "graduate", "held")))
check("the README links the glossary", "docs/GLOSSARY.md" in readme)

# 4. one first-week guide
check("README has no numbered first-week steps of its own and links the skill",
      "## Your first week" in readme and ".claude/skills/first-week/SKILL.md" in readme and "Put your exports in `data/inbox`" not in readme)
fw = rd(".claude/skills/first-week/SKILL.md")
check("the first-week skill carries the quick start and where files appear (after a run)", "/start <your-file.csv>" in fw and "after a run" in fw)
check("no other doc has a 'Your first week' heading", not [p for p in list((ROOT / "docs").glob("*.md")) + [ROOT / "CAVEATS.md"] if re.search(r"^#+ .*first week", p.read_text(encoding="utf-8"), re.I | re.M)])

# 5. admin box
cav = rd("CAVEATS.md"); top = cav[:cav.index("The repository ships with an invented demo company")]
items = re.findall(r"^> (\d)\. \*\*", top, re.M)
check("CAVEATS.md opens with a five-item admin box", "For your admin" in top and items == ["1", "2", "3", "4", "5"], items)
files = set(re.findall(r"`((?:config|scripts|\.claude)/[A-Za-z0-9_./-]+\.(?:json|py))`", top))
check("the admin box cites only files that exist, and the five topics", files and all((ROOT / f).is_file() for f in files)
      and all(k in top for k in ("AI-processing approval", "guard hooks", "alert channel", "Sending stays off", "do-not-contact")), [f for f in files if not (ROOT / f).is_file()])

# 6. one statement about sending
TRUE = "With the shipped permissions, nothing goes to a customer unless you graduate a scale message class and the send-gatekeeper releases each message; white-glove mail is never sent automatically."
check("README and HOW_IT_WORKS carry the one statement about sending", TRUE in readme and TRUE in rd("docs/HOW_IT_WORKS.md"))
bad = []
for p in [ROOT / "README.md", ROOT / "CAVEATS.md", *sorted((ROOT / "docs").glob("*.md"))]:
    for m in re.finditer(r"(sends no email|no email is sent|nothing is really sent)", p.read_text(encoding="utf-8"), re.I):
        t = p.read_text(encoding="utf-8"); ctx = t[max(0, m.start() - 200):m.end() + 300].lower()
        if "graduat" not in ctx and "set-up" not in ctx and "set up" not in ctx and "stays parked" not in ctx: bad.append(f"{p.name}: {t[m.start():m.end() + 60]!r}")
check("no page says the pack 'sends no email' without the graduation qualifier", not bad, bad)
check("README no longer says 'It sends no email.'", "It sends no email." not in readme and "Nothing is really sent." not in readme)

# 8. files that exist only after a run
check("README says the output files appear after a run", "after a run" in readme and "do not exist in a fresh copy" in readme)

# 7. apply regenerates the guide; a failure is one line
import setup_interview as si, setup_guide as sg
src = rd("scripts/setup_interview.py")
check("cmd_apply calls regenerate_setup_guide", "regenerate_setup_guide()" in src[src.index("def cmd_apply"):])
import tempfile
real_out = sg.OUT
with tempfile.TemporaryDirectory() as t:
    sg.OUT = Path(t) / "docs/SETUP_GUIDE.md"; sg.OUT.parent.mkdir()
    try:
        out = si.regenerate_setup_guide()
        check("regenerate writes the guide and says so in one line", sg.OUT.is_file() and sg.OUT.read_text(encoding="utf-8") == sg.text_now() and len(out) == 1, out)
    finally:
        sg.OUT = real_out
    orig = sg.write
    def boom(): raise RuntimeError("disk full")
    sg.write = boom
    try:
        out = si.regenerate_setup_guide()
        check("a failing regeneration prints one 'not regenerated' line and does not raise", len(out) == 1 and "not regenerated" in out[0] and "disk full" in out[0], out)
    finally:
        sg.write = orig
print("FAIL: " + ", ".join(fails) if fails else "all passed"); sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""Deck themes: the shipped theme is today's look; another theme changes colours and footer; a missing or
broken theme or template falls back and says so; the deck rules do not move with the theme. Works in temporary folders only."""
import json, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import render_deck as R
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))
def parts(f):  # every part of the file except the timestamped document properties
    z = zipfile.ZipFile(f); return {n: z.read(n) for n in z.namelist() if not n.startswith("docProps")}
def stable(f):  # parts() without the chart workbooks' bytes: each embedded .xlsx carries its creation time to the second, so two renders can differ by a tick (names are still compared)
    return {k: (None if "embeddings" in k else v) for k, v in parts(f).items()}
def slides_xml(f): return b"".join(v for k, v in sorted(parts(f).items()) if k.startswith("ppt/slides/slide"))

def slide_words(f):      # the words on each slide: the layout changed on purpose in WI-34 (larger text, run-level formatting), the words must not
    from pptx import Presentation
    return [[sh.text_frame.text.removeprefix("• ") for sh in sl.shapes if sh.has_text_frame and sh.text_frame.text.strip() and sh.text_frame.text != R.INTERNAL_BANNER]
             + [(sh.chart.chart_title.text_frame.text, list(sh.chart.plots[0].categories), [list(se.values) for se in sh.chart.plots[0].series]) for sh in sl.shapes if getattr(sh, "has_chart", False) and sh.has_chart]      # chart titles and data must not change either
             + [[c.text for row in sh.table.rows for c in row.cells] for sh in sl.shapes if getattr(sh, "has_table", False) and sh.has_table] for sl in Presentation(f).slides]

AID, DAY = "001TR00320000DUMMY", "2026-11-14"
SPEC = {"account_id": AID, "intent": "Show the ticket pattern and the fix", "shape": "Fix", "why_this_shape": "help", "left_out": "pricing", "footer": "Acme Test  |  Draft for the CSM to review. Not sent automatically.",
        "slides": [{"heading": "Five tickets asked the same question", "bullets": ["The same crew group question came up 5 times"], "evidence": ["F1"], "notes": "n",
                    "chart": {"type": "bar", "title": "Tickets", "categories": ["Oct", "Nov"], "values": [2, 3]}},
                   {"heading": "One shared walkthrough answers it", "bullets": ["A short session for the operations team"], "evidence": ["F1"]}]}
SHEET = {"account_name": "Acme Test", "facts": [{"id": "A1", "kind": "account", "text": "Account: Acme Test", "customer_safe": True},
                   {"id": "F1", "kind": "fact", "text": "5 tickets: 2 in Oct and 3 in Nov", "customer_safe": True}]}
tmp = Path(tempfile.mkdtemp())
OLDFOOT = SPEC["footer"]; LEGACY = SPEC; SPEC = {k: v for k, v in SPEC.items() if k != "footer"}      # the frozen renderer reads the old footer from the deck; the current one sets it by code (here handed the same text, so the look can be compared byte for byte)
import common
FOOT = "Prepared by " + common.company()["csm"]["name"] + " for Acme Test"      # the drafter's footer: both names exactly
SPEC = {**SPEC, "footer": FOOT}

shipped, note = R.load_theme()
check("the shipped theme is the neutral default (brand_source default), with no note", shipped != R.DEFAULT_THEME and shipped["fonts"]["heading"] == "Arial" and note is None, str(note))
R.render(SPEC, tmp / "a.pptx", theme=R.DEFAULT_THEME, footer=OLDFOOT); R.render(SPEC, tmp / "b.pptx", theme=R.DEFAULT_THEME, footer=OLDFOOT)
check("the classic theme renders exactly as the built-in default", stable(tmp / "a.pptx") == stable(tmp / "b.pptx"))
old = ROOT / "tests/fixtures/legacy_render_deck.py"      # the renderer as it was before kinds and the agent-written footer (frozen copy, tests only)
if old.is_file():
    (tmp / "old").mkdir(); (tmp / "old/render_deck.py").write_text(old.read_text(encoding="utf-8"), encoding="utf-8"); shutil.copy(ROOT / "scripts/common.py", tmp / "old/common.py")
    r = subprocess.run([sys.executable, "-c", f"import json,render_deck as R; R.render(json.loads({json.dumps(json.dumps(LEGACY))}), {str(tmp / 'c.pptx')!r}, 'Acme Test')"], cwd=tmp / "old", capture_output=True, text=True)
    check("the default look says the same words as the renderer before kinds (slides and charts), when the deck carries the old footer text itself", r.returncode == 0 and slide_words(tmp / "a.pptx") == slide_words(tmp / "c.pptx"), r.stderr[-300:])
else: print("FAIL  the frozen legacy renderer is missing"); fails += 1
x = slides_xml(tmp / "a.pptx")
check("default: Fix accent and the footer handed to the renderer", b"B45309" in x and OLDFOOT.encode() in x)
import common
R.render(SPEC, tmp / "g.pptx", theme=R.DEFAULT_THEME, footer=FOOT)
check("the footer the renderer prints is set by code: Prepared by the CSM for the customer", FOOT.startswith("Prepared by ") and FOOT.endswith(" for Acme Test") and common.company()["csm"]["name"] in FOOT and FOOT.encode() in slides_xml(tmp / "g.pptx"), FOOT)

def theme_file(obj, name="t.json"):
    p = tmp / name; p.write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8"); return p
th, note = R.load_theme(theme_file({"accent": {"Fix": "123ABC"}, "colours": {"ink": "222222"}, "fonts": {"heading": "Georgia"}, "footer": "Prepared for {account} by Example CS"}))      # an old theme file may still carry a footer: it is ignored
R.render(SPEC, tmp / "d.pptx", theme=th, footer=OLDFOOT); y = slides_xml(tmp / "d.pptx"); chart = b"".join(v for k, v in parts(tmp / "d.pptx").items() if "charts/" in k)
check("a theme with another accent changes the file's colours and fonts; a footer left in the theme is ignored and the footer handed to the renderer prints", note is None and b"123ABC" in y and b"B45309" not in y and b"123ABC" in chart
      and b"Prepared for" not in y and OLDFOOT.encode() in y and b"222222" in y and b'typeface="Georgia"' in y)
check("keys the theme leaves out keep the default", th["accent"]["Grow"] == "1F7A4D" and th["colours"]["mute"] == "64748B" and th["fonts"]["body"] == "Calibri")
for name, obj in (("not JSON", "{oops"), ("a bad colour", {"accent": {"Fix": "orange"}}), ("a font that is empty", {"fonts": {"body": ""}})):
    th, note = R.load_theme(theme_file(obj, "bad.json"))
    check(f"a broken theme ({name}) falls back to the default and says so", th == R.DEFAULT_THEME and note and "broken" in note and "default look" in note, str(note))
th, note = R.load_theme(tmp / "nope.json")
check("a missing theme file falls back to the default and says so", th == R.DEFAULT_THEME and "not found" in note)
th, note = R.load_theme(theme_file({"accent": {"Fix": "123ABC"}, "template": "config/no_such_template.pptx"}))
R.render(SPEC, tmp / "e.pptx", theme=th, footer=OLDFOOT)
check("a missing template falls back to the default layout, keeps the rest of the theme and says so", th["template"] is None and "not found" in note and b"123ABC" in slides_xml(tmp / "e.pptx"))
from pptx import Presentation
t = Presentation(); t.slides.add_slide(t.slide_layouts[0]).shapes.title.text = "TEMPLATE SLIDE"; t.save(tmp / "tpl.pptx")
th, note = R.load_theme(theme_file({"template": str(tmp / "tpl.pptx")}))
R.render(SPEC, tmp / "f.pptx", theme=th, footer=OLDFOOT); out = Presentation(tmp / "f.pptx")
check("a template's first layout is used, its own slides are dropped, every heading is shown",
      note is None and len(out.slides) == 2 and all(s.slide_layout.name == t.slide_layouts[0].name for s in out.slides)
      and b"TEMPLATE SLIDE" not in slides_xml(tmp / "f.pptx") and [s.shapes.title.text for s in out.slides] == [s["heading"] for s in SPEC["slides"]], str(note))

# the deck rules through the command line, in a copy with a loud theme: the theme changes the look, never the checks
repo = tmp / "repo"
shutil.copytree(ROOT / "scripts", repo / "scripts", ignore=shutil.ignore_patterns("__pycache__")); shutil.copytree(ROOT / "config", repo / "config")
(repo / "config/deck_theme.json").write_text(json.dumps({"accent": {"Fix": "FF00FF"}}), encoding="utf-8")
(repo / f"drafts/{DAY}").mkdir(parents=True); (repo / f"drafts/{DAY}/{AID}.facts.json").write_text(json.dumps(SHEET), encoding="utf-8"); (repo / f"decks/{DAY}").mkdir(parents=True)
def cli(spec, name):
    p = repo / f"decks/{DAY}/{AID}-{name}.deck.json"; p.write_text(json.dumps(spec), encoding="utf-8")
    r = subprocess.run([sys.executable, "scripts/render_deck.py", str(p)], cwd=repo, capture_output=True, text=True); return r, p.with_name(p.name.replace(".deck.json", ".pptx"))
r, f = cli(SPEC, "good")
check("command line: a valid deck renders with the configured theme", r.returncode == 0 and FOOT.encode() in slides_xml(f) and b"FF00FF" in slides_xml(f), r.stdout + r.stderr)
bad = json.loads(json.dumps(SPEC)); bad["slides"][1]["bullets"] = ["Saves 40 hours a month"]
r, f = cli(bad, "bad")
check("command line: the fact checks still refuse a number with no fact behind it", r.returncode == 1 and "numbers ['40']" in r.stdout and not f.exists(), r.stdout)
check("the refusal under the loud theme is exactly the default rules' answer", [l[len("deck problem: "):] for l in r.stdout.splitlines() if l.startswith("deck problem: ")] == R.problems(bad, SHEET) != [])
(repo / "config/deck_theme.json").write_text("{broken", encoding="utf-8")
r, f = cli(SPEC, "fallback")
check("command line: a broken theme still renders, in the default look, and says so", r.returncode == 0 and "using the default look" in r.stdout and b"B45309" in slides_xml(f), r.stdout + r.stderr)
shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

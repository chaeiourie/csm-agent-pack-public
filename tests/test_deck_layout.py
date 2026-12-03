#!/usr/bin/env python3
"""Customer decks a CSM can show without re-checking (WI-34): what a customer slide may show, how the text is laid out, and how the two copies differ.

Fails when: a customer slide says "not available" or shows a plan status with no reading (K13); a percentage axis passes 100 or the series is
named "%"; a KPI value wraps onto its label; any text box holds more text than it can show (measured with the renderer's own font metrics);
a run is smaller than the projected-size floor; formatting sits on the paragraph where PowerPoint ignores it (UI-069); a title overlaps its
accent bar; the internal copy lacks its INTERNAL banner or the customer copy has one; the PDF is titled by an internal id; deck_checks does not
default to the account's fact sheet. Real PowerPoint is not available here: fonts and wrapping are measured with Carlito/Liberation metrics and
checked by LibreOffice, never by PowerPoint itself.
Run: python3 tests/test_deck_layout.py
"""
import copy, json, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import render_deck as R
import deck_checks as K
from pptx import Presentation
from pptx.util import Emu
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{str(detail)[:500]}]"))
tmp = Path(tempfile.mkdtemp(prefix="decklayout-"))
FOOT = "Prepared by Sam Rivera for Acme Foods"
def deck(*slides, kind="review"):
    return {"account_id": "ACC-1", "kind": kind, "footer": FOOT, "intent": "i", "shape": "Prove", "slides": list(slides)}
def kpi(*tiles, **k): return {"type": "kpi", "heading": "Three readings show where you stand", "kpis": list(tiles), "evidence": [], **k}
def probs(*slides): return R.customer_slide_problems(deck(*slides))

# ---- K13: no "not available", no bare plan status on a customer slide
na = {"type": "content", "heading": "Your team set three outcomes", "bullets": ["Owner: not available"], "evidence": []}
check("a customer slide that says 'not available' is refused", any("not available" in p for p in probs(na)), probs(na))
check("the same words on an appendix slide are the CSM's own and pass", probs({**na, "type": "appendix"}) == [])
check("a 'not available' KPI tile is refused", bool(probs(kpi({"label": "Visits", "value": "not available"}))))
check("a table cell 'n/a' is refused", bool(probs({"type": "table", "heading": "Each outcome has a state", "table": {"columns": ["a", "b"], "rows": [["x", "n/a"]]}, "evidence": []})))
st = lambda t: probs({"type": "content", "heading": "Your onboarding outcome and its plan", "bullets": [t], "evidence": []})
check("'Status in our records: On Track' with no reading is refused", bool(st("Status in our records: On Track")), st("Status in our records: On Track"))
check("a status with its reading passes", st("On track: 90 of 100 starters activated, reading of 13 November 2026") == [])
check("a status that says no reading is on file passes", st("Status in our records: On Track, with no dated reading on file") == [])
check("a question to the customer about what is at risk is not a status and passes", st("Which of these outcomes do you see as at risk?") == [], st("Which of these outcomes do you see as at risk?"))
check("a plan status in a heading is refused too", bool(probs({"type": "content", "heading": "The new-starter objective is on track against target", "bullets": ["x"], "evidence": []})))
check("a KPI tile with a due date and no 'target' reads like a result and is refused", bool(probs(kpi({"label": "Crew scheduling", "value": "100%", "note": "Due 31 August 2026"}))))
check("...and passes once it says target", probs(kpi({"label": "Crew scheduling: target", "value": "100%", "note": "Due 31 August 2026"})) == [])
for w in ("unavailable", "not yet available", "TBD", "n/a"):
    check(f"'{w}' on a customer slide is refused", bool(probs({"type": "content", "heading": "Your team set three outcomes", "bullets": [f"Owner: {w}"], "evidence": []})))
check("a plain fact with its own figure is not a bare status ('complete across all 12 sites')", st("Rollout is complete across all 12 sites") == [])
check("...nor 'ahead of the 2026 target by 4 points'", st("Activation is ahead of the 2026 target by 4 points") == [])
check("'as of Q3' alone is not a reading", bool(st("On track as of Q3")) and bool(st("On track as of 2026")))
check("a question to the customer is not a status", st("Is the onboarding outcome still on track?") == [])
tb = {"type": "table", "heading": "Each outcome has a state we can discuss", "table": {"columns": ["Outcome", "State"], "rows": [["Onboarding", "on track"]]}, "evidence": []}
check("a table row with a bare status is refused", bool(probs(tb)))
tb2 = copy.deepcopy(tb); tb2["table"]["rows"] = [["Onboarding", "on track, reading 90% on 13 November 2026"]]
check("a table row whose status carries its reading passes", probs(tb2) == [])
check("K13 is wired into problems() (the renderer refuses)", any("not available" in p for p in R.problems({**deck(na), "slides": [na]}, None)))
check("K13 is a named deck check that fails", dict((c, r) for c, r, _ in K.run(deck(na)))["K13"] == "fail")
check("the glossary and the deck-builder skill name K13", all("K13" in (ROOT / f".claude/skills/{n}/SKILL.md").read_text(encoding="utf-8") for n in ("glossary", "deck-builder")))

# ---- charts: a share never passes 100, the series is the measure, alt text
pct = {"type": "chart", "heading": "Activation stayed close to 97 percent", "chart": {"type": "line", "title": "Share of seats activated", "categories": ["Aug", "Sep", "Oct", "Nov"], "values": [96.6, 97.1, 97.2, 96.2], "unit": "%"}, "evidence": []}
big = copy.deepcopy(pct); big["chart"]["values"][0] = 120
check("a percentage chart with a value over 100 is refused", any("above 100" in p for p in R.problems(deck(big), None)))
out = tmp / "pct.pptx"; R.render(deck(pct), out, theme=R.load_theme()[0], notes=False, footer=FOOT)
sl = Presentation(out).slides[0]; gf = next(sh for sh in sl.shapes if sh.has_chart); c = gf.chart
check("the value axis of a percentage chart stops at 100, not 120", c.value_axis.maximum_scale == 100, c.value_axis.maximum_scale)
check("the series is named by the measure, never a bare '%'", c.plots[0].series[0].name == "Share of seats activated", c.plots[0].series[0].name)
check("the chart carries alt text with its values", "96.6%" in (gf._element.nvGraphicFramePr.cNvPr.get("descr") or ""))
check("data labels read as percentages", '%' in c.plots[0].data_labels.number_format)

# ---- measured layout: KPI values fit, every box holds its text, nothing below the floor
long_tiles = [{"label": "Seats activated", "value": "1,173 of 1,300", "note": "90.2%, as of 13 November 2026"}, {"label": "Active in the last 30 days", "value": "1024 of 1173", "note": "87.3% of activated seats"},
              {"label": "Activation earlier", "value": "90.1% and 90.2%", "note": "on 21 August 2026; 90.2% on 13 November 2026"}, {"label": "Tickets", "value": "12 of 14 closed", "note": "x"}]
content = {"type": "content", "heading": "Your team raised eight tickets this quarter", "bullets": ["A fairly long bullet that runs to many words so that it wraps onto a second and a third line when it is set at the projected size here"] * 4, "evidence": []}
agenda = {"type": "agenda", "heading": "What we will cover today", "items": ["Where we started", "What the numbers show", "What happens next"], "evidence": []}
title = {"type": "title", "heading": "Onboarding new starters and the new Vietnam entity: a written summary for Harbourline Facilities Services", "subtitle": "Covers the objective and what comes next", "evidence": []}
withchart = {**content, "chart": pct["chart"]}
table = {"type": "table", "heading": "Each outcome has a state we can discuss", "table": {"columns": ["Outcome", "Measure", "Target", "Due"], "rows": [["Self-serve onboarding", "Share of new users activated", "90%", "22 December 2026"]] * 5}, "evidence": []}
spec = deck(title, agenda, content, withchart, kpi(*long_tiles), table, pct)
for copyname, notes in (("customer", False), ("internal", True)):
    f = tmp / f"{copyname}.pptx"; R.render(spec, f, theme=R.load_theme()[0], notes=notes, footer=FOOT)
    prs = Presentation(f); over, small, para_fmt, wrapped_kpi = [], [], [], []
    for n, sl in enumerate(prs.slides, 1):
        for sh in sl.shapes:
            if not sh.has_text_frame or not sh.text_frame.text.strip(): continue
            w, h = Emu(sh.width).inches, Emu(sh.height).inches
            for p in sh.text_frame.paragraphs:
                for r in p.runs:
                    if r.font.size is None: para_fmt.append((n, r.text[:20])); continue
                    if r.font.size.pt < 12: small.append((n, r.font.size.pt, r.text[:20]))
                if p._p.pPr is not None and p._p.pPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}defRPr") is not None: para_fmt.append((n, "defRPr"))
            runs = [r for p in sh.text_frame.paragraphs for r in p.runs]
            if not runs or Emu(sh.top).inches < 0.4 and "INTERNAL" in sh.text_frame.text: continue
            pt = runs[0].font.size.pt; bold = bool(runs[0].font.bold)
            lines = sum(R.wrapped_lines(p.text, pt, w, bold) for p in sh.text_frame.paragraphs)
            need = lines * pt * 1.2 / 72 + 0.1 * len(sh.text_frame.paragraphs)
            if need > h + 0.3 and sh.shape_type != 14: over.append((n, round(need, 2), round(h, 2), sh.text_frame.text[:30]))
            if pt >= 28 and sh.text_frame.text in {t["value"] for t in long_tiles} and lines > 1: wrapped_kpi.append((n, sh.text_frame.text))
        for sh in sl.shapes:     # a KPI value stays on one line whatever the size it was shrunk to
            if sh.has_text_frame and sh.text_frame.text in {t["value"] for t in long_tiles}:
                pt = sh.text_frame.paragraphs[0].runs[0].font.size.pt
                if R.wrapped_lines(sh.text_frame.text, pt, Emu(sh.width).inches, True) != 1: wrapped_kpi.append((n, sh.text_frame.text, pt))
    check(f"{copyname} copy: no text box holds more than it can show (measured)", not over, over)
    check(f"{copyname} copy: no KPI value wraps onto its label", not wrapped_kpi, wrapped_kpi)
    check(f"{copyname} copy: every run is at least 12 pt (footer floor) and the renderer's own floors hold", not small, small)
    check(f"{copyname} copy: size, colour and font sit on each run, none on the paragraph (PowerPoint ignores a paragraph default)", not para_fmt, para_fmt[:5])
    sizes = {r.font.size.pt for sl in prs.slides for sh in sl.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs for r in p.runs if r.font.size}
    check(f"{copyname} copy: footer and captions are not below the floors", min(sizes) >= R.MIN_PT["footer"] and R.MIN_PT["caption"] >= 14 and R.MIN_PT["table"] >= 16)
    if copyname == "customer": cust = prs
    else: internal = prs
check("a long KPI value is shrunk below the start size but not below the floor", R.fit_kpi_pt("90.1% and 90.2%", 2.8) < R.KPI_VALUE_PT[0] and R.fit_kpi_pt("90.1% and 90.2%", 2.8) >= R.KPI_VALUE_PT[1] and R.fit_kpi_pt("8", 2.8) == R.KPI_VALUE_PT[0])
check("table text is 16 pt or more", all(r.font.size.pt >= 16 for sh in cust.slides[5].shapes if sh.has_table for row in sh.table.rows for cell in row.cells for r in cell.text_frame.paragraphs[0].runs))
xml = zipfile.ZipFile(tmp / "customer.pptx").read("ppt/slides/slide3.xml").decode()
check("slide XML has sz on runs (rPr) and no paragraph defRPr", "defRPr" not in xml and len(re.findall(r'<a:rPr[^>]* sz="', xml)) >= 4)

# ---- the title does not overlap its accent bar; titles grow downwards
for sl, name in ((cust.slides[0], "title slide"), (cust.slides[2], "content slide")):
    tt = sl.shapes.title; bars = [sh for sh in sl.shapes if sh.shape_type == 1 and Emu(sh.height).inches <= 0.1]
    check(f"{name}: the title is top-anchored", tt.text_frame.vertical_anchor == 1, tt.text_frame.vertical_anchor)
    check(f"{name}: the accent bar ends above the title", all(Emu(b.top + b.height).inches <= Emu(tt.top).inches + 0.001 for b in bars) if bars else True)
title_need = R.wrapped_lines(title["heading"], cust.slides[0].shapes.title.text_frame.paragraphs[0].runs[0].font.size.pt, Emu(cust.slides[0].shapes.title.width).inches) * 36 * 1.2 / 72
sub = next(sh for sh in cust.slides[0].shapes if sh.has_text_frame and sh.text_frame.text.startswith("Covers"))
check("the title slide's heading ends above its subtitle", Emu(cust.slides[0].shapes.title.top).inches + title_need <= Emu(sub.top).inches + 0.05, (title_need, Emu(sub.top).inches))

# ---- internal and customer copies are clearly distinct
banner = lambda prs: [R.INTERNAL_BANNER in " ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in prs.slides]
check("every slide of the internal copy carries the INTERNAL banner", all(banner(internal)) and len(banner(internal)) == len(spec["slides"]))
check("no slide of the customer copy carries it", not any(banner(cust)))
check("the banner says INTERNAL and not to send it", "INTERNAL" in R.INTERNAL_BANNER and "DO NOT SEND" in R.INTERNAL_BANNER)

# ---- the command line: file names, PDF title by customer name, helpful errors, deck_checks default facts
work = tmp / "repo"; (work / "scripts").mkdir(parents=True); (work / "config").mkdir()
for f in (ROOT / "scripts").glob("*.py"): shutil.copy(f, work / "scripts" / f.name)
for f in (ROOT / "config").glob("*.json"): shutil.copy(f, work / "config" / f.name)
day = "2026-11-14"; (work / f"decks/{day}").mkdir(parents=True); (work / f"drafts/{day}").mkdir(parents=True); (work / "data/accounts").mkdir(parents=True)
import common; csm = common.company()["csm"]["name"]
foot = f"Prepared by {csm} for Acme Foods"
sheet = {"account_name": "Acme Foods", "deck_names": {"csm_name": csm, "customer_name": "Acme Foods"}, "facts": [{"id": "F1", "kind": "fact", "text": "8 tickets in 90 days", "customer_safe": True}]}
(work / f"drafts/{day}/ACC-1.facts.json").write_text(json.dumps(sheet), encoding="utf-8")
sp = deck({"type": "content", "heading": "Your team raised 8 tickets in 90 days", "bullets": ["8 tickets in the last 90 days"], "evidence": ["F1"]}, {"type": "content", "heading": "A short session would settle it", "bullets": ["We suggest one session"], "evidence": []}, kind="engagement")
sp["footer"] = foot; sp["why_this_shape"] = "x"; sp["left_out"] = "y"
dj = work / f"decks/{day}/ACC-1-x.deck.json"; dj.write_text(json.dumps(sp), encoding="utf-8")
r = subprocess.run([sys.executable, "scripts/render_deck.py", str(dj), "--pdf"], cwd=work, capture_output=True, text=True)
files = sorted(p.name for p in (work / f"decks/{day}").iterdir())
check("the internal copy's file name carries the word INTERNAL and still ends .csm.pptx", "ACC-1-x-INTERNAL.csm.pptx" in files and "ACC-1-x.pptx" in files, (r.stdout + r.stderr, files))
t = Presentation(work / f"decks/{day}/ACC-1-x.pptx").core_properties.title
check("the customer copy is titled by the customer's name, not the account id", "Acme Foods" in t and "ACC-1" not in t, t)
check("the internal copy's title says INTERNAL", Presentation(work / f"decks/{day}/ACC-1-x-INTERNAL.csm.pptx").core_properties.title.startswith("INTERNAL"))
if shutil.which("soffice") and (work / f"decks/{day}/ACC-1-x.pdf").is_file():
    info = subprocess.run(["pdfinfo", str(work / f"decks/{day}/ACC-1-x.pdf")], capture_output=True, text=True).stdout
    check("the PDF's own Title is the customer's name, not an internal id", re.search(r"^Title:.*Acme Foods", info, re.M) is not None and "ACC-1" not in info.split("Title:")[1].splitlines()[0], info[:300])
else: print("SKIP  PDF title: LibreOffice or the PDF is not available here")
bad = subprocess.run([sys.executable, "scripts/render_deck.py", "decks/nope.deck.json"], cwd=work, capture_output=True, text=True)
check("a missing deck file is a STOP line, not a traceback", "Traceback" not in bad.stderr and "STOP" in bad.stderr, bad.stderr)
(work / "decks/bad.deck.json").write_text("{nope", encoding="utf-8")
bad = subprocess.run([sys.executable, "scripts/render_deck.py", "decks/bad.deck.json"], cwd=work, capture_output=True, text=True)
check("invalid JSON says so, with no traceback", "Traceback" not in bad.stderr and "not valid JSON" in bad.stderr, bad.stderr)
hp = subprocess.run([sys.executable, "scripts/render_deck.py", "--help"], cwd=work, capture_output=True, text=True)
check("--help prints usage, no traceback", "usage" in (hp.stdout + hp.stderr).lower() and "Traceback" not in hp.stderr, hp.stderr)
dc = subprocess.run([sys.executable, "scripts/deck_checks.py", str(dj)], cwd=work, capture_output=True, text=True)
check("deck_checks defaults --facts to the account's fact sheet for that day (K3 and K10 are checked)", "no fact sheet" not in dc.stdout and re.search(r"^(OK|FAIL|WARN)\s+K3 ", dc.stdout, re.M) and not re.search(r"^WARN\s+K3 .*not checked", dc.stdout, re.M), dc.stdout + dc.stderr)
(work / f"drafts/{day}/ACC-1.facts.json").rename(work / f"drafts/{day}/moved.json")
dc = subprocess.run([sys.executable, "scripts/deck_checks.py", str(dj)], cwd=work, capture_output=True, text=True)
check("without a fact sheet deck_checks says so instead of guessing", "no fact sheet" in dc.stdout, dc.stdout)

# ---- WI-34b: body fills the band, customer-named copies, refusals quote the text, heading cap, contact line, per-kind look, own template
cust_sl = {sh.text_frame.text[:12]: sh for sl in cust.slides for sh in sl.shapes if sh.has_text_frame}
bodies = [sh for sl in (cust.slides[1], cust.slides[2]) for sh in sl.shapes if sh.has_text_frame and sh.text_frame.text.startswith(("•", "A fairly"))]
check("body bullets are anchored mid-height in the band between title and footer", bodies and all(sh.text_frame.vertical_anchor == 3 and abs(Emu(sh.top).inches - R.BODY_TOP) < 0.01 and abs(Emu(sh.height).inches - R.BODY_H) < 0.01 for sh in bodies), [(sh.text_frame.vertical_anchor, Emu(sh.top).inches) for sh in bodies])
two = {"type": "content", "heading": "Two things matter this quarter", "bullets": ["First short point", "Second short point"], "evidence": []}
R.render(deck(two), tmp / "two.pptx", theme=R.load_theme()[0], notes=False, footer=FOOT)
tb2 = next(sh for sh in Presentation(tmp / "two.pptx").slides[0].shapes if sh.has_text_frame and sh.text_frame.text.startswith("•"))
check("two short bullets are set at 28 pt or more, not 24", tb2.text_frame.paragraphs[0].runs[0].font.size.pt >= 28, tb2.text_frame.paragraphs[0].runs[0].font.size.pt)
tbl_sl = cust.slides[5]; tshape = next(sh for sh in tbl_sl.shapes if sh.has_table)
check("a table is centred in the band and its type is larger when it has few cells", R.BODY_TOP <= Emu(tshape.top).inches and Emu(tshape.top + tshape.height).inches <= R.BODY_TOP + R.BODY_H + 0.01 and all(r.font.size.pt >= 16 for row in tshape.table.rows for c in row.cells for r in c.text_frame.paragraphs[0].runs))
fewrows = {"type": "table", "heading": "Each outcome has a state we can discuss", "table": {"columns": ["Outcome", "Target"], "rows": [["Onboarding", "90%"], ["Scheduling", "100%"]]}, "evidence": []}
R.render(deck(fewrows), tmp / "few.pptx", theme=R.load_theme()[0], notes=False, footer=FOOT)
ts = next(sh for sh in Presentation(tmp / "few.pptx").slides[0].shapes if sh.has_table)
check("a small table is set at 20 pt", ts.table.cell(1, 0).text_frame.paragraphs[0].runs[0].font.size.pt == 20)
kp = next(sl for sl in cust.slides if any(sh.has_text_frame and sh.text_frame.text == "Seats activated" for sh in sl.shapes)); lab = next(sh for sh in kp.shapes if sh.has_text_frame and sh.text_frame.text == "Seats activated")
check("KPI tiles sit in the middle of the band, not under the title", Emu(lab.top).inches > R.BODY_TOP + 1.2, Emu(lab.top).inches)
# file names for the customer
files = sorted(str(p.relative_to(work / f"decks/{day}")) for p in (work / f"decks/{day}").rglob("*") if p.is_file())
cf = [f for f in files if f.startswith("for-customer/") and f.endswith((".pptx", ".pdf"))]
check("a customer-named copy is written under for-customer/ and carries the company name, not the account id", cf and all("Acme Foods" in f and "ACC-1" not in f for f in cf) and any(f.endswith(".pptx") for f in cf), files)
check("the customer-named copy of the pdf is written too", any(f.endswith(".pdf") for f in cf) or not (work / f"decks/{day}/ACC-1-x.pdf").is_file(), files)
check("no CSM copy is ever copied into for-customer/", not [f for f in cf if "INTERNAL" in f or f.endswith(".csm.pptx")], cf)
check("the working files keep their id-first names and the .csm.pptx suffix", "ACC-1-x.pptx" in files and "ACC-1-x-INTERNAL.csm.pptx" in files, files)
cpy = [work / f"decks/{day}" / f for f in cf if f.endswith(".pptx")][0]
check("the customer-named copy is the customer copy: the same slides, no INTERNAL banner, no notes", [s.shapes.title.text_frame.text for s in Presentation(cpy).slides] == [s.shapes.title.text_frame.text for s in Presentation(work / f"decks/{day}/ACC-1-x.pptx").slides] and "INTERNAL" not in " ".join(sh.text_frame.text for sl in Presentation(cpy).slides for sh in sl.shapes if sh.has_text_frame))
check("the readers that find a deck by id (today, deliver, plain) do not count the for-customer copy",
      len([x for x in (work / f"decks/{day}").glob("*.pptx") if not x.name.endswith(".csm.pptx")]) == 1 and len(list((work / f"decks/{day}").glob("ACC-1-*.pptx"))) == 2)
check("customer_file_stem never contains the account id and strips odd characters", R.customer_file_stem("Acme / Foods: Ltd", "ACC-1-review", "ACC-1") == "Acme Foods Ltd - review", R.customer_file_stem("Acme / Foods: Ltd", "ACC-1-review", "ACC-1"))
# review fixes: wrapped tables fit, stale PDF, odd names, same-name collision
wide = {"type": "table", "heading": "Each outcome has a state we can discuss", "table": {"columns": ["Outcome", "Measure", "Target", "Owner"], "rows": [["Self-serve onboarding for every new starter in the regional offices", "Share of new field users activated in their first week of use", "90%", "Regional operations lead for the northern group"]] * 3}, "evidence": []}
R.render(deck(wide), tmp / "wide.pptx", theme=R.load_theme()[0], notes=False, footer=FOOT)
tw = next(sh for sh in Presentation(tmp / "wide.pptx").slides[0].shapes if sh.has_table)
cw_t = Emu(tw.width).inches / len(tw.table.columns)
short = [(i, round(Emu(r.height).inches, 2)) for i, r in enumerate(tw.table.rows) if Emu(r.height).inches + 0.01 < max(R.wrapped_lines(c.text_frame.text, c.text_frame.paragraphs[0].runs[0].font.size.pt, cw_t - 0.2, i == 0) * c.text_frame.paragraphs[0].runs[0].font.size.pt * 1.2 / 72 for c in r.cells)]
check("every table row is as tall as its wrapped text needs (measured), so the table cannot run into the footer", not short, short)
check("a table of wrapped cells is shrunk and its rows grown so it ends inside the band above the footer (measured)", Emu(tw.top).inches >= R.BODY_TOP - 0.01 and sum(Emu(r.height).inches for r in tw.table.rows) <= R.BODY_H + 0.01 and Emu(tw.top).inches + sum(Emu(r.height).inches for r in tw.table.rows) <= 6.85, [Emu(r.height).inches for r in tw.table.rows])
ds = tmp / "dd" / "decks"; ds.mkdir(parents=True); pp = ds / "ACC-1-x.pptx"; shutil.copy(tmp / "customer.pptx", pp); stale = ds / "ACC-1-x.pdf"; stale.write_bytes(b"%PDF old")
R.write_customer_copies(pp, "Acme Foods", "ACC-1", pdf=stale); R.write_customer_copies(pp, "Acme Foods", "ACC-1", pdf=None)
check("a PDF that was not made this run is not copied, and an older copy is removed", not list((ds / "for-customer").glob("*.pdf")) and list((ds / "for-customer").glob("*.pptx")), list((ds / "for-customer").iterdir()))
st = R.customer_file_stem("Zażółć Gęślą & Co. 日本語/株式会社: Ltd?", "ACC-1-review", "ACC-1")
check("an accented or non-Latin name keeps its letters and loses / : ?", "Zażółć" in st and "日本語" in st and not re.search(r"[/\\:*?<>|]", st), st)
long_st = R.customer_file_stem("N" * 300, "ACC-1-" + "s" * 300, "ACC-1")
check("a 300-character name gives a file name well under the 255-byte limit", len((long_st + ".pptx").encode()) <= 255 and len(long_st) <= 125, len(long_st))
pp2 = ds / "ACC-2-x.pptx"; shutil.copy(pp, pp2); R.write_customer_copies(pp2, "Acme Foods", "ACC-2", pdf=None); fc = sorted(p.name for p in (ds / "for-customer").glob("*.pptx"))
check("a second account with the same customer name and deck never overwrites the first account's copy", len(fc) == 2 and any("(2)" in f for f in fc) and "Acme Foods - x.pptx" in fc, fc)
own = json.loads((ds / "for-customer/owners.json").read_text(encoding="utf-8"))
check("for-customer/owners.json records which account each file was made for, and re-running the same account reuses its name", own.get("Acme Foods - x") == "ACC-1" and own.get("Acme Foods - x (2)") == "ACC-2" and (R.write_customer_copies(pp2, "Acme Foods", "ACC-2", pdf=None)[0].name == "Acme Foods - x (2).pptx"), own)
# refusals quote the words and give the remedy
sheet2 = {"facts": [{"id": "F1", "kind": "fact", "text": "8 tickets in 90 days", "customer_safe": True}, {"id": "F2", "kind": "fact", "text": "20 seats idle", "customer_safe": False}]}
bs = {"type": "content", "heading": "A slide that quotes twenty-five seats in its bullet", "bullets": ["We saw 25 seats active this week in your team"], "evidence": ["F1"]}
msg = [m for m in R.number_problems(deck(bs), sheet2) if "numbers" in m]
check("a number refusal quotes the text the number is in and says what to do", msg and "We saw 25 seats active this week" in msg[0] and "add the fact id" in msg[0] and "remove the figure" in msg[0], msg)
uns = {"type": "content", "heading": "Twenty seats sit idle this month", "bullets": ["20 seats idle"], "evidence": ["F2"]}
msg = [m for m in R.number_problems(deck(uns), sheet2) if "customer-safe" in m]
check("a not-customer-safe refusal names the slide's words and the remedy", msg and "Twenty seats sit idle" in msg[0] and "appendix" in msg[0], msg)
long_h = {"type": "content", "heading": "word " * 30, "bullets": ["x"], "evidence": []}
msg = [m for m in R.problems(deck(long_h), None) if "characters" in m]
check("a heading over 100 characters is refused with its first 60 characters quoted", msg and "at most 100" in msg[0] and "'word word" in msg[0], msg)
check("a heading of 92 characters (the longest published sample) still passes", not [m for m in R.problems(deck({**long_h, "heading": ("abcdefgh " * 12)[:92]}), None) if "characters" in m])
# leave-behind closing slide names who to reply to
lbs = deck({"type": "title", "heading": "Where things stand for Acme Foods", "subtitle": "Readings", "evidence": []}, {"type": "content", "heading": "What happens next with your team", "bullets": ["Reply to the cover email"], "evidence": []}, kind="leave_behind")
sh_names = {"deck_names": {"csm_name": "Sam Rivera", "customer_name": "Acme Foods"}, "facts": []}
f_, w_ = K.leave_behind_read_alone(lbs, None, sh_names)
check("K12 warns when a leave-behind's closing slide names no one to reply to", any("names no one to reply to" in w for w in w_), w_)
lbs["slides"][1]["bullets"].append("Questions go to Sam Rivera, who prepared it for you")
f_, w_ = K.leave_behind_read_alone(lbs, None, sh_names)
check("K12 is satisfied by a closing line that names the CSM", not any("names no one" in w for w in w_), w_)
# each kind has its own look
def bar_of(kind):
    f = tmp / f"k-{kind}.pptx"; R.render(deck(content, kind=kind), f, theme=R.load_theme()[0], notes=False, footer=FOOT)
    return [(round(Emu(sh.left).inches, 2), round(Emu(sh.width).inches, 2), round(Emu(sh.height).inches, 2)) for sh in Presentation(f).slides[0].shapes if sh.shape_type == 1]
check("review, meeting and leave-behind decks look different at a glance (short rule, thin side bar, top band)", len({tuple(bar_of(k)) for k in ("review", "meeting", "leave_behind")}) == 3, [bar_of(k) for k in ("review", "meeting", "leave_behind")])
# own PowerPoint template (W-22)
rd = lambda p: (ROOT / p).read_text(encoding="utf-8")
import brand_setup as B
broot = tmp / "brandrepo"; (broot / "config").mkdir(parents=True); (broot / "config/deck_theme.json").write_text(json.dumps({"brand_source": "default", "template": None}), encoding="utf-8"); shutil.copy(ROOT / "config/permissions.json", broot / "config/permissions.json")
Presentation().save(tmp / "tpl.pptx")
import io, contextlib
def bs_run(*a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try: rc = B.main(list(a), root=broot)
        except SystemExit as e: rc = e.code
    return rc, buf.getvalue()
rc, out = bs_run("--pptx-template", str(tmp / "tpl.pptx")); th_ = json.loads((broot / "config/deck_theme.json").read_text(encoding="utf-8"))
check("brand_setup --pptx-template copies the file under config/brand/ and records it as the theme's template", th_.get("template") == "config/brand/tpl.pptx" and (broot / "config/brand/tpl.pptx").is_file() and "live PowerPoint" in out, out)
rc, out = bs_run("--pptx-template", str(tmp / "nope.pptx")); check("a missing or non-pptx template is refused with what to do", rc not in (0, None) and "STOP" in str(rc), (rc, out))
rc, out = bs_run("--pptx-template", "none"); check("--pptx-template none clears it", json.loads((broot / "config/deck_theme.json").read_text(encoding="utf-8")).get("template") is None)
check("the deck skill names the template option and says it needs live PowerPoint", "--pptx-template" in rd(".claude/skills/deck-builder/SKILL.md") and "PowerPoint" in rd(".claude/skills/deck-builder/SKILL.md"))
check("the leave-behind skill asks for a caption, a chart and a contact line (UI-077)", "Standing alone as a PDF" in rd(".claude/skills/leave-behind/SKILL.md") and "contact line" in rd(".claude/skills/leave-behind/SKILL.md"))

# ---- skills and commands: the drafter hands the verifier to the orchestrator; a thin QBR is built, not refused
rd = lambda p: (ROOT / p).read_text(encoding="utf-8")
check("the leave-behind skill and the drafter say 'needs verifier' and never claim a verdict", "needs verifier" in rd(".claude/skills/leave-behind/SKILL.md") and "needs verifier" in rd(".claude/agents/engagement-drafter.md"))
check("the drafter prompt names the INTERNAL copy and asks for 'needs verifier' for every deck path, not only leave-behinds", "<slug>-INTERNAL.csm.pptx" in rd(".claude/agents/engagement-drafter.md") and "for every deck\n    path you write" in rd(".claude/agents/engagement-drafter.md") and "<slug>.csm.pptx" not in rd(".claude/agents/engagement-drafter.md"))
check("the leave-behind command runs the verifier itself when the drafter says it needs one", "needs verifier" in rd(".claude/commands/leave-behind.md") and "evidence-verifier" in rd(".claude/commands/leave-behind.md"))
check("the review skill builds a minimum eight-slide deck with open-question slides for a healthy account (W-12)", "open-question" in rd(".claude/skills/qbr-builder/SKILL.md") and "is not a reason to refuse" in rd(".claude/skills/qbr-builder/SKILL.md"))
check("every published sample deck passes K13", all(not R.customer_slide_problems(json.loads(p.read_text(encoding="utf-8"))) for r in ("docs/samples", "showcase") for p in (ROOT / r).rglob("*.deck.json")))
shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{fails} failure(s)" if fails else "\nall passed"); sys.exit(1 if fails else 0)

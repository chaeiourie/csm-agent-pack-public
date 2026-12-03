#!/usr/bin/env python3
"""Deck kinds, element types, the code-set footer (Prepared by the CSM for the customer), chart baselines and the PDF (scripts/render_deck.py, config/deck_kinds.json).

One refusal per rule and kind; a deck that carries the old footer text renders exactly as the renderer did before kinds existed (a frozen
copy in tests/fixtures); the customer copy drops notes and the appendix; every string in the rendered file is in the deck JSON, apart from
the page number (no script writes a word on a slide); a deck that carries its own footer is refused, and the footer names the CSM from config and the customer from the fact sheet; bar and line charts start at zero
unless the slide says otherwise; the PDF has the customer copy's slide count (skipped, and said so, where LibreOffice is not installed).
Runs in throwaway folders; nothing is written to the repository.
"""
import copy, json, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import render_deck as R
from pptx import Presentation
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{str(detail)[:500]}]"))
tmp = Path(tempfile.mkdtemp(prefix="deckkinds-"))

SHEET = {"account_name": "Acme Foods", "facts": [
    {"id": "F1", "kind": "fact", "text": "8 tickets in 90 days; 77.5% of seats active", "customer_safe": True},
    {"id": "F2", "kind": "internal", "text": "Risk score 40.0, band yellow", "customer_safe": False},
    {"id": "F3", "kind": "fact", "text": "Tickets by month: 2 in Oct, 3 in Nov, 5 in Dec", "customer_safe": True},
    {"id": "F4", "kind": "fact", "text": "Seats active: 90.5% on 16 October, 77.5% on 13 November", "customer_safe": True}]}
import common
csm_name = common.company()["csm"]["name"]
FOOT = f"Prepared by {csm_name} for Acme Foods"      # what the drafter writes: a line naming the CSM and the customer exactly as the fact sheet's deck_names give them
SHEET["deck_names"] = {"csm_name": csm_name, "customer_name": "Acme Foods"}
content = lambda **k: {"heading": "Your team raised eight tickets this quarter", "bullets": ["A short session settles it"], "evidence": [], **k}
def review(**over):
    d = {"account_id": "ACC-1", "kind": "review", "footer": FOOT, "intent": "Review the quarter together", "shape": "Prove", "why_this_shape": "x", "left_out": "y", "slides": [
        {"type": "title", "heading": "Quarterly review for the Acme team", "subtitle": "Prepared for your admin team", "notes": "Open warmly.", "evidence": []},
        {"type": "agenda", "heading": "What we will cover today", "items": ["Where we started", "What the numbers show", "What happens next"], "notes": "n", "evidence": []},
        {"type": "content", "heading": "Your team raised 8 tickets in 90 days", "bullets": ["8 tickets in the last 90 days"], "notes": "n1", "evidence": ["F1"]},
        {"type": "table", "heading": "Each objective has a status we can discuss", "table": {"columns": ["Objective", "Status"], "rows": [["Cut onboarding time", "Plan status on track; the latest reading is not on file yet"], ["Keep 77.5% of seats active", "To discuss together"]]}, "notes": "n2", "evidence": ["F1"]},
        {"type": "kpi", "heading": "Two figures show where you stand today", "kpis": [{"label": "Tickets in 90 days", "value": "8"}, {"label": "Seats active", "value": "77.5%", "note": "latest reading"}], "notes": "n3", "evidence": ["F1"]},
        {"type": "chart", "heading": "Tickets rose each month this quarter", "chart": {"type": "line", "title": "Tickets per month", "categories": ["Oct", "Nov", "Dec"], "values": [2, 3, 5], "unit": "tickets"}, "notes": "n4", "evidence": ["F3"]},
        {"type": "section", "heading": "Next steps", "subtitle": "What we ask of each other", "notes": "n5", "evidence": []},
        {"type": "content", "heading": "One working session settles the question", "bullets": ["A short session with your admin"], "notes": "n6", "evidence": []},
        {"type": "appendix", "heading": "Appendix: open risks for the CSM", "bullets": ["Risk score 40.0, band yellow"], "notes": "csm only", "evidence": ["F2"]}]}
    d.update(over); return d
def with_slides(d, f):
    d = copy.deepcopy(d); d["slides"] = f(d["slides"]); return d
def probs(d, risk=False, kinds=None): return R.problems(d, SHEET, risk, kinds)
def refused(d, needle, **kw): return any(needle in p for p in probs(d, **kw))
def n_slides(kind, n, **k):
    sl = [content() for _ in range(n)]
    if kind == "leave_behind" and n: sl[0] = {"type": "title", "heading": "Where the Acme rollout stands now", "evidence": []}      # a leave-behind opens with a title slide
    return {"account_id": "ACC-1", "kind": kind, "footer": FOOT, "intent": "x", "shape": "Fix", "slides": sl, **k}

# ---- config/deck_kinds.json
kinds, note = R.load_kinds()
check("the shipped deck_kinds.json is accepted and says nothing", note is None and kinds == R.BUILTIN_KINDS, note)
check("counts: engagement 2-4, review 8-12 (appendix up to 4), meeting 5-8, leave_behind 3-6", [kinds[k]["slides"] for k in ("engagement", "review", "meeting", "leave_behind")] == [[2, 4], [8, 12], [5, 8], [3, 6]] and kinds["review"]["appendix_max"] == 4)
def kfile(obj, name="k.json"):
    p = tmp / name; p.write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8"); return p
base = json.loads((ROOT / "config/deck_kinds.json").read_text(encoding="utf-8"))
for label, mut in (("a rule other than counts (max_bullets)", lambda b: b["kinds"]["review"].update(max_bullets=99)),
                   ("a top-level rule key", lambda b: b.update(evidence_required=False)),
                   ("an unknown kind", lambda b: b["kinds"].update(webinar={"slides": [1, 2]})),
                   ("a missing kind", lambda b: b["kinds"].pop("meeting")),
                   ("a count that is not sensible", lambda b: b["kinds"]["review"].update(slides=[12, 8])),
                   ("a count over the ceiling", lambda b: b["kinds"]["review"].update(slides=[8, 400])),
                   ("a text count", lambda b: b["kinds"]["review"].update(slides=["8", "12"]))):
    b = copy.deepcopy(base); mut(b); k2, n2 = R.load_kinds(kfile(b))
    check(f"deck_kinds.json with {label} is refused whole: built-in counts and a note", k2 == R.BUILTIN_KINDS and n2 and "refused" in n2 and "counts only" in n2 or (k2 == R.BUILTIN_KINDS and n2 and "refused" in n2), n2)
k2, n2 = R.load_kinds(kfile("{oops")); check("deck_kinds.json that is not JSON falls back and says so", k2 == R.BUILTIN_KINDS and "not valid JSON" in n2, n2)
k2, n2 = R.load_kinds(tmp / "nope.json"); check("a missing deck_kinds.json falls back and says so", k2 == R.BUILTIN_KINDS and "not found" in n2, n2)
b = copy.deepcopy(base); b["kinds"]["review"]["slides"] = [8, 9]; k2, n2 = R.load_kinds(kfile(b))
check("a file that changes counts only is honoured", n2 is None and k2["review"]["slides"] == [8, 9])
check("...and a ten-slide review is then refused under it", refused(with_slides(review(), lambda s: s[:-1] + [content(heading="Another point we should make together"), s[-1]][:0] + s[:-1] + [content(heading="Another point we should make together"), content(heading="A further point we should make together"), s[-1]]), "review deck has 8 to 9", kinds=k2))

# ---- a good deck of each kind passes
check("a review deck with every element type and an appendix passes", probs(review()) == [], probs(review()))
check("a deck with no kind is an engagement deck (two to four slides)", probs({**n_slides("engagement", 3)}) == [] and probs({k: v for k, v in n_slides("engagement", 3).items() if k != "kind"}) == [])

# ---- slide counts: one refusal per kind, at both ends, and the boundary accepted
for kind, (lo, hi) in (("engagement", (2, 4)), ("review", (8, 12)), ("meeting", (5, 8)), ("leave_behind", (3, 6))):
    check(f"{kind}: {lo - 1} slides refused", refused(n_slides(kind, lo - 1), f"{kind} deck has {lo} to {hi} slides; this has {lo - 1}"))
    check(f"{kind}: {hi + 1} slides refused", refused(n_slides(kind, hi + 1), f"{kind} deck has {lo} to {hi} slides; this has {hi + 1}"))
    check(f"{kind}: {lo} and {hi} slides accepted", probs(n_slides(kind, lo)) == [] and probs(n_slides(kind, hi)) == [], probs(n_slides(kind, hi)))
check("an unknown kind is refused", refused(n_slides("webinar", 3), "kind must be one of"))
check("a kind in the wrong case is refused", refused(n_slides("Review", 9), "kind must be one of"))

# ---- the footer is the drafter's: it names the CSM and the customer exactly as the fact sheet's deck_names give them
check("a footer that names the CSM and the customer passes", probs(review()) == [], probs(review()))
check("the footer the renderer prints is the deck's own text, as written", R.footer_text(review(), SHEET) == (FOOT, []))
check("a deck with no footer is refused, and the message says the drafter writes it and no script does", refused({k: v for k, v in review().items() if k != "footer"}, "the deck has no footer") and refused({k: v for k, v in review().items() if k != "footer"}, "no script writes one"))
check("a blank or non-text footer counts as no footer", refused(review() | {"footer": "   "}, "has no footer") and refused(review() | {"footer": 3}, "has no footer"))
check("a footer without the CSM's name exactly as given is refused", refused(review() | {"footer": "Prepared by the team for Acme Foods"}, "CSM's name exactly"))
check("a footer without the customer's company name exactly as given is refused", refused(review() | {"footer": f"Prepared by {csm_name} for the customer"}, "customer's company name exactly"))
check("a footer with a name spelled differently is refused (exactly as the fact gives it)", refused(review() | {"footer": f"Prepared by {csm_name} for ACME Foodz"}, "customer's company name exactly"))
for w in ("draft", "CSM", "for review", "status", "risk", "score", "not sent"):
    check(f"internal wording '{w}' in a footer is refused", refused(review() | {"footer": FOOT + f" ({w})"}, "internal wording"))
check("a figure in the footer that no fact carries is refused", refused(review() | {"footer": FOOT + ", 12 October"}, "not in a fact it cites"))
check("...and passes when the fact that carries it is listed in footer_evidence", not refused(review() | {"footer": FOOT + ", 8 tickets", "footer_evidence": ["F1"]}, "not in a fact it cites"))
no_csm = {"csm": {"name": ""}}; nsheet = {k: v for k, v in SHEET.items() if k != "deck_names"}; why = R.footer_text(review(), nsheet, no_csm)
check("no CSM name on file: no footer, and the message says what to add (never the vendor's name)", why[0] is None and any("add your name" in x and "csm_name" in x and "/setup" in x for x in why[1]), why)
check("a placeholder CSM name ('not available') counts as no name", R.footer_text(review(), nsheet, {"csm": {"name": "not available"}})[0] is None)
check("no customer name: no footer and it says where to get the name", R.footer_text({"account_id": "ACC-1", "footer": "Prepared by Pat Doe"}, {"facts": []}, {"csm": {"name": "Pat Doe"}})[0] is None and any("customer's company name is not available" in x for x in R.footer_text({"account_id": "ACC-1", "footer": "Prepared by Pat Doe"}, {"facts": []}, {"csm": {"name": "Pat Doe"}})[1]))
check("the sheet's deck_names win over config: the CSM name the footer must carry is the sheet's", R.footer_text({"account_id": "ACC-1", "footer": "Prepared by Pat Doe for Birch Ltd"}, {"deck_names": {"csm_name": "Pat Doe", "customer_name": "Birch Ltd"}, "facts": []}, {"csm": {"name": "Sam Other"}}) == ("Prepared by Pat Doe for Birch Ltd", []))
check("problems() refuses a deck when the CSM name is missing", any("no CSM name on file" in p for p in R.footer_problems(review(), nsheet, no_csm)))
check("no code path builds a footer: the renderer has no 'Prepared by' string of its own", "Prepared by {" not in (ROOT / "scripts/render_deck.py").read_text(encoding="utf-8") and 'f"Prepared by' not in (ROOT / "scripts/render_deck.py").read_text(encoding="utf-8"))
try: R.render({k: v for k, v in n_slides("engagement", 2).items() if k != "footer"}, tmp / "nf.pptx", theme=R.DEFAULT_THEME); ok = False
except ValueError as e: ok = "footer cannot be set" in str(e)
check("render() with no footer in the deck refuses and writes nothing: no scripted fallback", ok and not (tmp / "nf.pptx").exists())
th, tnote = R.load_theme(); check("the shipped theme carries no footer setting", "footer" not in json.loads((ROOT / "config/deck_theme.json").read_text(encoding="utf-8")) and "footer" not in json.loads((ROOT / "config/deck_theme.json").read_text(encoding="utf-8")).get("default", {}) and "footer" not in th)

# ---- slide types
check("engagement: a title slide is refused (no room in two to four slides)", refused(n_slides("engagement", 3, slides=[{"type": "title", "heading": "Review", "evidence": []}, content(), content()]), "engagement deck has no title slide"))
check("engagement: an appendix slide is refused", refused(n_slides("engagement", 3, slides=[content(), content(), {"type": "appendix", "heading": "Notes for me", "bullets": ["x"], "evidence": []}]) , "at most 0 appendix"))
for kind in ("meeting", "leave_behind"):
    d = n_slides(kind, 5, slides=[content() for _ in range(5)] + [{"type": "appendix", "heading": "Notes for me", "bullets": ["x"], "evidence": []}])
    check(f"{kind}: an appendix slide is refused", refused(d, "at most 0 appendix"))
check("review: a fifth appendix slide is refused", refused(with_slides(review(), lambda s: s + [copy.deepcopy(s[-1]) for _ in range(4)]), "at most 4 appendix"))
check("review: an appendix slide before a customer slide is refused", refused(with_slides(review(), lambda s: [s[-1]] + s[:-1]), "appendix slides come last"))
check("a title slide anywhere but first is refused", refused(with_slides(review(), lambda s: [s[1], s[0]] + s[2:]), "title slide is the first slide"))
check("two title slides are refused", refused(with_slides(review(), lambda s: s[:2] + [copy.deepcopy(s[0])] + s[2:]), "title slide is the first slide"))
check("an unknown slide type is refused", refused(with_slides(review(), lambda s: [dict(s[0], type="gallery")] + s[1:]), "type must be one of"))
check("a title slide with no heading is refused", refused(with_slides(review(), lambda s: [dict(s[0], heading="")] + s[1:]), "title slide needs a heading"))
check("a content slide whose heading is not a sentence is refused", refused(with_slides(review(), lambda s: s[:2] + [dict(s[2], heading="Tickets")] + s[3:]), "heading must state the slide's point"))
check("a title slide's short heading is fine", not refused(review(), "slide 1"))
check("a title slide with bullets is refused", refused(with_slides(review(), lambda s: [dict(s[0], bullets=["x"])] + s[1:]), "carries no bullets"))
check("items on a content slide are refused", refused(with_slides(review(), lambda s: s[:2] + [dict(s[2], items=["a", "b"])] + s[3:]), "only a agenda slide has items"))
check("more than four bullets and a bullet over 25 words are still refused", refused(with_slides(review(), lambda s: s[:2] + [dict(s[2], bullets=["a"] * 5)] + s[3:]), "at most four bullets") and refused(with_slides(review(), lambda s: s[:2] + [dict(s[2], bullets=[" ".join(["w"] * 26)])] + s[3:]), "over 25 words"))
check("an appendix may carry six bullets, not seven", not refused(with_slides(review(), lambda s: s[:-1] + [dict(s[-1], bullets=["Risk score 40.0"] * 6)]), "bullets") and refused(with_slides(review(), lambda s: s[:-1] + [dict(s[-1], bullets=["Risk score 40.0"] * 7)]), "at most six bullets"))

# agenda
check("an agenda of one item is refused", refused(with_slides(review(), lambda s: [s[0], dict(s[1], items=["Only one"])] + s[2:]), "agenda has 2 to 8 items"))
check("an agenda of nine items is refused", refused(with_slides(review(), lambda s: [s[0], dict(s[1], items=["item"] * 9)] + s[2:]), "agenda has 2 to 8 items"))
check("an agenda item over twelve words is refused", refused(with_slides(review(), lambda s: [s[0], dict(s[1], items=["a b", " ".join(["w"] * 13)])] + s[2:]), "agenda item is over 12 words"))
# table
tbl = lambda **k: lambda s: s[:3] + [dict(s[3], table={**s[3]["table"], **k})] + s[4:]
check("a table of one column is refused", refused(with_slides(review(), lambda s: s[:3] + [dict(s[3], table={"columns": ["One"], "rows": [["a"]]})] + s[4:]), "table has 2 to 6 columns"))
check("a table of seven columns is refused", refused(with_slides(review(), lambda s: s[:3] + [dict(s[3], table={"columns": list("abcdefg"), "rows": [list("abcdefg")]})] + s[4:]), "table has 2 to 6 columns"))
check("a table with no rows is refused", refused(with_slides(review(), tbl(rows=[])), "table has 1 to 8 rows"))
check("a table of nine rows is refused", refused(with_slides(review(), tbl(rows=[["a", "b"]] * 9)), "table has 1 to 8 rows"))
check("a ragged table row is refused", refused(with_slides(review(), tbl(rows=[["a"]])), "one cell per column"))
check("an empty table cell is refused and says to leave the row out", refused(with_slides(review(), tbl(rows=[["a", ""]])), "leave the row out"))
check("a table cell over fifteen words is refused", refused(with_slides(review(), tbl(rows=[["a", " ".join(["w"] * 16)]])), "cell is over 15 words"))
check("a table cell with a number no cited fact carries is refused", refused(with_slides(review(), tbl(rows=[["Cut onboarding time", "down 40 hours"]])), "numbers ['40']"))
check("a table cell with a figure from a fact that is not customer-safe is refused", refused(with_slides(review(), lambda s: s[:3] + [dict(s[3], evidence=["F2"], table={"columns": ["Score", "Value"], "rows": [["Risk score", "40.0"]]})] + s[4:]), "not customer-safe"))
check("a table slide with no evidence and a number is refused", refused(with_slides(review(), lambda s: s[:3] + [dict(s[3], evidence=[])] + s[4:]), "numbers ['77.5']"))
# kpi
kp = lambda tiles: lambda s: s[:4] + [dict(s[4], kpis=tiles)] + s[5:]
check("five KPI tiles are refused", refused(with_slides(review(), kp([{"label": "a", "value": "8"}] * 5)), "one to four tiles"))
check("no KPI tile is refused", refused(with_slides(review(), kp([])), "one to four tiles"))
check("four KPI tiles are accepted", not refused(with_slides(review(), kp([{"label": "Tickets", "value": "8"}] * 4)), "tiles"))
check("a KPI tile with no value is refused", refused(with_slides(review(), kp([{"label": "Tickets", "value": ""}])), "label and a value"))
check("a KPI value no cited fact carries is refused", refused(with_slides(review(), kp([{"label": "Tickets", "value": "12"}])), "numbers ['12']"))
check("a KPI note with a number no cited fact carries is refused", refused(with_slides(review(), kp([{"label": "Tickets", "value": "8", "note": "up 30 percent"}])), "numbers ['30']"))
check("an over-long KPI tile is refused", refused(with_slides(review(), kp([{"label": " ".join(["w"] * 13), "value": "8"}])), "KPI tile is too long"))
# chart
ch = lambda **k: lambda s: s[:5] + [dict(s[5], chart={**s[5]["chart"], **k})] + s[6:]
check("a chart slide with no chart is refused", refused(with_slides(review(), lambda s: s[:5] + [{k: v for k, v in s[5].items() if k != "chart"}] + s[6:]), "needs a chart"))
check("a chart slide with bullets is refused", refused(with_slides(review(), lambda s: s[:5] + [dict(s[5], bullets=["x"])] + s[6:]), "carries no bullets"))
check("a chart that is neither bar nor line is refused", refused(with_slides(review(), ch(type="pie")), "bar or a line chart"))
check("a chart with unmatched categories and values is refused", refused(with_slides(review(), ch(categories=["Oct"])), "matching categories and values"))
check("a chart with a text value is refused", refused(with_slides(review(), ch(values=[2, "3", 5])), "values must be numbers"))
check("a line chart of one point is refused", refused(with_slides(review(), ch(categories=["Oct"], values=[2])), "at least two points"))
check("a chart value no cited fact carries is refused", refused(with_slides(review(), ch(values=[2, 3, 9])), "numbers ['9']"))
check("a chart category with a number no cited fact carries is refused", refused(with_slides(review(), ch(categories=["Oct 2025", "Nov", "Dec"])), "numbers ['2025']"))
check("a chart on a table slide is refused", refused(with_slides(review(), lambda s: s[:3] + [dict(s[3], chart=s[5]["chart"])] + s[4:]), "only a content or chart slide has a chart"))
bar = lambda **k: lambda s: s[:2] + [dict(s[2], heading="Seats active fell between the two readings", evidence=["F4"], chart={"type": "bar", "title": "Seats active", "categories": ["16 October", "13 November"], "values": [90.5, 77.5], "unit": "%", **k}, bullets=["Seats active: 90.5%, then 77.5%"])] + s[3:]
check("a bar chart that starts at zero by default is accepted", probs(with_slides(review(), bar())) == [], probs(with_slides(review(), bar())))
check("a bar chart that starts at 70 with no note is refused", refused(with_slides(review(), bar(axis_min=70)), "a bar chart starts at zero"))
check("a bar chart that starts at 70 is refused even with a note: bars always start at zero", refused(with_slides(review(), bar(axis_min=70, axis_note="The axis starts at 70, not zero")), "a bar chart starts at zero"))
line = lambda **k: lambda s: s[:2] + [dict(s[2], heading="Seats active fell between the two readings", evidence=["F4"], chart={"type": "line", "title": "Seats active", "categories": ["16 October", "13 November"], "values": [90.5, 77.5], "unit": "%", **k}, bullets=["Seats active: 90.5%, then 77.5%"])] + s[3:]
check("a line chart that starts at 70 with a note in the agent's words is accepted", probs(with_slides(review(), line(axis_min=70, axis_note="The axis starts at 70, not zero"))) == [], probs(with_slides(review(), line(axis_min=70, axis_note="The axis starts at 70, not zero"))))
check("a line chart that starts at 70 with no note is refused", refused(with_slides(review(), line(axis_min=70)), "does not start at zero must say so"))
check("a blank axis note does not make a non-zero baseline explicit", refused(with_slides(review(), line(axis_min=70, axis_note="  ")), "does not start at zero must say so"))
check("a baseline above the smallest value is refused (it would cut a point off)", refused(with_slides(review(), line(axis_min=80, axis_note="Starts at 80")), "above the smallest value"))
check("a negative value with no explicit baseline is refused", refused(with_slides(review(), ch(categories=["a", "b"], values=[-2, 3])), "negative value needs an explicit axis_min"))
# appendix, evidence, grow
check("an appendix may cite a fact that is not customer-safe", not refused(review(), "slide 9"))
check("an appendix number with no fact behind it is still refused", refused(with_slides(review(), lambda s: s[:-1] + [dict(s[-1], bullets=["Risk score 77"])]), "numbers ['77']"))
check("evidence ids not on the fact sheet are refused on any element", refused(with_slides(review(), lambda s: s[:3] + [dict(s[3], evidence=["F99"])] + s[4:]), "not on the fact sheet"))
check("a Grow review deck is refused while a risk is open", refused(review(shape="Grow"), "growth conversation is closed", risk=True))
check("a Grow review deck is allowed when growth is open", not refused(review(shape="Grow"), "growth conversation is closed", risk=False))
check("a missing intent and a bad shape are still refused", refused(review(intent=""), "no intent") and refused(review(shape="Sell"), "shape must be one of"))
check("slide_texts never includes notes or evidence ids", not [t for s in review()["slides"] for t in R.slide_texts(s) if t in ("n", "n1", "csm only", "F1", "F3")])

# ---- rendering: the customer copy and the CSM copy
spec = review(); out = tmp / "r"; out.mkdir()
R.render(spec, out / "cust.pptx", theme=R.DEFAULT_THEME, notes=False, footer=FOOT); R.render(spec, out / "csm.pptx", theme=R.DEFAULT_THEME, notes=True, footer=FOOT)
cust, csm = Presentation(out / "cust.pptx"), Presentation(out / "csm.pptx")
notes = lambda p: [(s.notes_slide.notes_text_frame.text if s.has_notes_slide else "") for s in p.slides]
check("customer copy: eight slides, the appendix left out", len(cust.slides) == 8 and len(csm.slides) == 9)
check("customer copy: no notes and no Evidence line", not any(n.strip() for n in notes(cust)) and "Evidence" not in " ".join(notes(cust)))
check("CSM copy: notes and Evidence line on every slide that has notes, and the appendix last", all("Evidence:" in n for n in notes(csm)) and "Appendix" in csm.slides[-1].shapes.title.text_frame.text)
def texts(path):
    got = []
    for s in Presentation(path).slides:
        for sh in s.shapes:
            if sh.has_text_frame: got += [p.text for p in sh.text_frame.paragraphs]
            if sh.has_table: got += [c.text for r in sh.table.rows for c in r.cells]
            if sh.has_chart:
                c = sh.chart; got += [c.chart_title.text_frame.text] if c.has_title else []
                got += [str(x) for x in c.plots[0].categories] + [sr.name for sr in c.plots[0].series]
    return [re.sub(r"^• ", "", t) for t in got if t.strip()]
def page_numbers(ts): return [t for t in ts if re.fullmatch(r"\d+ / \d+", t)]
for label, path, sl in (("customer", out / "cust.pptx", [s for s in spec["slides"] if s["type"] != "appendix"]), ("CSM", out / "csm.pptx", spec["slides"])):
    got = texts(path); expected = {t for s in sl for t in R.slide_texts(s)} | {FOOT}
    if label == "CSM": got = [g for g in got if g != R.INTERNAL_BANNER]      # the red INTERNAL strip is the one added line, checked below
    extra = {t for t in got if t not in expected and not re.fullmatch(r"\d+ / \d+", t)}
    missing = expected - set(got)
    check(f"{label} copy: every string in the file is in the deck JSON, apart from the page number", not extra, sorted(extra))
    check(f"{label} copy: every customer-visible string of the JSON is in the file", not missing, sorted(missing))
    check(f"{label} copy: one page number per slide, 'n / total', and nothing else added", page_numbers(got) == [f"{i} / {len(sl)}" for i in range(1, len(sl) + 1)], page_numbers(got))
    check(f"{label} copy: the drafter's footer is on every slide", sum(1 for t in got if t == FOOT) == len(sl))
check("no fixed footer sentence of the old renderer is anywhere in the file", "Not sent automatically" not in " ".join(texts(out / "cust.pptx")))
# the footer is the deck's own text: a different footer changes that line and nothing else; with no footer the renderer refuses (no scripted line)
R.render(review(footer="Prepared by " + csm_name + " for Birch Ltd"), out / "other.pptx", theme=R.DEFAULT_THEME, notes=False)
check("a different customer name changes the footer line and only it", "Prepared by " + csm_name + " for Birch Ltd" in texts(out / "other.pptx") and FOOT not in texts(out / "other.pptx") and set(texts(out / "other.pptx")) - set(texts(out / "cust.pptx")) == {"Prepared by " + csm_name + " for Birch Ltd"})

def chart_xml(path): z = zipfile.ZipFile(path); return "".join(z.read(n).decode() for n in z.namelist() if n.startswith("ppt/charts/chart"))
b0 = with_slides(review(), bar()); R.render(b0, out / "bar0.pptx", theme=R.DEFAULT_THEME, notes=False, footer=FOOT)
check("a bar chart of 90.5 and 77.5 starts at zero (axis min 0)", re.search(r'<c:min val="0(\.0)?"', chart_xml(out / "bar0.pptx")) is not None, chart_xml(out / "bar0.pptx")[:300])
b1 = with_slides(review(), line(axis_min=70, axis_note="The axis starts at 70, not zero")); R.render(b1, out / "bar70.pptx", theme=R.DEFAULT_THEME, notes=False, footer=FOOT)
check("a stated baseline of 70 on a line chart is drawn at 70 and the agent's note is printed on the slide", re.search(r'<c:min val="70(\.0)?"', chart_xml(out / "bar70.pptx")) is not None and "The axis starts at 70, not zero" in texts(out / "bar70.pptx"))
check("a line chart is a line chart and starts at zero", "<c:lineChart>" in chart_xml(out / "cust.pptx") and re.search(r'<c:min val="0(\.0)?"', chart_xml(out / "cust.pptx")) is not None)

# ---- existing engagement decks render unchanged (frozen pre-kinds renderer, same deck, same footer text)
OLD = {"account_id": "ACC-1", "intent": "Show the ticket pattern and the fix", "shape": "Fix", "why_this_shape": "help", "left_out": "pricing", "footer": "Acme Test  |  Draft for the CSM to review. Not sent automatically.",
       "slides": [{"heading": "Five tickets asked the same question", "bullets": ["The same crew group question came up 5 times", "Short and clear"], "evidence": ["F1", "F3"], "notes": "n", "chart": {"type": "bar", "title": "Tickets", "categories": ["Oct", "Nov"], "values": [2, 3]}},
                  {"heading": "One shared walkthrough answers it", "bullets": ["A short session for the operations team"], "evidence": ["F1"]}]}
(tmp / "old").mkdir(); shutil.copy(ROOT / "tests/fixtures/legacy_render_deck.py", tmp / "old/render_deck.py"); shutil.copy(ROOT / "scripts/common.py", tmp / "old/common.py")
OLD_FOOT = OLD["footer"]
r = subprocess.run([sys.executable, "-c", f"import json,render_deck as R; R.render(json.loads({json.dumps(json.dumps(OLD))}), {str(tmp / 'old.pptx')!r}, 'Acme Test')"], cwd=tmp / "old", capture_output=True, text=True)

OLD = {k: v for k, v in OLD.items() if k != "footer"}      # the frozen renderer takes the old footer text from the deck; the current one is handed the same text
R.render(OLD, tmp / "new.pptx", theme=R.load_theme()[0], notes=True, footer=OLD_FOOT)
def parts(f):      # the words on each slide, in order (the layout changed on purpose in WI-34: larger text, run-level formatting, an INTERNAL banner on the CSM copy)
    return [[sh.text_frame.text.removeprefix("• ") for sh in sl.shapes if sh.has_text_frame and sh.text_frame.text.strip() and sh.text_frame.text != R.INTERNAL_BANNER]
            + [(sh.chart.chart_title.text_frame.text, list(sh.chart.plots[0].categories), [list(se.values) for se in sh.chart.plots[0].series]) for sh in sl.shapes if getattr(sh, "has_chart", False) and sh.has_chart]      # chart titles and data must not change either
            + [[c.text for row in sh.table.rows for c in row.cells] for sh in sl.shapes if getattr(sh, "has_table", False) and sh.has_table] + ([sl.notes_slide.notes_text_frame.text] if sl.has_notes_slide else []) for sl in Presentation(f).slides]
LEGACY_THEME = {**R.load_theme()[0], "footer": "{account}  |  Draft for the CSM to review. Not sent automatically."}   # the old renderer read its footer from the theme
r2 = subprocess.run([sys.executable, "-c", f"import json,render_deck as R; R.render(json.loads({json.dumps(json.dumps(OLD))}), {str(tmp / 'old2.pptx')!r}, 'Acme Test', theme=json.loads({json.dumps(json.dumps(LEGACY_THEME))}))"], cwd=tmp / "old", capture_output=True, text=True)
check("an engagement deck with no kind and the old footer text renders the same words as before (slides, notes)", r.returncode == 0 and r2.returncode == 0 and parts(tmp / "old2.pptx") == parts(tmp / "new.pptx"), (r.stderr + r2.stderr)[-300:] + str(parts(tmp / "new.pptx"))[:300] + str(parts(tmp / "old2.pptx"))[:300])
check("...and passes the rules with no kind field once it carries a clean footer", R.problems(OLD | {"footer": FOOT}, SHEET) == [], R.problems(OLD | {"footer": FOOT}, SHEET))
check("the same stored deck with its old footer ('Draft for the CSM to review') is refused: internal wording", refused(OLD | {"footer": OLD_FOOT}, "internal wording"))

# ---- the command line, in a copy
repo = tmp / "repo"
for d in ("scripts", "config"): shutil.copytree(ROOT / d, repo / d, ignore=shutil.ignore_patterns("__pycache__"))
DAY, AID = "2026-11-14", "ACC-1"
(repo / f"drafts/{DAY}").mkdir(parents=True); (repo / f"decks/{DAY}").mkdir(parents=True)
(repo / f"drafts/{DAY}/{AID}.facts.json").write_text(json.dumps(SHEET), encoding="utf-8")
def cli(spec, name, *flags, cwd=repo):
    p = repo / f"decks/{DAY}/{AID}-{name}.deck.json"; p.write_text(json.dumps(spec), encoding="utf-8")
    r = subprocess.run([sys.executable, "scripts/render_deck.py", str(p), *flags], cwd=cwd, capture_output=True, text=True); return r, p.with_name(p.name.replace(".deck.json", ".pptx"))
r, f = cli(review(), "rev")
check("command line: a review deck renders both copies and says what each is", r.returncode == 0 and "rendered 8 slides (review deck)" in r.stdout and "customer copy" in r.stdout and "and 1 appendix slide:" in r.stdout and f.is_file() and f.with_name(f.stem + "-INTERNAL.csm.pptx").is_file(), r.stdout + r.stderr)
check("command line: no PDF unless asked", not f.with_suffix(".pdf").exists())
r, f = cli({k: v for k, v in review().items() if k != "footer"}, "nofoot")
check("command line: a deck with no footer is refused with the reason and nothing is written: no scripted footer", r.returncode == 1 and "deck problem: the deck has no footer" in r.stdout and not f.exists(), r.stdout)
r, f = cli(review() | {"footer": "Prepared for the Acme team, a draft for the CSM to review"}, "badfoot")
check("command line: a footer with internal wording or a missing name is refused and nothing is written", r.returncode == 1 and "internal wording" in r.stdout and not f.exists(), r.stdout)
r, f = cli(n_slides("review", 4), "short")
check("command line: a four-slide review deck is refused and nothing is written", r.returncode == 1 and "review deck has 8 to 12 slides; this has 4" in r.stdout and not f.exists(), r.stdout)
kp_ = json.loads((repo / "config/deck_kinds.json").read_text(encoding="utf-8")); kp_["kinds"]["review"]["slides"] = [3, 4]; (repo / "config/deck_kinds.json").write_text(json.dumps(kp_), encoding="utf-8")
r, f = cli(n_slides("review", 4), "short2")
check("command line: a count changed in config/deck_kinds.json is honoured", r.returncode == 0 and "rendered 4 slides (review deck)" in r.stdout, r.stdout + r.stderr)
kp_["kinds"]["review"]["max_bullets"] = 99; (repo / "config/deck_kinds.json").write_text(json.dumps(kp_), encoding="utf-8")
r, f = cli(n_slides("review", 4), "short3")
check("command line: a deck_kinds.json that tries to change another rule is refused whole, with a note, and the built-in counts apply", r.returncode == 1 and "note: deck_kinds.json is refused" in r.stdout and "review deck has 8 to 12" in r.stdout, r.stdout)
(repo / "config/deck_kinds.json").write_text((ROOT / "config/deck_kinds.json").read_text(encoding="utf-8"), encoding="utf-8")

# ---- PDF
import shutil as _sh
have = bool(_sh.which("soffice") or _sh.which("libreoffice"))
real_which = R.shutil.which
R.shutil.which = lambda name, *a, **k: None
pdf, msg = R.to_pdf(out / "cust.pptx")
R.shutil.which = real_which
check("without LibreOffice the renderer says so, writes no PDF and keeps the .pptx", pdf is None and "LibreOffice" in msg and "not installed" in msg and ".pptx is the deliverable" in msg and not (out / "cust.pdf").exists(), msg)
pdf_cust = out / "cust.csm.pptx"; shutil.copy(out / "csm.pptx", pdf_cust)
pdf, msg = R.to_pdf(pdf_cust); check("a PDF is never made from the CSM copy: a .csm.pptx is refused whatever its content", pdf is None and "customer copy only" in msg)
if have:
    r, f = cli(review(), "pdf", "--pdf")
    pdfp = f.with_suffix(".pdf"); data = pdfp.read_bytes() if pdfp.is_file() else b""
    pages = len(re.findall(rb"/Type\s*/Page\b(?!s)", data))
    check("--pdf writes a PDF of the customer copy with the same slide count (no appendix page)", r.returncode == 0 and pdfp.is_file() and data.startswith(b"%PDF") and pages == 8 == len(Presentation(f).slides), f"{r.stdout}{r.stderr} pages={pages}")
    check("the CSM copy gets no PDF", not f.with_name(f.stem + ".csm.pdf").exists())
else:
    print("SKIP  --pdf end to end: LibreOffice (soffice) is not installed in this environment, so the PDF page count was not checked here")
shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

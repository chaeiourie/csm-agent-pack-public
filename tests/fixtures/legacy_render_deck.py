#!/usr/bin/env python3
"""FROZEN copy of scripts/render_deck.py as it was before WP3 (fixed footer, engagement decks only). Used ONLY by tests/test_render_deck_kinds.py to prove that a deck carrying its own footer, with the old footer text, renders exactly as before. Never run by the pack; never edit.

The original docstring follows.
Turn a deck spec written by the engagement-drafter into a .pptx file.

Usage: python3 scripts/render_deck.py decks/<day>/<account_id>-<slug>.deck.json
Spec: {"account_id", "intent", "shape": Grow|Fix|Prove|Prepare|Decide|Recover|Composed, "why_this_shape", "left_out",
       "slides": [{"heading", "bullets": [up to 4], "chart": {"type": "bar", "title", "categories": [...], "values": [...], "unit"} (optional),
                   "notes", "evidence": ["F3", ...]}]}
Refuses a spec that breaks the deck rules: two to four slides; one idea per slide stated in its heading; at most four
short bullets; every number on a slide present in a fact listed in that slide's evidence; no Grow deck while a risk
signal is open. The renderer is an adapter: .pptx today; Google Slides or HTML are slots for later.
Two files are written: <name>.pptx is the customer copy (empty notes pane, no evidence ids) and <name>.csm.pptx is the CSM's copy
(speaker notes and an Evidence line, never attached to anything). A draft's header points to the deck spec; the customer copy is <name>.pptx.
A deck is never sent automatically; any message that carries one is held for the CSM.
The look (fonts, ink and accent colours, footer text, an optional .pptx template) comes from config/deck_theme.json;
a missing or broken theme falls back to the default look and says so. The theme never changes the rules above.
"""
import json, re, sys
from pathlib import Path
from common import ROOT

SHAPES = {"Grow", "Fix", "Prove", "Prepare", "Decide", "Recover", "Composed"}
NUM = re.compile(r"\d+(?:[.,]\d+)*")
nums = lambda t: {n.replace(",", "").rstrip(".") for n in NUM.findall(re.sub(r"https?://\S+", " ", str(t)))}

def problems(spec, sheet=None, has_open_risk=False):
    out = []; slides = spec.get("slides") or []
    if not spec.get("intent"): out.append("no intent line")
    if spec.get("shape") not in SHAPES: out.append(f"shape must be one of {sorted(SHAPES)}")
    if not 2 <= len(slides) <= 4: out.append(f"a deck has two to four slides; this has {len(slides)}")
    if spec.get("shape") == "Grow" and has_open_risk: out.append("the growth conversation is closed for this account (see the fact sheet's Account status line): the deck may be Fix, Prove, Prepare or Recover, not Grow")
    facts = {f["id"]: f for f in (sheet or {}).get("facts", [])}
    for n, s in enumerate(slides, 1):
        if not s.get("heading") or len(s["heading"].split()) < 3: out.append(f"slide {n}: the heading must state the slide's point in a sentence")
        b = s.get("bullets") or []
        if len(b) > 4: out.append(f"slide {n}: at most four bullets, found {len(b)}")
        if any(len(x.split()) > 25 for x in b): out.append(f"slide {n}: a bullet is over 25 words")
        ch = s.get("chart")
        if ch and (ch.get("type") != "bar" or len(ch.get("categories", [])) != len(ch.get("values", [])) or not ch.get("values")): out.append(f"slide {n}: chart must be a bar chart with matching categories and values")
        shown = nums(" ".join([s.get("heading", "")] + b)) | ({str(v).rstrip("0").rstrip(".") if isinstance(v, float) else str(v) for v in (ch or {}).get("values", [])})
        if sheet is not None:
            unknown = [i for i in s.get("evidence", []) if i not in facts]
            if unknown: out.append(f"slide {n}: evidence ids {unknown} are not on the fact sheet")
            unsafe = [i for i in s.get("evidence", []) if i in facts and not facts[i]["customer_safe"] and nums(facts[i]["text"]) & shown]
            if unsafe: out.append(f"slide {n}: uses figures from facts that are not customer-safe: {unsafe}")
            allowed = set().union(*[nums(facts[i]["text"]) for i in s.get("evidence", []) if i in facts]) if s.get("evidence") else set()
            stray = sorted(shown - allowed)
            if stray: out.append(f"slide {n}: numbers {stray} are not in the facts listed as this slide's evidence")
    return out

def open_risk(sheet):
    """A risk that blocks a Grow deck: a standing risk signal about this customer. Not a brief item (market news),
    not an information-only signal, and not a keyword hit whose context class scores nothing (coexisting, negated, ...)."""
    from common import company
    f0 = {k for k, v in company()["risk"]["context_class_factor"].items() if v == 0}
    return any(f["kind"] == "signal" and f.get("trigger_id", "").startswith("R-") and f.get("play") != "education-pack"
               and f.get("trigger_id") not in ("R-12", "R-13") and f.get("scores") is not False and f.get("severity") != "info"
               and f.get("context_class") not in f0 for f in sheet["facts"])

def growth_closed(sheet):
    """The fact sheet's Account status line decides whether a Grow deck is allowed; an older sheet without one falls back to the signal test."""
    st = next((f for f in sheet["facts"] if f["kind"] == "status"), None)
    return (st.get("status") != "green_expansion") if st else open_risk(sheet)

ACCENT = {"Grow": "1F7A4D", "Fix": "B45309", "Prove": "1D4ED8", "Prepare": "0F766E", "Decide": "6D28D9", "Recover": "B91C1C", "Composed": "334155"}
THEME = "config/deck_theme.json"
LAYOUT = {"accent_bar": True, "title_size": 30, "body_size": 20, "title_bold": True, "title_top": 0.55, "body_top": 2.3, "margin": 0.8}   # the classic layout
DEFAULT_THEME = {"fonts": {"heading": "Calibri", "body": "Calibri"}, "colours": {"ink": "0F172A", "mute": "64748B", "accent_default": "334155"},
                 "accent": ACCENT, "footer": "{account}  |  Draft for the CSM to review. Not sent automatically.", "template": None, "layout": LAYOUT}
HEX = re.compile(r"^[0-9A-Fa-f]{6}$")
BRAND_SOURCES = ("default", "user_guide", "canva_brand_template")

def _brand_overlay(t, p):
    """Apply brand_source to a loaded theme file: returns (extra theme keys, note). No brand_source key = the classic look, unchanged."""
    src = t.get("brand_source")
    if src is None: return {}, None
    if src not in BRAND_SOURCES: return {}, f"brand_source {src!r} is not one of {list(BRAND_SOURCES)}: using the default look"
    guide = None
    if src == "user_guide" and t.get("brand_guide"):
        g = ROOT / t["brand_guide"]
        if g.suffix.lower() == ".json" and g.is_file():
            try: guide = json.loads(g.read_text(encoding="utf-8"))
            except ValueError: guide = None
            if guide is not None: return {k: guide[k] for k in ("fonts", "colours", "accent") if isinstance(guide.get(k), dict)} | {"layout": LAYOUT | (t.get("default") or {}).get("layout", {})}, None
        note_extra = "the guide is not a JSON file the renderer can read (a PDF or image is applied in Canva by the CSM)" if g.is_file() else "the guide file is missing"
        return {**(t.get("default") or {})}, f"brand guide: {note_extra}; the local .pptx uses the neutral default look"
    return {**(t.get("default") or {})}, None      # default, and canva_brand_template (the Canva design carries the template; the local file keeps the default look)

def load_theme(path=None):
    """The deck look from config/deck_theme.json. Returns (theme, note); a missing or broken theme gives the default look and a note saying so.
    The theme may change fonts, colours, the footer ({account} is the customer's name) and a .pptx template whose first layout is used; nothing else."""
    p = Path(path) if path else ROOT / THEME
    if not p.is_file(): return DEFAULT_THEME, f"deck theme {p.name} not found: using the default look"
    try:
        t = json.loads(p.read_text(encoding="utf-8")); ov, bnote = _brand_overlay(t, p); t = {**t, **{k: v for k, v in ov.items() if not k.startswith("_") and k != "values_status"}}; th = {k: ({**DEFAULT_THEME[k], **(t.get(k) or {})} if isinstance(DEFAULT_THEME[k], dict) else t.get(k, DEFAULT_THEME[k])) for k in DEFAULT_THEME}
        bad = [f"fonts.{k}" for k, v in th["fonts"].items() if not isinstance(v, str) or not v.strip()] + [f"colours.{k}" for k, v in th["colours"].items() if not HEX.match(str(v))] \
            + [f"accent.{k}" for k, v in th["accent"].items() if not HEX.match(str(v))] + (["footer"] if not isinstance(th["footer"], str) else []) \
            + (["template"] if th["template"] is not None and not isinstance(th["template"], str) else [])
        bad += [f"layout.{k}" for k, v in th["layout"].items() if k not in LAYOUT or isinstance(v, bool) != isinstance(LAYOUT[k], bool) or not isinstance(v, (int, float, bool))]
        if bad: return DEFAULT_THEME, f"deck theme {p.name} is broken ({', '.join(bad)}): using the default look"
    except (ValueError, AttributeError, TypeError) as e: return DEFAULT_THEME, f"deck theme {p.name} is broken ({e}): using the default look"
    if th["template"] and not (ROOT / th["template"]).is_file() and not Path(th["template"]).is_file():
        return {**th, "template": None}, f"deck template {th['template']} not found: using the default slide layout"
    return th, bnote

def render(spec, dest, account_name=None, theme=None, notes=True):
    """notes=False is the customer copy: the notes pane stays empty. notes=True is the CSM copy: speaker notes and an Evidence line."""
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches, Pt
    th = theme or load_theme()[0]; lay = {**LAYOUT, **(th.get("layout") or {})}; M = lay["margin"]; hf, bf, tpl = th["fonts"]["heading"], th["fonts"]["body"], th.get("template")
    ink, mute, accent = RGBColor.from_string(th["colours"]["ink"]), RGBColor.from_string(th["colours"]["mute"]), RGBColor.from_string(th["accent"].get(spec.get("shape"), th["colours"]["accent_default"]))
    if tpl:
        prs = Presentation(str(ROOT / tpl if (ROOT / tpl).is_file() else tpl)); layout = prs.slide_layouts[0]
        for sid in list(prs.slides._sldIdLst): prs.part.drop_rel(sid.rId); prs.slides._sldIdLst.remove(sid)     # keep the template's look, not its slides
    else: prs = Presentation(); layout = prs.slide_layouts[5]
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5); total = len(spec["slides"])
    def box(sl, x, y, w, h, text, size, color, bold=False, font=bf):
        tf = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame; tf.word_wrap = True
        r = tf.paragraphs[0].add_run(); r.text = text; r.font.size = Pt(size); r.font.color.rgb = color; r.font.bold = bold; r.font.name = font
        return tf
    for n, s in enumerate(spec["slides"], 1):
        sl = prs.slides.add_slide(layout)
        if tpl:                                                                     # a template layout may carry placeholders the deck does not fill
            for ph in [p for p in sl.placeholders if p.placeholder_format.type not in (1, 3)]: ph._element.getparent().remove(ph._element)
        if lay["accent_bar"]: bar = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.28), prs.slide_height); bar.fill.solid(); bar.fill.fore_color.rgb = accent; bar.line.fill.background()
        else:                                                                  # a short accent rule above the heading instead of a full-height bar: one restrained use of colour
            bar = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(M), Inches(lay["title_top"] - 0.25), Inches(0.9), Inches(0.06)); bar.fill.solid(); bar.fill.fore_color.rgb = accent; bar.line.fill.background()
        t = sl.shapes.title
        if t is None: t = sl.shapes.add_textbox(0, 0, 1, 1); t.text_frame.word_wrap = True                  # a template layout with no title placeholder
        t.left, t.top, t.width, t.height = Inches(M), Inches(lay["title_top"]), Inches(round(12.6 - M, 3)), Inches(1.5)
        t.text_frame.text = s["heading"]; pt = t.text_frame.paragraphs[0]; pt.alignment = 1; pt.font.size = Pt(lay["title_size"]); pt.font.bold = lay["title_bold"]; pt.font.color.rgb = ink; pt.font.name = hf
        ch = s.get("chart"); width = 5.6 if ch else round(12.4 - M, 3)
        tf = sl.shapes.add_textbox(Inches(M), Inches(lay["body_top"]), Inches(width), Inches(4.1)).text_frame; tf.word_wrap = True
        for i, b in enumerate(s.get("bullets") or []):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = "• " + b; p.font.size = Pt(lay["body_size"]); p.font.color.rgb = ink; p.font.name = bf; p.space_after = Pt(14 if lay["body_size"] <= 20 else 20)
        if ch:
            data = CategoryChartData(); data.categories = ch["categories"]; data.add_series(ch.get("unit") or ch.get("title") or "", ch["values"])
            gf = sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(6.9), Inches(2.2), Inches(5.8), Inches(4.3), data)
            c = gf.chart; c.has_title = True; c.chart_title.text_frame.text = ch.get("title", ""); c.has_legend = False
            c.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(14)
            pl = c.plots[0]; pl.has_data_labels = True; pl.gap_width = 80
            if all(float(v).is_integer() for v in ch["values"]) and max(ch["values"]) <= 10:
                c.value_axis.major_unit = 1; c.value_axis.minimum_scale = 0; c.value_axis.has_major_gridlines = False
            pl.series[0].format.fill.solid(); pl.series[0].format.fill.fore_color.rgb = accent
        box(sl, M, 6.85, 9.5, 0.4, th["footer"].replace("{account}", account_name or spec.get("account_id", "")), 11, mute)
        box(sl, 11.6, 6.85, 1.2, 0.4, f"{n} / {total}", 11, mute)
        if notes and s.get("notes"): sl.notes_slide.notes_text_frame.text = s["notes"] + "\n\nEvidence: " + ", ".join(s.get("evidence", []))
    prs.save(dest)

if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit("usage: render_deck.py <deck.json>")
    src = Path(sys.argv[1]).resolve(); spec = json.loads(src.read_text(encoding="utf-8"))
    day = re.search(r"\d{4}-\d{2}-\d{2}", str(src)); aid = spec.get("account_id")
    sheet_path = ROOT / f"drafts/{day.group(0) if day else ''}/{aid}.facts.json"
    sheet = json.loads(sheet_path.read_text(encoding="utf-8")) if sheet_path.is_file() else None
    if sheet is None: sys.exit(f"STOP: fact sheet {sheet_path.relative_to(ROOT)} not found; run scripts/fact_sheet.py --account {aid} first")
    risk = growth_closed(sheet)
    bad = problems(spec, sheet, risk)
    if bad:
        for b in bad: print(f"deck problem: {b}")
        sys.exit(1)
    theme, note = load_theme()
    if note: print(f"note: {note}")
    aname = next((f["text"].split(": ", 1)[1] for f in sheet["facts"] if f["kind"] == "account"), None)
    dest = src.with_name(src.name.replace(".deck.json", ".pptx")); csm = dest.with_name(dest.stem + ".csm.pptx")
    render(spec, dest, theme=theme, account_name=aname, notes=False); render(spec, csm, theme=theme, account_name=aname, notes=True)
    print(f"rendered {len(spec['slides'])} slides -> {dest.relative_to(ROOT)} (customer copy, no notes: the only one that may go to the customer)")
    print(f"                          -> {csm.relative_to(ROOT)} (CSM copy with speaker notes and evidence: internal, never attach it). A deck is never sent automatically.")

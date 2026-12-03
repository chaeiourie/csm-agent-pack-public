#!/usr/bin/env python3
"""Turn a deck spec written by the engagement-drafter into a .pptx file (and, with --pdf, a PDF of the customer copy).

Usage: python3 scripts/render_deck.py decks/<day>/<account_id>-<slug>.deck.json [--pdf]
Spec: {"account_id", "kind": engagement|review|meeting|leave_behind (none = engagement), "intent",
       "purpose": (meeting decks) kickoff|success_plan_review|renewal_prep|exec_reconnect|onboarding_check,
       "recap_source": (leave-behind decks, only when the slides retell a meeting) "csm": the CSM said what the meeting covered,
       "shape": Grow|Fix|Prove|Prepare|Decide|Recover|Composed, "why_this_shape", "left_out",
       "footer": one line the engagement-drafter writes for every deck of every kind, printed on every slide as written; it carries the CSM's name and the customer's company name exactly as the fact sheet's deck_names fact gives them, no internal wording, and no figure unless the fact is listed in "footer_evidence": ["F3", ...] (K10); a deck with no footer is refused, and no script ever writes one,
       "slides": [{"type": content (default)|title|agenda|table|kpi|chart|section|appendix, "heading",
                   content: "bullets" (up to 4) and an optional "chart"; title/section: "subtitle"; agenda: "items";
                   table: "table": {"columns": [...], "rows": [[...]]}; kpi: "kpis": [{"label", "value", "note"}] (up to 4);
                   chart: "chart": {"type": bar|line, "title", "categories", "values", "unit", "axis_min", "axis_note"};
                   appendix: CSM copy only (bullets);
                   every slide: "notes", "evidence": ["F3", ...]}]}
Every word in the body of a slide is the agent's: the renderer writes no sentence of its own. Its only additions are the page number ("n / total")
and the footer text, which is the drafter's: the renderer prints it exactly as written. With no CSM name on file, or no footer in the deck, the deck is
refused and says what to add; the vendor's name is never used instead and no scripted footer exists.
Slide counts per kind come from config/deck_kinds.json (counts only; a file that tries to change any other rule is refused and the
built-in counts are used, with a note). Everything else is a rule in this file and the theme never changes it: one idea per slide
stated in its heading; at most four short bullets; every number on a slide present in a fact listed in that slide's evidence and
that fact customer-safe (an appendix is the CSM's own copy, so only the evidence is required there); no Grow deck while a risk
signal is open; a footer the drafter wrote that names the CSM and the customer exactly as the fact sheet gives them (K10); a chart axis that starts at zero unless the agent says otherwise on the slide.
The renderer is an adapter: .pptx today; Google Slides or HTML are slots for later.
Three kinds of file are written: <name>.pptx is the customer copy (empty notes pane, no evidence ids, no appendix), for-customer/<Customer name> - <deck>.pptx (and .pdf) are copies of it named for the customer (never the account id) and <name>-INTERNAL.csm.pptx is the
CSM's copy (a red INTERNAL banner on every slide) (speaker notes, an Evidence line, the appendix; never attached to anything). --pdf also writes <name>.pdf from the
customer copy with LibreOffice headless; without LibreOffice it says so and keeps the .pptx. A draft's header points to the deck spec.
A deck is never sent automatically; any message that carries one is held for the CSM.
The look (fonts, ink and accent colours, an optional .pptx template) comes from config/deck_theme.json; a missing or broken theme falls
back to the default look and says so. The theme never changes the rules above. Checks K1 to K10 (WP6) read slide_texts() and problems().
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from common import ROOT, require, read_json_or_stop
from common import plural as count_noun

SHAPES = {"Grow", "Fix", "Prove", "Prepare", "Decide", "Recover", "Composed"}
NUM = re.compile(r"\d+(?:[.,]\d+)*")
nums = lambda t: {n.replace(",", "").rstrip(".") for n in NUM.findall(re.sub(r"https?://\S+", " ", str(t)))}
words = lambda t: len(str(t).split())

# ---- deck kinds: counts live in config/deck_kinds.json, every other rule is in this file
KINDS_FILE = "config/deck_kinds.json"
BUILTIN_KINDS = {"engagement": {"slides": [2, 4], "appendix_max": 0}, "review": {"slides": [8, 12], "appendix_max": 4},
                 "meeting": {"slides": [5, 8], "appendix_max": 0}, "leave_behind": {"slides": [3, 6], "appendix_max": 0}}
CONTENT_TYPES = ("content", "table", "kpi", "chart")                       # slides that state a point: the heading is a sentence
ALL_TYPES = {"content", "title", "agenda", "table", "kpi", "chart", "section", "appendix"}
KIND_TYPES = {"engagement": {"content", "table", "kpi", "chart"},          # two to four slides leave no room for a title, agenda or section
              "review": ALL_TYPES, "meeting": ALL_TYPES, "leave_behind": ALL_TYPES - {"appendix"}}   # a leave-behind goes to the customer: no CSM-only slide
LIMITS = {"bullets": 4, "bullet_words": 25, "appendix_bullets": 6, "agenda_items": (2, 8), "agenda_words": 12, "table_cols": (2, 6), "table_rows": (1, 8),
          "cell_words": 15, "kpis": 4, "kpi_label_words": 12, "kpi_value_words": 6, "kpi_note_words": 15}

# ---- what a customer slide may show, and how big text must be to read when projected (WI-34)
NOT_AVAILABLE = re.compile(r"\bnot (?:yet )?available\b|\bunavailable\b|\bn/a\b|\bTBD\b", re.I)
# a plan status quoted without its reading (the figure it rests on): "On track", "recorded as complete", "status: at risk"
PLAN_STATUS = re.compile(r"\bon[- ]track\b|\boff[- ]track\b|\bat risk\b|\b(?:status|recorded as|marked as|is|as)\W+(?:behind|ahead|complete(?:d)?)\b", re.I)
READING_WORD = re.compile(r"\breadings?\b|\bmeasured\b", re.I)
_NOT_A_FIGURE = re.compile(r"\b20\d\d\b|\bQ[1-4]\b|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}\b", re.I)
def has_reading(t):
    """A status carries its reading when the line says 'reading' or 'measured', or holds a figure of its own (12 sites, 4 points, 87%). A bare year, quarter or date is not a figure: 'as of Q3' alone is no reading."""
    return bool(READING_WORD.search(t) or re.search(r"\d", _NOT_A_FIGURE.sub(" ", t)))
MIN_PT = {"body": 20, "body_beside_chart": 16, "caption": 14, "footer": 12, "table": 16, "kpi_note": 16, "kpi_label": 18}    # smallest sizes the renderer writes; tests/test_deck_layout.py measures them
KPI_VALUE_PT = (48, 20)                                                     # start size and the smallest the value is shrunk to
BODY_TOP, BODY_H = 2.1, 4.5          # the band between the title and the footer: body content is centred in it, so a short slide is not left empty underneath
HEADING_MAX = 100                    # characters; a heading longer than this is a paragraph, not a point (UI-073)
INTERNAL_BANNER = "INTERNAL - CSM COPY - DO NOT SEND TO THE CUSTOMER"

_FONT_CACHE = {}
def _metric_font(pt, bold=False):
    """A font with Arial's metrics (Liberation Sans, the wider of Arial and Calibri, so a fit is safe in both) or the nearest installed one, for measuring text. None when no TrueType font is found (callers then estimate)."""
    key = (pt, bold)
    if key in _FONT_CACHE: return _FONT_CACHE[key]
    f = None
    try:
        from PIL import ImageFont
        for name in (("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf"), ("Carlito-Bold.ttf" if bold else "Carlito-Regular.ttf"), ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")):
            try: f = ImageFont.truetype(name, int(pt * 10)); break          # 10 px per point keeps rounding small
            except OSError: continue
    except ImportError: f = None
    _FONT_CACHE[key] = f; return f

def text_width_in(text, pt, bold=False):
    """Width in inches of one unwrapped line (installed font with Calibri-like metrics, else an estimate). Used to fit KPI values and by the layout test."""
    f = _metric_font(pt, bold)
    if f is None: return len(str(text)) * pt * (0.6 if bold else 0.55) / 72
    return f.getlength(str(text)) / 10 / 72

def wrapped_lines(text, pt, width_in, bold=False):
    """Lines the text takes in a box width_in wide (0.1 in inset each side)."""
    avail = max(width_in - 0.2, 0.3); n = 0
    for para in str(text).split("\n"):
        line = ""; n += 1
        for w in para.split():
            cand = (line + " " + w).strip()
            if text_width_in(cand, pt, bold) <= avail or not line: line = cand
            else: n += 1; line = w
    return n

def fit_kpi_pt(value, width_in):
    """Largest size from KPI_VALUE_PT[0] down to KPI_VALUE_PT[1] at which the value stays on one line in a tile width_in wide (the smallest when none does)."""
    for pt in range(KPI_VALUE_PT[0], KPI_VALUE_PT[1] - 1, -2):
        if text_width_in(value, pt, True) * 1.03 <= width_in - 0.2: return pt
    return KPI_VALUE_PT[1]

def customer_slide_problems(spec):
    """What a customer slide may show (WI-34). No 'not available': that is a gap for the CSM, so it goes in an appendix slide or the notes, or the slide asks
    the customer a question. No plan status (on track, at risk, recorded as complete) without its reading in the same line or table row. Appendix slides are the CSM's own copy."""
    out = []
    for n, s in enumerate([x for x in spec.get("slides") or [] if x.get("type") != "appendix"], 1):
        texts = slide_texts(s); tb = s.get("table") or {}
        cells = {c for r in tb.get("rows") or [] if isinstance(r, list) for c in r}
        hit = next((t for t in texts if NOT_AVAILABLE.search(t)), None)
        if hit: out.append(f"slide {n}: a customer slide says 'not available' ({hit[:60]!r}): that gap is for the CSM, so move it to an appendix slide or the notes, or turn the slide into a question for the customer")
        units = [t for t in texts if t not in cells] + [" ".join(map(str, r)) for r in tb.get("rows") or [] if isinstance(r, list)] \
              + [" ".join(str(k.get(x) or "") for x in ("label", "value", "note")) for k in s.get("kpis") or []]
        for k in s.get("kpis") or []:
            lab = " ".join(str(k.get(x) or "") for x in ("label", "value", "note"))
            if re.search(r"\bdue\b|\bby (?:\d|end of)", lab, re.I) and not re.search(r"\btarget|\bgoal\b|\bmeasured\b|\breading\b", lab, re.I):
                out.append(f"slide {n}: a KPI tile with a due date ({lab[:60]!r}) reads like a result: label it as a target (the word 'target') or give the measured reading")
        bad = next((t for t in units if PLAN_STATUS.search(t) and not has_reading(t) and not t.rstrip().endswith("?")), None)      # a question to the customer is not a status
        if bad: out.append(f"slide {n}: a plan status is shown with no reading ({bad[:60]!r}): say the reading it rests on (a figure in the same line, or the word 'reading'), or that no reading is on file yet")
    return out

def load_kinds(path=None):
    """The per-kind slide counts. Returns (kinds, note). The file may change counts and nothing else: any other key, an unknown kind or a
    count that is not a sensible whole number makes the whole file refused, and the built-in counts are used with a note saying so."""
    p = Path(path) if path else ROOT / KINDS_FILE
    if not p.is_file(): return BUILTIN_KINDS, f"{p.name} not found: using the built-in slide counts"
    try: raw = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e: return BUILTIN_KINDS, f"{p.name} is not valid JSON ({e}): using the built-in slide counts"
    bad = []
    if not isinstance(raw, dict): bad.append("the file is not an object")
    else:
        bad += [f"top-level key {k!r}" for k in raw if k not in ("note", "kinds") and not k.startswith("_")]
        ks = raw.get("kinds")
        if not isinstance(ks, dict): bad.append("no 'kinds' object")
        else:
            bad += [f"unknown kind {k!r}" for k in ks if k not in BUILTIN_KINDS] + [f"kind {k!r} is missing" for k in BUILTIN_KINDS if k not in ks]
            for k, v in ks.items():
                if k not in BUILTIN_KINDS: continue
                if not isinstance(v, dict): bad.append(f"{k}: not an object"); continue
                bad += [f"{k}.{x} is not a count" for x in v if x not in ("slides", "appendix_max")]
                sl = v.get("slides"); am = v.get("appendix_max", 0)
                if not (isinstance(sl, list) and len(sl) == 2 and all(isinstance(n, int) and not isinstance(n, bool) for n in sl) and 1 <= sl[0] <= sl[1] <= 40): bad.append(f"{k}.slides must be [min, max] whole numbers from 1 to 40")
                if not (isinstance(am, int) and not isinstance(am, bool) and 0 <= am <= 10): bad.append(f"{k}.appendix_max must be a whole number from 0 to 10")
    if bad: return BUILTIN_KINDS, f"{p.name} is refused ({'; '.join(bad)}): it may change slide counts only; using the built-in slide counts"
    return {k: {"slides": list(v["slides"]), "appendix_max": v.get("appendix_max", 0)} for k, v in raw["kinds"].items()}, None

def kind_of(spec): return spec.get("kind") or "engagement"

# ---- meeting decks: the purpose the meeting serves (skill meeting-deck). Optional in the file, validated when present.
PURPOSES = ("kickoff", "success_plan_review", "renewal_prep", "exec_reconnect", "onboarding_check")
# A renewal-prep meeting carries no commercial terms (CLAUDE.md Never 5): no price, discount, contract or term wording, no renewal date, no currency.
COMMERCIAL = re.compile(r"price|pricing|priced|discount|% off|\bquote\b|invoice|contract|\bterms?\b|uplift|\bfees?\b|rebate|renewal (date|fee|amount|cost|terms?)|[£$€]", re.I)

def purpose_problems(spec):
    p = spec.get("purpose")
    if p is None: return []
    if kind_of(spec) != "meeting": return ["purpose is for a meeting deck (kind meeting)"]
    if p not in PURPOSES: return [f"purpose must be one of {list(PURPOSES)}"]
    if p != "renewal_prep": return []
    texts = [t for s in spec.get("slides") or [] for t in slide_texts(s)] + [str(spec.get("footer") or "")]
    hits = sorted({m.group(0).lower() for t in texts for m in COMMERCIAL.finditer(t)})
    return [f"a renewal-prep meeting deck carries no commercial terms, price, discount, contract or renewal date; found {hits}"] if hits else []

# ---- leave-behind decks (skill leave-behind): read alone, with nobody presenting. Layout and honesty rules only; every word is the agent's.
PRESENTER = re.compile(r"\bsee (?:the )?(?:speaker )?notes?\b|\bspeaker notes?\b|\bas i (?:said|mentioned)\b|\blet me\b|\bi(?:'ll| will) (?:walk|talk|show)\b|\bwalk (?:you )?through\b|\btalk track\b|\bon the next slide we\b", re.I)
# Wording that retells a meeting: a leave-behind may retell one only when the CSM supplied what happened (recap_source "csm"); the pack has no record of meetings.
RECOUNT = re.compile(r"\bwe (?:discussed|talked|agreed|covered|decided)\b|\byou (?:told|agreed|asked|said|raised|mentioned)\b|\bas discussed\b|\b(?:today|yesterday)'?s? (?:meeting|call|session)\b|\b(?:our|the|last) (?:meeting|call|session|workshop)\b|\bduring (?:our|the) (?:meeting|call)\b", re.I)
BODY_KEYS = ("bullets", "items", "table", "kpis", "chart")

def leave_behind_problems(spec):
    """A leave-behind goes to the customer as a PDF with no one beside it. It opens with a title slide, every other slide carries body text (a
    heading alone needs a presenter), nothing points at notes or a presenter, and it retells a meeting only when the CSM said what happened."""
    p = spec.get("recap_source")
    if kind_of(spec) != "leave_behind": return ["recap_source is for a leave-behind deck (kind leave_behind)"] if p is not None else []
    out = []; slides = [s for s in spec.get("slides") or [] if s.get("type") != "appendix"]
    if p not in (None, "csm"): out.append('recap_source is "csm" (the CSM told you what the meeting covered) or left out')
    if slides and slides[0].get("type") != "title": out.append("a leave-behind opens with a title slide that says who it is for and what it covers")
    for n, s in enumerate(slides, 1):
        if (s.get("type") or "content") not in ("title", "section") and not any(s.get(k) for k in BODY_KEYS): out.append(f"slide {n}: a leave-behind slide needs body text, a table, tiles or a chart; a heading alone needs someone to present it")
    texts = [t for s in slides for t in slide_texts(s)] + [str(spec.get("footer") or "")]
    pres = sorted({m.group(0).lower() for t in texts for m in PRESENTER.finditer(t)})
    if pres: out.append(f"a leave-behind is read with no presenter and no speaker notes, but the slides say {pres}")
    rec = sorted({m.group(0).lower() for t in texts for m in RECOUNT.finditer(t)})
    if rec and p != "csm": out.append(f"the slides retell a meeting {rec}, and nothing on record says what was discussed: add \"recap_source\": \"csm\" only when the CSM told you what the meeting covered, otherwise write what the facts show and what is proposed")
    return out

def slide_texts(s):
    """Every string a customer reads on one slide (never notes or evidence). The renderer must show all of these and nothing else
    except the page number; the checks read numbers from them."""
    t = [s.get("heading"), s.get("subtitle")] + list(s.get("bullets") or []) + list(s.get("items") or [])
    tb = s.get("table") or {}
    t += list(tb.get("columns") or []) + [c for r in (tb.get("rows") or []) for c in r]
    for k in s.get("kpis") or []: t += [k.get("label"), k.get("value"), k.get("note")]
    ch = s.get("chart") or {}
    t += [ch.get("title"), ch.get("unit"), ch.get("axis_note")] + list(ch.get("categories") or [])
    return [str(x) for x in t if x not in (None, "")]

def _num_text(v): return str(v).rstrip("0").rstrip(".") if isinstance(v, float) else str(v)

def _is_pct(ch): return "%" in str(ch.get("unit") or "") or bool(re.search(r"\bshare\b|\bpercent", str(ch.get("title") or ""), re.I))

def _chart_problems(n, ch):
    out = []; cats, vals = ch.get("categories"), ch.get("values")
    if ch.get("type") not in ("bar", "line"): out.append(f"slide {n}: a chart is a bar or a line chart")
    if not isinstance(cats, list) or not isinstance(vals, list) or len(cats) != len(vals) or not vals: out.append(f"slide {n}: chart must have matching categories and values"); return out
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals): out.append(f"slide {n}: chart values must be numbers"); return out
    if ch.get("type") == "line" and len(vals) < 2: out.append(f"slide {n}: a line chart needs at least two points")
    am = ch.get("axis_min", 0)
    if not isinstance(am, (int, float)) or isinstance(am, bool): out.append(f"slide {n}: axis_min must be a number"); return out
    if ch.get("type") == "bar" and am > 0: out.append(f"slide {n}: a bar chart starts at zero: bar length is the quantity, so a cut-off axis exaggerates a change; remove axis_min, or use a line chart with an axis_note if the zoomed view is the point"); return out
    if am != 0 and not str(ch.get("axis_note") or "").strip(): out.append(f"slide {n}: a chart axis that does not start at zero must say so on the slide: add axis_note, in your words")
    if am > min(vals): out.append(f"slide {n}: axis_min {am} is above the smallest value, which the chart would cut off")
    if _is_pct(ch) and max(vals) > 100: out.append(f"slide {n}: a percentage chart has a value above 100, which a share cannot be: check the values or the unit")
    if min(vals) < 0 and am == 0: out.append(f"slide {n}: a chart with a negative value needs an explicit axis_min (below the smallest value) and an axis_note")
    return out

NO_NAME = {"", "not available", "n/a", "none", "unknown", "tbd"}
def _clean(x): return " ".join(str(x or "").split())
def _quote(t, n=60):
    """The first n characters of a slide's text, quoted, so a refusal names the words it is about."""
    t = _clean(t); return repr(t[:n] + ("..." if len(t) > n else ""))
# Wording that must never reach a customer's file in a footer (K10): internal status, review and draft language.
INTERNAL = re.compile(r"\bdrafts?\b|\bcsm\b|for (?:internal|review)|\binternal\b|not sent|\bstatus\b|\brisks?\b|\bat risk\b|\bscores?\b|\bhealth\b|\bchurn|\bwhite[- ]glove\b|\bsegment\b|\bconfidential\b", re.I)

def deck_names(spec, sheet=None, cfg=None):
    """The two names a footer must carry, exactly as the fact sheet gives them: (csm_name, customer_name, problems). They come from the fact sheet's
    deck_names (the CSM's name from config/personal.local.json or config/company.json csm.name, set in /setup; the customer's company name). With no sheet
    the same two sources are read directly. A missing name is a problem that says what to add; the vendor's name never stands in for it."""
    dn = (sheet or {}).get("deck_names") or {}
    csm = _clean(dn.get("csm_name"))
    if not csm:
        if cfg is None:
            from common import company; cfg = company() or {}
        csm = _clean((cfg.get("csm") or {}).get("name"))
    cust = _clean(dn.get("customer_name")) or _clean((sheet or {}).get("account_name")); aid = spec.get("account_id")
    if not cust and aid:
        rec = ROOT / f"data/accounts/{aid}.json"
        if rec.is_file():
            try: cust = _clean(json.loads(rec.read_text(encoding="utf-8")).get("name"))
            except (ValueError, AttributeError): cust = ""
    out = []
    if csm.lower() in NO_NAME: out.append("no CSM name on file, so the footer cannot say who prepared the deck: add your name (run /setup and answer csm_name, or set csm.name in config/company.json) and run again. The agent writes the footer from that name; the company's name never stands in for it")
    if cust.lower() in NO_NAME: out.append("the customer's company name is not available (no account_name on the fact sheet, no name on the account record), so the footer cannot say who the deck is for: run scripts/fact_sheet.py --account <id> or add the name to the account's record, then run again")
    return csm, cust, out

def footer_text(spec, sheet=None, cfg=None):
    """The footer of every slide, exactly as the engagement-drafter wrote it in the deck's "footer" (no code ever writes or completes one).
    Returns (text or None, problems). The footer must exist, carry the CSM's name and the customer's company name exactly as the fact sheet's deck_names
    give them, use no internal wording, and state no figure that is not in the deck_names fact or a fact listed in "footer_evidence"."""
    csm, cust, out = deck_names(spec, sheet, cfg)
    f = spec.get("footer")
    if not isinstance(f, str) or not _clean(f):
        return None, out + ["the deck has no footer: the engagement-drafter writes one for every deck (a short line for the customer's file that names the CSM and the customer company exactly as the fact sheet's deck_names fact gives them); no script writes one"]
    f = _clean(f); low = f.lower()
    if csm.lower() not in NO_NAME and csm.lower() not in low: out.append(f"the footer does not carry the CSM's name exactly as the fact sheet gives it ({csm!r})")
    if cust.lower() not in NO_NAME and cust.lower() not in low: out.append(f"the footer does not carry the customer's company name exactly as the fact sheet gives it ({cust!r})")
    hits = sorted({m.group(0).lower() for m in INTERNAL.finditer(f)})
    if hits: out.append(f"the footer uses internal wording {hits}: it is on a customer's file; write a plain line for the customer that says who prepared the deck for whom")
    if sheet is not None:
        facts = {x["id"]: x for x in sheet.get("facts", [])}; cited = [i for i in (spec.get("footer_evidence") or []) if i in facts]
        names_ids = [x["id"] for x in sheet.get("facts", []) if x.get("kind") == "deck_names"]
        allowed = set().union(set(), *[nums(facts[i]["text"]) for i in cited + names_ids])
        stray = sorted(nums(f) - allowed)
        if stray: out.append(f"the footer states figures {stray} that are not in a fact it cites: list the fact ids in the deck's footer_evidence, or leave the figure out")
    return (None if out else f), out

def footer_problems(spec, sheet=None, cfg=None):
    """Hook for check K10 and problems(): everything wrong with the footer the drafter wrote (missing, a name not exactly as given, a figure with no
    cited fact, internal wording), and a missing CSM or customer name with what to add."""
    return footer_text(spec, sheet, cfg)[1]

def kind_problems(spec, kinds=None):
    """K1: the kind is known and the slide count is in that kind's range (config/deck_kinds.json); appendix slides are CSM copy only and come last."""
    out = []; slides = spec.get("slides") or []; kinds = kinds or load_kinds()[0]; kind = kind_of(spec)
    if kind not in kinds: out.append(f"kind must be one of {sorted(kinds)}")
    else:
        lo, hi = kinds[kind]["slides"]; body = [s for s in slides if s.get("type") != "appendix"]; app = len(slides) - len(body)
        if not lo <= len(body) <= hi: out.append(f"a {kind} deck has {lo} to {hi} slides; this has {len(body)}")
        if app > kinds[kind]["appendix_max"]: out.append(f"a {kind} deck may carry at most {kinds[kind]['appendix_max']} appendix slides (CSM copy only); this has {app}")
        if any(s.get("type") == "appendix" for s in slides[:len(body)]) and app: out.append("appendix slides come last")
    return out

def number_problems(spec, sheet):
    """K3: every number on a slide (heading, bullet, table cell, KPI tile, chart value) is in a fact that slide cites, and that fact is customer-safe
    (the CSM-only appendix may use any fact). Needs the fact sheet; without one nothing can be checked."""
    out = []; slides = spec.get("slides") or []; facts = {f["id"]: f for f in (sheet or {}).get("facts", [])}
    for n, s in enumerate(slides, 1):
        ty = s.get("type") or "content"; ch = s.get("chart")
        shown = nums(re.sub(r"\bF\d{1,3}\b", " ", " ".join(slide_texts(s)))) | {_num_text(v) for v in (ch or {}).get("values", []) if isinstance(v, (int, float))}
        if sheet is not None:
            unknown = [i for i in s.get("evidence", []) if i not in facts]
            if unknown: out.append(f"slide {n} ({_quote(s.get('heading'))}): evidence ids {unknown} are not on the fact sheet: use ids from this account's fact sheet, or remove them")
            unsafe = [] if ty == "appendix" else [i for i in s.get("evidence", []) if i in facts and not facts[i]["customer_safe"] and nums(facts[i]["text"]) & shown]
            if unsafe: out.append(f"slide {n} ({_quote(s.get('heading'))}): uses figures from facts that are not customer-safe: {unsafe}: take the figure out, or move the slide to the CSM appendix")
            allowed = set().union(*[nums(facts[i]["text"]) for i in s.get("evidence", []) if i in facts]) if s.get("evidence") else set()
            if ch and ch.get("axis_min"): allowed |= {_num_text(ch["axis_min"])}      # the baseline the agent states is layout, not a claim
            stray = sorted(shown - allowed)
            if stray:
                where = "; ".join(f"{_quote(t)}" for t in dict.fromkeys(t for t in slide_texts(s) if nums(t) & set(stray)))
                out.append(f"slide {n}: numbers {stray} are not in the facts listed as this slide's evidence (in {where or _quote(s.get('heading'))}): add the fact id to the slide's evidence, or remove the figure")
    return out

def problems(spec, sheet=None, has_open_risk=False, kinds=None):
    out = []; slides = spec.get("slides") or []; kinds = kinds or load_kinds()[0]; kind = kind_of(spec)
    if not spec.get("intent"): out.append("no intent line")
    if spec.get("shape") not in SHAPES: out.append(f"shape must be one of {sorted(SHAPES)}")
    out += footer_problems(spec, sheet) + purpose_problems(spec) + leave_behind_problems(spec)
    out += kind_problems(spec, kinds)
    if spec.get("shape") == "Grow" and has_open_risk: out.append("the growth conversation is closed for this account (see the fact sheet's Account status line): the deck may be Fix, Prove, Prepare or Recover, not Grow")
    facts = {f["id"]: f for f in (sheet or {}).get("facts", [])}
    titles = [n for n, s in enumerate(slides, 1) if s.get("type") == "title"]
    if titles and (titles != [1]): out.append("a title slide is the first slide, and there is only one")
    for n, s in enumerate(slides, 1):
        ty = s.get("type") or "content"
        if ty not in ALL_TYPES: out.append(f"slide {n}: type must be one of {sorted(ALL_TYPES)}"); continue
        if kind in kinds and ty not in KIND_TYPES[kind]: out.append(f"slide {n}: a {kind} deck has no {ty} slide")
        if ty in CONTENT_TYPES:
            if not s.get("heading") or len(s["heading"].split()) < 3: out.append(f"slide {n}: the heading must state the slide's point in a sentence")
        elif not str(s.get("heading") or "").strip(): out.append(f"slide {n}: a {ty} slide needs a heading")
        if len(_clean(s.get("heading"))) > HEADING_MAX: out.append(f"slide {n}: the heading is {len(_clean(s.get('heading')))} characters ({_quote(s.get('heading'))}): at most {HEADING_MAX}; state the point in one short sentence and put the rest in the body")
        b = s.get("bullets") or []; cap = LIMITS["appendix_bullets"] if ty == "appendix" else LIMITS["bullets"]
        if ty in ("title", "section", "agenda", "table", "kpi", "chart") and b: out.append(f"slide {n}: a {ty} slide carries no bullets")
        if len(b) > cap: out.append(f"slide {n}: at most {'six' if ty == 'appendix' else 'four'} bullets, found {len(b)}")
        if any(words(x) > LIMITS["bullet_words"] for x in b): out.append(f"slide {n}: a bullet is over 25 words")
        for key, allowed in (("items", ("agenda",)), ("table", ("table",)), ("kpis", ("kpi",)), ("subtitle", ("title", "section"))):
            if s.get(key) and ty not in allowed: out.append(f"slide {n}: only a {' or '.join(allowed)} slide has {key}")
        if ty == "agenda":
            it = s.get("items") or []; lo_i, hi_i = LIMITS["agenda_items"]
            if not lo_i <= len(it) <= hi_i: out.append(f"slide {n}: an agenda has {lo_i} to {hi_i} items; this has {len(it)}")
            if any(words(x) > LIMITS["agenda_words"] for x in it): out.append(f"slide {n}: an agenda item is over {LIMITS['agenda_words']} words")
        if ty == "table":
            tb = s.get("table") or {}; cols, rows = tb.get("columns") or [], tb.get("rows") or []
            if not LIMITS["table_cols"][0] <= len(cols) <= LIMITS["table_cols"][1]: out.append(f"slide {n}: a table has {LIMITS['table_cols'][0]} to {LIMITS['table_cols'][1]} columns; this has {len(cols)}")
            if not LIMITS["table_rows"][0] <= len(rows) <= LIMITS["table_rows"][1]: out.append(f"slide {n}: a table has {LIMITS['table_rows'][0]} to {LIMITS['table_rows'][1]} rows; this has {len(rows)}")
            if any(not isinstance(r, list) or len(r) != len(cols) for r in rows): out.append(f"slide {n}: every table row must have one cell per column")
            cells = list(cols) + [c for r in rows if isinstance(r, list) for c in r]
            if any(not str(c).strip() for c in cells): out.append(f"slide {n}: a table cell is empty: leave the row out of the customer slide (the CSM appendix says what is missing)")
            if any(words(c) > LIMITS["cell_words"] for c in cells): out.append(f"slide {n}: a table cell is over {LIMITS['cell_words']} words")
        if ty == "kpi":
            kp = s.get("kpis") or []
            if not 1 <= len(kp) <= LIMITS["kpis"]: out.append(f"slide {n}: a KPI slide has one to four tiles; this has {len(kp)}")
            if any(not str(k.get("label") or "").strip() or not str(k.get("value") or "").strip() for k in kp): out.append(f"slide {n}: every KPI tile has a label and a value")
            if any(words(k.get("label")) > LIMITS["kpi_label_words"] or words(k.get("value")) > LIMITS["kpi_value_words"] or words(k.get("note")) > LIMITS["kpi_note_words"] for k in kp): out.append(f"slide {n}: a KPI tile is too long")
        ch = s.get("chart")
        if ty == "chart" and not ch: out.append(f"slide {n}: a chart slide needs a chart")
        if ch and ty not in ("content", "chart"): out.append(f"slide {n}: only a content or chart slide has a chart")
        if ch: out += _chart_problems(n, ch)
    out += number_problems(spec, sheet) + customer_slide_problems(spec)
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
                 "accent": ACCENT, "template": None, "layout": LAYOUT}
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
    The theme may change fonts, colours, layout and a .pptx template whose first layout is used; nothing else. It carries no footer: the footer is
    the drafter's, in the deck (a "footer" key left in an older theme file is ignored)."""
    p = Path(path) if path else ROOT / THEME
    if not p.is_file(): return DEFAULT_THEME, f"deck theme {p.name} not found: using the default look"
    try:
        t = json.loads(p.read_text(encoding="utf-8")); ov, bnote = _brand_overlay(t, p); t = {**t, **{k: v for k, v in ov.items() if not k.startswith("_") and k != "values_status"}}; th = {k: ({**DEFAULT_THEME[k], **(t.get(k) or {})} if isinstance(DEFAULT_THEME[k], dict) else t.get(k, DEFAULT_THEME[k])) for k in DEFAULT_THEME}
        bad = [f"fonts.{k}" for k, v in th["fonts"].items() if not isinstance(v, str) or not v.strip()] + [f"colours.{k}" for k, v in th["colours"].items() if not HEX.match(str(v))] \
            + [f"accent.{k}" for k, v in th["accent"].items() if not HEX.match(str(v))] \
            + (["template"] if th["template"] is not None and not isinstance(th["template"], str) else [])
        bad += [f"layout.{k}" for k, v in th["layout"].items() if k not in LAYOUT or isinstance(v, bool) != isinstance(LAYOUT[k], bool) or not isinstance(v, (int, float, bool))]
        if bad: return DEFAULT_THEME, f"deck theme {p.name} is broken ({', '.join(bad)}): using the default look"
    except (ValueError, AttributeError, TypeError) as e: return DEFAULT_THEME, f"deck theme {p.name} is broken ({e}): using the default look"
    if th["template"] and not (ROOT / th["template"]).is_file() and not Path(th["template"]).is_file():
        return {**th, "template": None}, f"deck template {th['template']} not found: using the default slide layout"
    return th, bnote

def _chart(sl, ch, x, y, w, h, accent, Inches, Pt, CategoryChartData, XL_CHART_TYPE):
    data = CategoryChartData(); data.categories = ch["categories"]; data.add_series((ch.get("title") if _is_pct(ch) and str(ch.get("unit") or "").strip() == "%" else ch.get("unit") or ch.get("title")) or "", ch["values"])   # the series is named by the measure, never a bare "%"
    line = ch.get("type") == "line"
    gf = sl.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS if line else XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), data)
    alt = f"{ch.get('title') or 'Chart'}: " + ", ".join(f"{a} {_num_text(b)}{'%' if _is_pct(ch) else ''}" for a, b in zip(ch["categories"], ch["values"]))
    gf._element.nvGraphicFramePr.cNvPr.set("descr", alt[:250])           # alt text for screen readers
    c = gf.chart; c.has_title = True; c.chart_title.text_frame.text = ch.get("title", ""); c.has_legend = False
    c.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(14)
    pl = c.plots[0]; pl.has_data_labels = True
    if not line: pl.gap_width = 80
    am = ch.get("axis_min", 0)
    if _is_pct(ch) and max(ch["values"]) <= 100: c.value_axis.maximum_scale = 100        # a share never passes 100
    if _is_pct(ch): pl.data_labels.number_format = '0.#"%"'; pl.data_labels.number_format_is_linked = False; pl.data_labels.font.size = Pt(14)
    c.value_axis.minimum_scale = am                                       # zero unless the agent states another baseline (and says so on the slide)
    if all(float(v).is_integer() for v in ch["values"]) and max(ch["values"]) <= 10:
        c.value_axis.major_unit = 1; c.value_axis.has_major_gridlines = False
    if line:
        sr = pl.series[0]; sr.smooth = False; sr.format.line.color.rgb = accent; sr.format.line.width = Pt(3)
        sr.marker.format.fill.solid(); sr.marker.format.fill.fore_color.rgb = accent; sr.marker.format.line.color.rgb = accent
    else: pl.series[0].format.fill.solid(); pl.series[0].format.fill.fore_color.rgb = accent

def render(spec, dest, theme=None, notes=True, footer=None, title=None):
    """notes=False is the customer copy: the notes pane stays empty and appendix slides are left out. notes=True is the CSM copy: speaker notes,
    an Evidence line and the appendix. Every word of the body comes from the spec; the only text added is the page number; the footer is the deck's own "footer", printed as written."""
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches, Pt
    from pptx.enum.text import MSO_ANCHOR
    if footer is None:      # the footer is the drafter's, printed as written (its names and wording are checked by problems() and K10); there is no code fallback
        footer = _clean(spec.get("footer")) if isinstance(spec.get("footer"), str) else ""
        if not footer: raise ValueError("deck footer cannot be set: the deck has no footer, and no script writes one; the engagement-drafter writes it")
    th = theme or load_theme()[0]; lay = {**LAYOUT, **(th.get("layout") or {})}; M = lay["margin"]; hf, bf, tpl = th["fonts"]["heading"], th["fonts"]["body"], th.get("template")
    ink, mute, accent = RGBColor.from_string(th["colours"]["ink"]), RGBColor.from_string(th["colours"]["mute"]), RGBColor.from_string(th["accent"].get(spec.get("shape"), th["colours"]["accent_default"]))
    if tpl:
        prs = Presentation(str(ROOT / tpl if (ROOT / tpl).is_file() else tpl)); layout = prs.slide_layouts[0]
        for sid in list(prs.slides._sldIdLst): prs.part.drop_rel(sid.rId); prs.slides._sldIdLst.remove(sid)     # keep the template's look, not its slides
    else: prs = Presentation(); layout = prs.slide_layouts[5]
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    slides = [s for s in spec["slides"] if notes or s.get("type") != "appendix"]; total = len(slides); CW = round(12.4 - M, 3)
    def box(sl, x, y, w, h, text, size, color, bold=False, font=bf):
        tf = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame; tf.word_wrap = True
        r = tf.paragraphs[0].add_run(); r.text = text; r.font.size = Pt(size); r.font.color.rgb = color; r.font.bold = bold; r.font.name = font
        return tf
    def para(p, text, size, color, font, bold=False):
        """Text and formatting on the run, where PowerPoint reads it (a paragraph-level default is ignored by PowerPoint, UI-069)."""
        r = p.add_run(); r.text = text; r.font.size = Pt(size); r.font.color.rgb = color; r.font.name = font; r.font.bold = bold; return r
    def bullets_in(sl, x, y, w, h, items, size, prefix="• "):
        tf = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE      # centred in the body band
        for i, b in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); para(p, prefix + b, size, ink, bf); p.space_after = Pt(14 if size <= 20 else 20)
        return tf
    def fit_body(items, width, size, floor=None):
        """Body text as large as the box allows, never below MIN_PT body: the slide is read from the back of a room."""
        floor = floor or MIN_PT["body"]
        while size > floor and sum(wrapped_lines("• " + b, size, width) for b in items) * size * 1.2 / 72 + 0.1 * len(items) > BODY_H - 0.3: size -= 2
        return size
    def rect(sl, x, y, w, h, rgb):
        sh = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)); sh.fill.solid(); sh.fill.fore_color.rgb = rgb; sh.line.fill.background(); return sh
    for n, s in enumerate(slides, 1):
        ty = s.get("type") or "content"
        sl = prs.slides.add_slide(layout)
        if tpl:                                                                     # a template layout may carry placeholders the deck does not fill
            for ph in [p for p in sl.placeholders if p.placeholder_format.type not in (1, 3)]: ph._element.getparent().remove(ph._element)
        ttop = {"title": 1.9, "section": 2.5}.get(ty, lay["title_top"]); tsize = lay["title_size"] + (8 if ty in ("title", "section") else 0)
        kind_ = kind_of(spec)
        if kind_ == "leave_behind":                                                # each kind has its own look at a glance (UI-076): a leave-behind carries a band across the top
            bar = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(0.16)); bar.fill.solid(); bar.fill.fore_color.rgb = accent; bar.line.fill.background()
        elif kind_ == "meeting":                                                   # a meeting deck carries a thin side bar
            bar = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.12), prs.slide_height); bar.fill.solid(); bar.fill.fore_color.rgb = accent; bar.line.fill.background()
        elif lay["accent_bar"]: bar = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.28), prs.slide_height); bar.fill.solid(); bar.fill.fore_color.rgb = accent; bar.line.fill.background()
        else:                                                                  # a short accent rule above the heading instead of a full-height bar: one restrained use of colour
            bar = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(M), Inches(ttop - 0.25), Inches(0.9), Inches(0.06)); bar.fill.solid(); bar.fill.fore_color.rgb = accent; bar.line.fill.background()
        t = sl.shapes.title
        if t is None: t = sl.shapes.add_textbox(0, 0, 1, 1); t.text_frame.word_wrap = True                  # a template layout with no title placeholder
        t.left, t.top, t.width, t.height = Inches(M), Inches(ttop), Inches(round(12.6 - M, 3)), Inches(2.3 if ty in ("title", "section") else 1.5)
        t.text_frame.word_wrap = True; t.text_frame.vertical_anchor = MSO_ANCHOR.TOP          # top-anchored: a long title grows downwards, never up over the accent bar
        if len(s["heading"]) > 70 and ty in ("title", "section"): tsize -= 6
        t.text_frame.text = ""; pt = t.text_frame.paragraphs[0]; pt.alignment = 1; para(pt, s["heading"], tsize, ink, hf, bold=lay["title_bold"])
        if notes:                                                                  # every internal slide says so, in a red strip across the top
            bn = rect(sl, 0, 0, 13.333, 0.34, RGBColor.from_string("B91C1C")); tfb = bn.text_frame; tfb.vertical_anchor = MSO_ANCHOR.MIDDLE
            para(tfb.paragraphs[0], INTERNAL_BANNER, 12, RGBColor.from_string("FFFFFF"), bf, bold=True); tfb.paragraphs[0].alignment = 2
        ch = s.get("chart"); width = 6.1 if (ch and ty != "chart") else CW
        if ty in ("title", "section"):
            if s.get("subtitle"): box(sl, M, ttop + 2.3, CW, 1.0, s["subtitle"], lay["body_size"], mute)
        elif ty == "agenda":
            its = s.get("items") or []; bullets_in(sl, M, BODY_TOP, CW, BODY_H, its, fit_body(its, CW, lay["body_size"] + 8))
        elif ty == "table":
            tb = s["table"]; cols, rows = tb["columns"], tb["rows"]
            fs = MIN_PT["table"] + (4 if len(rows) <= 4 and len(cols) <= 4 else 2 if len(rows) <= 6 and len(cols) <= 5 else 0)   # fewer cells, bigger type
            rh = 0.75 if len(rows) <= 4 else 0.62 if len(rows) <= 6 else 0.5; cw_ = CW / len(cols)
            need = lambda f: [max(rh, max(wrapped_lines(str(t), f, cw_ - 0.2, i == 0) * f * 1.2 / 72 + 0.15 for t in r)) for i, r in enumerate([cols] + rows)]   # wrapped cells make a row taller
            while fs > MIN_PT["table"] and sum(need(fs)) > BODY_H: fs -= 2                                   # bigger type only while the table still fits the band
            hs = need(fs); th_ = sum(hs); ty0 = BODY_TOP + max(0.0, (BODY_H - th_) / 2)      # the table sits in the middle of the band
            gf = sl.shapes.add_table(len(rows) + 1, len(cols), Inches(M), Inches(ty0), Inches(CW), Inches(th_)); tbl = gf.table
            for row_, h_ in zip(tbl.rows, hs): row_.height = Inches(h_)
            for r_i, row in enumerate([cols] + rows):
                for c_i, text in enumerate(row):
                    cell = tbl.cell(r_i, c_i); cell.text = ""; cell.fill.solid(); cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                    cell.fill.fore_color.rgb = accent if r_i == 0 else RGBColor.from_string("FFFFFF" if r_i % 2 else "F1F5F9")
                    para(cell.text_frame.paragraphs[0], str(text), fs, RGBColor.from_string("FFFFFF") if r_i == 0 else ink, bf, bold=r_i == 0)
        elif ty == "kpi":
            kp = s["kpis"]; gap = 0.3; tw = round((CW - gap * (len(kp) - 1)) / len(kp), 3); ky = BODY_TOP + 0.5      # tiles are 3.3 in tall: centred in the band
            for i, k in enumerate(kp):
                x = M + i * (tw + gap); rect(sl, x, ky, tw, 0.05, accent)
                vtf = box(sl, x, ky + 0.2, tw, 1.0, str(k["value"]), fit_kpi_pt(str(k["value"]), tw), accent, bold=True, font=hf)   # shrunk to stay on one line: never onto its label
                box(sl, x, ky + 1.3, tw, 1.1, str(k["label"]), MIN_PT["kpi_label"] + 2, ink)
                if k.get("note"): box(sl, x, ky + 2.5, tw, 1.1, str(k["note"]), MIN_PT["kpi_note"], mute)
        elif ty == "chart":
            _chart(sl, ch, M, 2.2, CW, 4.2, accent, Inches, Pt, CategoryChartData, XL_CHART_TYPE)
            if ch.get("axis_note"): box(sl, M, 6.4, CW, 0.4, ch["axis_note"], MIN_PT["caption"], mute)
        else:                                                                       # content and appendix: bullets, with an optional chart beside them
            bl = s.get("bullets") or []; bullets_in(sl, M, BODY_TOP, width, BODY_H, bl, fit_body(bl, width, lay["body_size"] + (2 if ch else 8), MIN_PT["body_beside_chart"] if ch else None))
            if ch:
                _chart(sl, ch, 7.1, 2.2, 5.6, 4.3, accent, Inches, Pt, CategoryChartData, XL_CHART_TYPE)
                if ch.get("axis_note"): box(sl, 7.1, 6.45, 5.6, 0.4, ch["axis_note"], MIN_PT["caption"], mute)
        box(sl, M, 6.85, 9.5, 0.4, footer, MIN_PT["footer"], mute)
        box(sl, 11.6, 6.85, 1.2, 0.4, f"{n} / {total}", MIN_PT["footer"], mute)
        if notes and s.get("notes"): sl.notes_slide.notes_text_frame.text = s["notes"] + "\n\nEvidence: " + ", ".join(s.get("evidence", []))
    if title: prs.core_properties.title = title                                    # the PDF's title: the customer's name, never an internal id
    prs.core_properties.author = ""
    prs.save(dest)

CUSTOMER_DIR = "for-customer"
def customer_file_stem(cust_name, dest_stem, account_id):
    """The name the customer sees on the file: the customer's company name, then what the deck is (the part of the working name after the account id). Never the account id.
    The working files keep their id-first names because deliver, today, plain and the board find a deck by them; this is a copy beside them under for-customer/."""
    what = dest_stem[len(account_id):].lstrip("-_ ") if account_id and dest_stem.startswith(str(account_id)) else dest_stem
    clean = lambda t, n: re.sub(r"\s+", " ", re.sub(r"[^\w.,' ()&+-]", " ", str(t))).strip(" .-")[:n].strip(" .-")      # \w keeps accented and non-Latin names; capped well under 255 bytes
    return f"{clean(cust_name, 60) or 'Deck'} - {clean(what, 60) or 'deck'}"

def write_customer_copies(dest, cust_name, account_id, pdf=None):
    """Copy the customer .pptx (and the .pdf made in this run) to <day folder>/for-customer/<Customer name> - <deck>.pptx|pdf. Returns the paths written.
    Only the customer copy is ever copied; the CSM copy (.csm.pptx) is not. for-customer/owners.json records which account each name was made for: a file made
    for another account is never overwritten (two customers can share a name), the new one gets " (2)", " (3)" ... in its name (CLAUDE.md Never 6)."""
    dest = Path(dest)
    if dest.name.endswith(".csm.pptx"): return []
    d = dest.parent / CUSTOMER_DIR; d.mkdir(exist_ok=True); base = customer_file_stem(cust_name, dest.stem, account_id); out = []
    mf = d / "owners.json"
    try: owners = json.loads(mf.read_text(encoding="utf-8"))
    except (OSError, ValueError): owners = {}
    stem, k = base, 1
    while owners.get(stem, str(account_id)) != str(account_id) or (stem not in owners and (d / (stem + ".pptx")).is_file()): k += 1; stem = f"{base} ({k})"    # a file with no record is treated as another account's
    owners[stem] = str(account_id); mf.write_text(json.dumps(owners, indent=1, sort_keys=True), encoding="utf-8")
    for src, ext in ((dest, ".pptx"), (pdf, ".pdf")):            # only a PDF made in this run: an older one beside the deck is stale
        t = d / (stem + ext)
        if src and Path(src).is_file(): shutil.copy(src, t); out.append(t)
        elif t.is_file(): t.unlink()
    return out

def to_pdf(pptx):
    """The customer copy as a PDF (LibreOffice headless). Returns (pdf path or None, message). Never refuses a deck and never fakes a PDF:
    without LibreOffice it says so and the .pptx stays the deliverable."""
    pptx = Path(pptx)
    if pptx.name.endswith(".csm.pptx"): return None, "refused: a PDF is made from the customer copy only, never the CSM copy"
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice: return None, "LibreOffice (soffice) is not installed: no PDF written; the .pptx is the deliverable"
    try:
        with tempfile.TemporaryDirectory() as t:
            subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", t, str(pptx)], check=True, capture_output=True, timeout=180)
            src = Path(t) / (pptx.stem + ".pdf"); out = pptx.with_suffix(".pdf"); shutil.copy(src, out)
    except (subprocess.SubprocessError, OSError) as e: return None, f"the PDF could not be made ({type(e).__name__}): no PDF written; the .pptx is the deliverable"
    return out, f"wrote {out}"

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    args = [a for a in sys.argv[1:] if a != "--pdf"]; want_pdf = "--pdf" in sys.argv[1:]
    if "--help" in args or "-h" in args or len(args) != 1: sys.exit("usage: render_deck.py decks/<run date>/<account_id>-<slug>.deck.json [--pdf]\n" + __doc__.split("Spec:")[0].split("\n", 1)[1].strip())
    src = Path(args[0]).resolve(); require(src, "/prep <account> deck (it writes the deck into decks/<run date>/)")
    spec = read_json_or_stop(src, "run the deck step again so it writes a new deck file, then render that one")
    want_pdf = want_pdf or kind_of(spec) == "leave_behind"      # a leave-behind goes out as a PDF: always make it (PDF first)
    day = re.search(r"\d{4}-\d{2}-\d{2}", str(src)); aid = spec.get("account_id")
    sheet_path = ROOT / f"drafts/{day.group(0) if day else ''}/{aid}.facts.json"
    sheet = json.loads(sheet_path.read_text(encoding="utf-8")) if sheet_path.is_file() else None
    if sheet is None and not day:
        sys.exit(f"STOP: {src.relative_to(ROOT) if src.is_relative_to(ROOT) else src} is not in a dated folder, so its fact sheet cannot be found. "
                 "Keep decks in decks/<run date>/ (for example decks/2026-11-14/<name>.deck.json) and run this again.")
    if sheet is None: sys.exit(f"STOP: fact sheet {sheet_path.relative_to(ROOT)} not found; run scripts/fact_sheet.py --account {aid} first")
    risk = growth_closed(sheet)
    kinds, knote = load_kinds()
    if knote: print(f"note: {knote}")
    bad = problems(spec, sheet, risk, kinds)
    if bad:
        for b in bad: print(f"deck problem: {b}")
        sys.exit(1)
    theme, note = load_theme()
    if note: print(f"note: {note}")
    dest = src.with_name(src.name.replace(".deck.json", ".pptx")); csm = dest.with_name(dest.stem + "-INTERNAL.csm.pptx")      # the word INTERNAL is in the name and in a banner on every slide; .csm.pptx stays the suffix every script tests for
    foot, _ = footer_text(spec, sheet)
    csm_n, cust_name, _ = deck_names(spec, sheet); first = _clean((spec["slides"][0] or {}).get("heading"))
    ttl = first if cust_name.lower() in first.lower() else f"{first} - {cust_name}"          # the PDF is titled by the customer's name, never the account id
    render(spec, dest, theme=theme, notes=False, footer=foot, title=ttl); render(spec, csm, theme=theme, notes=True, footer=foot, title="INTERNAL (CSM copy) - " + ttl)
    cust_n = len([s for s in spec["slides"] if s.get("type") != "appendix"]); app_n = len(spec["slides"]) - cust_n
    print(f"rendered {cust_n} slides ({kind_of(spec)} deck) -> {dest.relative_to(ROOT)} (customer copy, no notes, no appendix: the only one that may go to the customer)")
    print(f"                          -> {csm.relative_to(ROOT)} (CSM copy with speaker notes, evidence" + (f" and {count_noun(app_n, 'appendix slide')}" if app_n else "") + ": internal, never attach it). A deck is never sent automatically.")
    pdf = None
    if want_pdf:
        pdf, msg = to_pdf(dest); print(f"pdf: {msg}")
    base_stem = customer_file_stem(cust_name, dest.stem, aid)
    for c in write_customer_copies(dest, cust_name, aid, pdf): print(f"customer-named copy -> {c.relative_to(ROOT)} (same file, named for the customer: this is the one to attach)" + (" - that name was already used for another account, so this one carries a number" if c.stem != base_stem else ""))

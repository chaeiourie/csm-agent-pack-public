#!/usr/bin/env python3
"""Deck checks K1 to K12: the rules a deck must pass before it is shown to the CSM, written once so the draft checks, the tests and a person at a terminal agree.

Nothing here writes a word of a deck. Each check reads the agent's deck spec (decks/<day>/<id>-<slug>.deck.json), the fact sheet, and the customer copy
(<name>.pptx and <name>.pdf beside the spec), and answers ok, fail or warn (warn: something the check needs is not there yet, such as the rendered file).

Which K is new and which gives an existing rule its code (a K never re-implements a rule another check owns, so the two cannot disagree):
  K1  named view of render_deck.kind_problems (the rule the renderer refuses on; D19 includes it), plus leave_behind_problems for a leave-behind (readable with no presenter)
  K2  new: the agent's agenda matches the headings of the slides that follow
  K3  named view of render_deck.number_problems (numbers in a cited, customer-safe fact; D19 includes it)
  K4  extends D24: the customer copy (.pptx, and .pdf when there is one) has no notes, no evidence ids, no appendix text
  K5  new for every deck kind (a renewal-prep meeting deck keeps the renderer's stricter rule, render_deck.purpose_problems)
  K6  named view of the D19b leak check, which reads the whole spec, notes included
  K7  new: a trend slide cites a series fact or says "not assessed: <n> snapshots", and its heading and bars name the same dates
  K8  new: the PDF has as many pages as the customer .pptx has slides
  K9  new, repository-wide: every published sample deck has the agent's plan and a verifier pass beside it, and no CSM copy is published
  K11 new: a product the customer does not own is not named on a customer slide, unless the deck is a Grow deck and the fact sheet says the growth conversation is open
  K13 new: no customer slide says "not available" (that gap goes in the CSM appendix or notes) or shows a plan status (on track, at risk, ...) without its reading
  K12 new, leave-behind only: no placeholder wording, a PDF beside the deck, and a closing slide that says what happens next (a warning when that wording is unclear)
  K10 extends render_deck.footer_problems: the engagement-drafter writes the footer of every deck; it must exist, carry the CSM's name and the customer's company name exactly as the fact sheet's deck_names fact gives them, use no internal wording (draft, CSM, review, status, risk, score, not sent) and state no figure outside a cited fact; a CSM name must be on file

Usage: python3 scripts/deck_checks.py <deck.json> [--facts <facts.json>]    one deck, K1 to K8 and K10 to K12 (needs the draft's facts file for K3)
       python3 scripts/deck_checks.py --published                          K9 over every published sample, and K1 to K10 on each
"""
import json, re, subprocess, sys
from pathlib import Path
from common import ROOT
from common import plural as count_noun
import render_deck as R, plain_copy

OK, FAIL, WARN = "ok", "fail", "warn"
NAMES = {"K1": "K1 the deck's kind is known and its slide count is in range",
         "K2": "K2 the agenda matches the slide headings",
         "K3": "K3 every number is in a cited, customer-safe fact",
         "K4": "K4 the customer copy has no notes, no evidence ids and no appendix",
         "K5": "K5 no price, discount, contract term, roadmap date or legal position on a slide",
         "K6": "K6 no other customer's name anywhere in the deck, notes included",
         "K7": "K7 a trend slide has series facts or says 'not assessed', and its heading and bars name the same dates",
         "K8": "K8 the PDF has the customer .pptx's slide count",
         "K10": "K10 the footer the drafter wrote names the CSM and the customer exactly as the fact sheet gives them: no internal wording, no uncited figure, a CSM name on file",
         "K11": "K11 no product the customer does not own on a customer slide, unless a Grow conversation is open",
         "K13": "K13 no customer slide says 'not available' or shows a plan status without its reading",
         "CC1": plain_copy.CODE_NAME,
         "K12": "K12 a leave-behind has no placeholder wording, a PDF beside it and a closing slide that says what happens next"}

def body_slides(spec): return [s for s in spec.get("slides") or [] if s.get("type") != "appendix"]
def customer_texts(spec): return [t for s in body_slides(spec) for t in R.slide_texts(s)] + [str(spec.get("footer") or "")]

# ---------------------------------------------------------------- K2 the agenda
STOP = set("this that with from your have will what when which their about into over some more than then them they were been also each other here there those these would could should after before".split())
def stems(text): return {re.sub(r"(ing|ed|es|s)$", "", w)[:5] for w in re.findall(r"[a-z]{4,}", (text or "").lower()) if w not in STOP}

def agenda_problems(spec):
    """The agenda is the agent's promise of what the deck covers. Returns (fails, warns). A fail: more items than slides to carry them. A warn: an item shares no
    content word with any later heading, which a script cannot tell from a fair paraphrase; the verifier answers it (is it taken up by a slide, whatever the wording?)."""
    slides = body_slides(spec); out = []; warn = []
    for n, s in enumerate(slides, 1):
        if s.get("type") != "agenda": continue
        later = [x for x in slides[n:] if x.get("type") not in ("agenda", "title")]
        items = s.get("items") or []
        if len(items) > len(later): out.append(f"slide {n}: the agenda lists {len(items)} items but only {len(later)} slides follow")
        for it in items:
            if not any(stems(it) & stems(x.get("heading")) for x in later):
                warn.append(f"slide {n}: agenda item '{it}' shares no word with any later heading: judge whether a slide takes it up, whatever the wording")
    return out, warn

# ---------------------------------------------------------------- K4 the customer copy
EVIDENCE_ID = re.compile(r"\bF\d+\b")

def pptx_text(path):
    from pptx import Presentation
    out = []
    for sl in Presentation(str(path)).slides:
        t = []
        for sh in sl.shapes:
            if sh.has_text_frame: t.append(sh.text_frame.text)
            if getattr(sh, "has_table", False) and sh.has_table: t += [c.text for r in sh.table.rows for c in r.cells]
        notes = sl.notes_slide.notes_text_frame.text if sl.has_notes_slide else ""
        out.append(("\n".join(t), notes))
    return out

def pdf_pages(path):
    """(page count, [text of each page] or None when pdftotext is absent)."""
    try:
        n = int(re.search(r"^Pages:\s+(\d+)", subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=60).stdout, re.M).group(1))
    except Exception:
        n = len(re.findall(rb"/Type\s*/Page\b", Path(path).read_bytes()))
    try:
        txt = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, timeout=60).stdout
        return n, txt.split("\f")[:n]
    except Exception:
        return n, None

def customer_copy_problems(spec, cp, pdf=None):
    """Returns (problems, note). cp is <name>.pptx; pdf is <name>.pdf or None. note says what could not be checked."""
    if cp is None or not Path(cp).is_file(): return [], f"{Path(cp).name if cp else 'the customer .pptx'} not rendered yet: run scripts/render_deck.py"
    out = []; slides = pptx_text(cp)
    for i, (txt, notes) in enumerate(slides, 1):
        if notes.strip(): out.append(f"slide {i} of {Path(cp).name} carries speaker notes")
        if EVIDENCE_ID.search(txt): out.append(f"slide {i} of {Path(cp).name} shows an evidence id {sorted(set(EVIDENCE_ID.findall(txt)))}")
    app = [s for s in spec.get("slides") or [] if s.get("type") == "appendix"]
    alltxt = "\n".join(t for t, _ in slides)
    leaked = [s.get("heading") for s in app if s.get("heading") and s["heading"] in alltxt]
    if leaked or len(slides) != len(body_slides(spec)): out.append(f"the customer .pptx has {len(slides)} slides, the deck has {len(body_slides(spec))} customer slides: the appendix is the CSM's copy only")
    if pdf and Path(pdf).is_file():
        n, pages = pdf_pages(pdf)
        for i, t in enumerate(pages or [], 1):
            if EVIDENCE_ID.search(t): out.append(f"page {i} of {Path(pdf).name} shows an evidence id")
            if any(s.get("heading") and s["heading"] in re.sub(r"\s+", " ", t) for s in app): out.append(f"page {i} of {Path(pdf).name} carries an appendix heading")
    return out, ""

# ---------------------------------------------------------------- K5 commercial and legal words
CORE = re.compile(r"price|pricing|priced|discount|% off|\bquote\b|invoice|contract|\bpayment terms?\b|\bterms? and conditions\b|rebate|roadmap|release date|will ship|"
                  r"\bcoming (?:in|this|next) (?:q\d|quarter|month|year)|legal|liabilit|indemni|guarantee|\bSLA\b|[£$€]", re.I)

def commercial_problems(spec):
    texts = customer_texts(spec); hits = sorted({m.group(0).lower() for t in texts for m in CORE.finditer(t)})
    out = [f"a customer slide or the footer carries commercial, roadmap or legal wording {hits}: a deck never states or promises these (CLAUDE.md Never 5)"] if hits else []
    return out + R.purpose_problems(spec)

# ---------------------------------------------------------------- K7 trends
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
def months_in(text): return {MONTHS[w[:3]] for w in re.findall(r"[a-z]+", (text or "").lower()) if w[:3] in MONTHS and (len(w) == 3 or w in
        ("january february march april june july august september october november december sept".split()))}
def years_in(text): return set(re.findall(r"\b20\d\d\b", text or ""))

PERIOD_WORDS = re.compile(r"\b(?:each|every|per) (?:month|week|quarter)\b|\bmonthly\b|\bweekly\b|\bover time\b|\bsince (?:january|february|march|april|may|june|july|august|september|october|november|december)\b", re.I)

def trend_problems(spec, sheet=None):
    from draft_lib import TREND_WORDS
    facts = {f["id"]: f for f in (sheet or {}).get("facts", [])}; out = []
    for n, s in enumerate(body_slides(spec), 1):
        ch = s.get("chart") or {}; text = " ".join(R.slide_texts(s))
        is_trend = bool(TREND_WORDS.search(text) or PERIOD_WORDS.search(text)) or ch.get("type") == "line"      # two readings in a bar chart are not a trend claim
        if not is_trend: continue
        cited = [facts[i] for i in s.get("evidence", []) if i in facts]
        series = [f for f in cited if f.get("kind") in ("monthly", "trend")]
        says = re.search(r"not assessed", text, re.I)
        if sheet is not None and not says:
            if not series: out.append(f"slide {n} shows a trend and cites no series fact (monthly or trend): cite one, or say 'not assessed: <n> snapshots'")
            elif not any(f.get("assessed", True) for f in series): out.append(f"slide {n} shows a trend from a series that is not assessed: say 'not assessed: <n> snapshots' instead")
        if ch:     # the heading and the bars must name the same dates (a verifier once caught a heading from August over bars that began in September)
            cats = " ".join(str(c) for c in ch.get("categories") or []); head = " ".join(str(x or "") for x in (s.get("heading"), ch.get("title"), ch.get("axis_note")))
            hm, cm, hy, cy = months_in(head), months_in(cats), years_in(head), years_in(cats)
            if cm and hm - cm: out.append(f"slide {n}: the heading or chart title names {'a month' if len(hm - cm) == 1 else 'months'} {sorted(hm - cm)} that the chart's bars do not show")
            if cy and hy - cy: out.append(f"slide {n}: the heading or chart title names {'a year' if len(hy - cy) == 1 else 'years'} {sorted(hy - cy)} that the chart's bars do not show")
    return out

# ---------------------------------------------------------------- K10 the footer
INTERNAL = R.INTERNAL      # one list of internal wording, kept in render_deck.py beside the footer rules

def footer_wording_problems(spec, sheet=None):
    """K10: the footer is the drafter's. It exists, names the CSM and the customer exactly as the fact sheet's deck_names fact gives them, uses no
    internal wording, and states no figure that is not in a cited fact. Without a CSM name on file it fails and says what to add."""
    return R.footer_problems(spec, sheet)

# ---------------------------------------------------------------- K11 products the customer does not own
def unowned_product_problems(spec, sheet=None, names=None):
    """A customer slide names no add-on or bundle of ours that this customer does not own. The one exception is a Grow deck while the fact sheet says the growth
    conversation is open (R.growth_closed). The names come from config/company.json products (addons and bundles); who owns what comes from the fact sheet's
    product facts. Returns (fails, note): with no fact sheet nothing can be said, and the note says so (a finding, never a pass)."""
    if sheet is None: return [], "not checked: no fact sheet, so what the customer owns is not known"
    if names is None:
        from common import company
        pr = (company() or {}).get("products") or {}; names = list(pr.get("addons") or []) + list(pr.get("bundles") or [])
    owned = {str(f.get("product") or "").lower() for f in sheet.get("facts", []) if f.get("kind") == "product"}
    if spec.get("shape") == "Grow" and not R.growth_closed(sheet): return [], ""
    out = []
    for n, s in enumerate(body_slides(spec), 1):
        text = " ".join(R.slide_texts(s))
        for p in names:
            if p and p.lower() not in owned and re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", text, re.I):
                out.append(f"slide {n} names {p}, which this customer does not own: name it only on a Grow deck while the fact sheet says the growth conversation is open")
    return out, ""

# ---------------------------------------------------------------- K12 a leave-behind read alone
PLACEHOLDER = re.compile(r"\[[^\]\n]*\]|<[^>\n]+>|\bTBD\b|\bTODO\b|\blorem ipsum\b|\bX{3,}\b|\bplaceholder\b|\binsert [a-z ]{1,30} here\b|\byour name here\b", re.I)
NEXT_WORDS = re.compile(r"\bnext\b|\bwhat happens\b|\bfrom here\b|\bfollow[- ]?up\b|\bgoing forward\b|\bto agree\b|\bwe(?:'ll| will)\b|\bnext steps?\b", re.I)

def leave_behind_read_alone(spec, pdf=None, sheet=None):
    """(fails, warns) for a leave-behind: no placeholder wording on any customer slide or in the footer, a PDF beside the deck (a warning when it is not made yet:
    LibreOffice builds it), and a closing slide that says what happens next (a warning when the wording is unclear: a script cannot tell a fair paraphrase from a gap).
    The draft footer rule is K10's and the presenter wording is K1's, so neither is repeated here."""
    fails, warns = [], []
    slides = body_slides(spec)
    hits = sorted({m.group(0) for t in customer_texts(spec) for m in PLACEHOLDER.finditer(t)})
    if hits: fails.append(f"placeholder wording {hits}: a leave-behind goes out as it is, so every slot must be filled or the line removed")
    if not (pdf and Path(pdf).is_file()): warns.append("no PDF beside the deck yet (LibreOffice is needed): run scripts/render_deck.py --pdf, the PDF is what the customer reads")
    if slides:
        last = slides[-1]; text = " ".join(R.slide_texts(last))
        if not NEXT_WORDS.search(text): warns.append("the closing slide does not clearly say what happens next: a leave-behind is read alone, so end on the next step and who takes it, in roles")
        csm = R.deck_names(spec, sheet)[0]
        if csm and csm.lower() not in R.NO_NAME and csm.lower() not in text.lower(): warns.append(f"the closing slide names no one to reply to (UI-077): the PDF is read alone, so end with a contact line naming {csm}, who prepared it, exactly as the fact sheet gives the name")
    return fails, warns

# ---------------------------------------------------------------- run them
def run(spec, sheet=None, cp=None, pdf=None, leak=None, has_open_risk=False):
    """K1 to K8 and K10 to K12 for one deck: a list of (code, result, detail). leak is a function(text) -> list of other-customer hits (draft_lib.leak_check bound to the account)."""
    res = []
    def add(code, probs, note_warn=""):      # a fail wins; a warn (note_warn) is for the verifier to answer
        res.append((code, FAIL if probs else (WARN if note_warn else OK), "; ".join(probs) or note_warn))
    add("K1", R.kind_problems(spec) + R.leave_behind_problems(spec))
    af, aw = agenda_problems(spec); add("K2", af, "; ".join(aw))
    add("K3", R.number_problems(spec, sheet) if sheet is not None else [], "" if sheet is not None else "not checked: no fact sheet for this deck")
    probs, note = customer_copy_problems(spec, cp, pdf); add("K4", probs, note)
    add("K5", commercial_problems(spec))
    add("K6", leak(json.dumps(spec)) if leak else [], "" if leak else "not checked: no list of other customers to compare with")
    add("K7", trend_problems(spec, sheet))
    kind = R.kind_of(spec)
    if pdf and Path(pdf).is_file() and cp and Path(cp).is_file():
        n, _ = pdf_pages(pdf); m = len(pptx_text(cp)); add("K8", [f"the PDF has {n} pages but the customer .pptx has {m} slides: re-render with scripts/render_deck.py --pdf"] if n != m else [])
    elif kind == "engagement": res.append(("K8", OK, "no PDF is made for an engagement deck"))
    else: res.append(("K8", WARN, "no PDF yet (LibreOffice is needed): run scripts/render_deck.py --pdf before the deck is shown"))
    add("K10", footer_wording_problems(spec, sheet))
    add("K13", R.customer_slide_problems(spec))
    f11, n11 = unowned_product_problems(spec, sheet); add("K11", f11, n11)
    pc = plain_copy.problems("\n".join(customer_texts(spec))); add("CC1", pc)      # customer slides in plain words (separate from K1 to K12)
    if kind == "leave_behind":
        f12, w12 = leave_behind_read_alone(spec, pdf, sheet); add("K12", f12, "; ".join(w12))
    return res

# ---------------------------------------------------------------- K9 published samples
def sample_sets(root=ROOT):
    sets = [p.parent for p in sorted((root / "docs/samples").glob("*/RUN.json"))]
    sets += [p.parent for p in sorted((root / "showcase/examples/agent_runs").glob("*/RUN.json")) if "decks" in json.loads(p.read_text(encoding="utf-8"))]
    return sets

def published_problems(root=ROOT):
    """K9: every published sample deck has the agent's plan, its draft and a verifier pass beside it, was not written by a script, and no CSM copy is published.
    Returns a list of problems."""
    out = []
    for d in sample_sets(root):
        meta = json.loads((d / "RUN.json").read_text(encoding="utf-8")); rel = d.relative_to(root)
        for k in meta.get("decks", []):
            stem, draft = k["stem"], Path(k["draft"]).stem; w = f"{rel}/{stem}"
            plan = d / "plans" / f"{k['account_id']}.plan.md"
            if not plan.is_file() or not re.search(r"^decision:\s*(followed|adapted|departed)\b", plan.read_text(encoding="utf-8"), re.I | re.M): out.append(f"{w}: no plan by the engagement-drafter (a 'Decision:' line) beside the deck")
            if not (d / "drafts" / k["draft"]).is_file(): out.append(f"{w}: the draft {k['draft']} is not published beside the deck")
            v = d / "drafts" / f"{draft}.verdict.json"; vd = json.loads(v.read_text(encoding="utf-8")) if v.is_file() else {}
            if vd.get("verdict") != "pass": out.append(f"{w}: no evidence-verifier pass beside the deck ({vd.get('verdict', 'no verdict file')})")
            elif not any(str(c.get("check", "")).startswith("J1") for c in vd.get("checks", [])): out.append(f"{w}: the verdict has no judgement checks (J1): a script alone does not pass a deck")
            spec_p = d / "decks" / f"{stem}.deck.json"
            if not spec_p.is_file(): out.append(f"{w}: the deck spec is not published"); continue
            sp = json.loads(spec_p.read_text(encoding="utf-8"))
            if not sp.get("intent") or not str(sp.get("why_this_shape") or "").strip(): out.append(f"{w}: the deck spec carries no intent or reason from the agent")
        for p in d.rglob("*.csm.pptx"): out.append(f"{rel}: the CSM copy {p.name} is published")
    return out

def main(argv):
    if argv[:1] == ["--published"]:
        bad = published_problems()
        for b in bad: print("FAIL K9 " + b)
        print("K9 ok: every published sample deck has the agent's plan and a verifier pass" if not bad else f"{count_noun(len(bad), 'K9 problem')}")
        return 1 if bad else 0
    if not argv or not argv[0].endswith(".deck.json"): sys.exit(__doc__)
    dp = Path(argv[0]).resolve(); spec = json.loads(dp.read_text(encoding="utf-8"))
    if "--facts" in argv: fp = Path(argv[argv.index("--facts") + 1])
    else:      # default: the account's own fact sheet for the run day in the deck's path (drafts/<day>/<account_id>.facts.json)
        day = re.search(r"\d{4}-\d{2}-\d{2}", str(dp)); fp = ROOT / f"drafts/{day.group(0) if day else ''}/{spec.get('account_id')}.facts.json"
    sheet = json.loads(fp.read_text(encoding="utf-8")) if fp.is_file() else None
    if sheet is None: print(f"note: no fact sheet at {fp} (pass --facts): K3, K10 and K11 cannot be checked")
    cp = dp.with_name(dp.name.replace(".deck.json", ".pptx")); pdf = cp.with_suffix(".pdf")
    aid = spec.get("account_id"); lk = None
    if aid and (ROOT / f"data/accounts/{aid}.json").is_file():
        import draft_lib; lk = lambda t: draft_lib.leak_check(t, aid)
    res = run(spec, sheet, cp, pdf, lk)
    for code, r, d in res: print(f"{r.upper():5} {NAMES.get(code, code)}" + (f"  -> {d}" if d else ""))
    return 1 if any(r == FAIL for _, r, _ in res) else 0

if __name__ == "__main__": sys.exit(main(sys.argv[1:]))

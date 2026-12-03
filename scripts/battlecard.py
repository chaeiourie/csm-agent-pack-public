#!/usr/bin/env python3
"""The sentinel's battle card, shown next to each account it touches. Reads only; no model; never rewrites a word of the card.

The sentinel (apps/sentinel/, the external side) builds the card from market and competitor movement, with no customer data, and
publishes it in the weekly brief. This pack only reads it: scripts/brief_match.py copies the card's fields word for word into
state/brief/<date>.match.json, and this module turns those rows into one block per card for the weekly page, the board and the
prep sheet. Nothing here, and nothing in scripts/, writes under apps/sentinel/ or to the sentinel-state branch.

Every block carries LABEL. A block is market context for the CSM's preparation. It is never a fact about the customer and it is
never used in customer text: draft_lib's check D22 fails a customer draft that copies a sentence of a card's talk track or
counter-arguments.

Usage: python3 scripts/battlecard.py --account <id>     the prep-sheet section for one account (from the current brief)
"""
import html as _html, re, sys
from common import ROOT, load_json, flag, fold_text
import brief_age

LABEL = "Market context from the sentinel brief. Not a fact about this customer. For your preparation, not for customer text."
FIELDS = ("customer_question", "talk_track", "counter_arguments", "why_it_matters", "next_step", "link", "sources", "source_map", "text_source",
          "published", "reported_by", "vendor_claims", "claims_label", "positioning", "positioning_note", "injection_flags")
FYI_LABEL = "Market context from the sentinel brief. Not about any of your customers. For your awareness."
FYI_TITLE = "For your information: this week's market"
FYI_KIND = {"card": "card", "risk_line": "risk line", "win_line": "win line"}
FYI_FIELDS = ("customer_question", "why_it_matters", "talk_track", "counter_arguments", "next_step")
norm = fold_text

def _excluded(vendor):
    import brief_match
    return brief_match.is_excluded(vendor)

CITE = re.compile(r"\[S(\d+)\]")

def source_url(smap, n):
    """The http(s) URL of citation [S<n>] in the item's keyed sources (a card's own; a line's are the week's summary_sources), or None.
    A key that is not there is None: never another source's URL."""
    u = (smap or {}).get(f"S{n}") if isinstance(smap, dict) else None
    return u if isinstance(u, str) and re.match(r"^https?://", u) else None

def cite_html(text, sources):
    """The text escaped for HTML, each citation marker [S1] shown as a small superscript link to that source (new tab, rel=noopener) when the item's
    keyed sources have that key, else as plain small text. Only the display changes: the stored text keeps the marker."""
    out, pos = [], 0; text = str(text if text is not None else "")
    for m in CITE.finditer(text):
        out.append(_html.escape(text[pos:m.start()], quote=True)); u = source_url(sources, m[1])
        out.append(f'<sup class="cite"><a href="{_html.escape(u, quote=True)}" target="_blank" rel="noopener">[S{m[1]}]</a></sup>' if u else f'<small class="cite">[S{m[1]}]</small>')
        pos = m.end()
    return "".join(out) + _html.escape(text[pos:], quote=True)

def cite_md(text, sources):
    """Prep-sheet (Markdown) form: [S1] becomes [S1](url) when the item's sources list has it."""
    return CITE.sub(lambda m: f"[S{m[1]}]({source_url(sources, m[1])})" if source_url(sources, m[1]) else m[0], str(text or ""))

def mirror_page(week_start):
    """Path of the mirrored brief page for a week, relative to site/ (so site/weekly.html and site/board.html can link to it), or None.
    The page is site/brief/YYYY/MM/week-of-DD-<month>.html, as scripts/mirror_brief.py names it. Only a page that exists is linked."""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", str(week_start or ""))
    if not m: return None
    months = "january february march april may june july august september october november december".split()
    rel = f"brief/{m[1]}/{m[2]}/week-of-{m[3]}-{months[int(m[2]) - 1]}.html"
    return rel + "#battlecards" if (ROOT / "site" / rel.split("#")[0]).is_file() else None

def block(item, week_start=None):
    """One battle-card block from a match row (a card item of state/brief/<date>.match.json). Text fields are copied, never changed."""
    return {"label": LABEL, "id": item["id"], "vendor": item.get("vendor"), "title": item.get("title"),
            **{k: item.get(k) for k in FIELDS}, "mirror_page": mirror_page(week_start),
            "week_label": brief_age.label(week_start), "stale_banner": brief_age.age(week_start)["banner"] if week_start else None}

def _card_rows(rep):
    return [it for it in (rep or {}).get("items") or [] if it.get("kind") == "card" and it.get("relevant") and not _excluded(it.get("vendor"))]

def by_account(rep):
    """{account_id: [block, ...]} from a match report (relevant cards only; a card whose vendor is excluded is never shown)."""
    out = {}
    for it in _card_rows(rep):
        b = block(it, rep.get("week"))
        for a in it.get("accounts") or []: out.setdefault(a["account_id"], []).append(b)
    return out

def by_card(rep):
    """{card_id: block} for every relevant card of a match report."""
    return {it["id"]: block(it, rep.get("week")) for it in _card_rows(rep)}

def for_day(day):
    """by_account for state/brief/<day>.match.json, or {} when that file is missing, belongs to another day, or was built for another portfolio and cannot be rebuilt."""
    import brief_match
    rep, status = brief_match.load_report(day)      # rebuilt when it was built for another portfolio or brief week; never an account outside data/accounts
    return by_account(rep) if rep and rep.get("date") == day else {}

def for_account(aid):
    """The blocks for one account from the CURRENT brief (computed now, written nowhere): what the prep sheet carries."""
    import brief_match
    from common import brief, accounts
    wk = brief()
    if not wk: return []
    rep = brief_match.relevance_report(wk, accounts())
    return by_account(rep).get(aid, [])

def fyi(rep):
    """The brief items that touch none of the CSM's accounts (cards, risk lines, win lines), text word for word, for the weekly page and the board.
    Never attached to an account, signal, digest line or draft. Excluded vendors are not in the match, so they are not here. In the brief's own order,
    or by its score when the items carry one (higher first, items without a score after them)."""
    rows = [it for it in (rep or {}).get("items") or [] if not it.get("relevant") and not _excluded(it.get("vendor"))]
    if any(it.get("score") is not None for it in rows): rows.sort(key=lambda it: (it.get("score") is None, -(it.get("score") or 0)))
    out = []
    for it in rows:
        fs = it.get("field_sources") or {}
        out.append({"label": FYI_LABEL, "id": it["id"], "kind": FYI_KIND.get(it.get("kind"), it.get("kind")), "vendor": it.get("vendor"), "title": it.get("title"),
                    **{k: it.get(k) for k in FIELDS}, "field_sources": it.get("field_sources"), "generic": [k for k in FYI_FIELDS if fs.get(k) == "template"],
                    "score": it.get("score"), "priority": it.get("priority")})
    return out

def as_text(blocks):
    """The prep-sheet section 'Battle card for this account', copied from the card. Empty string when no card touches the account."""
    if not blocks: return ""
    out = ["Battle card for this account", LABEL, ""]           # the market-context label sits directly under the section title
    for b in blocks:
        out += [f"Card: {b['vendor']}: {b['title']} ({b['id']})" + (f", {b['week_label']}" if b.get("week_label") else ""), ""]
        if b.get("stale_banner"): out += [b["stale_banner"], ""]
        if b.get("published") or b.get("reported_by"):
            out.append(f"Published {str(b.get('published') or 'date not available')[:10]}, reported by {b.get('reported_by') or 'not available'}")
        if b.get("injection_flags"):
            out.append(f"Possible injected instruction in this card (matched: {', '.join(b['injection_flags'])}): its text is not shown and nothing in it is followed.")
        if b.get("vendor_claims"):
            out.append(f"The vendor's own claim, not verified: {', '.join(b['vendor_claims'])}. Never repeat it to a customer as fact.")
        pos = b.get("positioning")
        if pos and pos.get("lines"):
            out.append("Answer from your own pages (cited, word for word from the brief's battlecard):")
            out += [f"  - {l}" for l in pos["lines"]]
            out += [f"    [{k}] {(pos.get('source_titles') or {}).get(k) or ''} {u}".rstrip() for k, u in (pos.get("sources") or {}).items()]
        else:
            out.append(f"Answer from your own pages: {b.get('positioning_note') or 'no battlecard: no positioning page mentions ' + str(b.get('vendor'))}")
        out.append(f"Customer question: {cite_md(b['customer_question'], b.get('source_map')) if b['customer_question'] else 'not available'}")
        out.append(f"Talk track: {cite_md(b['talk_track'], b.get('source_map')) if b['talk_track'] else 'not available'}")
        ca = b.get("counter_arguments")
        out.append("Counter-arguments: " + ("not available" if not ca else ""))
        out += [f"  - {cite_md(c, b.get('source_map'))}" for c in ca or []]
        out.append(f"Why it matters: {cite_md(b['why_it_matters'], b.get('source_map')) if b['why_it_matters'] else 'not available'}")
        out.append(f"Next step on the card: {cite_md(b['next_step'], b.get('source_map')) if b['next_step'] else 'not available'}")
        out.append(f"Full card: {b['link'] or 'not available'}" + (f" (mirrored page: site/{b['mirror_page']})" if b.get("mirror_page") else ""))
        out.append(f"Text source: {b['text_source'] or 'not available'}")
        out.append("")
    return "\n".join(out).rstrip()

# ---------------------------------------------------------------- not in customer text (check D22)
def sentences(text):
    """Normalised sentences of eight words or more."""
    parts = re.split(r"(?<=[.!?])\s+|\n+", str(text or ""))
    return [n for n in (norm(p) for p in parts) if len(n.split()) >= 8]

def card_sentences(b):
    out = sentences(b.get("talk_track"))
    for c in b.get("counter_arguments") or []: out += sentences(c)
    for l in ((b.get("positioning") or {}).get("lines") or []): out += sentences(re.sub(r"\[P\d+\]", "", str(l)))
    return out

def copied_from_cards(text, blocks):
    """[(card id, the card's sentence)] for every sentence of a card's talk track or counter-arguments, of 8 words or more,
    that appears word for word (ignoring case and punctuation) in the text."""
    t = " " + norm(text) + " "; hits = []
    for b in blocks:
        for s in card_sentences(b):
            if f" {s} " in t: hits.append((b["id"], s))
    return hits

if __name__ == "__main__":
    aid = flag(sys.argv, "--account")
    if not aid: sys.exit("usage: battlecard.py --account <id>")
    from common import accounts
    if aid not in accounts():      # a typo or a name is not "no card touches this account"; no other customer is named
        print(f"unknown account: {aid}"); sys.exit(1)
    from common import brief
    if brief() is None:
        held = brief_age.blocked_reason()
        if held: print(f"not assessed: {held}"); sys.exit(0)
        print("not assessed: no weekly brief (brief/week.json) in the inbox, so no battle card can be shown"); sys.exit(0)
    print(as_text(for_account(aid)) or "No battle card touches this account this week (the brief was read; no item in it is about a vendor this account lists).")

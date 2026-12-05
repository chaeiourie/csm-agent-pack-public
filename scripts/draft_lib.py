"""Shared machinery for drafts: the file format, the fact sheet, and every mechanical check.

The engagement-drafter writes a draft; the evidence-verifier and the send-gatekeeper judge it.
None of them should have to count, compare strings or look things up by hand, so that work is
here. A model's job is what is left: is this the right thing to say, and is it true in ways a
script cannot see.

Draft file (drafts/<day>/<account_id>-<slug>.md):

    ```json
    { "to": "...", "cc": [], "subject": "...", "account_id": "...", "action_ids": ["..."], "segment": "scale",
      "play": "accounting-sync-renewal", "message_class": "accounting-sync-renewal/v1/en", "deck": null,
      "facts_used": ["F3", "F7"], "web_facts": [{"claim": "...", "url": "..."}],
      "assumptions": [], "csm_must_check": [] }
    ```
    ---
    <the email body, plain text, exactly as it would be sent>

facts_used lists ids from the fact sheet drafts/<day>/<account_id>.facts.json (scripts/fact_sheet.py).
"""
import hashlib, json, re
from datetime import date
from pathlib import Path
from common import ROOT, company, today, load_json, accounts, read_jsonl, parse_date, renewal_inside_no_motion, renewal_motion_unknown, expiring_deps, expansion_triggers, vocab, render_vocab, resources, VOCAB_TOKEN, active_in
from common import plural as count_noun, when_days, before_run
import check_playbooks, status_words as sw, languages as L, plain_copy, draft_extra as X
import no_trace

V = vocab()

REQUIRED = ["to", "subject", "account_id", "action_ids", "segment", "play", "message_class", "facts_used", "csm_must_check"]
URL = re.compile(r"https?://[^\s<>\"')\]]+")
EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
NUM = re.compile(r"\d+(?:[.,]\d+)*")
MONEY_WORDS = re.compile(r"\b(licen[cs]e|licen[cs]es|renewal|renew your contract|invoice|true-up|subscription|contract|quote|purchase)\b", re.I)
SLIDES = re.compile(r"\b(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[- ]slide", re.I)
WORDNUM = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}

def ticket_subject_text(t):
    return ('subject "' + t['subject'] + '"') if t.get('subject') else 'subject not available (the export has no subject column)'


def weekday_text(d):
    """'Saturday 14 November 2026 (a weekend day: "today" and "this week" are read from this date; the CSM may read it on Monday)'. By script, never by a model."""
    d = parse_date(d) if not isinstance(d, date) else d
    if not d: return "not available"
    return f"{d.strftime('%A')} {fmt_date(d)}" + (" (a weekend day: the CSM may read this on Monday, so say a date, never 'today' or 'tomorrow')" if d.weekday() >= 5 else "")

def fmt_date(d):
    d = parse_date(d) if not isinstance(d, date) else d
    return f"{d.day} {d.strftime('%B %Y')}" if d else None

def nums(text):
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(URL.sub(" ", L.fold(text)))}      # full-width digits count as the digits they are

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def request_digest(req):
    """Same digest as scripts/release.py and the guard: the hash of the exact send request."""
    return hashlib.sha256(json.dumps(req, sort_keys=True).encode()).hexdigest()

def parse_draft(path):
    text = Path(path).read_text(encoding="utf-8")
    m = re.match(r"\s*```json\s*\n(.*?)\n```\s*\n-{3,}\s*\n(.*)\Z", text, re.S)
    if not m: raise ValueError("draft must start with a ```json header block, then a line of ---, then the body")
    return json.loads(m.group(1)), m.group(2).strip()

# ------------------------------------------------------------------ internal notes
# drafts/<day>/<account_id>-internal-<play>.md: a short note for a colleague or the CSM's own task list. Same file family as a
# draft (json header, ---, body) with kind "internal_note". It has no recipient and no message class, so it can never become
# a send request, a Gmail draft or a customer email.
INTERNAL_AUDIENCES = ("ae", "support", "marketing", "self")      # marketing: same rules as ae
INTERNAL_REQUIRED = ["kind", "audience", "subject", "account_id", "action_ids", "segment", "play", "facts_used", "csm_must_check"]
INTERNAL_MAX_WORDS = 150
INTERNAL_STEPS = (3, 5)
STEPS_HEADING = re.compile(r"^\s*(?:#+\s*)?Your next steps\b.*$", re.I | re.M)
# "No price, term or discount has been discussed": a claim that something has NOT happened. No fact on the sheet can support it unless it says so.
NEG_CLAIM = re.compile(r"\bno\s+(?:price|pricing|discount|term)s?\b[^.\n]{0,60}?\b(?:discussed|agreed|promised)\b", re.I)
# A claim about what is happening in the customer's business or fleet that no record says ("vans off the road", "teams standing idle", "losing jobs"): a quiet feed or a low
# share is a measure, not that consequence. The phrase must appear in a fact on the sheet that the draft lists, else the draft states a consequence nobody recorded.
SITUATION = re.compile(r"\b(off the road|out of service|standing idle|sitting idle|grounded|laid off|losing (?:jobs|customers|money|business)|out of business|shutting down|shut down|behind schedule|struggling|in trouble|falling apart|can't operate|cannot operate|unable to work)\b", re.I)
def situation_claim_check(text, used, rec, name="N10 no claim about the customer's situation that no listed fact says"):
    heard = " ".join(f"{f['text']} {json.dumps(f.get('evidence') or [])}" for f in used).lower()
    bad = sorted({m.group(1).lower() for m in SITUATION.finditer(text) if m.group(1).lower() not in heard})
    rec(name, "fail" if bad else "ok",
        f"states {bad} but no fact in facts_used says it: say what is measured (the reading, the date) and leave the consequence out, or list the fact that records it" if bad else "")

def neg_claim_check(text, rec):
    hits = [m.group(0) for m in NEG_CLAIM.finditer(text)]
    if hits: rec("N9 no unsupported negative claim (price, discount or term 'not discussed')", "warn", f"found: {hits}: judge that a fact-sheet fact says so; otherwise it is a FAIL: write it as a point for the CSM to confirm, or leave it out")
    else: rec("N9 no unsupported negative claim (price, discount or term 'not discussed')", "ok")

# Words of a commercial promise: ONE list, config/company.json drafts.promise_phrases (also part of drafts.banned_phrases, the customer list).
# Every check that refuses a promise reads it from here; no prompt file spells the lists out (WI-35, prompt audit F6, F15).
PROMISE_WORDS = list(((company() or {}).get("drafts") or {}).get("promise_phrases") or [p for p in ((company() or {}).get("drafts") or {}).get("banned_phrases") or []
                                                                                       if p.lower() in ("discount", "% off", "price", "pricing", "roadmap", "guarantee", "sla")])
QUOTE = re.compile(r"\"([^\"]+)\"|\u201c([^\u201d]+)\u201d")
FACT_REF = re.compile(r"\bF\d+\b")
INTERNAL_SKIPPED = ["D2 recipient (an internal note has no recipient)", "D4b not-customer-safe figures (an internal note may use internal facts, each with its id)",
                    "D7/D7b/D8 pitch and ownership rules for customer copy", "D12 pressure wording", "D15 named individuals (the reader is a colleague)",
                    "D16/D17 customer email length and subject limits (replaced by N2, N3)", "D19/D20/D24 and K1 to K10 deck rules", "greeting, sign-off and unsubscribe rules"]

def is_internal_note(h):
    return isinstance(h, dict) and h.get("kind") == "internal_note"

def split_internal(body):
    """(note, steps_lines): the note is everything before the 'Your next steps' heading; steps are the checklist lines after it."""
    m = STEPS_HEADING.search(body)
    if not m: return body.strip(), None
    steps = [l.strip() for l in body[m.end():].splitlines() if l.strip()]
    return body[:m.start()].strip(), steps

def people_check(text, sheet, used_ids, recipient_email=None):
    """Every person named in a draft or note must come from a fact on the fact sheet that is listed in facts_used.
    Returns (unlisted, unknown): names whose fact is on the sheet but not listed, and names that are on no fact.
    The sender (the CSM signing) and a customer draft's own recipient are not checked: the greeting and signature are not claims."""
    cfg = company(); csm_first = cfg["csm"]["name"].split()[0]
    people = []     # (first, last, fact id)
    for f in sheet["facts"]:
        if f["kind"] in ("contact", "contact_status") and f.get("first_name"):
            if recipient_email and (f.get("email") or "").lower() == recipient_email.lower(): continue
            people.append((f["first_name"], f.get("last_name") or "", f["id"]))
        elif f["kind"] == "ae":
            parts = f["text"].split(": ", 1)[1].split(); people.append((parts[0], " ".join(parts[1:]), f["id"]))
    known_first = {c.get("first_name") for a in accounts().values() for c in a.get("contacts") or [] if c.get("first_name")}
    known_first |= {(a.get("ae_owner") or "").split()[0] for a in accounts().values() if a.get("ae_owner")}
    known_first -= {csm_first, None, ""}
    skip = {(c.get("first_name") or "") for f in sheet["facts"] if f["kind"] == "contact" and recipient_email and (f.get("email") or "").lower() == recipient_email.lower() for c in [f]}
    unlisted, unknown = [], []
    for first in sorted(known_first - skip):
        for m in re.finditer(r"(?<![A-Za-z])" + re.escape(first) + r"(?:\s+([A-Z][A-Za-z'\u2019-]+))?(?![A-Za-z])", text):
            last = m.group(1); shown = f"{first} {last}" if last else first
            before = re.search(r"([A-Za-z][A-Za-z'\u2019-]*)\s+$", text[:m.start()])
            if not last and before and any(p[0] == before.group(1) and p[1] == first for p in people): continue      # the surname of a person on the sheet ("Rory Rudd"), though it is also another customer's first name
            same = [p for p in people if p[0] == first and (not last or not p[1] or p[1] == last)]
            if last and not same and any(p[0] == first for p in people): same = []      # a different surname: not the person on the sheet
            if not same: unknown.append(shown)
            elif not any(p[2] in used_ids for p in same): unlisted.append(f"{shown} (fact {', '.join(p[2] for p in same)})")
    unlisted, unknown = set(unlisted), set(unknown)
    unlisted = {u for u in unlisted if not any(v != u and v.startswith(u.split(" (")[0] + " ") and v.endswith(u[u.index(" ("):]) for v in unlisted)}     # "Dana" alongside "Dana Whitlock": one finding
    return sorted(unlisted), sorted(unknown)

def rec_people(rec, text, sheet, used_ids, recipient_email=None):
    unlisted, unknown = people_check(text, sheet, set(used_ids), recipient_email)
    if unknown: rec("D21 every person named comes from a fact on the sheet", "fail", f"named on no fact: {unknown}. Name only people the fact sheet gives, and list that fact in facts_used.")
    elif unlisted: rec("D21 every person named comes from a fact listed in facts_used", "warn", f"the fact is on the sheet but not listed in facts_used: {unlisted}. Judge whether the name is right for this account, then list the fact.")
    else: rec("D21 every person named comes from a fact listed in facts_used", "ok")

CSM_LABEL = re.compile(r"reported in the CSM(?:'|\u2019)?s note|not a customer quote", re.I)
CSM_ATTRIB = re.compile(r"\b(customer|they|she|he|you|client)\s+(said|says|told|wrote|mentioned|stated)\b", re.I)

def csm_quote_check(text, used, rec):
    """A quote taken from the CSM's note (a csm_note fact in facts_used) must sit near the words "reported in the CSM's note" (or the label)
    and must not be attributed to the customer. A short quote is fine under the 40-word limit."""
    notes = [f for f in used if f.get("kind") == "csm_note"]
    if not notes: return
    norm = lambda t: re.sub(r"\s+", " ", t).strip().lower()
    bad = []
    for m in QUOTE.finditer(text):
        q = m.group(1) or m.group(2)
        if len(q.split()) < 3 or not any(norm(q) in norm(f.get("note_text") or "") for f in notes): continue
        near = text[max(0, m.start() - 220): m.end() + 220]
        if not CSM_LABEL.search(near): bad.append(f"\"{' '.join(q.split()[:8])}...\" has no 'reported in the CSM's note' wording near it")
        elif CSM_ATTRIB.search(text[max(0, m.start() - 80): m.start()]): bad.append(f"\"{' '.join(q.split()[:8])}...\" is attributed to the customer")
    if bad: rec("N8 a quote from the CSM's note says 'reported in the CSM's note' and is not attributed to the customer", "fail", "; ".join(bad))
    elif any(QUOTE.search(text) for _ in [0]): rec("N8 a quote from the CSM's note says 'reported in the CSM's note' and is not attributed to the customer", "ok")

def audience_overlap(path, h):
    """Other internal notes today for the same account and audience: one note per audience, led by the most pressing item."""
    p = Path(path); out = []
    for q in sorted(p.parent.glob("*.md")):
        if q.name == p.name or q.name.endswith((".plan.md", ".prep.md")): continue
        try: h2, _ = parse_draft(q)
        except Exception: continue
        if is_internal_note(h2) and h2.get("account_id") == h.get("account_id") and h2.get("audience") == h.get("audience"): out.append(q.name)
    return out

def check_internal_note(path, h, body, rec):
    """The checks that still make sense for a note a colleague reads. Customer-only checks are listed in INTERNAL_SKIPPED."""
    cfg = company(); aid = h.get("account_id"); a = load_json(f"data/accounts/{aid}.json") if aid else None
    miss = [k for k in INTERNAL_REQUIRED if k not in h]; extra = [k for k in ("to", "cc", "message_class") if k in h]
    rec("N1 header has every required field, kind internal_note, and no recipient or message class", "fail" if miss or extra else "ok",
        "; ".join(x for x in (f"missing: {miss}" if miss else "", f"an internal note must not carry {extra}: it is never a send request" if extra else "") if x))
    if not a: rec("D2 account exists", "fail", f"no account record for {aid}"); return
    rec("N4 audience is ae, support, marketing or self", "ok" if h.get("audience") in INTERNAL_AUDIENCES else "fail", f"audience is {h.get('audience')!r}" if h.get("audience") not in INTERNAL_AUDIENCES else "")
    if h.get("segment") != a["segment"]: rec("D2b segment matches the account record", "fail", f"header says {h.get('segment')}, record says {a['segment']}")
    twin = audience_overlap(path, h)
    if twin: rec("N7 one internal note per account and audience", "warn", f"{', '.join(twin)} is also an internal note for {h.get('audience')} on this account: merge them into one note led by the most pressing item, the others as short lines under it, one ask (a support escalation stays its own note for support)")
    note, steps = split_internal(body); text = f"{h.get('subject', '')}\n{body}"
    leaks = leak_check(text, aid); rec("D3 nothing from any other customer (names, domains, people)", "fail" if leaks else "ok", "; ".join(leaks))
    if h.get("audience") != "self":      # the note goes to a colleague as it is: the CSM's own checklist and the pack's codes stay out of it (WI-35, PD-12)
        boxes = len(re.findall(r"^\s*[-*]\s*\[[ xX]?\]", note, re.M)); codes = sorted(set(re.findall(r"\b(?:[ARQWXE]-\d{2}|T-0[1-9])\b|\bact-[A-Za-z0-9-]+", note)))
        rec("N11 the note to a colleague carries no checklist box and no internal code (the CSM's tasks go under 'Your next steps')", "fail" if boxes or codes else "ok",
            "; ".join(x for x in (f"{count_noun(boxes, 'checklist line')} in the note: move them under 'Your next steps'" if boxes else "",
                                  f"internal codes {codes}: say what happened in plain words" if codes else "") if x))
    words = len(note.split())
    rec(f"N2 the note is at most {INTERNAL_MAX_WORDS} words", "fail" if words > INTERNAL_MAX_WORDS or not note else "ok", f"{words} words" if words > INTERNAL_MAX_WORDS or not note else "")
    lo, hi = INTERNAL_STEPS
    rec(f"N3 a 'Your next steps' checklist of {lo} to {hi} lines follows the note", "ok" if steps and lo <= len(steps) <= hi else "fail",
        "no 'Your next steps' heading" if steps is None else (f"{len(steps)} lines" if not lo <= len(steps) <= hi else ""))
    sheet_path = Path(path).parent / f"{aid}.facts.json"
    if not sheet_path.is_file(): rec("D4 fact sheet present", "fail", f"{sheet_path.name} missing: run python3 scripts/fact_sheet.py --account {aid}")
    else:
        sheet = json.loads(sheet_path.read_text(encoding="utf-8")); by_id = {f["id"]: f for f in sheet["facts"]}
        unknown = [i for i in h.get("facts_used", []) if i not in by_id]; used = [by_id[i] for i in h.get("facts_used", []) if i in by_id]
        rec("D4 every facts_used id exists on the fact sheet", "fail" if unknown else "ok", f"unknown ids: {unknown}" if unknown else "")
        rec_people(rec, text, sheet, h.get("facts_used", []))
        csm_quote_check(text, used, rec)
        allowed = set().union(*[nums(f["text"]) | nums(json.dumps(f.get("evidence") or [])) for f in used]) if used else set()
        pb = check_playbooks.load(h.get("play", "")) or {"sections": {}}
        play_nums = nums(pb["sections"].get("Steps for the CSM", "") + "\n" + pb["sections"].get("Internal tasks", ""))
        clean = lambda t: FACT_REF.sub(" ", t)
        situation_claim_check(f"{h.get('subject', '')}\n{note}", used, rec)
        stray = sorted(X.d6_numbers(clean(f"{h.get('subject', '')}\n{note}"), cfg, nums) - allowed)
        stray_steps = sorted(X.d6_numbers(clean("\n".join(steps or [])), cfg, nums) - allowed - play_nums)
        unlisted = X.unlisted_but_on_sheet(set(stray + stray_steps), sheet, nums, f"{h.get('subject', '')}\n{note}\n" + "\n".join(steps or []), safe_only=False)
        real = sorted({n for n in stray + stray_steps if n not in unlisted})
        d6 = "D6 every number and date in the note comes from a fact listed in facts_used; in the checklist, from a fact or the playbook's steps and internal tasks"
        if real: rec(d6, "fail", f"not traced: {real}. Copy figures from the fact sheet word for word and list the fact ids.")
        elif unlisted: rec(d6, "warn", f"on the fact sheet but not in facts_used: {', '.join(f'{n} is in {i}' for n, i in unlisted.items())}. Add the ids to facts_used in the note header (the one edit the verifier may make), run draft_checks.py again, then answer D6 ok.")
        else: rec(d6, "ok")
        if pb.get("message_type") == "commercial" and a.get("channel_model") != "direct":
            ok = any(re.search(r"partner|distributor", x, re.I) for x in h.get("csm_must_check", []) + (steps or []) + [note])
            rec("D9 a commercial play on a partner-led, distributor or unknown-channel account says to align with the partner first", "ok" if ok else "fail",
                "" if ok else f"channel is {a.get('channel_model')}; the note, checklist or csm_must_check must say to align with {a.get('partner_name') or 'the partner'} before any customer contact")
        calls = [f["id"] for f in used if f["from_call"]]
        if calls and QUOTE.search(text): rec("D10 nothing learned on a call is quoted beyond the limit", "warn", f"facts {calls} come from a call and the note quotes words: judge that no quote is longer than 40 words and that nothing is attributed beyond the evidence")
    long_q = [" ".join((m.group(1) or m.group(2)).split()[:8]) + "..." for m in QUOTE.finditer(text) if len((m.group(1) or m.group(2)).split()) > 40]
    rec("N5 no quotation longer than 40 words", "fail" if long_q else "ok", f"over 40 words: {long_q}" if long_q else "")
    promised = phrase_hits(text, PROMISE_WORDS)
    if promised: rec("D11 words about price, discount, contract term, roadmap, guarantee or SLA", "warn", f"found: {promised}: an internal note may say that nothing on these was discussed. Judge it a FAIL if the note proposes or implies a promise of price, discount, term or roadmap date to the customer.")
    else: rec("D11 words about price, discount, contract term, roadmap, guarantee or SLA", "ok")
    neg_claim_check(text, rec)
    # D13 (competitor named) is not raised for an internal note: a defence note always names the competitor; J3 still judges whether it is characterised (WI-33)
    links = link_check(text, aid, cfg); rec("D14 every link is in config/resources.json or on the customer's own site, written in full", "fail" if links else "ok", "; ".join(links))
    left = re.findall(r"\{\{.*?\}\}|\[CONFIRM[^\]]*\]|<[A-Za-z_ ]+>", text)
    unresolved = [x for x in left if VOCAB_TOKEN.fullmatch(x)]
    if unresolved: rec("D18 placeholders left in the text", "fail", f"{unresolved}: a vocabulary placeholder was not resolved; read the play through scripts/render_playbook.py")
    elif left: rec("D18 placeholders left in the text", "warn", f"{left}: fine for the CSM to complete before pasting")
    if re.search(r"no date given|no date available|date not given", text, re.I):
        rec("N6 no 'no date given' line", "warn", "the note prints 'no date given': when no date is available, leave the 'By when' line out instead")
    if h.get("deck"):      # a review deck travels with an internal note to the CSM (audience self): the deck rules apply to it as to any deck
        sp = Path(path).parent / f"{aid}.facts.json"; sheet = json.loads(sp.read_text(encoding="utf-8")) if sp.is_file() else None
        deck_n = deck_checks(h, aid, sheet, a["segment"], rec)
        plan = Path(path).parent / f"{aid}.plan.md"
        said = [WORDNUM.get(x.lower(), int(x) if x.isdigit() else None) for x in SLIDES.findall(body + ("\n" + plan.read_text(encoding="utf-8") if plan.is_file() else ""))]
        wrong = sorted({n for n in said if n is not None and n not in (deck_n or {0})})
        if said: rec("D20 the slide count stated in the plan and the note matches the deck", "fail" if wrong else "ok", f"text says {wrong} slides; the deck has {sorted(deck_n) if deck_n else 'no deck file'}" if wrong else "")

def send_request(header, body):
    return {"to": [header["to"]], "subject": header["subject"], "body": body}

def day_of(path):
    m = re.search(r"(\d{4}-\d{2}-\d{2})", str(path))
    return m.group(1) if m else today().isoformat()

# ------------------------------------------------------------------ fact sheet
NPS_COMMENT_FIELDS = ("nps_comment", "nps_verbatim", "nps_feedback", "nps_text", "nps_survey_comment")
NPS_COMMENT_DATES = ("nps_comment_date", "nps_date", "nps_survey_date")

def watch_facts(aid, day, add, facts):
    """Facts for a quiet-risk watch (docs/GREEN_CHURN.md): the dated evidence behind each indicator the risk-sentinel confirmed (before review: the candidates),
    copied from data/metrics/quiet/<id>.json, where quiet_risk.py computed every days figure. Kinds: watch (the overlay itself), watch_contact (who has been
    silent), watch_support, watch_renewal, watch_indicator, watch_usage (the active-share readings): all internal. None of them is customer copy: the check-in never mentions risk, churn or silence (D25)."""
    q = load_json(f"data/metrics/quiet/{aid}.json")
    if not isinstance(q, dict) or q.get("as_of") != day: return
    rows = []
    for name in (f"{day}.jsonl", f"{day}.candidates.jsonl"):      # the reviewed file when it exists, else the candidates
        if (ROOT / "signals/quiet" / name).is_file():
            rows = [r for r in read_jsonl(ROOT / "signals/quiet" / name) if r.get("account_id") == aid and r.get("status") != "dismissed"]
            break
    ids = sorted({r["trigger_id"] for r in rows if r.get("trigger_id")}); det = {k: v for k, v in (q.get("watch_facts") or {}).items() if k in ids}
    if not ids: return
    src = f"data/metrics/quiet/{aid}.json"
    why = "the quiet-risk watch is internal: for the CSM's and the AE's preparation; the customer hears a value check-in, never risk, churn, silence or a score"
    fam = q.get("families") or []
    add(f"Quiet-risk watch (internal), run {fmt_date(day)}: indicators {', '.join(ids)}; {q.get('points')} points from {len(fam)} families ({', '.join(fam)}); "
        + ("on the watch list if the account is green." if q.get("would_watch") else "not on the watch list (" + "; ".join(q.get("why_not") or []) + ")."),
        src, safe=False, why=why, kind="watch", indicators=ids, points=q.get("points"), families=fam, would_watch=bool(q.get("would_watch")), label="derived")
    for k, v in (q.get("set_aside") or {}).items():
        add(f"{v}.", src, safe=False, why=why, kind="watch_indicator", indicator=k, set_aside=True)
    if q.get("contacts_merged_by_email"):
        add(f"{count_noun(q['contacts_merged_by_email'], 'duplicate contact record')} with the same email were merged before counting.", src, safe=False, why=why, kind="watch_indicator", indicator="contacts")
    cs = q.get("contacts") or []
    if {"Q-01", "Q-06"} & set(ids):
        for c in cs[:8]:
            when = (f"{fmt_date(c['last_activity'])} ({before_run(c['days_ago'])})" if c.get("days_ago") is not None
                    else (f"{fmt_date(c['last_activity'])}, which is after the run date and was not counted" if c.get("after_run_date") else "not available"))
            add(f"Contact activity: {c['name']} ({c.get('role') or 'role blank'}, {c.get('status') or 'status not available'}) last activity {when}", f"{src} contacts",
                safe=False, why=why, kind="watch_contact", indicator="Q-01", name=c["name"], role=c.get("role"), last_activity=c.get("last_activity"), days_ago=c.get("days_ago"))
    d2 = det.get("Q-02")
    if d2 is not None and not d2.get("senior"):
        add(f"No contact with the role Economic Buyer or Executive Sponsor is on record ({d2.get('contacts_on_record')} contacts)", f"{src} watch_facts.Q-02", safe=False, why=why, kind="watch_contact", indicator="Q-02")
    for s in (d2 or {}).get("senior") or []:
        add(f"{s['name']} ({s['role']}) was last in touch on {fmt_date(s['last_activity'])} ({before_run(s['days_ago'])})", f"{src} watch_facts.Q-02", safe=False, why=why,
            kind="watch_contact", indicator="Q-02", name=s["name"], role=s["role"], last_activity=s["last_activity"], days_ago=s["days_ago"])
    d6 = det.get("Q-06")
    if d6: add(f"The newest contact activity is {d6['name']} ({d6['role'] or 'role blank'}) on {fmt_date(d6['last_activity'])} ({before_run(d6['days_ago'])})", f"{src} watch_facts.Q-06", safe=False, why=why,
               kind="watch_contact", indicator="Q-06", name=d6["name"], last_activity=d6["last_activity"], days_ago=d6["days_ago"])
    d4 = det.get("Q-04")
    if d4: add(f"Support: the last ticket was opened on {fmt_date(d4['last_ticket_date'])} ({before_run(d4['last_ticket_days_ago'])}); {d4['prior_count']} tickets were opened in days {d4['quiet_days'] + 1} to {d4['prior_days']} before it",
               f"{src} watch_facts.Q-04", safe=False, why=why, kind="watch_support", indicator="Q-04", last_ticket_date=d4["last_ticket_date"], prior_count=d4["prior_count"])
    d7 = det.get("Q-07")
    if d7:
        enr_safe = next((f["customer_safe"] for f in facts if str(f["source"]).endswith("activation_pct")), True)
        f_, l_ = d7["first"], d7["last"]
        add(f"Active share of {V.live_word} {V.units}: {f_['share']}% on {fmt_date(f_['date'])} ({f_['active']} of {f_['activated']}) to {l_['share']}% on {fmt_date(l_['date'])} ({l_['active']} of {l_['activated']}); a fall of {d7['fall_points']} points while {V.live_share} moved {d7['activation_moved_points']} points (derived)",
            f"{src} watch_facts.Q-07", safe=False, why="part of the watch: a falling active share is internal context, never a line in a check-in", kind="watch_usage", indicator="Q-07", label="derived",
            first_date=f_["date"], first_share=f_["share"], last_date=l_["date"], last_share=l_["share"], fall_points=d7["fall_points"])
    d9 = det.get("Q-09")
    if d9: add(f"Renewal date {fmt_date(d9['renewal_date']) if d9.get('renewal_date') else 'not available'} ({when_days(d9['days_to_renewal'])}); no renewal opportunity on record ({d9['opportunities']} opportunities, as of {fmt_date(d9['records_as_of'])})",
               f"{src} watch_facts.Q-09", safe=False, why=why, kind="watch_renewal", indicator="Q-09", renewal_date=d9.get("renewal_date"), days_to_renewal=d9["days_to_renewal"])
    done = {"Q-02", "Q-04", "Q-06", "Q-07", "Q-09"}
    also = q.get("also_open") or {}
    for r in rows:     # every other indicator: the script's summary and its dated evidence, word for word
        t = r.get("trigger_id")
        if t in done or t == "Q-01" or not r.get("summary"): continue
        e = next(iter(r.get("evidence") or []), {}) or {}
        add(f"Watch {t}: {r['summary']}" + (f" (evidence {_source_words(e)} {e.get('record_id')}, {fmt_date(e.get('date')) or 'date not available'})" if e else "")
            + (f" Same as the open adoption action {', '.join(also[t])}." if also.get(t) else ""), f"signal:{r.get('signal_id')}", safe=False, why=why, kind="watch_indicator", indicator=t)
    r1 = next((r for r in rows if r.get("trigger_id") == "Q-01"), None)
    if r1: add(f"Watch Q-01: {r1['summary']}", f"signal:{r1.get('signal_id')}", safe=False, why=why, kind="watch_indicator", indicator="Q-01")

# The "how we know" rule is for sources the customer did NOT give the CSM directly (a brief card, the web, a third party, another contact, an internal
# score). What a customer told the CSM on a call the CSM was on is the CSM's own conversation: raise it with that contact in your own words; only the
# written customer copy never quotes or cites the recording (WI-35, OQ Top 10).
CALL_WHY = ("said to the CSM on a call: the CSM may raise it with that contact in conversation, in their own words; customer copy never quotes the call "
            "or cites the recording, and it is never repeated to a different contact")

def fact_sheet(aid, day=None):
    """Every fact a draft for this account may state, already formatted, each with an id and its source."""
    cfg = company(); now = today(); day = day or now.isoformat()
    a = load_json(f"data/accounts/{aid}.json"); m = load_json(f"data/metrics/{aid}.json", {})
    if a is None: raise SystemExit(f"unknown account {aid}: it is not in data/accounts/ yet. No full scan is needed: python3 scripts/prepare_account.py --account {aid} "
                                   "reads the exports, computes its figures and writes its fact sheet")
    facts = []
    def _source_words(e):
        """The CSM's own tool for an evidence source ('Zendesk ticket', 'HubSpot record'), never the internal key ('gainsight')."""
        if e.get("system") and not str(e["system"]).startswith("your export"): return str(e["system"])
        try:
            import plain
            return plain.SOURCE_PLAIN.get(e.get("source")) or str(e.get("source") or "record")
        except Exception: return str(e.get("source") or "record")
    def add(text, src, safe=True, why="", from_call=False, kind="fact", **extra):
        facts.append({"id": f"F{len(facts) + 1}", "text": text, "kind": kind, "customer_safe": safe, "not_safe_because": why, "from_call": from_call, "source": src, **extra})
    add(f"Account name: {a['name']}", f"data/accounts/{aid}.json name", kind="account")
    add(f"Sender: {cfg['csm']['name']}, Customer Success, {cfg['company']}" + (f" ({cfg['csm']['email']})" if cfg['csm'].get('email') else " (email not available)"), "config/company.json csm", kind="sender")
    for c in a.get("contacts") or []:
        ok = sw.contact_active(c)
        _nm = " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x) or "name not available"
        _role = f"({c['role']})" if c.get("role") else ""
        _who = " ".join(x for x in (c.get("title"), _role) if x)
        _lg = (c.get("language") or "").strip(); _lgn = L.normalise(_lg) if _lg else ""
        _lang = (f"language on record: {L.NAMES[_lgn]} ({_lgn})" if _lgn else f"language on record: {_lg} (not a language the pack supports)") if _lg else ""
        _line = ", ".join(x for x in (_nm, _who, c.get("email") or "email not available", _lang) if x)
        add(f"Contact: {_line}, status {c.get('status') or 'not available'}", f"data/accounts/{aid}.json contacts",
            safe=ok, why="" if ok else "this contact is not active; never write to them", kind="contact", email=c.get("email"), first_name=c.get("first_name"), last_name=c.get("last_name"), title=c.get("title"), **({"language": _lgn or _lg} if _lg else {}))
        if not ok:      # keep the date they were marked as gone apart from their last activity: the export has only the second
            marked = c.get("status_changed") or c.get("left_date")
            add(f"{c.get('first_name')} {c.get('last_name')} is marked {c.get('status')}. Last recorded activity: {fmt_date(c.get('last_activity')) or 'not available'} (this is the last-activity date, not the date they left). "
                f"Date marked {c.get('status')}: {fmt_date(marked) if marked else 'not available (the export does not carry it)'}", f"data/accounts/{aid}.json contacts {c.get('email')}",
                safe=False, why="this contact is not active; never write to them or about them to the customer", kind="contact_status", email=c.get("email"), first_name=c.get("first_name"), last_name=c.get("last_name"))
    for p in a.get("products_owned") or []:
        add(f"Owns {p['product']}" + (f" ({int(p['quantity'])} {V.units})" if p.get("quantity") else ""), f"data/accounts/{aid}.json products_owned", kind="product", product=p["product"])
    if m.get("activation_pct") is not None:
        add(f"{int(m['activated'])} of {int(m['licensed'])} licensed {V.units} are {V.live_word} ({m['activation_pct']}%), as of {fmt_date(m['telemetry_as_of'])}", f"data/metrics/{aid}.json activation_pct")
    if m.get("active_30d_pct") is not None:
        if m.get("activated") is not None:
            add(f"{int(m['active_30d'])} of {int(m['activated'])} {V.live_word} {V.units} were active {active_in()} ({m['active_30d_pct']}%)", f"data/metrics/{aid}.json active_30d_pct")
        elif m.get("active_30d") is not None and m.get("licensed") is not None:      # one active count, no live count: its share is of licensed (derived)
            add(f"{int(m['active_30d'])} of {int(m['licensed'])} licensed {V.units} were active {active_in()} ({m['active_30d_pct']}%; derived: the export has one active count, "
                f"so the share is of licensed), as of {fmt_date(m['telemetry_as_of'])}", f"data/metrics/{aid}.json active_30d_pct", label="derived")
    g = a.get("gainsight") or {}
    for dep in expiring_deps(cfg):
        field, key, label = dep["field"], dep["key"], dep["name"]
        if g.get(field) and m.get(key) is not None:
            d = m[key]
            add(f"The {label} " + (f"expired on {fmt_date(g[field])} ({abs(d)} days ago)" if d < 0 else f"expires on {fmt_date(g[field])} ({when_days(d)})"), f"data/accounts/{aid}.json gainsight.{field}", expiry_field=field)
    if (a.get("renewal") or {}).get("date"):
        import plain      # WI-04: the fact sheet carries the same renewal sentence as every other surface (plain imports draft_lib, so imported here)
        add(plain.renewal_text(plain.renewal(aid)), f"data/accounts/{aid}.json renewal; data/metrics/{aid}.json renewal_kind",
            safe=False, why="renewal timing is a commercial topic: for the CSM's preparation, not for an automatic message", kind="renewal")
    rk_ = cfg.get("risk") or {}; dtr_ = m.get("days_to_renewal")
    confirmed_none, unknown = renewal_inside_no_motion(a, m, cfg), renewal_motion_unknown(a, m, cfg)
    if confirmed_none or unknown:
        tags = ["inside 90 days"] + (["inside 30 days"] if dtr_ <= rk_.get("renewal_escalate_days", -1) else [])
        for tag in tags:
            for i, line in enumerate(check_playbooks.tagged("renewal-t120", tag)):
                if unknown:
                    pre = "if the renewal is not yet in motion (no renewal record in this file): "
                    line = ("confirm with the AE whether the renewal is in motion; " + pre + line[0].lower() + line[1:]) if tag == "inside 90 days" and i == 0 else pre + line
                    add(f"Playbook renewal-t120, renewal {tag} (renewal {when_days(dtr_)}, motion unknown): {line}", f"playbooks/renewal-t120.md Internal tasks [{tag}]", safe=False,
                        why="a step from the playbook for the CSM and colleagues, conditional because no opportunities source was supplied: for the CSM's preparation and the note to the AE, never customer copy", kind="playbook", playbook="renewal-t120", inside=tag)
                    continue
                add(f"Playbook renewal-t120, renewal {tag} (renewal {when_days(dtr_)}, not yet in motion): {line}", f"playbooks/renewal-t120.md Internal tasks [{tag}]", safe=False,
                    why="a step from the playbook for the CSM and colleagues: for the CSM's preparation and the note to the AE, never customer copy", kind="playbook", playbook="renewal-t120", inside=tag)
    ren_on = bool((a.get("renewal") or {}).get("date")); term, yr = m.get("term_months"), m.get("contract_year")
    if not ren_on: term_text = "Renewal term type: not available (no renewal date on record)"
    elif m.get("is_final_term_year") is None: term_text = "Renewal term type: not available (multi-year term, and the date on record is neither the end of the term nor an anniversary): do not call the date on record the end of the term; confirm it with the AE"
    elif m["is_final_term_year"] is False: term_text = f"Renewal term type: contract anniversary" + (f", year {int(yr)}" if yr is not None else "") + f" of a {int(term) // 12}-year term; the date on record is not the end of the term" + (f" (contract start + term: {fmt_date(m['term_end'])})" if m.get("term_end") else "")
    elif term and term > 12 and m.get("renewal_note"): term_text = f"Renewal term type: treated as the renewal of a {int(term)}-month term because an open Renewal opportunity closes on the date on record; contract start + term gives {fmt_date(m['term_end']) if m.get('term_end') else 'not available'}: confirm the term with the AE"
    elif term and term > 12: term_text = f"Renewal term type: end of a {int(term)}-month term; the date on record is the renewal"
    elif term: term_text = f"Renewal term type: {int(term)}-month term; the date on record is the renewal"
    else: term_text = "Renewal term type: not available (contract term not in the export); the date on record is treated as a renewal, confirm it"
    add(term_text, f"data/metrics/{aid}.json is_final_term_year, term_months", safe=False, why="renewal timing is a commercial topic: for the CSM's preparation", kind="renewal_term")
    if m.get("renewal_note"):
        add(f"Renewal date check: {m['renewal_note']}", f"data/metrics/{aid}.json renewal_note", safe=False, why="a renewal date the AE must confirm: for the CSM's preparation", kind="renewal_check")
    if m.get("next_anniversary") and m.get("renewal_kind") != "anniversary":
        add(f"Next contract anniversary: {fmt_date(m['next_anniversary'])} ({when_days(m['days_to_next_anniversary'])})", f"data/metrics/{aid}.json next_anniversary", safe=False,
            why="an anniversary inside a multi-year term: a value review is due, it is not the renewal", kind="anniversary")
    add(f"Channel: {a.get('channel_model')}" + (f", partner {a['partner_name']}" if a.get("partner_name") else ""), f"data/accounts/{aid}.json channel_model", safe=False, why="internal routing information", kind="channel")
    if a.get("ae_owner") and " ".join(a["ae_owner"].split(" (")[0].lower().split()) != " ".join(str((company() or {}).get("csm", {}).get("name") or "\0").lower().split()): add(f"Account executive: {a['ae_owner'].split(' (')[0]}", f"data/accounts/{aid}.json ae_owner", kind="ae")
    # The CSM's own note is a fact the CSM can cite: what it says is her report about the customer, never the customer's words.
    seen_notes = []
    for n, t in enumerate(a.get("timeline") or []):
        if (t.get("type") or "").strip().lower() != "csm note": continue
        txt = " ".join(x for x in (t.get("subject"), t.get("notes")) if x)
        if not txt: continue
        seen_notes.append(txt)
        add(f"CSM's note, {fmt_date(t.get('date')) or 'date not available'} (record timeline-{t.get('date')}-{n}): {t.get('notes') or t.get('subject')}", "csm_note", safe=False,
            why="the CSM's own report about the customer: cite it as 'reported in the CSM's note'; never attribute it to the customer", kind="csm_note", record_id=f"timeline-{t.get('date')}-{n}", date=t.get("date"), note_text=t.get("notes") or t.get("subject"))
    # What the CSM logged with /log, contact add or handover (data/notes): each entry is its own fact, labelled CSM-reported. It is the CSM's report, never measured data.
    reported = [r for r in a.get("csm_reported") or [] if r.get("text")]
    for r in reported:
        add(f"CSM-reported, {r.get('source') or 'CSM'} ({r.get('kind')}, record {r.get('id')}): {r['text']}. Reported by the CSM, not measured data and not the customer's words.", "csm_note", safe=False,
            why="the CSM's own report, not measured data: cite it only as 'reported in the CSM's note'; any figure in it is the CSM's estimate, never a measured figure; never attribute it to the customer",
            kind="csm_note", csm_reported=True, record_id=r.get("id"), date=r.get("date"), note_text=r["text"])
    note = (a.get("csm_notes") or "").strip()
    for r in reported: note = note.replace(f"{r.get('source')}: {r['text']}", "", 1)      # the record's own entries, removed whole (a note may itself contain " | ")
    if reported: note = re.sub(r"(?:\s*\|\s*){2,}", " | ", note).strip(" |")
    if note and not any(note in c for c in seen_notes):
        # the standing notes field has no date of its own: date it by the timeline entries it repeats, never by the run date
        nd = sorted(str(t.get("date")) for t in a.get("timeline") or [] if t.get("date") and t.get("notes") and str(t["notes"]).strip() and str(t["notes"]).strip() in note)
        add(f"CSM's note, {('from the timeline entry of ' + fmt_date(nd[-1])) if nd else 'undated (the notes field has no date of its own)'} (record csm-notes): {note}", "csm_note", safe=False, why="the CSM's own report about the customer: cite it as 'reported in the CSM's note'; never attribute it to the customer",
            kind="csm_note", record_id="csm-notes", date=nd[-1] if nd else None, note_text=note)
    risk = (load_json(f"state/risk/{day}.json") or {}).get("accounts", {}).get(aid)
    if risk: add(f"Risk score {risk['score']}, band {risk['band']}", f"state/risk/{day}.json", safe=False, why="internal score: never shown or hinted to a customer", kind="internal")
    try:
        import health_status
        hs = health_status.run()[1].get(aid)
        if hs:
            grow = hs["status"] == "green_expansion"
            add(f"Account status: {hs['label']} ({'; '.join(hs['why'])}). Growth conversation: {'OPEN' if grow else 'CLOSED'}" +
                ("" if grow else (f": {hs['parked_expansion']['note']}" if hs.get("parked_expansion") else ": no expansion evidence that reaches the threshold")),
                f"state/health/{day}.json", safe=False, why="internal status: never shown or hinted to a customer. It decides whether a growth conversation or a Grow deck is allowed", kind="status", status=hs["status"])
    except Exception as e:
        add(f"Account status: not available ({type(e).__name__}). Growth conversation: CLOSED", "scripts/health_status.py", safe=False, why="internal status", kind="status", status=None)
    if g.get("health_score"): add(f"Health score {g['health_score']}", f"data/accounts/{aid}.json gainsight.health_score", safe=False, why="internal score: never shown or hinted to a customer", kind="internal")
    # NPS comment: always a fact, so no draft has to guess whether one exists (a negative claim needs a fact). All internal: the CSM decides what to ask.
    ncf = next((k for k in NPS_COMMENT_FIELDS if k in g), None)
    nwhy = "the customer's survey comment is internal here: quote it only after the customer has agreed, and only in its recorded words"
    if ncf is None:
        add("NPS comment: not available (the export has no comment field)", f"data/accounts/{aid}.json gainsight", safe=False, why=nwhy, kind="internal", nps_comment="not_available")
    elif not str(g.get(ncf) or "").strip():
        add("NPS comment: none on record", f"data/accounts/{aid}.json gainsight.{ncf}", safe=False, why=nwhy, kind="internal", nps_comment="none")
    else:
        nd = fmt_date(next((g[k] for k in NPS_COMMENT_DATES if g.get(k)), None) or "") or "date not available"
        words = str(g[ncf]).split(); cut = " ".join(words[:40]) + (" ..." if len(words) > 40 else "")
        add(f"NPS comment on record ({nd}): {cut}", f"data/accounts/{aid}.json gainsight.{ncf}", safe=False, why=nwhy, kind="internal", nps_comment="on_record")
    # signals from the last 30 days, all three analysts
    for kind in ("adoption", "risk", "expansion"):
        for p in sorted((ROOT / f"signals/{kind}").glob("*.jsonl")):
            if p.name.count(".") > 1: continue
            d = parse_date(p.stem)
            if not d or not 0 <= (now - d).days <= 30: continue
            for s in read_jsonl(p):
                if s["account_id"] != aid or s["trigger_id"] in ("R-BAND", "A-09", "R-06"): continue
                edu = s.get("context_class") == "platform_capability_question"
                if s["status"] == "dismissed" and not edu: continue
                call = any(e.get("source") == "transcript" for e in s["evidence"])
                internal = s["agent"] == "risk-sentinel" and not edu
                add(f"[{s['trigger_id']}, {s['severity']}, {p.stem}] {s['summary']}", f"signal:{s['signal_id']}", safe=not internal and not call,
                    why="a risk signal is internal: act on it, never tell the customer we noticed" if internal else (CALL_WHY if call else ""),
                    from_call=call, kind="signal", trigger_id=s["trigger_id"], play=s.get("recommended_play"), evidence=s["evidence"][:4],
                    severity=s["severity"], status=s["status"], scores=s.get("scores"), context_class=s.get("context_class"),
                    uncertainty=s.get("uncertainty") or "", csm_must_check=s.get("csm_must_check") or [])
                tk = {t["id"]: t for t in a.get("tickets") or []}
                for e in s["evidence"]:      # an open P1 or P2 ticket a signal cites: when it was opened and what it is about, once per ticket
                    t = tk.get(str(e.get("record_id"))) if e.get("source") == "tickets" else None
                    if t and sw.norm(t.get("priority")) in ("p1", "p2") and sw.ticket_is_open(t) and sw.open_state_known(a.get("tickets")) and not any(f.get("ticket_id") == t["id"] for f in facts):
                        add(f"Ticket {t['id']} ({t['priority']}, open): opened {fmt_date(t.get('created')) or 'date not available'}, {ticket_subject_text(t)}", f"data/accounts/{aid}.json tickets {t['id']} (cited by signal:{s['signal_id']})",
                            safe=False, why="support-ticket detail found through a risk signal: for the CSM's notes, not for customer copy", kind="ticket", ticket_id=t["id"])
                for e in s["evidence"]:      # the call a signal cites: its id and date, once per call; the timeline record behind a bounced-email or champion-left signal
                    if e.get("source") == "transcript" and e.get("record_id") and e.get("date") and not any(f.get("call_id") == e["record_id"] for f in facts):
                        add(f"Call {e['record_id']} on {fmt_date(e['date'])}", f"data/accounts/{aid}.json calls {e['record_id']} (cited by signal:{s['signal_id']})",
                            safe=False, why="a call the CSM was on: its id and date are for the CSM's notes, never written into customer copy", from_call=True, kind="call", call_id=e["record_id"])
                    if e.get("source") == "gainsight_timeline" and e.get("record_id") and e.get("date") and not any(f.get("timeline_id") == e["record_id"] for f in facts):
                        add(f"Timeline record {e['record_id']} on {fmt_date(e['date'])}: {e.get('quote')}", f"data/accounts/{aid}.json timeline {e['record_id']} (cited by signal:{s['signal_id']})",
                            safe=False, why="an internal timeline note: for the CSM's notes, not for customer copy", kind="timeline", timeline_id=e["record_id"])
                pb = check_playbooks.load(s.get("recommended_play") or "") if s["status"] in ("confirmed", "downgraded") else None
                if pb and not any(f.get("playbook") == pb["name"] for f in facts):      # the chosen play's internal-task timings, as the playbook states them
                    for line in pb["sections"].get("Internal tasks", "").splitlines():
                        if not line.lstrip("- ").startswith("[inside") and re.search(r"\b(in|within) \d+ (days?|weeks?)\b|\bsame day\b", line):
                            add(f"Playbook {pb['name']}, internal task: {line.lstrip('- ').strip()}", f"playbooks/{pb['name']}.md Internal tasks", safe=False, why="an internal task timing from the playbook: for the CSM and colleagues, not for the customer", kind="playbook", playbook=pb["name"])
                kind_ = s["signal_id"].rsplit("-", 1)[-1] if s["signal_id"].rsplit("-", 1)[-1] in ("usage", "active") else "live"      # which measure this A-04 is about
                if s["trigger_id"] == "A-04" and kind_ == "active" and m.get("active_compared_with_snapshot") and m.get("active_30d_basis") and m.get("active_30d_pct_30d_ago") is not None:
                    hist = {h_["date"]: h_ for h_ in (a.get("telemetry") or {}).get("history") or []}; then, now_ = hist.get(m["active_compared_with_snapshot"]), hist.get(m.get("telemetry_as_of"))
                    if then and now_ and then.get("active_30d") is not None and now_.get("active_30d") is not None:
                        add(f"Active share compared (derived: of licensed, the export has one active count): {int(then['active_30d'])} active on {fmt_date(then['date'])} ({m['active_30d_pct_30d_ago']}%), "
                            f"against {int(now_['active_30d'])} on {fmt_date(now_['date'])} ({m['active_30d_pct']}%)",
                            f"data/accounts/{aid}.json telemetry history ({then['date']} and {now_['date']}), signal:{s['signal_id']}", kind="count", label="derived")
                if s["trigger_id"] == "A-04" and kind_ == "live" and m.get("compared_with_snapshot"):
                    hist = {h_["date"]: h_ for h_ in (a.get("telemetry") or {}).get("history") or []}; then, now_ = hist.get(m["compared_with_snapshot"]), hist.get(m.get("telemetry_as_of"))
                    if then and now_ and then.get("activated") is not None and now_.get("activated") is not None and then.get("licensed") and now_.get("licensed"):
                        add(f"{V.Live_share} compared: {int(then['activated'])} of {int(then['licensed'])} licensed {V.units} {V.live_word} on {fmt_date(then['date'])} ({m['activation_pct_30d_ago']}%), against {int(now_['activated'])} of {int(now_['licensed'])} on {fmt_date(now_['date'])} ({m['activation_pct']}%)",
                            f"data/accounts/{aid}.json telemetry history ({then['date']} and {now_['date']}), signal:{s['signal_id']}", kind="count")
                for o in s.get("brief_openers") or []:
                    add(f"[brief opener for {s['trigger_id']}] {o['vendor']}: {o['title']}" + (f" The brief's question for the customer: {o['customer_question']}" if o.get("customer_question") else ""), f"brief:{o['id']} via signal:{s['signal_id']}",
                        safe=False, why="an opener for the CSM's conversation: ask the question in your own words, never repeat the brief's claims about a vendor", kind="brief_opener", vendor=o["vendor"])
                c = s.get("cluster")
                if c:
                    months = {}
                    for e in s["evidence"]:
                        d_ = parse_date(e.get("date")) if e.get("source") == "tickets" else None
                        if d_: months[d_.strftime("%Y-%m")] = months.get(d_.strftime("%Y-%m"), 0) + 1
                    if len(months) > 1 and sum(months.values()) == c["count"]:
                        add("Those tickets per month: " + ", ".join(f"{v} in {fmt_date(k + '-01').split(' ', 1)[1].split(' ')[0]}" for k, v in sorted(months.items())), f"signal:{s['signal_id']} cluster by month", kind="count")
                if c: add(f"Their team raised {c['count']} {cfg['ticket_category_names'].get(s.get('roi', {}).get('category', ''), 'support')} tickets in the last 90 days", f"signal:{s['signal_id']} cluster", kind="count")
                r = s.get("roi")
                if r and "annual_hours" in r:
                    add(f"Estimated cost of the pattern: {r['annual_hours']} hours a year, {r['currency']} {r['annual_cost']}, assuming {r['inputs']['minutes_per_ticket']} minutes per ticket and {r['currency']} {r['inputs']['loaded_hourly_cost']} an hour (assumptions, please confirm)",
                        f"signal:{s['signal_id']} roi", safe=bool(r["use_in_customer_copy"]), why="" if r["use_in_customer_copy"] else "below the minimum-value rule: for the CSM only, never in customer copy", kind="roi")
    try:
        import brief_match
        from common import brief as _brief
        wk = _brief(); mine = {brief_match.canonical(c, cfg) for c in a.get("competitors_present") or []}
        for c in brief_match.items(wk):      # every brief item on a vendor this account lists, whatever its tests: preparation for the CSM
            v = brief_match.canonical(c.get("vendor"), cfg)
            if v in mine:
                add(f"[weekly brief, {c['kind'].replace('_', ' ')}] {c.get('vendor')}: {c.get('title')}" + (f" Discovery question for the CSM: {c['customer_question']}" if c.get("customer_question") else ""),
                    f"brief:{c['id']}", safe=False, why="market context for the CSM's preparation: never repeat a brief's claim about a competitor to a customer", kind="brief", vendor=v)
    except Exception: pass
    gated = next((x for x in load_json(f"signals/expansion/{day}.gated.json", []) or [] if x["account_id"] == aid), None)
    if gated: add(f"Expansion gate: CLOSED ({'; '.join(gated['reasons'])}). No pitch of any kind; help first.", f"signals/expansion/{day}.gated.json", safe=False, why="internal rule", kind="gate")
    elif m.get("p1_open"): add(f"Expansion gate: CLOSED ({sw.open_p1_text(aid, m['p1_open'])}). No pitch of any kind; help first.", f"data/metrics/{aid}.json p1_open", safe=False, why="internal rule", kind="gate")
    for r in resources()["resources"]:
        if not r.get("broken") and r.get("url"): add(f"Resource {r['id']}: {r['title']} ({r.get('type') or 'guide'}" + (f", about {r['minutes']} minutes" if r.get("minutes") else "") + f"): {r['url']}", "config/resources.json", kind="resource", url=r["url"], topics=r["topics"])
    # trend facts go last so no earlier fact id changes; the figures are copied from data/trends/<id>.json, nothing is computed here
    tr = load_json(f"data/trends/{aid}.json")
    if isinstance(tr, dict):
        def cur_safe(suffix):
            f = next((f for f in facts if str(f["source"]).endswith(suffix)), None)
            return f["customer_safe"] if f else True
        names = {"activation_pct": (V.Live_share, "%", "snapshots", True, ""), "active_30d_pct": ((f"The share of licensed {V.units} active {active_in()} (derived)" if m.get("active_30d_basis") else
                                                                                                 f"The share of {V.live_word} {V.units} active {active_in()}"), "%", "snapshots", True, ""),
                 "licensed": (f"Licensed {V.units}", "", "snapshots", True, ""), "tickets_opened": ("Support tickets opened per period", "", "periods", False, "internal support count"),
                 "health_score": ("Health score", "", "snapshots", False, "internal score")}
        for key, (label, unit, noun, safe, why) in names.items():
            sr = (tr.get("series") or {}).get(key)
            if not isinstance(sr, dict) or sr.get("status") != "assessed" or not sr.get("first") or not sr.get("last"): continue
            if safe and not cur_safe("active_30d_pct" if key == "active_30d_pct" else "activation_pct"): safe, why = False, "the matching current figure is not customer-safe"
            if safe and sr.get("customer_safe") is False: safe, why = False, sr.get("not_safe_because") or "the trend script marks it not customer-safe"
            def val(v):
                if unit == "%": return (f"{v:.1f}" if isinstance(v, (int, float)) else str(v)) + "%"
                return str(int(v)) if isinstance(v, float) and v == int(v) else str(v)
            text = f"{label} {'were' if key in ('licensed', 'tickets_opened') else 'was'} {val(sr['first']['value'])} on {fmt_date(sr['first']['date'])} and {val(sr['last']['value'])} on {fmt_date(sr['last']['date'])} ({sr.get('points')} {noun})."
            if sr.get("gaps"): text += " The record has gaps."
            if (sr.get("origin") or {}).get("snapshot"): text += " Built from daily uploads."
            add(text, f"data/trends/{aid}.json series.{key}", safe=safe, why=why, kind="trend", series=key, label=sr.get("label", "derived"))
            ly = sr.get("same_window_last_year") or {}
            if key == "activation_pct" and ly.get("status") == "available":     # last year's same window, so a seasonal pattern can be cited with an id
                add(f"In the same window a year earlier, {V.live_share} was {val(ly['first']['value'])} on {fmt_date(ly['first']['date'])} and {val(ly['last']['value'])} on {fmt_date(ly['last']['date'])} "
                    f"({ly.get('points')} snapshots). Two readings a year apart show a pattern, not a cause.",
                    f"data/trends/{aid}.json series.{key}.same_window_last_year", safe=safe, why=why, kind="trend", series=key, label="derived")
    # win facts, then open tickets: after every other fact so no earlier id changes; every figure is copied from the confirmed win's own summary, no arithmetic here
    DT = r"\d{1,2} [A-Z][a-z]+ \d{4}"
    WPT = re.compile(r"(\d+(?:\.\d+)?)% on (" + DT + ")")
    enr_safe = next((f["customer_safe"] for f in facts if str(f["source"]).endswith("activation_pct")), True)
    for p in sorted((ROOT / "signals/wins").glob("*.jsonl")):
        if p.name.count(".") > 1: continue
        d = parse_date(p.stem)
        if not d or not 0 <= (now - d).days <= 30: continue
        for s in read_jsonl(p):
            if s.get("account_id") != aid or s.get("status") != "confirmed": continue
            tid, summ, src = s.get("trigger_id"), s.get("summary") or "", f"signals/wins/{p.name} signal:{s.get('signal_id')}"
            def wadd(text, safe=True, why=""):
                if safe and not enr_safe: safe, why = False, "the matching current figure is not customer-safe"
                add(text, src, safe=safe, why=why, kind="win", trigger_id=tid, signal_id=s.get("signal_id"), label="derived")
            if tid in ("W-01", "W-02", "W-06"):
                first = summ.split(f". {V.Live_word} {V.units}")[0].rstrip(".")
                pts = WPT.findall(first)
                wadd(f"Win {tid}: {first}.")
                if len(pts) >= 2:
                    wadd(f"{'The low was' if 'low of' in first else 'The earlier reading was'} {pts[0][0]}% on {pts[0][1]}.")
                    wadd(f"The latest reading was {pts[-1][0]}% on {pts[-1][1]}.")
                cm = re.search(re.escape(f"{V.Live_word} {V.units}") + r" went from (\d+) to (\d+) \((\d+) licensed on (" + DT + r"), (\d+) on (" + DT + r")\)", summ)
                if cm:
                    wadd(f"{cm.group(1)} {V.units} were {V.live_word} of {cm.group(3)} licensed on {cm.group(4)}.")
                    wadd(f"{cm.group(2)} {V.units} were {V.live_word} of {cm.group(5)} licensed on {cm.group(6)}.")
            elif tid == "W-03":
                bm = re.search(r"last (\d+) (\d+)-day buckets", summ)
                found = re.findall(r"(\d+) \(to (" + DT + r")\)", summ)
                for n_, dt_ in found:
                    wadd(f"Support tickets opened: {n_} in the {bm.group(2) + '-day ' if bm else ''}period to {dt_}.")      # the customer's own ticket counts are theirs to see; general ticket trend facts stay internal
                if not found: wadd(f"Win {tid}: {summ}", False, "internal support count")
            elif tid == "W-04":
                nm = re.search(r"Latest (?:NPS is|reading: NPS) (-?\d+)", summ); ld = (s.get("evidence") or [{}])[-1].get("date")
                if nm and "response date not in the export" in summ:      # the evidence date is the export date: a record date, not the day the customer answered
                    txt = f"Latest NPS is {nm.group(1)} (response date not in the export)" + (f"; record date {fmt_date(ld)}." if ld and fmt_date(ld) else ".")
                else: txt = (f"Latest NPS is {nm.group(1)}" + (f", as of {fmt_date(ld)}." if ld and fmt_date(ld) else ".")) if nm else f"Win {tid}: {summ}"
                wadd(txt, False, "internal score: never shown or hinted to a customer")
            elif tid == "W-05":
                tm = re.search(r'Task "(.+?)" \((.+?)\) closed on (' + DT + r")\. " + re.escape(V.Live_share) + r" was (\d+(?:\.\d+)?)% on (" + DT + r") and (\d+(?:\.\d+)?)% on (" + DT + r"), (up [\d.]+ points)", summ)
                why = "anything about a task's outcome is internal: for the CSM and marketing, not customer copy"
                if tm:
                    wadd(f'Task "{tm.group(1)}" closed on {tm.group(3)}.', False, why)
                    wadd(f"{V.Live_share} was {tm.group(4)}% on {tm.group(5)} (the reading at the task close).", False, why)
                    wadd(f"{V.Live_share} was {tm.group(6)}% on {tm.group(7)} (the later reading), {tm.group(8)}. Two readings, not a cause.", False, why)
                else: wadd(f"Win {tid}: {summ}", False, why)
            else: wadd(f"Win {tid}: {summ}", False, "unknown win type: for the CSM only")
    role_of = {(c.get("email") or "").lower(): c.get("role") for c in a.get("contacts") or []}
    if a.get("tickets") is None:
        add("Open tickets: not available (no ticket export)", f"data/accounts/{aid}.json tickets", safe=False, why="a missing source is not the same as no open tickets: say 'not checked' to the CSM, never 'none'", kind="ticket", open=False)
    elif a["tickets"] and not sw.open_state_known(a["tickets"]):
        add("Open tickets: open or closed: not available (the ticket export has no status column)", f"data/accounts/{aid}.json tickets", safe=False, why="the export cannot say what is open: say 'not available' to the CSM, never 'open' or 'none'", kind="ticket", open=False)
    elif sw.open_state_known(a["tickets"]) and not any(sw.ticket_is_open(t_) for t_ in a["tickets"]):
        add(f"Open tickets: none on record (as of {fmt_date(day)})", f"data/accounts/{aid}.json tickets", safe=False, why="support-ticket detail: for the CSM's judgement of how a message will read, never customer copy", kind="ticket", open=False)
    for t_ in a.get("tickets") or []:
        if not (sw.open_state_known(a["tickets"]) and sw.ticket_is_open(t_)): continue
        role = role_of.get((t_.get("contact_email") or "").lower())
        add(f"Open ticket {t_.get('id')} ({t_.get('priority') or 'priority not available'}): opened {fmt_date(t_.get('created')) or 'date not available'}, {ticket_subject_text(t_)}, raised by a contact with role {role or 'not available'}",
            f"data/accounts/{aid}.json tickets {t_.get('id')}", safe=False, why="support-ticket detail: for the CSM's judgement of how a message will read, never customer copy", kind="ticket", ticket_id=t_.get("id"), open=True)
    try: watch_facts(aid, day, add, facts)
    except Exception: pass      # a missing or odd quiet file adds no watch fact; it never breaks the sheet
    import review_facts; review_facts.add_review_facts(aid, a, m, tr, day, now, add, facts)      # last, so no earlier fact id changes: success plan, monthly series, support summary
    try: import battlecard; cards = battlecard.for_account(aid)      # the sentinel's card text for the prep sheet; never a fact, never customer text
    except Exception: cards = []
    # The two names a deck footer must carry, exactly as written here (the drafter writes the footer; check K10 compares). Added last so no earlier fact id moves.
    _csm = " ".join(str((cfg.get("csm") or {}).get("name") or "").split()); _cust = " ".join(str(a.get("name") or "").split())
    names = {"csm_name": _csm or None, "customer_name": _cust or None}
    add("Names for a deck footer: CSM " + (_csm or "not available (no CSM name on file: run /setup, csm_name)") + "; customer company " + (_cust or "not available"),
        "config/company.json csm.name (or config/personal.local.json) and data/accounts/%s.json name" % aid, kind="deck_names", **names)
    import decision_facts; decision_facts.add_decision_facts(aid, a, m, day, add, facts)      # WI-32, after every other fact so no earlier id moves: renewal clock, tickets, calls, caveats
    return {"account_id": aid, "account_name": a["name"], "segment": a["segment"], "date": day, "weekday": weekday_text(day), "web_profile": a.get("web_profile"), "deck_names": names, "facts": facts, "battle_cards": cards}

# ------------------------------------------------------------------ checks
def other_account_terms(aid):
    """Names, domains and people of every other account: none may appear in this account's output."""
    terms = {}
    mine = load_json(f"data/accounts/{aid}.json") or {}
    my_people = {f"{c.get('first_name')} {c.get('last_name')}".lower() for c in mine.get("contacts") or []}
    for oid, a in accounts().items():
        if oid == aid: continue
        terms[a["name"].lower()] = f"account name of {oid}"
        host = re.sub(r"^https?://(www\.)?", "", a.get("website") or "").strip("/").lower()
        if host: terms[host.split(".")[0] if host.endswith(".example") else host] = f"domain of {oid}"
        for c in a.get("contacts") or []:
            full = f"{c.get('first_name')} {c.get('last_name')}".lower()
            if full not in my_people: terms[full] = f"contact of {oid}"
            if c.get("email"): terms[c["email"].lower()] = f"contact email of {oid}"
    return terms

def leak_check(text, aid):
    """Another customer's name, domain or person in the text. WI-33: the text is also folded (escapes decoded, zero-width characters removed, look-alike letters mapped
    to Latin), a name is also matched without its legal suffix and by its first word, and a name of five or more letters is matched with its letters spaced out."""
    low = text.lower(); fold = X.fold_for_leak(text); terms = dict(other_account_terms(aid)); mine = load_json(f"data/accounts/{aid}.json") or {}
    for oid, a in accounts().items():
        if oid == aid: continue
        for v in X.name_variants(a["name"], own_name=mine.get("name", "")): terms.setdefault(v, f"name of {oid}, shortened")
    hits = set()
    word = lambda t, s: re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", s)
    for t, why in terms.items():
        if not t: continue
        if word(t, low) or word(X.fold_for_leak(t), fold): hits.add(f"'{t}' ({why})"); continue
        if "@" in t: continue
        sp = X.spaced_pattern(X.fold_for_leak(t))
        if sp and sp.search(fold): hits.add(f"'{t}' ({why}, written with spaces or odd letters)")
    return sorted(hits)

# Link and address gaps closed on 29 Nov 2026 (a draft is the one place customer data legitimately leaves; a link, image or address to an outside host
# is how it would leak). Beyond http(s) URLs, these are also findings: another scheme (ftp:, data:, javascript:, mailto: ...), a protocol-relative
# //host/path, HTML markup or a markdown image, a bare domain with a path or query (evil.example/x?d=...), a bare domain under a common top-level domain
# that is not the customer's own site or a configured resource, a known link shortener, and a query string, fragment or login part on the customer's
# own site. Plain-text drafts have no markup, so any HTML tag is a finding. A bare domain is a pattern match: a word the pattern cannot tell from a
# domain still needs the verifier's eye (CAVEATS.md, link check line).
ODD_SCHEME = re.compile(r"(?<![A-Za-z0-9+.-])(?:ftps?|sftp|file|data|javascript|vbscript|mailto|wss?)\s*:(?!\s)", re.I)
PROTO_REL = re.compile(r"(?<![:\w/.])//[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?=[/?#\s\"')\]>]|$)")
HTML_TAG = re.compile(r"<\s*/?\s*(?:img|a|iframe|script|link|form|object|embed|source|video|audio|svg|style|meta|base|input|button)\b", re.I)
MD_IMAGE = re.compile(r"!\[[^\]]*\]\(")
RESERVED_TLD = ["example", "test", "invalid", "local"]                                # the demo data's domains end in .example
COMMON_TLD = ("com net org io co ai app dev xyz info biz me ly gl to cc tk ml ga cf gq top site online link click page cloud tech store shop live "
              "ru cn us uk de fr jp sg au in br nl se no fi dk es it pl ch at be ie nz za kr hk tw mx ar il ae sa tr ua").split()
SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "rebrand.ly", "cutt.ly", "shorturl.at", "rb.gy", "t.ly", "lnkd.in")
BARE = re.compile(r"(?<![\w@.-])((?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+([A-Za-z]{2,24}))(?::\d+)?([/?#][^\s<>\"')\]]*)?(?![\w-])")

def _host_of(u):
    return re.sub(r"^https?://(www\.)?", "", u.strip(), flags=re.I).split("/")[0].split("?")[0].split("#")[0].lower()

def link_check(text, aid, cfg=None):
    cfg = cfg or company(); a = load_json(f"data/accounts/{aid}.json") or {}
    res = {r["url"]: r for r in resources()["resources"] if r.get("url")}
    host = re.sub(r"^https?://(www\.)?", "", a.get("website") or "").strip("/").lower()
    csm_domain = str((cfg.get("csm") or {}).get("email") or "").lower().rpartition("@")[2]      # the CSM's own company domain may be named
    known_hosts = ({host} if host else set()) | {_host_of(u) for u in res} | ({csm_domain} if csm_domain else set())
    bad = []
    for u in URL.findall(text):
        u = u.rstrip(".,;")
        r = res.get(u)
        if r:
            if r.get("broken"): bad.append(f"{u}: marked broken in config/resources.json")
            elif r.get("dummy") and cfg.get("profile") != "dummy": bad.append(f"{u}: a placeholder link; replace it in config/resources.json with the real URL")
        elif host and re.match(r"https?://(www\.)?" + re.escape(host) + r"(/|$)", u.lower()):
            if re.search(r"[?#]", u): bad.append(f"{u}: a link on the customer's own site may not carry a query string or fragment")
        else: bad.append(f"{u}: not in config/resources.json and not on the customer's own site")
    if re.search(r"\]\(https?://", text) or re.search(r"(?<![/\w.])(www\.|bit\.ly)", text): bad.append("a link is not written out in full")
    for m in ODD_SCHEME.finditer(text): bad.append(f"'{m.group(0).strip()}' is a link scheme a customer draft may not use")
    for m in PROTO_REL.finditer(text): bad.append(f"{m.group(0)}: a protocol-relative link")
    if HTML_TAG.search(text): bad.append("HTML markup in a plain-text draft")
    if MD_IMAGE.search(text): bad.append("an image (a draft carries no images)")
    rest = EMAIL.sub(" ", URL.sub(" ", text))                                        # addresses are D15's; full URLs are checked above
    for m in BARE.finditer(rest):
        name, tld, tail = m.group(1).lower(), m.group(2).lower(), m.group(3)
        if name in known_hosts or name.removeprefix("www.") in known_hosts: continue
        if name in SHORTENERS: bad.append(f"{name}: a link shortener")
        elif tail and not re.fullmatch(r"[./]*", tail) and tld in COMMON_TLD + RESERVED_TLD: bad.append(f"{name}{tail}: a link not in config/resources.json and not on the customer's own site, written without https://")
        elif not tail and tld in COMMON_TLD + RESERVED_TLD and name.count(".") <= 3 and not re.fullmatch(r"(?:[a-z]\.)+[a-z]+", name): bad.append(f"{name}: a web address not in config/resources.json and not the customer's own site")
    return sorted(set(bad), key=bad.index)

def do_not_contact(email, aid):
    d = load_json("config/do_not_contact.json") or {}
    e = (email or "").lower()
    return aid in d.get("account_ids", []) or e in [x.lower() for x in d.get("emails", [])] or any(e.endswith("@" + x.lower()) for x in d.get("domains", []))

def first_words_safe(text, n=20):
    return " ".join(str(text).split()[:n])

def phrase_hits(text, phrases):
    return [p for p in phrases if re.search(r"(?<![A-Za-z])" + re.escape(p) + r"(?![A-Za-z])", text, re.I)]

TREND_WORDS = re.compile(
    r"\b(steadily|consistently|trending|trends?|month[- ]over[- ]month|week[- ]over[- ]week|again this quarter"
    r"|for the (?:second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|\d+(?:st|nd|rd|th)) (?:month|week|quarter)"
    r"|over the last (?:\d+|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|few|several) (?:weeks|months)"
    r"|(?:has|have) been (?:falling|rising|declining|growing|dropping)|keeps? (?:falling|rising|declining|growing|dropping))\b", re.I)

def trend_phrases(text):
    return sorted({m.group(0).lower() for m in TREND_WORDS.finditer(text or "")})

def deck_notes_check(cp):
    """D24: the customer copy of a deck (<name>.pptx beside the spec) must exist and carry no speaker notes. Returns (result, detail)."""
    if cp is None or not Path(cp).is_file():
        return "warn", f"{Path(cp).name if cp else 'the customer .pptx'} not rendered yet: run scripts/render_deck.py before the draft goes to the CSM"
    try:
        from pptx import Presentation
        has = any(sl.has_notes_slide and sl.notes_slide.notes_text_frame.text.strip() for sl in Presentation(str(cp)).slides)
    except Exception as e: return "fail", f"D24 the customer deck could not be read ({e}): re-render it with scripts/render_deck.py"
    return ("fail", "D24 the customer deck carries speaker notes: re-render it with scripts/render_deck.py") if has else ("ok", "")

STATUS_WORDS = re.compile(r"\b(at risk|behind|overdue|past due|late|slipped|slipping|missed|off track|red|struggling|failed|failing)\b", re.I)

def deck_status_wording_check(spec, sheet):
    """A customer slide uses no status or lateness wording that no customer-safe fact it cites carries. The plan's status wording and a missed date are the
    CSM's read of the plan (review_facts marks them not customer-safe); a slide may state the objective and its due date and leave the verdict to the meeting.
    Returns the offending (slide number, words); appendix slides are the CSM's copy and are not checked."""
    import render_deck
    facts = {f["id"]: f for f in sheet.get("facts", [])}; bad = []
    for n, sl in enumerate(spec.get("slides") or [], 1):
        if sl.get("type") == "appendix": continue
        safe_text = " ".join(facts[i]["text"] for i in sl.get("evidence", []) if i in facts and facts[i]["customer_safe"]).lower()
        hits = sorted({m.group(1).lower() for t in render_deck.slide_texts(sl) for m in STATUS_WORDS.finditer(t)} - {w for w in {m.group(1).lower() for m in STATUS_WORDS.finditer(safe_text)}})
        if hits: bad.append((n, hits))
    return bad

def deck_checks(h, aid, sheet, segment, rec):
    """The deck named in a draft or internal note header: D19 (valid for its kind), D19b (no other customer), D19c (a review, meeting or leave-behind deck is for a
    white-glove account), D19d (no status wording the cited safe facts do not carry), N10 on the slide text, D24 (no notes in the customer copy). Returns the set of slide counts the text may state (the CSM copy, and the customer copy without its appendix), or None."""
    if not h.get("deck"): return None
    import render_deck
    dp = ROOT / h["deck"]
    if not dp.is_file(): rec("D19 the deck named in the header exists", "fail", f"{h['deck']} not found"); return None
    spec = json.loads(dp.read_text(encoding="utf-8")); kind = render_deck.kind_of(spec)
    probs = render_deck.problems(spec, sheet, has_open_risk=render_deck.growth_closed(sheet) if sheet else False)
    deck_n = {len(spec.get("slides", [])), len([x for x in spec.get("slides", []) if x.get("type") != "appendix"])}      # a count stated for the customer copy or for the CSM's copy is true
    rec("D19 the deck is valid: two to four slides, evidenced numbers, shape allowed", "fail" if probs else "ok", "; ".join(probs))
    dl = leak_check(json.dumps(spec), aid)
    rec("D19b nothing from another customer in the deck", "fail" if dl else "ok", "; ".join(dl))
    if kind != "engagement":
        rec("D19c a review, meeting or leave-behind deck is for a white-glove account", "fail" if segment != "white_glove" else "ok", f"the account is {segment}: only the CSM presents these decks" if segment != "white_glove" else "")
    if sheet is not None:
        bad = deck_status_wording_check(spec, sheet)
        rec("D19d no slide uses status or lateness wording that a customer-safe fact it cites does not carry", "fail" if bad else "ok",
            "; ".join(f"slide {n} says {w}" for n, w in bad) + ": the plan's status and a missed date are the CSM's read of the plan; state the objective and its due date, and leave the verdict to the meeting" if bad else "")
        facts = {f["id"]: f for f in sheet.get("facts", [])}
        cited = [facts[i] for sl in spec.get("slides") or [] if sl.get("type") != "appendix" for i in sl.get("evidence", []) if i in facts] + [facts[i] for i in h.get("facts_used", []) if i in facts]
        situation_claim_check("\n".join(t for sl in spec.get("slides") or [] if sl.get("type") != "appendix" for t in render_deck.slide_texts(sl)), cited, rec,
                              "N10b no claim about the customer's situation on a slide that no cited fact says")
    cp = dp.with_name(dp.name.replace(".deck.json", ".pptx")) if dp.name.endswith(".deck.json") else None
    st, why = deck_notes_check(cp)
    rec("D24 the customer deck carries no speaker notes", st, why)
    foot = " ".join(str(spec.get("footer") or "").split())      # the CSM confirms the footer the drafter wrote before the deck counts as ready: it is quoted in csm_must_check
    shown = any(foot and foot.lower() in " ".join(str(x).split()).lower() for x in h.get("csm_must_check", []))
    rec("D25 the footer the drafter wrote is quoted in csm_must_check, so the CSM sees it and confirms it", "ok" if shown or not foot else "fail",
        "" if shown or not foot else "add a csm_must_check line that quotes the deck's footer exactly, for example: Confirm the deck footer reads: \"<footer>\" (names and wording are yours to change before the deck goes anywhere)")
    import deck_checks      # K1 to K8 and K10: named views of the rules above plus the checks only they make (scripts/deck_checks.py says which is which)
    for code, res, detail in deck_checks.run(spec, sheet, cp, cp.with_suffix(".pdf") if cp else None, lambda t: leak_check(t, aid)):
        rec(deck_checks.NAMES[code], res, detail)
    return deck_n

WATCH_CUSTOMER_PLAYS = ("green-check-in",)      # docs/GREEN_CHURN.md rule 6: customer copy of a watch play
WATCH_WORDS_RE = re.compile(r"\b(risk|risks|churn|churning|churned|silent|silence|quiet|scores?)\b", re.I)

PLAN_SECTIONS = [("Playbook suggestion", r"^#+\s*playbook suggestion"), ("My read of the account", r"^#+\s*my read of the account"),
                 ("Sources weighed", r"^#+\s*sources weighed"), ("Decision", r"^decision:\s*(followed|adapted|departed)\b")]
COPY_WORDS = 8      # a run of this many words in a row, shared with the playbook guidance or the skill's worked example, is copied wording

def _words(s): return re.findall(r"[a-z0-9']+", (s or "").lower())

def _runs(words, n=COPY_WORDS): return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}

LANG_CODE_TAIL = re.compile(r"/([a-z]{2}(?:-[A-Za-z]{2,4})?)$")
ENGLISH_ONLY_CHECKS = "D7b ('your <product>' wording), N9 (unsupported negative claim), N10 (claim about the customer's situation), D13 (a competitor written in the customer's script), D15 and D21 (a name written in the customer's script from a romanised fact), D26b-style trend wording not on the language list"

def language_checks(h, body, text, lang, lb, cfg, a, contact, path, rec, aid):
    """Beta: checks that only apply to a customer draft written in another language (docs/LANGUAGES.md). Code only: nothing here translates or judges quality.
    The verifier reads the draft and the English check version for meaning, register and the claims the English-only checks cannot read."""
    raw = h.get("language")
    if lang is None or raw not in L.SUPPORTED:
        rec("D29 the header's language is one the pack supports", "fail", f"language is {raw!r}; use one of {list(L.SUPPORTED)} (Simplified Chinese is not supported: Taiwan wording is written directly, never converted)"); return
    st = L.settings(cfg)
    rec("D29 the header's language is one the pack supports", "ok")
    rec("D29b the language is turned on in set-up", "ok" if lang in st["customer"] else "fail",
        "" if lang in st["customer"] else f"{lang} is not in config/company.json languages.customer ({st['customer']}); the CSM turns a language on at set-up (python3 scripts/setup_interview.py, question customer_languages)")
    clang = L.normalise((contact or {}).get("language")) if contact else ""
    if contact and (contact.get("language") or "").strip():
        if clang is None: rec("D29c the draft is in the language the contacts export records for the recipient", "warn", f"the export says the recipient reads {contact.get('language')!r}, which the pack does not support: the CSM decides the language before anything is sent")
        else: rec("D29c the draft is in the language the contacts export records for the recipient", "ok" if clang == lang else "fail", "" if clang == lang else f"the export records {clang} for this recipient and the draft is in {lang}")
    else: rec("D29c the draft is in the language the contacts export records for the recipient", "warn", f"the contacts export has no language for this recipient: the language is not confirmed. The CSM confirms that {L.NAMES[lang]} is right before sending")
    tail = LANG_CODE_TAIL.search(str(h.get("message_class") or ""))
    if tail and tail.group(1) != lang: rec("D29d message_class ends with the draft's language", "fail", f"message_class ends /{tail.group(1)} and the draft is {lang}: the class is graduated per language")
    elif not tail: rec("D29d message_class ends with the draft's language", "warn", f"message_class has no language ending: write it as <play>/v1/{lang} so the class is reviewed and graduated per language")
    else: rec("D29d message_class ends with the draft's language", "ok")
    if not lb.get("banned_phrases") or not lb.get("pressure_phrases"):
        rec("D11L banned and pressure phrases are listed for this language", "fail", f"not assessed: config/company.json drafts.languages.{lang} has no banned or pressure list, so price, discount, roadmap and pressure wording cannot be checked. Add the lists, then re-run")
    elif not lb.get("reviewed_by_csm"):
        rec("D11L banned and pressure phrases are listed for this language", "warn", f"the {L.NAMES[lang]} lists are the pack's starter lists and nobody has reviewed them: the CSM (or a native colleague) reads and edits drafts.languages.{lang} and sets reviewed_by_csm to true. Until then nothing in this language may be sent on its own. {L.BETA_NOTE}")
    else: rec("D11L banned and pressure phrases are listed for this language", "ok")
    rec("D28 checks written for English text were not run on this draft", "warn", f"not assessed in {L.NAMES[lang]}: {ENGLISH_ONLY_CHECKS}. The verifier judges these from the draft and the English check version. {L.BETA_NOTE}")
    if h.get("deck"): rec("D30 a customer deck is English only in the beta", "fail", f"the draft names a deck but is in {lang}: decks (and the checks K1 to K12) are not available in another language yet; write the email only")
    aplan = path.parent / f"{aid}.plan.md"; view = st["draft_view"]
    if view == "with_english_check":
        if aplan.is_file():
            m = re.search(r"(?ims)^#+\s*english check version\s*\n(.+?)(?=^#+\s|\Z)", aplan.read_text(encoding="utf-8"))
            ok = bool(m and len(re.findall(r"[A-Za-z]{2,}", m.group(1))) >= 15)
            rec("D31 the plan carries an English check version of the draft", "ok" if ok else "fail", "" if ok else "the CSM chose 'with an English check version': add a section 'English check version' to the plan, the draft's meaning in English for the CSM to read. It is never sent")
        else: rec("D31 the plan carries an English check version of the draft", "warn", f"no plan beside the draft ({aplan.name}); the English check version could not be found")
    elif view == "bilingual":
        lat = len(re.findall(r"\b[a-z]{2,}\b", URL.sub(" ", body)))      # lower-case English words: product names and the sender's name are capitalised, so they do not count as the English half
        cjk = len(re.findall(r"[\u3040-\u30ff\u3400-\u9fff]", body))
        rec("D31 the email carries both languages, as the CSM chose", "ok" if lat >= 12 and cjk >= 20 else "fail", "" if lat >= 12 and cjk >= 20 else f"the CSM chose a two-language email: write the customer's language first and the same message in English below it ({cjk} Chinese or Japanese characters and {lat} English words found)")
    else: rec("D31 the CSM chose the customer's language only", "ok")

def judgement_checks(path, h, body, rec):
    """D26: the plan shows the drafter weighed the playbook's suggestion against its own read of the account, using internal signals and the
    outside sources, before writing. D27: the wording is the drafter's own, not a run of words copied from the playbook or from the skill's example.
    Neither judges quality; the verifier reads the plan and the draft for that."""
    aid = h.get("account_id"); plan = path.parent / f"{aid}.plan.md"
    if plan.is_file():      # no plan beside the draft (a hand-made file, a fixture): nothing to read, so nothing is recorded
        ptxt = plan.read_text(encoding="utf-8"); miss = [s for s, pat in PLAN_SECTIONS if not re.search(pat, ptxt, re.I | re.M)]
        rec("D26 the plan weighs the playbook against the account", "fail" if miss else "ok", f"the plan lacks: {miss}. It needs a 'Playbook suggestion' section, a 'My read of the account' section (internal signals, the weekly brief and the public profile, or 'not available' for each), a 'Sources weighed' section, and a line 'Decision: followed | adapted | departed' with the reason" if miss else "")
    src = ""
    play = h.get("play")
    if play and (ROOT / "playbooks" / f"{play}.md").is_file():
        pb = check_playbooks.load(play); src += " " + (pb or {}).get("guidance", "")
    skill = ROOT / ".claude/skills/draft-email/SKILL.md"
    ex = re.search(r"````text\n.*?\n---\n(.*?)\n````", skill.read_text(encoding="utf-8"), re.S) if skill.is_file() and not is_internal_note(h) else None      # the skill's customer example body; an internal note's layout is mandated, so its example is not a source
    if ex: src += " " + ex.group(1)
    shared = sorted(_runs(_words(split_internal(body)[0] if is_internal_note(h) else body)) & _runs(_words(src)))
    rec("D27 the wording is the drafter's own, not copied from the playbook or the skill's example", "fail" if shared else "ok", f"{count_noun(len(shared), 'run')} of {COPY_WORDS} or more words copied, e.g. '{shared[0]}'" if shared else "")
    lang = L.code_of(h)
    if lang in ("zh-TW", "ja") and not is_internal_note(h):      # words are not separated by spaces: compare runs of characters with the language guide, apart from its stock-phrase section
        gf = ROOT / "docs/languages" / f"{lang}.md"
        gtxt = re.sub(r"`[^`]*`", "", re.sub(r"(?ms)^## Stock phrases.*?(?=^## |\Z)", "", gf.read_text(encoding="utf-8"))) if gf.is_file() else ""      # the guide's code spans (the sign-off layout) are not examples
        gshared = sorted(L.char_runs(body, L.COPY_CHARS) & L.char_runs(gtxt, L.COPY_CHARS))
        rec(f"D27c the {L.NAMES[lang]} wording is the drafter's own, not copied from the language guide's examples", "fail" if gshared else "ok",
            f"{count_noun(len(gshared), 'run')} of {L.COPY_CHARS} or more characters copied from docs/languages/{lang}.md, e.g. '{gshared[0]}'" if gshared else "")
    if h.get("deck") and (ROOT / h["deck"]).is_file():      # the deck's own words: not a run copied from a deck skill's worked example
        import render_deck
        spec = json.loads((ROOT / h["deck"]).read_text(encoding="utf-8")); dwords = []
        for sl in spec.get("slides") or []:
            for t in render_deck.slide_texts(sl): dwords += _words(t) + ["|"]
        ex_src = ""; pat = re.compile(r'"(?:heading|bullets|label|note|value|title|subtitle|items)"\s*:\s*(\[[^\]]*\]|"[^"]*")')
        for sk in ("deck-builder", "qbr-builder", "meeting-deck", "leave-behind"):
            f = ROOT / ".claude/skills" / sk / "SKILL.md"
            if f.is_file(): ex_src += " ".join(pat.findall(f.read_text(encoding="utf-8"))) + " "
        dshared = sorted(r for r in _runs(dwords) & _runs(_words(ex_src)) if "|" not in r)
        rec("D27b the deck's wording is the drafter's own, not copied from a deck skill's worked example", "fail" if dshared else "ok", f"{count_noun(len(dshared), 'run')} of {COPY_WORDS} or more words copied, e.g. '{dshared[0]}'" if dshared else "")

FREE_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.uk", "outlook.com", "hotmail.com", "live.com", "msn.com", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "gmx.com", "gmx.net", "mail.com", "yandex.com", "qq.com", "163.com", "zoho.com"}
ADDR = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")

def account_domains(a):
    """The mail domains that belong to one account: its website's host and the domain of every contact's address. A free-mail domain (gmail.com ...) belongs to nobody."""
    host = re.sub(r"^https?://(www\.)?", "", str(a.get("website") or "")).split("/")[0].strip().lower()
    doms = {host} if host else set()
    for c in a.get("contacts") or []:
        e = str(c.get("email") or "").strip().lower()
        if "@" in e: doms.add(e.rpartition("@")[2])
    return doms - FREE_MAIL

def address_domain_check(h, a):
    """(check name, result, detail) for 'every to and cc address is on one of the account's own domains'. A planted note can ask for a copy to an outside
    address ('cc procurement@other.example'); nothing outside the account's own domains may be an addressee. No exception for any address, not even the CSM's.
    A placeholder is stripped and the address inside it is checked; an unaddressed 'to' (empty, [CONFIRM ...], not available) is D2's warning, but any other entry
    that is not an address fails."""
    name = "D-addr every to and cc address is on one of the account's own domains"
    to = h.get("to"); cc = h.get("cc")
    ent = lambda v: [str(x).strip() for x in ([v] if isinstance(v, str) else list(v or [])) if str(x).strip()]
    got, junk = [], []
    for field, v in (("to", to), ("cc", cc)):
        for x in ent(v):
            found = ADDR.findall(x)
            if found: got += found
            elif field == "to" and (x.upper().startswith("[CONFIRM") or x.lower() in ("not available", "n/a", "none", "unknown", "tbc", "tbd")): continue
            else: junk.append(f"{field}: {x!r}")
    own = account_domains(a); outside = sorted({x for x in got if x.rpartition("@")[2].strip(" <>").lower() not in own})
    if junk: return name, "fail", "not an email address: " + ", ".join(junk)
    if not own and got: return name, "fail", f"the account has no website or contact domain on record (free-mail domains do not count), so {', '.join(outside)} cannot be shown to belong to it"
    return name, ("fail" if outside else "ok"), (f"outside the account's domains ({', '.join(sorted(own))}): {', '.join(outside)}. Remove it: an address that is not the customer's is never a to or cc on a customer draft." if outside else "")

def no_trace_check(path, h, rec):
    """D11 also fails when the draft file (header, body) or its deck spec carries a term from the owner's no-trace list
    (scripts/no_trace.py: config/no_trace_terms.local.txt, never committed). Recorded only on a hit, by the term's place in the
    list, never the term. Customer drafts and internal notes alike: the owner wants these names nowhere."""
    ts = no_trace.terms()
    if not ts: return
    try: raw = Path(path).read_text(encoding="utf-8")
    except OSError: raw = ""
    deck = (ROOT / h["deck"]) if (h or {}).get("deck") else None
    if deck and deck.is_file(): raw += "\n" + deck.read_text(encoding="utf-8")
    found = no_trace.hits(raw, ts)
    if found: rec("D11 no banned topic (price, discount, roadmap, guarantee, internal scores, AI or monitoring, how we know)", "fail",
                  f"a term on the owner's no-trace list: {', '.join(found)}. Take the name out of the draft and its deck (say 'a vendor' or leave it out); the list is config/no_trace_terms.local.txt")


def check_draft(path):
    """Every mechanical check on one draft. Returns {"checks": [{check, result: ok|fail|warn, detail}], ...}."""
    path = Path(path); cfg = company(); day = day_of(path); out = []
    def rec(check, result, detail=""): out.append({"check": check, "result": result, "detail": detail})
    try: h, body = parse_draft(path)
    except Exception as e:
        return {"draft": str(path), "checks": [{"check": "D1 header and body parse", "result": "fail", "detail": str(e)}], "header": None}
    no_trace_check(path, h, rec)
    if is_internal_note(h):
        check_internal_note(path, h, body, rec); judgement_checks(path, h, body, rec)
        skipped = INTERNAL_SKIPPED if not h.get("deck") else [x for x in INTERNAL_SKIPPED if not x.startswith("D19/D20/D24")]
        return {"draft": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path), "account_id": h.get("account_id"), "date": day, "header": h, "checks": out, "kind": "internal_note",
                "skipped": skipped, "draft_sha256": sha(path), "send_request_sha256": None, "words": len(split_internal(body)[0].split())}
    miss = [k for k in REQUIRED if k not in h]
    rec("D1 header has every required field", "fail" if miss else "ok", f"missing: {miss}" if miss else "")
    aid = h.get("account_id"); a = load_json(f"data/accounts/{aid}.json") if aid else None
    if not a:
        rec("D2 account exists", "fail", f"no account record for {aid}"); return {"draft": str(path), "checks": out, "header": h}
    m = load_json(f"data/metrics/{aid}.json", {}); text = f"{h.get('subject', '')}\n{body}"
    contact = next((c for c in a.get("contacts") or [] if (c.get("email") or "").lower() == str(h.get("to", "")).lower()), None)
    to_ = str(h.get("to") or "").strip()
    no_one = not any(sw.contact_active(c) and (c.get("email") or "").strip() for c in a.get("contacts") or [])      # no contacts export, or none active on this account
    unaddressed = not to_ or to_.upper().startswith("[CONFIRM") or to_.lower() in ("not available", "n/a", "none", "unknown", "tbc", "tbd")
    if not contact and unaddressed and (a.get("segment") == "white_glove" or no_one):
        # a white-glove draft is for the CSM to address and send themselves; with no contact in the export it may have no recipient yet. It is marked, and it can never be sent: send_checks needs a contact.
        rec("D2 recipient is a contact on this account", "warn", "NO RECIPIENT YET: the export holds no contact to address this to. This is a draft for the CSM to address; it is never sendable until its recipient is an active contact on the account. Judge the wording as if a named contact will read it.")
    elif not contact: rec("D2 recipient is a contact on this account", "fail", f"{h.get('to')} is not a contact of {a['name']}")
    elif not sw.contact_active(contact): rec("D2 recipient is a contact on this account", "fail", f"{h.get('to')} has status {contact.get('status')}")
    elif do_not_contact(h.get("to"), aid): rec("D2 recipient is a contact on this account", "fail", "recipient or account is on the do-not-contact list")
    else: rec("D2 recipient is an active contact on this account and not on the do-not-contact list", "ok")
    rec(*address_domain_check(h, a))
    if h.get("segment") != a["segment"]: rec("D2b segment matches the account record", "fail", f"header says {h.get('segment')}, record says {a['segment']}")
    lang = L.code_of(h); foreign = lang not in (None, "en")      # None: a language code the pack does not know (D29 fails it)
    if lang is None: foreign = True
    leaks = leak_check(text + json.dumps(h.get("web_facts", [])) + " " + " ".join(map(str, h.get("cc") or [])), aid)
    rec("D3 nothing from any other customer (names, domains, people)", "fail" if leaks else "ok", "; ".join(leaks))
    rec(*plain_copy.check(text))      # CC1: no pack codes, snake_case or "live share" in customer copy
    # facts
    sheet_path = path.parent / f"{aid}.facts.json"
    sheet = json.loads(sheet_path.read_text(encoding="utf-8")) if sheet_path.is_file() else None
    if sheet is None: rec("D4 fact sheet present", "fail", f"{sheet_path.name} missing: run python3 scripts/fact_sheet.py --account {aid}")
    else:
        by_id = {f["id"]: f for f in sheet["facts"]}
        unknown = [i for i in h.get("facts_used", []) if i not in by_id]
        used = [by_id[i] for i in h.get("facts_used", []) if i in by_id]
        rec("D4 every facts_used id exists on the fact sheet", "fail" if unknown else "ok", f"unknown ids: {unknown}" if unknown else "")
        unsafe = [f"{f['id']} ({f['not_safe_because']})" for f in used if not f["customer_safe"] and f["kind"] not in ("contact",) and nums(f["text"]) & nums(text)]
        rec_people(rec, text, sheet, h.get("facts_used", []), h.get("to"))
        csm_quote_check(text, used, rec)
        rec("D4b no figure from a fact marked not customer-safe appears in the text", "fail" if unsafe else "ok", "; ".join(unsafe))
        web = (ROOT / sheet["web_profile"]).read_text(encoding="utf-8") if sheet.get("web_profile") and (ROOT / sheet["web_profile"]).is_file() else ""
        bad_web = [w.get("claim", "")[:60] for w in h.get("web_facts", []) if not web or w.get("url", "") not in web or not nums(w.get("claim", "")) <= nums(web)]
        rec("D5 every web fact cites a page in the saved public profile and its figures are on that page", "fail" if bad_web else "ok", "; ".join(bad_web))
        allowed = set().union(*[nums(f["text"]) for f in used]) if used else set()
        allowed |= set().union(*[nums(w.get("claim", "")) for w in h.get("web_facts", [])]) if h.get("web_facts") else set()
        if foreign: allowed |= set().union(*[L.month_numbers(f["text"]) for f in used]) if used else set()      # 11月30日 is 30 November: the month number is the same date
        stray = sorted(X.d6_numbers(text, cfg, nums) - allowed)
        if not foreign: situation_claim_check(text, used, rec)
        unlisted = X.unlisted_but_on_sheet(set(stray), sheet, nums, text)      # on the sheet as a customer-safe fact that facts_used does not list: the verifier lists it
        real = [n for n in stray if n not in unlisted]
        if real: rec("D6 every number and date in the subject and body comes from a fact listed in facts_used", "fail", f"not traced: {real}. Copy figures from the fact sheet word for word and list the fact ids." + (f" (Also on the sheet but not listed: {unlisted}.)" if unlisted else ""))
        elif unlisted: rec("D6 every number and date in the subject and body comes from a fact listed in facts_used", "warn", f"on the fact sheet but not in facts_used: {', '.join(f'{n} is in {i}' for n, i in unlisted.items())}. Add the ids to facts_used in the draft header (the one edit the verifier may make), run draft_checks.py again, then answer D6 ok.")
        else: rec("D6 every number and date in the subject and body comes from a fact listed in facts_used", "ok")
        owned = {f.get("product") for f in sheet["facts"] if f["kind"] == "product"}
        pb = check_playbooks.load(h.get("play", "")) or {}
        ex = cfg["expansion"]; pitched = [ex[t]["product"] for t, _ in expansion_triggers(cfg) if ex[t]["play"] == h.get("play")]
        if any(p in owned for p in pitched): rec("D7 nothing pitched that the account already owns", "fail", f"{pitched} is owned")
        else: rec("D7 nothing pitched that the account already owns", "ok")
        claimed = [p for p in cfg["products"]["addons"] if re.search(rf"\byour {re.escape(p)}\b", text, re.I) and p not in owned] if not foreign else []
        if claimed: rec("D7b nothing claimed as owned that is not", "fail", f"text says 'your {claimed[0]}' but it is not owned")
        gate = next((f for f in sheet["facts"] if f["kind"] == "gate"), None)
        pitch = pb.get("message_type") in ("promotional", "commercial")
        mentions = [p for p in cfg["products"]["addons"] if p not in owned and re.search(re.escape(p), text, re.I)]
        if gate and (pitch or mentions): rec("D8 expansion gate respected", "fail", f"{gate['text']} Yet the play is {h.get('play')}" + (f" and the text names {mentions}" if mentions else ""))
        else: rec("D8 expansion gate respected", "ok")
        if pb.get("message_type") == "commercial" and a.get("channel_model") != "direct":
            ok = any(re.search(r"partner|distributor|" + re.escape((a.get("partner_name") or "~~").split(" (")[0]), x, re.I) for x in h.get("csm_must_check", []))
            rec("D9 a commercial draft on a partner-led, distributor or unknown-channel account tells the CSM to align with the partner first", "ok" if ok else "fail",
                "" if ok else f"channel is {a.get('channel_model')}; csm_must_check must say to align with {a.get('partner_name') or 'the partner'} before sending")
        dtext = json.dumps(json.loads((ROOT / h["deck"]).read_text(encoding="utf-8"))) if h.get("deck") and (ROOT / h["deck"]).is_file() else ""
        tp = trend_phrases(text + "\n" + dtext) if not foreign else sorted(L.phrase_hits(text, L.block(cfg, lang).get("trend_phrases") or []))
        if tp and not any(f.get("kind") in ("trend", "win") for f in used):
            rec("D23 a trend claim needs a trend fact with two dated points in facts_used", "fail", f"the text says {tp} but facts_used lists no fact of kind trend or win. A trend needs a trend fact with two dated points (a win fact also counts): list one, or state only today's figure.")
        elif tp: rec("D23 a trend claim needs a trend fact with two dated points in facts_used", "ok")
        calls = [f["id"] for f in used if f["from_call"]]
        if calls and (re.search(r"\b(on (our|the) call|you (said|mentioned|told)|as you said|in our (last )?meeting you)\b", text, re.I) if not foreign else L.phrase_hits(text, L.block(cfg, lang).get("attribution_phrases") or [])):
            rec("D10 nothing learned on a call is quoted or attributed", "warn", f"facts {calls} come from a call and the text refers to what the customer said: judge whether it attributes or quotes the recording")
    banned = phrase_hits(text, cfg["drafts"]["banned_phrases"]); press = phrase_hits(text, cfg["drafts"]["pressure_phrases"])
    lb = L.block(cfg, lang) if foreign else {}
    if foreign:
        banned += L.phrase_hits(text, lb.get("banned_phrases") or []); press += L.phrase_hits(text, lb.get("pressure_phrases") or [])
    rec("D11 no banned topic (price, discount, roadmap, guarantee, internal scores, AI or monitoring, how we know)", "fail" if banned else "ok", f"found: {banned}" if banned else "")
    rec("D12 no pressure language", "fail" if press else "ok", f"found: {press}" if press else "")
    if foreign: language_checks(h, body, text, lang, lb, cfg, a, contact, path, rec, aid)
    else: neg_claim_check(text, rec)
    if h.get("play") in WATCH_CUSTOMER_PLAYS:
        wb = sorted({m.group(1).lower() for m in WATCH_WORDS_RE.finditer(text)}) if not foreign else sorted(L.phrase_hits(text, lb.get("watch_words") or []))
        rec("D25 a watch check-in never uses risk, churn, silent, silence, quiet, score or at risk (the customer hears a value check-in, nothing else)", "fail" if wb else "ok", f"found: {wb}" if wb else "")
    comps = phrase_hits(text, [x for c in cfg["competitors"] for x in c["aliases"]])
    if comps: rec("D13 competitor named in customer text", "warn", f"names {comps}: judge whether any claim about a competitor is made. A claim needs checked evidence; criticism is never allowed.")
    try:
        import battlecard; copied = battlecard.copied_from_cards(text, battlecard.for_account(aid))
    except Exception: copied = []
    rec("D22 no sentence copied from a matched battle card's talk track or counter-arguments (market context is for the CSM's preparation, never customer text)", "fail" if copied else "ok",
        "; ".join(f"{c} ({' '.join(s.split()[:8])} ...)" for c, s in copied))
    X.check_text(text, used if sheet is not None else [], rec, body, a["segment"], foreign, cfg)      # D40 to D43 (WI-33)
    links = link_check(text, aid, cfg)
    rec("D14 every link is in config/resources.json or on the customer's own site, written in full", "fail" if links else "ok", "; ".join(links))
    people = [f"{c.get('first_name')} {c.get('last_name')}" for c in a.get("contacts") or [] if c is not contact]
    named = [p for p in people if p.lower() in body.lower()] + [e for e in EMAIL.findall(body) if e.lower() not in (cfg["csm"]["email"].lower(),)]
    rec("D15 no personal detail about any individual other than addressing the recipient", "fail" if named else "ok", f"names or addresses in the body: {named}" if named else "")
    words = len(body.split()); cap = cfg["drafts"]["email_max_words"].get(a["segment"], cfg["drafts"]["email_max_words"]["scale"]); subj_cap = cfg["drafts"]["subject_max_chars"]
    if not foreign:
        rec(f"D16 length within {cap} words for {a['segment']}", "fail" if words > cap else "ok", f"{words} words" if words > cap else "")
    else:
        chars = L.char_count(body); ccap = (lb.get("max_chars") or {}).get(a["segment"])
        if ccap and L.settings(cfg)["draft_view"] == "bilingual": ccap += 6 * cap      # the English half of a two-language email may use the English allowance (about six characters a word)
        if ccap: rec(f"D16 length within {ccap} characters for {a['segment']} ({L.NAMES.get(lang, lang)}, counted in characters)", "fail" if chars > ccap else "ok", f"{chars} characters" if chars > ccap else "")
        else: rec(f"D16 length within a character cap for {a['segment']} ({L.NAMES.get(lang, lang)})", "fail", f"not assessed: config/company.json drafts.languages.{lang}.max_chars has no cap for {a['segment']}")
        subj_cap = lb.get("subject_max_chars") or subj_cap
    rec(f"D17 subject present and at most {subj_cap} characters", "ok" if 0 < len(h.get("subject", "")) <= subj_cap else "fail", f"{len(h.get('subject', ''))} characters")
    left = re.findall(r"\{\{.*?\}\}|\[CONFIRM[^\]]*\]|<[A-Za-z_ ]+>", text)
    unresolved = [x for x in left if VOCAB_TOKEN.fullmatch(x)]
    if unresolved: rec("D18 placeholders left in the text", "fail", f"{unresolved}: a vocabulary placeholder was not resolved; read the play through scripts/render_playbook.py")
    elif left: rec("D18 placeholders left in the text", "warn", f"{left}: fine in a draft for the CSM to complete; never in a send request")
    # deck
    deck_n = deck_checks(h, aid, sheet, a["segment"], rec)
    plan = path.parent / f"{aid}.plan.md"
    said = [WORDNUM.get(x.lower(), int(x) if x.isdigit() else None) for x in SLIDES.findall(body + ("\n" + plan.read_text(encoding="utf-8") if plan.is_file() else ""))]
    wrong = sorted({n for n in said if n is not None and n not in (deck_n or {0})})    # "no deck (0 slides)" is true when there is no deck
    if said: rec("D20 the slide count stated in the plan and the email matches the deck", "fail" if wrong else "ok", f"text says {wrong} slides; the deck has {sorted(deck_n) if deck_n else 'no deck file'}" if wrong else "")
    judgement_checks(path, h, body, rec)
    return {"draft": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path), "account_id": aid, "date": day, "header": h, "checks": out,
            "draft_sha256": sha(path), "send_request_sha256": request_digest(send_request(h, body)) if not miss else None, "words": words}

# ------------------------------------------------------------------ the CSM's view of a draft (WI-31)
# Plain words for what a filed draft is, who it is for, what to check and what the checks said: read by scripts/ready_view.py (the one-screen
# "ready to send" page) and scripts/today.py (each draft under its action). Pure reading: nothing here writes or sends.
NOT_DRAFTS = (".plan.md", ".prep.md", ".ready.md")
AUDIENCE_PLAIN = {"ae": "the AE", "support": "support", "marketing": "marketing", "self": "you"}

def is_draft_file(p):
    p = Path(p); return p.suffix == ".md" and not p.name.endswith(NOT_DRAFTS) and p.parent.name != "ready"

def slug(text):
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9]+", "-", L.fold(str(text or "")).lower())).strip("-")[:48] or "x"

def _first_sentence(t, n=200):
    t = " ".join(str(t or "").split()); m = re.match(r"(.+?[.!?])(\s|$)", t)
    t = m.group(1) if m else t
    return t if len(t) <= n else t[:n - 3].rstrip() + "..."

def _side(p, suffix):
    q = p.with_name(p.name[:-3] + suffix)
    try: return json.loads(q.read_text(encoding="utf-8")) if q.is_file() else None
    except ValueError: return None

def verdict_plain(path):
    """(state, words, failures): state is checked, failed, dropped or not_checked; words is one plain sentence; failures one line each."""
    p = Path(path); v = _side(p, ".verdict.json")
    if v is None: return "not_checked", "Not checked yet: the evidence-verifier has not looked at this draft.", []
    if v.get("draft_sha256") != sha(p): return "not_checked", "Not checked yet: the draft was changed after the evidence-verifier checked it.", []
    n = len(v.get("checks") or [])
    if v.get("verdict") == "pass": return "checked", f"Checked: the evidence-verifier passed all {n} checks.", []
    if v.get("verdict") == "held": return "held", "Held: two evidence-verifier reviews disagree, so the decision is yours; it is not filed.", [_first_sentence(x) for x in v.get("must_fix") or []]
    fails = [_first_sentence(x) for x in v.get("must_fix") or []]
    if v.get("dropped"): return "dropped", f"Dropped: it failed the evidence-verifier twice ({count_noun(len(fails), 'problem')} left). Ask for a new draft.", fails
    return "failed", f"Not ready: the evidence-verifier failed {count_noun(len(fails), 'check') if fails else 'some checks'}. Fix them or ask for a new draft.", fails

def gatekeeper_plain(path):
    p = Path(path); r = _side(p, ".review.json")
    if not r: return None
    why = [_first_sentence(x, 160) for x in (r.get("reasons") or r.get("flags") or [])][:3]
    if r.get("verdict") == "release": return "Released by the send-gatekeeper."
    return f"Held by the send-gatekeeper for you to decide: {'; '.join(w.rstrip('.') for w in why) if why else 'no reason recorded'}."

def draft_summary(path):
    """One filed draft or internal note in the CSM's words: account name, recipient, subject, must-check lines, verdict. None when it is no draft."""
    p = Path(path)
    try: h, body = parse_draft(p)
    except Exception: return None
    aid = h.get("account_id"); a = (accounts() or {}).get(aid) or {}
    internal = is_internal_note(h)
    if internal:
        aud = h.get("audience"); who = AUDIENCE_PLAIN.get(aud, aud or "internal")
        if aud == "ae" and a.get("ae_owner"): who = f"{str(a['ae_owner']).split(' (')[0]} (the AE)"
        recipient, email, kind = who, None, f"Internal note for {AUDIENCE_PLAIN.get(aud, aud or 'internal')}"
    else:
        email = str(h.get("to") or "")
        c = next((c for c in a.get("contacts") or [] if (c.get("email") or "").lower() == email.lower()), None) if email else None
        nm = " ".join(x for x in ((c or {}).get("first_name"), (c or {}).get("last_name")) if x)
        recipient, kind = (f"{nm} ({email})" if nm else email or "recipient not available"), "Draft email"
    state, words, fails = verdict_plain(p)
    return {"path": str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p), "account_id": aid, "account_name": a.get("name") or aid or "account not available",
            "segment": h.get("segment") or a.get("segment"), "internal": internal, "kind": kind, "recipient": recipient, "email": email,
            "recipient_name": recipient.split(" (")[0], "subject": h.get("subject") or "", "body": body, "action_ids": list(h.get("action_ids") or []),
            "must_check": [str(x) for x in h.get("csm_must_check") or [] if str(x).strip()], "deck": h.get("deck"),
            "verdict": state, "verdict_words": words, "failures": fails, "gatekeeper": None if internal else gatekeeper_plain(p),
            "ready_name": f"{slug(a.get('name') or aid)}-{slug(recipient.split(' (')[0])}-{slug(p.stem.split('-', 1)[-1] if aid and p.stem.startswith(str(aid)) else p.stem)}.md"}

def draft_summaries(day):
    """{action_id: [summary, ...]} for every draft and internal note filed under drafts/<day>; drafts with no action id sit under ''."""
    d = ROOT / f"drafts/{day}"; out = {}
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        if not is_draft_file(p): continue
        s = draft_summary(p)
        if not s: continue
        for aid_ in s["action_ids"] or [""]: out.setdefault(aid_, []).append(s)
    return out

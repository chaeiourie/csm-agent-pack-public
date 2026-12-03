#!/usr/bin/env python3
"""The one held list: every message the send-gatekeeper held or rejected, in plain words. No model; read-only.

Usage: python3 scripts/held.py [--all] [--every-day] [--json]
  (no flag)    the run day's held messages still waiting for the CSM's decision
  --all        also the ones the CSM already decided
  --every-day  every day on file, not only the run day
  --json     the list as JSON (what the board embeds)

The board (build_board.py), the morning view (today.py) and held_help.py all read this module, so "held" means one thing
everywhere: the gatekeeper's review beside a draft (drafts/<day>/<name>.review.json) has verdict hold or reject, or
release.py recorded it as held. Each problem is one entry:
  - every check that reads flag or reject, and
  - every check that reads ok but carries blocks_send: true (for example V3 when the holiday calendar is not verified):
    the check passed, but the guard still will not send it, so it is listed and never read as fine.
Each entry says the problem in plain words, who fixes it, and what to say to Claude; the check id is only a small tag.
A message is named by its account name and subject, never by its hash. The 16-character ticket is kept for recording
the CSM's decision (/feedback <ticket> sent edited), nothing else.
A message the gatekeeper passed but release.py kept because automatic sending is off (class not graduated, no legal sign-off, no signing key)
is NOT held: it is "Ready for you to send by hand", with nothing to fix, and never counted as held.
A ledger line (state/review_ledger.jsonl) with no review file beside any draft is still listed, by its ticket and class, so nothing held is lost. It writes nothing and sends nothing. A held message can always be sent by the CSM by hand after fixing it.
"""
import hashlib, json, sys
from common import ROOT, load_json, read_jsonl

RECORD = "python3 scripts/record_decision.py {t} <sent_unchanged|sent_edited|discarded>"

# check id -> (plain words, who fixes it, what to say to Claude). {acc} is the account name, {country} the recipient's country.
CHECKS = {
    "R1": ("Raw template text would show in the message (a merge field, a placeholder or formatting marks).", "Claude (the drafter)", "Say \"redraft the {acc} message without the placeholder\"."),
    "R2": ("The greeting does not use the recipient's first name as it is on the record.", "You, or Claude", "Fix the greeting by hand, or say \"redraft the {acc} message with the right greeting\"."),
    "R3": ("The subject line is empty, too long or carries a draft tag.", "You, or Claude", "Edit the subject by hand, or say \"shorten the subject of the {acc} message\"."),
    "R4": ("A link in the message is not one the pack allows.", "You, or Claude", "Remove the link by hand, or say \"redraft the {acc} message without that link\"."),
    "R5": ("The message is too long, or is not signed with your name.", "You, or Claude", "Shorten or sign it by hand, or say \"shorten the {acc} message\"."),
    "R6": ("The message has a table or a very long paragraph.", "You, or Claude", "Split it by hand, or say \"redraft the {acc} message in short paragraphs\"."),
    "R7": ("A deck or attachment goes with it, and those are never sent automatically.", "You", "Read the attachment, then send it yourself."),
    "R9": ("It is written in another language (beta); the first ones in a language are read by you.", "You", "Read it; if it is right, send it yourself."),
    "C1": ("The evidence check did not pass this exact message (it changed, or it was never checked).", "Claude (the evidence-verifier)", "Say \"check the {acc} draft again\"."),
    "C2": ("The tone may be wrong for this customer.", "You", "Read it and soften it by hand, or say \"redraft the {acc} message in a warmer tone\"."),
    "C3": ("It does not read as one person writing to one person.", "You, or Claude", "Say \"redraft the {acc} message as a personal note\"."),
    "C4": ("It names a competitor, or uses banned or pressure wording.", "You, or Claude", "Remove the wording by hand, or say \"redraft the {acc} message without it\"."),
    "C5": ("It asks for more than one thing, or the ask is not easy to say yes to.", "You, or Claude", "Say \"redraft the {acc} message with one easy ask\"."),
    "P1": ("The recipient is not allowed: not an active contact, more than one recipient, or a white-glove account.", "You", "Check the recipient. White-glove mail is always yours to send."),
    "P2": ("This kind of message is never sent automatically.", "You", "Read it and send it yourself if it is right."),
    "P3": ("The recipient's country has no rule in the compliance settings{country_in}.", "You, with Claude", "Say \"add the compliance rule for {country}\". It is a protected setting, so Claude explains the impact and asks you before changing it."),
    "P4": ("The body has personal data or another customer's data.", "Claude (the drafter)", "Do not send it. Say \"redraft the {acc} message\"."),
    "P5": ("It quotes or attributes something said on a call.", "You, or Claude", "Remove the quote by hand, or say \"redraft the {acc} message without the call quote\"."),
    "P6": ("It is not signed by a named person at your company.", "You", "Add your signature by hand."),
    "P7": ("The AI disclosure line the compliance settings require is missing.", "You", "Add the disclosure line by hand before sending."),
    "P8": ("The recipient is not on {acc}'s confirmed recipient list yet.", "You, at a terminal", "Say \"propose recipients for {acc}\", then confirm them yourself: python3 scripts/confirm_recipients.py confirm \"{acc}\"."),
    "V1": ("The topic may not concern a product they own or a problem their data shows.", "You", "Read it and decide; say \"why was the {acc} message held?\" for the detail."),
    "V2": ("There is a live problem or the renewal is close, so a person should send this.", "You", "Read it against the open problem and send it yourself if it still fits."),
    "V3": ("The date is not safe: a public holiday or quiet period, a date already past, or a holiday calendar that is not confirmed{country_in}.", "You, with Claude", "Check the date. If the calendar is not confirmed, say \"add the holiday calendar for {country}\" (a protected setting: Claude asks before changing it)."),
    "V4": ("The recipient's role may not fit what the message asks.", "You", "Tell Claude who should get it, or add the right contact in your CRM."),
    "V5": ("This contact was written to recently.", "You", "Wait, or send it yourself if it cannot wait."),
    "V6": ("A business claim in it may not match the customer's site.", "You", "Check the claim and correct it by hand."),
    "V7": ("The account is partner-led: align with the partner first.", "You", "Talk to the partner, then send it yourself."),
    "B1": ("Another message in today's batch goes to the same person.", "You", "Keep one of the two."),
    "B2": ("More than a third of today's batch shares one fault, so the cause is upstream.", "Claude", "Say \"why were today's messages held?\"."),
    "L1": ("One of your saved lessons applies to it.", "You", "Read it with the lesson in mind."),
}
GENERIC = ("A send check flagged it.", "You", "Say \"why was the {acc} message held?\".")

def _ticket(req):
    """The 16-character ticket release.py writes for a send request (the start of its hash)."""
    return hashlib.sha256(json.dumps(req, sort_keys=True).encode()).hexdigest()[:16] if req is not None else None

def _plain(cid, acc, country, reason, ok_but_blocks=False):
    words, who, say = CHECKS.get(cid, GENERIC)
    f = {"acc": acc, "country": country or "the recipient's country", "country_in": f" ({country})" if country else ""}
    return {"code": cid, "plain": words.format(**f), "who": who, "say": say.format(**f), "detail": str(reason or "")[:300],
            "ok_but_blocks": ok_but_blocks}

def _items(review, acc):
    country = review.get("recipient_country"); out = []
    for c in review.get("checks") or []:
        r = c.get("result")
        if r in ("flag", "reject"): out.append(_plain(c.get("id"), acc, country, c.get("reason")))
        elif r == "ok" and c.get("blocks_send"): out.append(_plain(c.get("id"), acc, country, c.get("reason"), ok_but_blocks=True))
    if not review.get("checks"):      # a review without its checks: the flags are all there is
        for fl in review.get("flags") or []:
            cid, _, why = str(fl).partition(" "); out.append(_plain(cid, acc, country, why))
    return out

def _verdict(review, items):
    """reject, hold, by_hand (the gatekeeper found nothing; release.py kept it only because automatic sending is off for it: the class is not
    graduated, there is no legal sign-off or no signing key) or None (released)."""
    v = str(review.get("verdict") or ""); rec = str(review.get("recorded_as") or "")
    if v == "reject" or rec.startswith("reject"): return "reject"
    if v == "release" and rec.startswith("hold") and not items: return "by_hand"
    if v in ("hold", "release") and (v == "hold" or rec.startswith("hold")): return "hold"
    return None

BY_HAND_BADGE = "Ready for you to send by hand: automatic sending is off"

def badge(e):
    if e["verdict"] == "by_hand": return BY_HAND_BADGE
    n = len(e["items"]); things = f"{n} thing{'s' if n != 1 else ''} to fix"
    return f"Rejected: {things} · do not send" if e["verdict"] == "reject" else f"Held: {things} · do not send as is"

def by_hand(e):
    if e["verdict"] == "reject": return "Do not send this one as it stands: ask Claude to redraft it."
    if e["verdict"] == "by_hand": return "Nothing to fix: every send check passed. Read it, send it from your own mailbox, then tell Claude what you did."
    if not e["items"]: return "No problem was recorded: read it, then send it by hand or discard it, and tell Claude what you did."
    return "You can send this by hand after fixing these: edit the draft, send it from your own mailbox, then tell Claude what you did."

def record_line(e):
    t = e.get("ticket")
    if not t: return "Tell Claude what you did with it."
    return (f'Tell me what you did, in chat: say "ticket {t} discarded" (or "sent unchanged", or "sent edited: <what you changed>") '
            "and I record it for you (WI-28: a to-do is something you say, never a command to type).")

def entries(include_decided=False, day=None, include_by_hand=False):
    """The held or rejected messages of the run day (day="all": every day on file). Each: {account_id, account_name, subject, to, day, draft,
    review, ticket, verdict, decided, items[], n, badge, by_hand, record, why}. A message the gatekeeper passed and release.py kept only because
    automatic sending is off is not held (verdict by_hand): it is listed only with include_by_hand, and never counted as held."""
    if day is None:
        from common import today
        day = today().isoformat()
    ledger = {}
    for x in read_jsonl("state/review_ledger.jsonl"): ledger[x.get("ticket")] = x      # the newest line per ticket says where it stands
    out, seen = [], set()
    dd = ROOT / "drafts"
    for rp in sorted(dd.glob("*/*.review.json"), reverse=True) if dd.is_dir() else []:
        rel = str(rp.relative_to(ROOT)); review = load_json(rel)
        if not isinstance(review, dict): continue
        base = rel[: -len(".review.json")]; md = base + ".md"
        req = load_json(base + ".send_request.json"); t = _ticket(req); seen.add(t)      # every day's reviews count as seen, so an older day's ticket never comes back as a ledger-only line
        if day != "all" and rp.parent.name != day: continue
        hdr = {}
        try:
            import draft_lib; hdr, _ = draft_lib.parse_draft(ROOT / md)
        except Exception: pass
        aid = review.get("account_id") or hdr.get("account_id") or rp.name.split("-")[0]
        acc = (load_json(f"data/accounts/{aid}.json") or {}).get("name") or review.get("account_name") or aid
        items = _items(review, acc); v = _verdict(review, items)
        if not v or (v == "by_hand" and not include_by_hand): continue
        lg = ledger.get(t) or {}
        to = (req or {}).get("to") or hdr.get("to") or ""
        e = {"account_id": aid, "account_name": acc, "subject": (req or {}).get("subject") or hdr.get("subject") or "subject not available",
             "to": ", ".join(to) if isinstance(to, list) else str(to), "day": rp.parent.name, "draft": md if (ROOT / md).is_file() else None, "review": rel,
             "ticket": t, "verdict": v, "decided": lg.get("csm_decision"), "items": items, "class_key": review.get("class_key"),
             "why": str(review.get("recorded_as") or "")[:300]}
        out.append(e)
    for t, x in ledger.items():      # a ledger line with no review file on disk: still held, named by its class
        if t in seen or x.get("gatekeeper_verdict") == "release": continue
        items = [_plain(str(f).partition(" ")[0], "this account", None, str(f).partition(" ")[2]) for f in x.get("flags") or []]
        out.append({"account_id": None, "account_name": None, "subject": x.get("class_key") or "unknown class", "to": "", "day": str(x.get("at") or "")[:10], "draft": None,
                    "review": None, "ticket": t, "verdict": "reject" if x.get("gatekeeper_verdict") == "reject" else "hold", "decided": x.get("csm_decision"), "items": items,
                    "class_key": x.get("class_key"), "why": ""})
    for e in out: e.update(n=len(e["items"]), badge=badge(e), by_hand=by_hand(e), record=record_line(e))
    return [e for e in out if include_decided or not e["decided"]]

def for_draft(draft_rel):
    """The held entry for one draft (decided or not), or None when it is not held."""
    d = str(draft_rel or "").split("/")
    return next((e for e in entries(include_decided=True, day=d[1] if len(d) > 2 else "all", include_by_hand=True) if e["draft"] == draft_rel), None)

def name(e):
    """How a message is named: account and subject, never the hash."""
    return f"{e['account_name']}: \"{e['subject']}\"" if e.get("account_name") else f"Ticket {e['ticket']} (class {e['subject']}; no review file beside a draft)"

def lines(include_decided=False, day=None):
    """One line per held message of the run day, for the morning view (today.py) and the digest."""
    out = []
    for e in entries(include_decided, day):
        probs = " ".join(f"({i}) {x['plain']} Who fixes it: {x['who']}. {x['say']} [{x['code']}]" for i, x in enumerate(e["items"], 1))
        out.append(f"{name(e)}" + (f" to {e['to']}" if e["to"] else "") + f". The send check {'rejected' if e['verdict'] == 'reject' else 'held'} it: {e['badge']}." + (f" {probs}" if probs else " No flag recorded.") + f" {e['by_hand']} {e['record']}")
    return out

def count(include_decided=False, day=None): return len(entries(include_decided, day))

if __name__ == "__main__":
    args = sys.argv[1:]
    if any(a in ("-h", "--help") for a in args): sys.exit(__doc__)
    es = entries("--all" in args, "all" if "--every-day" in args else None)
    if "--json" in args: print(json.dumps(es, indent=1)); sys.exit(0)
    if not es: print("No held message is waiting for you.")
    for l in lines("--all" in args, "all" if "--every-day" in args else None): print("- " + l)
    print("Read-only: nothing was changed and nothing was sent.")

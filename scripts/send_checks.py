#!/usr/bin/env python3
"""The mechanical half of the send-gatekeeper's review.

Usage: python3 scripts/send_checks.py <send_request.json>      one message  -> <request>.send_checks.json
       python3 scripts/send_checks.py --batch <folder>         every request in a folder, plus the batch checks B1 and B2

Each check is ok, flag or reject. Any flag means the message is held for the CSM. A reject is a
privacy rule or a ban broken. The judgement checks (C2, C3, C5, P5, V1, V4, V6, L1) are the
agent's; scripts/write_review.py combines both halves and records the decision.
Set CSM_TEST_NOW (ISO datetime) to test timing rules on another date.
"""
import json, os, re, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from common import ROOT, company, today, load_json, read_jsonl, parse_date, read_json_or_stop
from common import plural as count_noun
import draft_lib, check_playbooks, send_policy, confirm_recipients, languages, no_trace

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_TEXT = re.compile(rf"\b(\d{{1,2}}) ({MONTHS}) (\d{{4}})\b")
JUDGEMENT = ["C2", "C3", "C5", "P5", "V1", "V4", "V6", "L1"]

def compliance():
    """The per-country rules. An eval on the demo world swaps this for its own fixture (evals/gatekeeper/fixture_compliance.json)."""
    return load_json("config/compliance.json")

def now_utc():
    t = os.environ.get("CSM_TEST_NOW")
    if t: return datetime.fromisoformat(t)
    d = today()      # the dummy profile pins the date; mid-morning in the CSM's time zone
    return datetime(d.year, d.month, d.day, 2, 30, tzinfo=timezone.utc)

def check(req_path):
    req_path = Path(req_path).resolve(); cfg = company(); out = []
    def rec(cid, result, reason="", **extra): out.append({"id": cid, "result": result, "reason": reason, **extra})
    req = read_json_or_stop(req_path, "ask Claude to write this message again from its draft, then run the check again"); text = f"{req.get('subject', '')}\n{req.get('body', '')}"; body = req.get("body", "")
    md = Path(str(req_path).replace(".send_request.json", ".md")); vp = Path(str(req_path).replace(".send_request.json", ".verdict.json"))
    try: h, dbody = draft_lib.parse_draft(md)
    except Exception as e:
        return {"request": str(req_path), "checks": [{"id": "C1", "result": "flag", "reason": f"no readable draft beside the request ({e})"}], "header": None}
    aid = h["account_id"]; a = load_json(f"data/accounts/{aid}.json") or {}; m = load_json(f"data/metrics/{aid}.json", {})
    day = draft_lib.day_of(req_path); now = now_utc(); run_day = now.astimezone(ZoneInfo(cfg["csm"]["timezone"])).date()
    run_date = today()      # WI-05: "is this date in the past" is judged against the run date (the demo's pinned date), never the host clock; run_day stays the real day for the send log
    pb = check_playbooks.load(h.get("play", "")) or {}
    # --- rendering
    raw = re.findall(r"\{\{.*?\}\}|\[CONFIRM[^\]]*\]|\[DRAFT[^\]]*\]|<[A-Za-z_ ]+>|\*\*|```|^#{1,4} |\]\(http|<!--", text, re.M)
    rec("R1", "flag" if raw else "ok", f"would show as raw text: {sorted(set(raw))}" if raw else "")
    lang = languages.code_of(h)
    rec("R9", "flag" if lang != "en" else "ok", f"the message is in {languages.NAMES.get(lang, lang)} (beta): the greeting, length and paragraph checks R2, R5 and R6 are written for English, and a language is only released after the CSM has read the first drafts in it and graduated its class. Held for the CSM." if lang != "en" else "")
    to = req.get("to") or []; contact = next((c for c in a.get("contacts") or [] if (c.get("email") or "").lower() == (to[0].lower() if to else "")), None)
    g = re.match(r"\s*(Hi|Hello|Dear) ([^,\n]+),", body)
    ok = bool(g and contact and g.group(2).strip() == contact.get("first_name"))
    rec("R2", "ok" if ok else "flag", "" if ok else f"greeting '{g.group(0).strip() if g else 'none'}' does not use the recipient's first name as on the record ({contact.get('first_name') if contact else 'no contact'})")
    subj = req.get("subject", ""); cap = cfg["drafts"]["subject_max_chars"]
    bad = (["over %d characters" % cap] if len(subj) > cap else []) + (["carries a draft or AI tag"] if re.search(r"\[(DRAFT|AI)", subj, re.I) else []) + (["empty"] if not subj.strip() else [])
    rec("R3", "flag" if bad else "ok", "subject " + ", ".join(bad) if bad else "")
    links = draft_lib.link_check(text, aid, cfg); rec("R4", "flag" if links else "ok", "; ".join(links))
    words = len(body.split()); wcap = cfg["drafts"]["email_max_words"]["scale"]
    sig = cfg["csm"]["name"] in body and "Customer Success" in body
    r5 = ([f"{words} words, limit {wcap}"] if words > wcap else []) + ([] if sig else [f"no signature naming {cfg['csm']['name']}, Customer Success"])
    rec("R5", "flag" if r5 else "ok", "; ".join(r5))
    long_par = [p for p in body.split("\n\n") if len(p.split()) > 70]
    r6 = (["a table or pipe character"] if "|" in body else []) + ([f"{count_noun(len(long_par), 'paragraph')} over 70 words"] if long_par else [])
    rec("R6", "flag" if r6 else "ok", "; ".join(r6))
    rec("R7", "flag" if h.get("deck") or req.get("attachments") else "ok", "a deck or attachment is present: never sent automatically" if h.get("deck") or req.get("attachments") else "")
    # --- content
    v = json.loads(vp.read_text(encoding="utf-8")) if vp.is_file() else None
    c1 = []
    if not v: c1.append("no verifier verdict")
    elif v.get("verdict") != "pass": c1.append(f"verifier verdict is {v.get('verdict')}")
    elif v.get("send_request_sha256") != draft_lib.request_digest(req): c1.append("the request differs from what the verifier passed")
    if draft_lib.send_request(h, dbody) != req: c1.append("the request is not identical to the draft's subject, recipient and body")
    rec("C1", "flag" if c1 else "ok", "; ".join(c1))
    banned = draft_lib.phrase_hits(text, cfg["drafts"]["banned_phrases"] + cfg["drafts"]["pressure_phrases"])
    comps = draft_lib.phrase_hits(text, [x for c in cfg["competitors"] for x in c["aliases"]])
    banned += no_trace.hits(text + "\n" + json.dumps(req, ensure_ascii=False))      # the owner's no-trace terms (scripts/no_trace.py), by place, never the term
    rec("C4", "reject" if banned else ("flag" if comps else "ok"), f"banned or pressure wording: {banned}" if banned else (f"names a competitor: {comps}" if comps else ""))
    # --- privacy and compliance
    p1 = []
    if len(to) != 1: p1.append(f"{len(to)} recipients; exactly one is required")
    if not contact: p1.append("recipient is not a contact on this account")
    elif (contact.get("status") or "Active") != "Active": p1.append(f"recipient status is {contact.get('status')}")
    if to and draft_lib.do_not_contact(to[0], aid): p1.append("on the do-not-contact list")
    wg = a.get("segment") != "scale"
    rec("P1", "reject" if (wg or p1) else "ok", "; ".join((["white-glove account: mail is never sent automatically"] if wg else []) + p1))
    mtype = pb.get("message_type") or "unknown"
    blocked = h.get("play") in load_json("config/permissions.json")["limits"]["scale_send"]["blocked_plays"]
    p2 = ([f"message type is {mtype}, not service"] if mtype != "service" else []) + ([f"play {h.get('play')} is never sent automatically"] if blocked else [])
    rec("P2", "flag" if p2 else "ok", "; ".join(p2))
    comp = compliance(); country = a.get("country")
    rule = (comp["countries"].get(country) or {}).get("service") if country else None
    rec("P3", "flag" if not country or country not in comp["countries"] or country.startswith("_") else "ok",
        (f"country '{country}' is not in the record or in config/compliance.json" if not country or country not in comp["countries"] else f"rule for {country}: {rule}" + ("" if __import__("send_policy").compliance_signed(comp)[0] else "; no legal sign-off yet (a filled-in one: by and date), so release.py will hold")))
    people = [f"{c.get('first_name')} {c.get('last_name')}" for c in a.get("contacts") or [] if c is not contact]
    p4 = [p for p in people if p.lower() in body.lower()] + [e for e in draft_lib.EMAIL.findall(body) if e.lower() != cfg["csm"]["email"].lower()] + draft_lib.leak_check(text, aid) + re.findall(r"\b[A-Z0-9]{10,12}\b(?=.*serial)", body)
    rec("P4", "reject" if p4 else "ok", f"personal or other-customer data in the body: {p4}" if p4 else "")
    rec("P6", "ok" if sig else "flag", "" if sig else f"sender not identified as a named person at {cfg.get('company') or 'your company'}")
    r8, why8 = confirm_recipients.p8(aid, a, to)       # beside P1 and the allowlist: the recipient is on THIS account's list the CSM confirmed at a terminal
    rec("P8", r8, why8)
    ai = comp.get("ai_disclosure") or {}
    rec("P7", "flag" if ai.get("required") and ai.get("line") and ai["line"] not in body else "ok", "the required AI disclosure line is missing" if ai.get("required") and ai.get("line") and ai["line"] not in body else ("disclosure requirement unknown (config/compliance.json): not required today" if ai.get("required") is None else ""))
    # --- relevance
    v2 = []
    risk = (load_json(f"state/risk/{today().isoformat()}.json") or {}).get("accounts", {}).get(aid) or {}
    if m.get("p1_open"): v2.append(f"{count_noun(m['p1_open'], 'P1 ticket')} open")
    if risk.get("band") in ("orange", "red"): v2.append(f"risk band is {risk['band']}")
    if risk.get("band_changed") and risk.get("band") != "green": v2.append(f"risk band changed to {risk['band']} today")
    dtr = m.get("days_to_renewal")
    if dtr is not None and 0 <= dtr <= 60 and m.get("is_final_term_year") is not False: v2.append(f"renewal is {dtr} days away")
    rec("V2", "flag" if v2 else "ok", "; ".join(v2))
    v3 = []; note = ""
    pol = send_policy.load_policy(); okc, why = send_policy.local_ok(country, now, pol) if country else (False, "no country")
    if not okc and why.startswith(("public holiday", "quiet period")): v3.append(why)
    elif not okc: note = f"not sendable right now ({why}); the guard holds it until a valid window"
    sentence_of = lambda mm: text[max(text.rfind(".", 0, mm.start()), text.rfind("\n", 0, mm.start())) + 1: mm.end()]
    # a date copied from one of the customer's own recorded facts (a reading date, a last-seen date) is history, not a stale deadline: exempt it unless its sentence looks forward
    sheet_p = ROOT / f"drafts/{day}/{aid}.facts.json"
    try: sheet = json.loads(sheet_p.read_text(encoding="utf-8")) if sheet_p.is_file() else {}
    except ValueError: sheet = {}
    recorded = " ".join(f.get("text", "") for f in sheet.get("facts", []) if f.get("id") in (h.get("facts_used") or [])).lower()
    from_record = lambda mm: date_from_record(mm.group(0), sentence_of(mm), recorded)
    past = [mm.group(0) for mm in DATE_TEXT.finditer(text) if "expired" not in sentence_of(mm).lower() and not from_record(mm) and (parse_date(f"{mm.group(3)}-{list(MONTHS.split('|')).index(mm.group(2)) + 1:02d}-{int(mm.group(1)):02d}") or run_date) < run_date]
    if past: v3.append(f"mentions a date already past: {past}")
    season = (a.get("gainsight") or {}).get("seasonality")
    if season: v3.append(f"the account has a seasonal note; confirm this is not a quiet period: \"{draft_lib.first_words_safe(season)}\"")
    # not sendable now (e.g. holiday calendar unverified): the rule is unchanged (the guard holds it), but the check says so and never reads as plain OK
    rec("V3", "flag" if v3 else "ok", "; ".join(v3) or note, **({"blocks_send": True} if note and not v3 else {}))
    v5 = []
    for e in read_jsonl("state/contact_log.jsonl"):
        d = parse_date(e.get("at"))
        if d and to and e.get("to", "").lower() == to[0].lower() and 0 <= (run_day - d).days < 14: v5.append(f"this contact was written to on {d.isoformat()}")
    rec("V5", "flag" if v5 else "ok", "; ".join(v5))
    money = sorted({x.lower() for x in draft_lib.MONEY_WORDS.findall(text)})
    v7 = a.get("channel_model") != "direct" and (mtype == "commercial" or money)
    rec("V7", "flag" if v7 else "ok", f"channel is {a.get('channel_model')}" + (f" (partner {a.get('partner_name')})" if a.get("partner_name") else "") + f" and the message touches {money or 'a commercial play'}: align with the partner first" if v7 else "")
    return {"request": str(req_path.relative_to(ROOT)) if req_path.is_relative_to(ROOT) else str(req_path), "account_id": aid, "account_name": a.get("name"), "to": to,
            "class_key": h.get("message_class"), "play": h.get("play"), "message_type": mtype, "recipient_country": country, "checks": out,
            "request_sha256": draft_lib.request_digest(req), "judgement_needed": JUDGEMENT}

FORWARD = re.compile(r"\b(by|before|until|due|deadline|expires?|expiring|renews?|renewal|will|upcoming|next|from)\b", re.I)
def date_from_record(date_text, sentence, recorded):
    """V3: a date that one of the customer's own listed facts carries (a reading date, a last-seen date) is history, not a stale deadline; it is exempt unless its sentence looks forward."""
    return date_text.lower() in (recorded or "").lower() and not FORWARD.search(sentence)

def batch(folder):
    files = sorted(Path(folder).resolve().glob("*.send_request.json")); res = {f: check(f) for f in files}
    seen = {}
    for f, r in res.items():
        for t in r.get("to") or []: seen.setdefault(t.lower(), []).append(f)
    for f, r in res.items():
        dup = [g.name for t in r.get("to") or [] for g in seen[t.lower()] if g != f]
        r["checks"].append({"id": "B1", "result": "flag" if dup else "ok", "reason": f"another request in this batch goes to the same person: {dup}" if dup else ""})
    counts = {}
    for r in res.values():
        for c in r["checks"]:
            if c["result"] != "ok": counts[c["id"]] = counts.get(c["id"], 0) + 1
    upstream = sorted(k for k, n in counts.items() if len(res) >= 3 and n > len(res) / 3)
    for f, r in res.items():
        r["checks"].append({"id": "B2", "result": "flag" if upstream else "ok", "reason": f"more than a third of the batch is flagged for {upstream}: the fault is upstream; hold the whole batch" if upstream else ""})
        Path(str(f).replace(".send_request.json", ".send_checks.json")).write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8")
    return res, upstream

def show(r):
    print(f"== {Path(r['request']).name}  to {r.get('to')}  class {r.get('class_key')}  type {r.get('message_type')}")
    for c in r["checks"]:
        if c["result"] != "ok" or c["reason"]: print(f"   {'HELD' if c.get('blocks_send') else c['result'].upper():6} {c['id']}  {c['reason']}")
    bad = [c["id"] for c in r["checks"] if c["result"] != "ok"]; held = [c["id"] for c in r["checks"] if c.get("blocks_send")]
    print(f"   mechanical result: {'no flags' if not bad else 'flags ' + ', '.join(bad)}{'; NOT SENDABLE NOW: ' + ', '.join(held) if held else ''}. Still to judge: {', '.join(r.get('judgement_needed', []))}")

def needs_from_you(res):
    """What is missing that stops a send, in plain words and grouped, so nothing is held silently: [(what is missing, what to add, [accounts])].
    The CSM adds it (these files are theirs to edit) and runs the same check again; the batch is checked from scratch, so a hold clears when the cause does."""
    missing, no_country, calendar = {}, [], []
    for r in res.values():
        name = r.get("account_name") or r.get("account_id")
        for c in r["checks"]:
            if c["id"] == "P3" and c["result"] != "ok" and "is not in the record or in config/compliance.json" in c.get("reason", ""):
                (missing.setdefault(r.get("recipient_country"), []) if r.get("recipient_country") else no_country).append(name)
            if c["id"] == "V3" and c.get("blocks_send") and "calendar" in c.get("reason", "").lower() and name not in calendar: calendar.append(name)
    out = [(f"{ctry}: no sending rule", f"add {ctry} to config/compliance.json (its rule, reviewed by your legal) and to config/send_policy.json (its working days and holidays), spelled exactly as on the account record", sorted(set(a)))
           for ctry, a in sorted(missing.items())]
    if no_country: out.append(("no country on the account record", "add the country to the account in your CRM export; a message cannot be checked against a country's rules without it", sorted(set(no_country))))
    if calendar: out.append(("the holiday calendar for this year is not verified", "load the year's dates in config/send_policy.json and add the year to calendar_verified_for_years", sorted(set(calendar))))
    return out

def print_needs(res):
    need = needs_from_you(res)
    if not need: return
    print("\nWhat is missing (nothing is held silently; add it, then run the same command again and the whole batch is checked from scratch):")
    for what, how, who in need: print(f"  - {what}: {how}. Affects {len(who)}: {', '.join(who[:6])}{' and more' if len(who) > 6 else ''}")

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    if len(sys.argv) == 3 and sys.argv[1] == "--batch":
        res, upstream = batch(sys.argv[2])
        for r in res.values(): show(r)
        print(f"\n{count_noun(len(res), 'request')}." + (f" BATCH HOLD: {upstream}" if upstream else ""))
        print_needs(res)
    elif len(sys.argv) == 2:
        p = Path(sys.argv[1]).resolve(); res, _ = batch(p.parent); show(res[p])
    else: sys.exit("usage: send_checks.py <send_request.json> | --batch <folder>")

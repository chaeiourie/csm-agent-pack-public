"""Facts a CSM decides with (WI-32): the renewal clock, the renewal opportunity, ticket age and reply state, recent closed tickets, recent
timeline notes, the seasonality note, the source system's own health score beside this run's status, the CRM's competitor field, the NPS score
with its response date, the customer's own decision criterion and timing from a call, and every reviewed signal's caveats.

Called by draft_lib.fact_sheet after every other fact, so no earlier fact id moves. Every fact here is internal (customer_safe False): it is for
the CSM's judgement, the prep sheet and the note to the AE, never customer copy. Date arithmetic (ticket age, the notice deadline) is done here,
by script, from the run date; nobody counts days by hand. A field the export does not carry reads "not available", never a guess.
`context_lines` prints the same facts for `account_review.py context` so a reviewer may state the figures.
"""
import re
from datetime import timedelta
from common import ROOT, company, parse_date

TL_DAYS = 60            # timeline notes from the last 60 days
CLOSED_DAYS = 90        # closed tickets from the last 90 days
MAX_CLOSED, MAX_TL, MAX_CAVEATS = 8, 5, 3
REPLY_FIELDS = ("first_response", "first_response_at", "first_response_date", "first_reply", "first_reply_at", "last_agent_reply", "agent_replied", "responded")
NOTICE_FIELDS = ("notice_days", "notice_period_days", "notice_period")
DECIDE = re.compile(r"\b(decid\w*|decision\w*|criteri\w*|turn on|matters? most|deciding factor)\b", re.I)
WHEN = re.compile(r"\b(before|by|until|in|end of|after)\b.{0,40}\b(january|february|march|april|may|june|july|august|september|october|november|december|"
                  r"q[1-4]|quarter|renewal|year|month|week|spring|summer|autumn|fall|winter)\b", re.I)
WHY_CALL = ("learned on a call the CSM was on: the customer said it to the CSM directly, so the CSM may refer to it with that contact; "
            "for the prep sheet and the note to the AE (internal), never quoted in customer copy")

def _fmt(d):
    d = d if hasattr(d, "toordinal") else parse_date(d)
    return f"{d.day} {d.strftime('%B')} {d.year}" if d else None

def _yes_no(v):
    s = str(v).strip().lower() if v is not None else ""
    if s in ("true", "yes", "y", "1", "auto", "auto-renew", "auto renew"): return "yes"
    if s in ("false", "no", "n", "0", "manual"): return "no"
    return None

def _num(v):
    try: return int(float(str(v).strip().split()[0]))
    except Exception: return None

def renewal_clock(a, run):
    """(text, extras): auto-renew, notice period and the notice deadline. The deadline is renewal date minus the notice period, by script."""
    ren = a.get("renewal") or {}
    ar = _yes_no(ren.get("auto_renew")); rdate = parse_date(ren.get("date"))
    nd = next((_num(ren.get(k)) for k in NOTICE_FIELDS if _num(ren.get(k)) is not None), None)
    if nd is None: nd = next((_num((a.get("extra") or {}).get(k)) for k in (a.get("extra") or {}) if "notice" in k.lower() and _num((a.get("extra") or {}).get(k)) is not None), None)
    parts = [f"auto-renew {ar}" if ar else "auto-renew not available (the export has no auto-renew value)"]
    deadline = None
    if nd is None: parts.append("notice period not available (the export has no notice-period field)"); parts.append("notice deadline not available")
    else:
        parts.append(f"notice period {nd} days")
        if rdate:
            deadline = rdate - timedelta(days=nd); left = (deadline - run).days
            parts.append(f"notice deadline {_fmt(deadline)} " + (f"(in {left} days)" if left >= 0 else f"(passed {-left} days ago)"))
        else: parts.append("notice deadline not available (no renewal date on record)")
    text = "Renewal clock: " + "; ".join(parts)
    if ar == "yes" and rdate:
        text += (". It auto-renews, so the notice deadline, not the renewal date, is the real clock" + ("" if deadline else ": confirm the notice period with the AE"))
    return text, {"auto_renew": ar, "notice_days": nd, "notice_deadline": deadline.isoformat() if deadline else None}

def renewal_opportunity(a):
    opps = a.get("opportunities")
    if opps is None: return "Renewal opportunity: not available (no opportunities export)", None
    ren = [o for o in opps if "renew" in str(o.get("type") or o.get("name") or "").lower()]
    if not ren: return "Renewal opportunity: none on record in the opportunities export", None
    o = sorted(ren, key=lambda o: str(o.get("close_date") or ""))[-1]
    bits = [f"stage {o.get('stage') or 'not available'}", f"forecast {o.get('forecast') or 'not available'}",
            f"close date {_fmt(o.get('close_date')) or 'not available'}", f"last activity {_fmt(o.get('last_activity')) or 'not available'}"]
    return "Renewal opportunity in the CRM: " + ", ".join(bits), o.get("stage")

def source_health(a, facts, ours=None):
    g = a.get("gainsight") or {}
    st = next((f for f in facts if f.get("kind") == "status"), None)
    ours = ours or (st["text"].split("Account status: ", 1)[-1].split(" (")[0] if st else "not available")
    hs, lab = g.get("health_score"), g.get("health_label")
    src = (f"health score {hs}" if hs not in (None, "") else "health score not available") + (f", label {lab}" if lab else ", label not available")
    return f"Source system's own health reading (Gainsight): {src}. This run's status: {ours}. Two readings of one account: where they disagree, tell the CSM, never the customer"

def competitors(a):
    if "competitors_present" not in a: return "Competitors listed in the CRM: not available (no competitor field in the export)"
    c = [str(x) for x in a.get("competitors_present") or [] if str(x).strip()]
    return ("Competitors listed in the CRM: " + ", ".join(c) + " (a CRM field: it does not say the competitor is in use)") if c else "Competitors listed in the CRM: none listed"

def seasonality(a, m):
    s = (a.get("gainsight") or {}).get("seasonality") or (m or {}).get("seasonality_note")
    return f"Seasonality note (Gainsight): {s}" if s else "Seasonality note: none on record"

def nps(a):
    g = a.get("gainsight") or {}
    if g.get("nps") in (None, ""): return "NPS score: not available (none in the export)"
    import draft_lib
    d = next((g[k] for k in draft_lib.NPS_COMMENT_DATES if g.get(k)), None)
    return f"NPS score: {g['nps']}, " + (f"response dated {_fmt(d)}" if d and _fmt(d) else "response date not available (the export has no response date; the export date is not the day the customer answered)")

def ticket_facts(aid, a, run):
    """[(text, extras)] for open tickets (age, first reply) and tickets closed in the last 90 days."""
    import draft_lib, status_words as sw
    out = []; tks = a.get("tickets")
    if not tks or not sw.open_state_known(tks): return out
    for t in tks:
        if not sw.ticket_is_open(t): continue
        c = parse_date(t.get("created")); age = (run - c).days if c else None
        future = age is not None and age < 0; age = None if future else age      # opened after the run date: no age can be stated
        rf = next((k for k in REPLY_FIELDS if k in t), None)
        reply = ("first reply: not available (the ticket export has no reply field)" if rf is None else
                 f"first reply: {_fmt(t[rf]) or t[rf]}" if t.get(rf) not in (None, "", False, "false") else "first reply: none on record")
        out.append((f"Open ticket {t.get('id')}: open {age} days (opened {_fmt(c)}, as of {_fmt(run)}); {reply}" if age is not None else
                    f"Open ticket {t.get('id')}: age not available (opened {_fmt(c)}, after the run date {_fmt(run)}); {reply}" if future else
                    f"Open ticket {t.get('id')}: age not available (no opened date); {reply}", {"kind": "ticket_age", "ticket_id": t.get("id"), "age_days": age}))
    closed = []
    for t in tks:
        cd = parse_date(t.get("closed"))
        if sw.ticket_is_open(t) or not cd or not 0 <= (run - cd).days <= CLOSED_DAYS: continue
        closed.append((cd, t))
    for cd, t in sorted(closed, key=lambda x: x[0], reverse=True)[:MAX_CLOSED]:
        out.append((f"Closed ticket {t.get('id')} ({t.get('priority') or 'priority not available'}): opened {_fmt(t.get('created')) or 'date not available'}, closed {_fmt(cd)}, {draft_lib.ticket_subject_text(t)}. "
                    "Read it before writing on the same topic", {"kind": "ticket_closed", "ticket_id": t.get("id")}))
    return out

def timeline_facts(a, run):
    rows = []
    for n, t in enumerate(a.get("timeline") or []):
        d = parse_date(t.get("date"))
        if (t.get("type") or "").strip().lower() == "csm note" or not d or not 0 <= (run - d).days <= TL_DAYS: continue
        txt = ": ".join(x for x in (t.get("subject"), t.get("notes")) if x)
        if txt: rows.append((d, n, t, txt))
    if not rows: return [(f"Timeline notes in the last {TL_DAYS} days: none on record", {"kind": "timeline_note"})]
    import injection
    out = []
    for d, n, t, txt in sorted(rows, key=lambda r: r[0], reverse=True)[:MAX_TL]:
        head, ex = f"Timeline {t.get('type') or 'entry'}, {_fmt(d)} (record timeline-{t.get('date')}-{n})", {"kind": "timeline_note", "record_id": f"timeline-{t.get('date')}-{n}", "date": t.get("date")}
        hit = injection.flags(txt)      # CLAUDE.md Never 7: text that reads as an instruction is reported, never carried
        out.append((f"{head}: not carried, possible injected instruction ({'; '.join(hit)}); read the record yourself", {**ex, "possible_injection": hit}) if hit else (f"{head}: {txt}", ex))
    return out

def _sentences(text): return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]

def call_decisions(a):
    """[(text, extras)]: the customer's own words on a call about what the decision turns on and when it is made. Customer lines only; a line that
    reads like an instruction to an assistant is never carried."""
    import keyword_hits, injection
    cfg = company(); out = []
    for c in a.get("calls") or []:
        p = ROOT / str(c.get("transcript") or "")
        if not p.is_file(): continue
        lines = [l for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        for i, line in enumerate(lines):
            if keyword_hits.speaker_of(line, cfg) != "customer" or ":" not in line: continue
            body = line.split(":", 1)[1].strip()
            asked = i > 0 and keyword_hits.speaker_of(lines[i - 1], cfg) == "us" and DECIDE.search(lines[i - 1])
            for s in _sentences(body):
                if injection.flags(s): continue
                q = " ".join(s.split()[:40]); where = f"call {c.get('call_id')} on {_fmt(c.get('date')) or 'date not available'}"
                if DECIDE.search(s) and WHEN.search(s):
                    out.append((f"Decision timing, in the customer's words ({where}): \"{q}\"", {"kind": "decision_timing", "call_id": c.get("call_id")}))
                elif asked or DECIDE.search(s):
                    out.append((f"Decision criterion, in the customer's words ({where}): \"{q}\"", {"kind": "decision_criterion", "call_id": c.get("call_id")}))
    return out

def signal_caveats(a, facts):
    """[(text, extras)]: what each reviewed signal says to check, so it reaches csm_must_check; plus a channel conflict on the record."""
    import injection
    out = []
    for f in facts:
        if f.get("kind") != "signal": continue
        items = [x for x in (f.get("csm_must_check") or []) if str(x).strip()]
        if str(f.get("uncertainty") or "").strip(): items.append(f["uncertainty"])
        for x in list(dict.fromkeys(" ".join(str(x).split()) for x in items))[:MAX_CAVEATS]:
            ex = {"kind": "signal_caveat", "for_fact": f["id"], "trigger_id": f.get("trigger_id")}; hit = injection.flags(x)      # Never 7: reported, never carried
            out.append((f"Check before acting on {f.get('trigger_id')} ({f['id']}): the review text is not carried, possible injected instruction ({'; '.join(hit)}); read the signal yourself", {**ex, "possible_injection": hit})
                       if hit else (f"Check before acting on {f.get('trigger_id')} ({f['id']}): {x[:300]}", ex))
    if str(a.get("channel_model") or "").strip().lower() == "direct" and a.get("partner_name"):
        out.append((f"Check before any customer contact: the channel on record is direct, yet a partner ({a['partner_name']}) is named. Confirm with the AE who owns the relationship",
                    {"kind": "signal_caveat", "for_fact": None, "trigger_id": None}))
    return out

def add_decision_facts(aid, a, m, day, add, facts, status_label=None):
    run = parse_date(day); src = f"data/accounts/{aid}.json"
    why = "for the CSM's judgement, the prep sheet and the note to the AE: internal, never customer copy"
    t, ex = renewal_clock(a, run); add(t, f"{src} renewal (auto_renew, notice period; deadline computed by scripts/decision_facts.py)", safe=False, why="renewal timing is a commercial topic: " + why, kind="renewal_clock", **ex)
    t, stage = renewal_opportunity(a); add(t, f"{src} opportunities", safe=False, why="commercial pipeline: " + why, kind="renewal_opportunity", stage=stage)
    add(source_health(a, facts, status_label), f"{src} gainsight.health_score, gainsight.health_label", safe=False, why="internal score: never shown or hinted to a customer", kind="source_health")
    add(competitors(a), f"{src} competitors_present", safe=False, why="a CRM field about competitors: " + why, kind="crm_competitors")
    add(seasonality(a, m), f"{src} gainsight.seasonality", safe=False, why=why, kind="seasonality")
    add(nps(a), f"{src} gainsight.nps", safe=False, why="internal score: never shown or hinted to a customer", kind="nps")
    for t, ex in ticket_facts(aid, a, run): add(t, f"{src} tickets {ex.get('ticket_id')}", safe=False, why="support-ticket detail: " + why, **ex)
    for t, ex in timeline_facts(a, run): add(t, f"{src} timeline", safe=False, why="an internal timeline note: " + why, **ex)
    for t, ex in call_decisions(a): add(t, f"{src} calls {ex.get('call_id')}", safe=False, why=WHY_CALL, from_call=True, **ex)
    for t, ex in signal_caveats(a, facts): add(t, "signal review (uncertainty, csm_must_check)", safe=False, why="a check for the CSM: copy it into csm_must_check", **ex)

KINDS = ("renewal_clock", "renewal_opportunity", "source_health", "crm_competitors", "seasonality", "nps", "ticket_age", "ticket_closed",
         "timeline_note", "decision_criterion", "decision_timing", "signal_caveat")

def context_lines(aid, a, m, day, status_label=None):
    """The same facts as plain lines for account_review.py context, plus days to renewal, adoption figures and the success plan."""
    facts = []
    def add(text, src, safe=True, why="", from_call=False, kind="fact", **extra):
        facts.append({"id": f"C{len(facts) + 1}", "text": text, "kind": kind, **extra})
    m = m or {}; ren = a.get("renewal") or {}
    L = ["Figures and facts you may state (from data/accounts, data/metrics and scripts/decision_facts.py; nothing here is computed by you):"]
    try:      # the one renewal sentence every surface shows (plain.renewal_text, WI-04), with the raw day count a reviewer may cite
        import plain
        rtext = plain.renewal_text(plain.renewal(aid))
    except Exception as e: rtext = f"renewal wording not available ({type(e).__name__})"
    dtr = m.get("days_to_renewal")
    L.append(f"- Renewal: {rtext}. Days to renewal: {dtr if dtr is not None else 'not available'} (renewal date {ren.get('date') or 'not available'})")
    ad = [f"{k} {m[k]}" for k in ("licensed", "activated", "activation_pct", "activation_pct_30d_ago", "activation_change_points_30d", "active_30d", "active_30d_pct", "active_30d_pct_30d_ago") if m.get(k) is not None]
    L.append("- Adoption figures (as of " + str(m.get("telemetry_as_of") or "not available") + "): " + ("; ".join(ad) if ad else "not available"))
    sp = a.get("success_plan")
    if sp is None: L.append("- Success plan: not available (no success-plan export)")
    elif not sp: L.append("- Success plan: none on record")
    for p in sp or []:
        L.append(f"- Success plan: {p.get('objective') or 'objective not available'}; metric {p.get('metric') or 'not available'}; target {p.get('target') or 'not available'}; "
                 f"due {p.get('due_date') or 'not available'}; status {p.get('status') or 'not available'}")
    try: add_decision_facts(aid, a, m, day, add, facts, status_label)
    except Exception as e: L.append(f"- Decision facts: not available ({type(e).__name__})")
    for f in facts: L.append(f"- {f['text']}")
    return L

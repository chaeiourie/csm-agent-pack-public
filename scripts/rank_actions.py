#!/usr/bin/env python3
"""Merge today's reviewed signals into one ranked list of actions.

    priority = impact (1-5, ARR quintile) x urgency (1-5) x confidence (0.5 | 0.75 | 1.0)

Then: one action per account and trigger (evidence merged); expansion actions are held on an
account with open risk; an alert repeated inside the cooldown window is not raised again unless
its severity rose; each account keeps at most its budget of open actions (white glove 3,
scale 1) and scale accounts share a weekly budget; the top few go in the daily digest and the
rest stay in the queue with their rank. Medium and high severity rank ahead of low; within each,
by priority. Without the cut, 70 accounts produce a list nobody reads.

What never waits behind the cut (WI-06): an open action on an expiring credential that has expired or expires in under
CREDENTIAL_EXEMPT_DAYS days, and the most severe action of an account that does not auto-renew and renews within
RENEWAL_EXEMPT_DAYS days (days from data/metrics, worked out by compute_metrics.py; never an education-only or
context-only action), is outside the daily digest limit, the weekly scale budget, the per-account limit and the cooldown:
while the condition holds it is in the digest every day and uses no budget place (`budget_exempt` says why). At most
ranking.exempt_max_per_day (default EXEMPT_MAX_PER_DAY) are exempt in one run, in rank order; the rest are ranked like any
other action and carry `exempt_overflow`, and the digest says how many wait in the queue. This decides only what the CSM is
shown: whether anything is sent is still decided by scripts/send_policy.py and the gatekeeper, independently of this.

Renewal proximity (OQ-12): an open medium or high risk action on an account that does not auto-renew, whose date on record
is the end of a term (is_final_term_year not false) and is 0 to 90 days away, has its priority multiplied by 1.25
(RENEWAL_WEIGHT; config ranking.renewal_proximity {"days", "factor"} overrides it). It changes the order only, never a status,
a severity or a budget. The action carries `renewal_weight` and its rank_reason says so.

Carried forward: an action the scribe saw open but outside the digest is listed in state/actions_carried.json with the date
it was first left out; on a later day it carries `carried_from` (that stored date) so the CSM sees how long it has waited.
Only an action shown in a digest is put into the cooldown (scripts/scribe.py stamps state/alerts_sent.json).

Usage: python3 scripts/rank_actions.py      -> actions/queue.json
Reads signals/{adoption,risk,expansion}/<today>.jsonl (reviewed files only), data/metrics,
state/risk/<today>.json, state/alerts_sent.json and state/actions_carried.json. Deterministic: a rerun writes the same file.
"""
import status_words as sw
import json, re, sys
from datetime import date, timedelta
from common import signal_measure, ROOT, company, today, load_json, accounts, read_jsonl, parse_date, expiring_deps, vocab
import check_playbooks, plain, injection, daily_loop
import renewals_ahead
import health_status as H
from win_triggers import headline_of

V = vocab()

SEV = ["info", "low", "medium", "high"]
SKIP = {"R-06", "R-BAND", "X-INJECTION", "X-NOTE", "X-NEW", "A-00", "A-09"}     # mirrors, notices and hypotheses: shown in the digest, never actions

NEUTRAL_IMPACT = 3      # the middle of the 1-5 scale: what an account with no ARR on record gets, the same for all of them
ARR_NOTE = "ARR not available: ordered by urgency and confidence"


WHO = {"review": "account-reviewer", "adoption": "adoption-monitor", "risk": "risk-sentinel", "expansion": "expansion-scout", "wins": "adoption-monitor"}
WIN_ORDER = ("W-02", "W-01", "W-06", "W-05", "W-03", "W-04")      # which confirmed win leads when an account has several; the others ride on it as "also"
WINS_DEFAULT = {"per_day": 3, "promoter_min": 9, "cooldown_days": 30}
EXIT_PLAY = "exit-risk-response"      # playbooks/exit-risk-response.md: the exit or renewal-risk conversation (R-10)
P2_WORDS = ("P2", "SEV2", "SEV-2", "HIGH")
RENEWAL_HOLD_DAYS = 90      # W-04: a reference ask inside this many days of the renewal is held (not dismissed) until it is checked against the renewal
HEADROOM_NOTE = {"play": "headroom-plan", "audience": "ae", "what": "a short internal note to the AE about capacity (headroom-plan)"}
P1_WORDS = ("P1", "SEV1", "SEV-1", "CRITICAL", "URGENT")      # docs/WINS.md rule 6; config/history.json "wins" overrides
CREDENTIAL_EXEMPT_DAYS = 14      # an expiring credential action with fewer days than this (or expired) is outside the digest and weekly budgets
RENEWAL_EXEMPT_DAYS = 30         # the first open action of a non-auto-renewing account renewing within this many days is too
RENEWAL_WEIGHT = {"days": 90, "factor": 1.25}      # OQ-12: open risk inside 90 days of a non-auto renewal ranks a little higher (order only)
EXEMPT_MAX_PER_DAY = 5           # ranking.exempt_max_per_day overrides it: the most actions exempt from the limits in one run

def renewal_facts(aid, accs):
    """(days_to_renewal, is_final_term_year, auto_renew) from data/metrics and the account record; each None when not on record."""
    m = load_json(f"data/metrics/{aid}.json", {}) or {}
    return m.get("days_to_renewal"), m.get("is_final_term_year"), renewals_ahead.auto_renews(accs.get(aid))

def renewal_weighted(a, accs, rw):
    """True for an open-risk action (risk-sentinel, medium or high, not education) on an account that does not auto-renew, renewing at the end of a term
    within rw["days"] days."""
    if a["agent"] != "risk-sentinel" or a["severity"] == "low" or a.get("education_only") or a.get("context_only"): return False
    dtr, final, auto = renewal_facts(a["account_id"], accs)
    return auto is False and final is not False and isinstance(dtr, (int, float)) and 0 <= dtr <= rw["days"]

def budget_exempt(a, accs, cred_ids):
    """Why this action is outside the digest and weekly budgets, or "": an expired or nearly expired credential, or a non-auto renewal inside 30 days."""
    if a.get("education_only") or a.get("context_only"): return ""
    due = a.get("due_in_days")
    if a["trigger_id"] in cred_ids and isinstance(due, (int, float)) and due < CREDENTIAL_EXEMPT_DAYS:
        return "the credential has expired" if due < 0 else "the credential expires today" if due == 0 else f"the credential expires in {plain.days(due)}"
    dtr, final, auto = renewal_facts(a["account_id"], accs)
    if auto is False and final is not False and isinstance(dtr, (int, float)) and 0 <= dtr <= RENEWAL_EXEMPT_DAYS:
        return f"renewal in {plain.days(dtr)} and the account does not auto-renew"
    return ""

def waiting_candidates(day, missing):
    """One line naming the candidates nobody has reviewed yet, or "" when every kind was reviewed."""
    parts = []
    for k in missing:
        p = ROOT / f"signals/{k}/{day}.candidates.jsonl"
        n = sum(1 for l in p.read_text(encoding="utf-8").splitlines() if l.strip()) if p.is_file() else 0
        if n: parts.append(f"{n} {k} (the {WHO[k]})")
    if not parts: return ""
    return ("Not reviewed yet, so not ranked: " + ", ".join(parts) + " candidates are waiting. "
            "Run the analysts (/scan, or the agents named), then run this again; until then the top actions are incomplete.")

def ae_name(a):
    """The account executive's name from the record, or '' when there is none or the owner column holds the CSM themselves (a CRM where the company owner is the CSM):
    never route a task to 'the AE' when the owner is the person reading it."""
    n = re.sub(r"\s*\(AE\)\s*$", "", str(a.get("ae_owner") or "")).split(" (")[0].strip()
    me = str(((company() or {}).get("csm") or {}).get("name") or "").strip()
    return "" if n and me and " ".join(n.lower().split()) == " ".join(me.lower().split()) else n

def has_arr(a): return (a.get("arr") or {}).get("amount") is not None

def quintiles(accs):
    """ARR quintile 1-5 among the accounts that have ARR; an account without ARR gets the neutral middle value."""
    out = {}
    by_ccy = {}
    for a in accs.values():
        if has_arr(a): by_ccy.setdefault(a["arr"].get("currency"), []).append(a)
    for grp in by_ccy.values():      # amounts in different currencies are never ranked side by side: a quintile within each currency
        ranked = sorted(grp, key=lambda a: a["arr"]["amount"]); n = len(ranked)
        out.update({a["account_id"]: min(5, i * 5 // n + 1) for i, a in enumerate(ranked)})
    out.update({a["account_id"]: NEUTRAL_IMPACT for a in accs.values() if not has_arr(a)})
    return out

def urgency_of(sig, m, u):
    due = m.get(next((d["key"] for d in expiring_deps() if d["id"] == sig["trigger_id"]), ""), None)
    # Renewal proximity makes a risk urgent. It does not make a low-severity nudge urgent.
    ren = m.get("days_to_renewal") if m.get("is_final_term_year") is not False and sig["agent"] == "risk-sentinel" and sig["severity"] != "low" else None
    if (due is not None and due <= u["due_days_5"]) or (ren is not None and 0 <= ren <= u["renewal_days_5"]): return 5, due
    if (due is not None and due <= u["due_days_4"]) or (ren is not None and 0 <= ren <= u["renewal_days_4"]): return 4, due
    if (ren is not None and 0 <= ren <= u["renewal_days_3"]) or sig["severity"] == "high": return 3, due
    return (2 if sig["severity"] == "medium" else 1), due

def collect(day):
    out, missing = [], []
    for kind in ("adoption", "risk", "expansion"):
        rows = read_jsonl(f"signals/{kind}/{day}.jsonl")
        if not rows and not (ROOT / f"signals/{kind}/{day}.jsonl").is_file(): missing.append(kind)      # an empty reviewed file is reviewed
        out += rows
    out += read_jsonl(f"signals/review/{day}.jsonl")      # an action the account-reviewer proposed (X-REVIEW, half weight): ranked and budgeted like any other, never a status
    return out, missing

def risky_accounts(acts, risk, cfg, signals=None):
    """Accounts with an open high-severity risk action, or an orange or red risk band (the expansion gate bands), or (WI-11) an open budget or exit
    signal (expansion.gate.open_risk_triggers, default R-03 and R-10) whatever the band."""
    out = {a["account_id"] for a in acts if a["agent"] == "risk-sentinel" and a["severity"] == "high" and not a["education_only"]}
    return out | {aid for aid, r in (risk or {}).items() if r.get("band") in cfg["expansion"]["gate"]["bands"]} | open_defence_accounts(signals, cfg)

OPEN = ("confirmed", "downgraded")

def open_defence_accounts(signals, cfg, triggers=None):
    """Accounts with an open reviewed risk signal in `triggers` (default: the expansion gate's open_risk_triggers, R-03 and R-10) that the score counts."""
    ids = set(triggers or H.gate_risk_ids(cfg))
    return {s["account_id"] for s in signals or [] if s.get("trigger_id") in ids and s.get("status") in OPEN and s.get("scores") is not False and s.get("agent") == "risk-sentinel"}

def exit_open_accounts(signals):
    """Accounts with an open exit signal (R-10) or an open high-severity competitor signal (R-01): customer-facing adoption plays are held there until the CSM releases them."""
    return {s["account_id"] for s in signals or [] if s.get("status") in OPEN and s.get("scores") is not False and s.get("agent") == "risk-sentinel"
            and (s.get("trigger_id") == "R-10" or (s.get("trigger_id") == "R-01" and s.get("severity") == "high"))}

AE_NOTE_PLAY = "adoption-ae-note"
AE_FIRST = {"triggers": ("A-03", "A-04", "A-05"), "days": 90}
RELEASE_FILE = "state/adoption_release.json"

def adoption_released():
    """{account id: date} the CSM released for customer-facing adoption plays despite an open exit or high competitor signal (state/adoption_release.json)."""
    r = load_json(RELEASE_FILE, {}) or {}
    return r if isinstance(r, dict) else {}

def open_p1(a, m):
    """An open P1 ticket: data/metrics p1_open, else the account's own tickets (priority P1 and not closed)."""
    if isinstance(m.get("p1_open"), (int, float)) and m["p1_open"] > 0: return True
    return any(sw.is_p1(t.get("priority")) and sw.norm(t.get("status")) != "closed" and not t.get("closed") for t in a.get("tickets") or [])

def open_p1_ids(a, m):
    """Ids of the account's open P1 tickets; an empty list when only data/metrics says there is one."""
    return [str(t.get("id")) for t in a.get("tickets") or [] if sw.is_p1(t.get("priority")) and sw.norm(t.get("status")) != "closed" and not t.get("closed")]

def win_holds(acts, risk, cfg, accs):
    """{account id: [(what holds it, how it is released, seat_only)]} (docs/WINS.md rule 3): an open P1 ticket, a confirmed risk signal of medium or
    higher today, an orange or red risk band (the expansion gate bands), and, for the seat wins W-01, W-02 and W-06 only, an open adoption action of
    medium or higher on the account (the customer's own admin has a problem to fix first)."""
    out = {}
    add = lambda aid, what, done, dev=False: out.setdefault(aid, []).append((what, done, dev))
    rnames = ((cfg.get("risk") or {}).get("triggers") or {})
    for a in acts:
        # WI-50: a win is held while ANY problem is open on the account, so a downgraded risk of any severity (a downgrade question still open) holds it too, as a medium or high one does
        if a.get("education_only") or (a["severity"] not in ("medium", "high") and not (a["agent"] == "risk-sentinel" and a.get("downgraded") and not a.get("context_only"))): continue
        if a["agent"] == "risk-sentinel":
            tid_ = a.get("trigger_id") or ""; nm = str((rnames.get(tid_) or {}).get("name") or "").split(" (")[0]
            add(a["account_id"], f"the {nm.lower()} risk ({tid_})" if 0 < len(nm.split()) <= 3 else f"the risk {tid_}" + (f" ({nm})" if nm else ""), "resolved")
        elif a["agent"] == "adoption-monitor":
            add(a["account_id"], f"the open adoption action \"{plain.verb(a.get('play'))}\" ({a.get('trigger_id')})", "done or dismissed", True)
    for aid, r in (risk or {}).items():
        if r.get("band") in cfg["expansion"]["gate"]["bands"]: add(aid, f"the {r['band']} risk band", "left behind")
    for aid, a in accs.items():
        m = load_json(f"data/metrics/{aid}.json", {}) or {}
        if open_p1(a, m):
            ids = open_p1_ids(a, m)
            add(aid, (f"the open P1 ticket{'s' if len(ids) > 1 else ''} {', '.join(ids)}" if ids else "the open P1 ticket"), "closed")
    return out

def win_hold_accounts(acts, risk, cfg, accs):
    """Accounts whose wins are held by anything but an adoption action (the rule for every win; W-01, W-02 and W-06 have one more, see win_holds)."""
    return {aid for aid, items in win_holds(acts, risk, cfg, accs).items() if any(not dev for _, _, dev in items)}

GONE = ("inactive", "left", "former", "departed", "removed", "leaver")
WIN_WORDS = {"W-01": "climb", "W-02": "deployment milestone", "W-03": "calmer support queue", "W-04": "promoter score", "W-05": "result", "W-06": "headroom news"}
NO_CONTACT = "no contact on record: add the admin's contact, or the draft goes to you as an internal note"
SEPARATE = "Separate record, no link established: "
SEAT_WINS = ("W-01", "W-02", "W-06")

def _person(c):
    return {"name": f"{c.get('first_name') or ''} {c.get('last_name') or ''}".strip(), "role": c.get("role"), "email": c.get("email")}

def raise_with(a):
    """The hands-on admin to raise a win with: contact role Admin, else Champion, else the first active contact. None when nobody active has an email on record."""
    cs = [c for c in a.get("contacts") or [] if str(c.get("status") or "").strip().lower() not in GONE and c.get("email")]
    for role in ("admin", "champion"):
        for c in cs:
            if str(c.get("role") or "").strip().lower() == role: return _person(c)
    return _person(cs[0]) if cs else None

def recipient_tickets(a, rw):
    """Open P1 or P2 tickets raised by the person the win would go to (the contact email on the ticket matches raise_with): [(id, name)]."""
    em = str((rw or {}).get("email") or "").strip().lower()
    if not em: return []
    return [(str(t.get("id")), rw["name"]) for t in a.get("tickets") or []
            if str(t.get("contact_email") or "").strip().lower() == em and (sw.is_p1(t.get("priority")) or (t.get("priority") or "").strip().upper() in P2_WORDS)
            and sw.norm(t.get("status")) != "closed" and not t.get("closed")]

def hold_reason(tid, items):
    """(state_reason, release_when) built from what holds the win, each item named."""
    cond = " and ".join(f"the account has left {w}" if d == "left behind" else f"{w} is {d}" for w, d, _ in items)
    return f"held until {cond}; mention the {WIN_WORDS.get(tid, 'good news')} in that conversation", cond[:1].upper() + cond[1:] + "."

def headroom_line(w6):
    """One sentence for a W-02 lead that carries W-06: the figures are copied from the W-06 signal (its summary, else its last evidence quote)."""
    m = re.search(re.escape(f"{V.Live_word} {V.units}") + r" went from \d+ to (\d+) \(\d+ licensed on .+?, (\d+) on ", w6.get("summary") or "") \
        or re.search(re.escape(V.live_word) + r" ([\d,]+) of ([\d,]+) licensed", str((w6.get("evidence") or [{}])[-1].get("quote")))
    if not m: return ""
    return f" {V.Live_word} {V.units} are {m.group(1)} of {m.group(2)} licensed: headroom is small; capacity is a separate conversation with the AE (play headroom-plan)."

def wins_config():
    w = (load_json("config/history.json", {}) or {}).get("wins") or {}
    return {k: w.get(k, v) for k, v in WINS_DEFAULT.items()}

def build_wins(rows, accs, cfg, now, risk, sent, acts, wcfg=None):
    """Confirmed wins as their own lane (docs/WINS.md rules 2, 3, 6): one lead per account (the others listed as "also"), never in `actions`, never against the scale
    budget. State open, held (open P1 ticket, medium-or-higher risk or a gated band; for seat wins an open adoption action; for any win an open P1 or P2
    ticket raised by the person it would go to; for W-04 a renewal within 90 days), or cooldown (same account and trigger surfaced inside the cooldown).

    Display fields, one per purpose: `in_digest` means "shown in full" (at most wins.per_day, open before held); `listed` is true for every win the digest
    lists (all open and held wins, so a cooldown win is not listed); `headline` is one short clause with the figures and dates in short form, built from
    the summary's own values. A lead that carries W-06 in `also` gets `follow_up`: an internal note to the AE (headroom-plan)."""
    wcfg = wcfg or wins_config(); q = quintiles(accs); holds = win_holds(acts, risk, cfg, accs); best = {}; allw = {}
    for s in rows:
        if s.get("status") != "confirmed" or s.get("account_id") not in accs: continue
        aid, tid = s["account_id"], s["trigger_id"]; prev = sent.get(f"{aid}:{tid}")
        cool = bool(prev and prev["date"] != now.isoformat() and (now - date.fromisoformat(prev["date"])).days < wcfg["cooldown_days"])
        rank = WIN_ORDER.index(tid) if tid in WIN_ORDER else len(WIN_ORDER)
        allw.setdefault(aid, []).append((rank, s))
        if aid in best and (best[aid][0], best[aid][1]) <= (cool, rank): continue      # one lead per account: one not in cooldown first, then the fixed order W-02, W-01, W-06, W-05, W-03, W-04
        best[aid] = (cool, rank, s, prev)
    out = []
    for aid, (cool, rank, s, prev) in best.items():
        tid = s["trigger_id"]
        also = [{"trigger_id": o["trigger_id"], "play": o.get("recommended_play"), "summary": SEPARATE + o["summary"] if o["trigger_id"] == "W-05" else o["summary"]} for _, o in sorted(allw[aid], key=lambda x: (x[0], str(x[1].get("signal_id")))) if o is not s]
        release = ""; a = accs[aid]; play = s.get("recommended_play"); pb = check_playbooks.load(play) if play else None
        if cool: state, why = "cooldown", f"surfaced on {prev['date']}; not repeated inside {wcfg['cooldown_days']} days"
        rw = raise_with(a)
        if (pb or {}).get("message_type") == "internal":      # an internal play (headroom-plan, success-story) goes to a colleague, not the customer
            ae = ae_name(a)
            rw = {"name": ae, "role": "AE", "email": None} if ae else None
        std = [i for i in holds.get(aid, []) if tid in SEAT_WINS or not i[2]]
        extra = []      # (reason, release_when) beyond the shared hold rule
        rt = recipient_tickets(a, rw)
        if rt:
            ids = " and ".join(f"{i} raised by {n}" for i, n in rt)
            extra.append((f"held until ticket {ids} {'are' if len(rt) > 1 else 'is'} resolved; good news to someone waiting on a fix reads badly",
                          f"Ticket {ids} {'are' if len(rt) > 1 else 'is'} resolved."))
        dtr = (load_json(f"data/metrics/{aid}.json", {}) or {}).get("days_to_renewal")
        if tid == "W-04" and isinstance(dtr, (int, float)) and 0 <= dtr <= RENEWAL_HOLD_DAYS:
            extra.append((f"renewal {plain.when_days(int(dtr))}: check the ask against the renewal first", "The ask has been checked against the renewal."))
        if cool: pass
        elif std or extra:
            state = "held"; parts = [hold_reason(tid, std)] if std else []
            why = "; ".join([p[0] for p in parts] + [e[0] for e in extra]); release = " ".join([p[1] for p in parts] + [e[1] for e in extra])
        else: state, why = "open", ""
        summary = s["summary"]
        if tid == "W-02" and any(o["trigger_id"] == "W-06" for o in also): summary += headroom_line(next(o for _, o in allw[aid] if o["trigger_id"] == "W-06"))
        wid = f"win-{aid}-{tid}-{now.isoformat()}"      # one id for the queue row and for a draft header
        out.append({"win_id": wid, "action_id": wid, "account_id": aid, "account_name": a["name"], "segment": a["segment"], "trigger_id": tid, "kind": "win",
                    "play": play, "playbook_found": bool(pb), "message_type": (pb or {}).get("message_type") or "none", "summary": summary,
                    "evidence": list(s["evidence"]), "signal_ids": [s["signal_id"]], "also": also, "impact": q[aid], "arr_available": has_arr(a),
                    "renewal": plain.renewal_text(plain.renewal(aid)), "state": state, "state_reason": why, "release_when": release if state == "held" else "", "raise_with": rw,
                    **({} if rw else {"recipient_note": NO_CONTACT}), "headline": s.get("headline") or headline_of(tid, s["summary"], s["evidence"]),
                    **({"follow_up": dict(HEADROOM_NOTE)} if any(o["trigger_id"] == "W-06" for o in also) else {}), "in_digest": False, "listed": state in ("open", "held")})
    out.sort(key=lambda w: (-w["impact"], w["trigger_id"], w["account_id"]))
    for n, w in enumerate(out, 1): w["rank"] = n
    shown = 0
    for st in ("open", "held"):          # an open win takes a digest place before a held one
        for w in out:
            if w["state"] == st and shown < wcfg["per_day"]: w["in_digest"] = True; shown += 1
    return out

WATCH_KEY = "Q-WATCH"      # the cooldown store (state/alerts_sent.json) key suffix for a watched account: "<account>:Q-WATCH"

def check_in_person(a):
    """Who a watch check-in goes to: the Champion, else the Admin, else the first active contact (roles in any letter case); None when nobody active has an email."""
    cs = [c for c in a.get("contacts") or [] if str(c.get("status") or "").strip().lower() not in GONE and c.get("email")]
    for role in ("champion", "admin"):
        for c in cs:
            if str(c.get("role") or "").strip().lower() == role: return _person(c)
    return _person(cs[0]) if cs else None

def buyer_person(a, now):
    """The person who signs off on the renewal: an active Economic Buyer or Executive Sponsor (newest activity first), else any with that role. {name, title, role} or None. No email."""
    cs = [c for c in a.get("contacts") or [] if str(c.get("role") or "").strip().lower() in ("economic buyer", "executive sponsor")]
    live = lambda c: str(c.get("status") or "").strip().lower() not in GONE
    key = lambda c: (live(c), str(c.get("last_activity") or "") if str(c.get("last_activity") or "") <= now.isoformat() else "")
    cs.sort(key=key, reverse=True)
    if not cs: return None
    c = cs[0]
    return {"name": f"{c.get('first_name') or ''} {c.get('last_name') or ''}".strip() or "name not available", "title": c.get("title") or "title not available", "role": c.get("role")}

def watch_step_line(play, rw, check_in, buyer, ren_iso, talk_by=None):
    """The single next-step line of a watch entry: one owner, one task (plain words). The date is `talk_by` (the renewal minus the R-09 window, worked out by build_watch), never the renewal date alone."""
    rd = plain.short_date(ren_iso); tb = plain.short_date(talk_by)
    if play == "multi-thread":
        ae = (rw or {}).get("name") or "name not available"
        who = f"the person who signs off on the renewal ({buyer['name']}, {buyer['title']}, {buyer['company']})" if buyer else "whoever signs off on the renewal (no buyer or sponsor on record)"
        return f"Ask the AE ({ae}) to set up a call with {who}" + (f" by {tb} (renewal {rd})" if tb and rd else f" (renewal {rd}; no talk-by date available)" if rd else "")
    if check_in: return f"Send a check-in to {check_in['name']}" + (f", {check_in['company']}" if check_in.get("company") else "") + " about next year's plans"
    return "Add a contact to the record, then send a check-in about next year's plans" if play == "green-check-in" else plain.verb(play)

def build_watch(health, accs, now, sent, qc=None, acts=None):
    """The green-churn watch as its own lane (docs/GREEN_CHURN.md rules 1, 6, 7): one entry per watched account (a `watch` object from health_status,
    only green or green + expansion accounts have one), never in `actions`, never against the scale budget. State open, or cooldown (surfaced inside
    quiet.cooldown_days). `in_digest` is true for the top quiet.per_day open entries (points, then days to renewal ascending, then ARR); `listed` is true
    for every open entry (the board lists them all). `raise_with`: the hands-on admin or champion for a check-in, the AE for an internal play."""
    qc = qc or H.quiet_config(); out = []
    for aid, v in sorted((health or {}).items()):
        w = v.get("watch")
        if not w or aid not in accs: continue
        a = accs[aid]; play = w["play"]; pb = check_playbooks.load(play) if play else None
        check_in = check_in_person(a); rw = check_in
        if check_in: check_in = dict(check_in, company=a["name"])      # a named person always comes with the company (UI-013)
        if (pb or {}).get("message_type") == "internal":      # multi-thread and exec-reconnect go to a colleague, not the customer
            ae = ae_name(a)
            rw = {"name": ae, "role": "AE", "email": None} if ae else None
        prev = sent.get(f"{aid}:{WATCH_KEY}")
        cool = bool(prev and prev["date"] != now.isoformat() and (now - date.fromisoformat(prev["date"])).days < qc["cooldown_days"])
        m = load_json(f"data/metrics/{aid}.json", {}) or {}
        dtr = m.get("days_to_renewal")
        wid = f"watch-{aid}-{now.isoformat()}"
        ren_iso = (a.get("renewal") or {}).get("date"); rdate = parse_date(ren_iso)
        win = (company().get("risk") or {}).get("renewal_window_days")
        talk_by = (rdate - timedelta(days=int(win))).isoformat() if rdate and isinstance(win, (int, float)) else None      # the renewal date minus the R-09 window, worked out here
        cool_until = (date.fromisoformat(prev["date"]) + timedelta(days=qc["cooldown_days"])).isoformat() if prev else None
        mine = [x for x in acts or [] if x["account_id"] == aid and x["trigger_id"] in ("A-11", "A-06") and x.get("state") in ("open", "queued")]
        w = {**w, "indicators": [{**i, "also_open": i.get("also_open") or [x["trigger_id"] for x in mine]} if i["trigger_id"] == "Q-08" and mine else i for i in w["indicators"]]}      # one fact, one task
        buyer = buyer_person(a, now)
        if buyer: buyer = dict(buyer, company=a["name"])
        also = (["exec-reconnect"] if play == "multi-thread" and any(i["trigger_id"] == "Q-02" for i in w["indicators"]) else []) + (["green-check-in"] if play == "multi-thread" and check_in else [])
        row = {"watch_id": wid, "action_id": wid, "account_id": aid, "account_name": a["name"], "segment": a["segment"], "kind": "watch", "play": play,
               "playbook_found": bool(pb), "message_type": (pb or {}).get("message_type") or "none", "points": w["points"], "families": w["families"],
               "indicators": w["indicators"], "reviewed": w["reviewed"], "also_plays": also,
               "arr": (a.get("arr") or {}).get("amount"), "days_to_renewal": dtr, "renewal": plain.renewal_text(plain.renewal(aid)),
               "state": "cooldown" if cool else "open", "state_reason": f"surfaced on {prev['date']}; not repeated inside {qc['cooldown_days']} days" if cool else "",
               "raise_with": rw, **({} if rw else {"recipient_note": NO_CONTACT}), "in_digest": False, "listed": not cool,
               "check_in_to": check_in, "buyer": buyer, "renewal_date": ren_iso, "talk_by": talk_by, "cooldown_until": cool_until}
        row["step"] = watch_step_line(play, rw, check_in, buyer, ren_iso, talk_by)
        row.update({k: w[k] for k in ("since", "days_on_watch", "change") if k in w})
        row["headline"] = plain.watch_headline(row, now.isoformat())
        out.append(row)
    out.sort(key=lambda r: (-r["points"], r["days_to_renewal"] if isinstance(r["days_to_renewal"], (int, float)) else 10**6, -(r["arr"] or 0), r["account_id"]))
    shown = 0
    for n, r in enumerate(out, 1):
        r["rank"] = n
        if r["state"] == "open" and shown < qc["per_day"]: r["in_digest"] = True; shown += 1
    return out

def true_up_step(measure, ae):
    what = plain.over_words(measure)
    if measure is None and plain._U.get("value_basis") == "both": what = "use over the licence and over the " + plain._U.get("volume_unit", "usage") + (" allowance" if plain._U.get("has_allowance") else " commit")
    return f"Tell the AE ({ae}) about {what}" if ae else f"Tell the AE about {what}"

def review_leads(day):
    """{account id: lead} from today's account reviews (state/account_review/<day>/<id>.json, written by account_review.py record): the lead action,
    the play the reviewer chose and the ids folded into the lead. Empty when no review named a lead."""
    d = ROOT / f"state/account_review/{day}"; out = {}
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        if f.name == "plan.json": continue
        r = load_json(str(f.relative_to(ROOT)), {}) or {}
        if r.get("lead"): out[r["account_id"]] = r["lead"]
    return out

def apply_leads(acts, leads):
    """The account review may name an account's lead action, change its play and fold same-story actions into it (account_review.py checked all of it
    when it stored the review; the checks that depend on today's queue are repeated here, and a review that no longer fits is skipped and said).
    The lead takes the account's first slot (the slots the account's actions already held, so no other account's order changes). Its own play and rank
    stay as script_play and script_rank. A folded action keeps its slot and its row, takes no budget and no digest place, and names its lead."""
    notes = []
    by = {a["action_id"]: a for a in acts}
    for aid, lead in sorted(leads.items()):
        ld = by.get(lead["action_id"]); fold = [by[f] for f in lead.get("fold") or [] if f in by]
        exits = [a for a in acts if a["account_id"] == aid and a["trigger_id"] == "R-10" and a["severity"] != "low" and not a["education_only"]]
        bad = (not ld or ld["account_id"] != aid or len(fold) != len(lead.get("fold") or [])
               or (exits and exits[0] is not ld) or any(SEV.index(f["severity"]) > SEV.index(ld["severity"]) for f in fold))
        if bad: notes.append(f"{aid}: the account review's lead choice no longer fits today's actions and was not applied"); continue
        idx = [i for i, a in enumerate(acts) if a["account_id"] == aid]
        ld["script_rank"] = acts.index(ld) + 1; ld["script_play"] = ld["play"]
        if lead["play"] != ld["play"]:
            pb = check_playbooks.load(lead["play"])
            if not pb: notes.append(f"{aid}: play {lead['play']} is not a playbook; the script's play stays"); continue
            ld.update({"play": lead["play"], "playbook_found": True, "message_type": pb.get("message_type") or "none", "play_changed_by": "account-reviewer"}); ld.pop("plain_step", None)
        ld["review_reason"] = lead["why"]
        mine = [acts[i] for i in idx]; mine.remove(ld); mine.insert(0, ld)
        for i, a in zip(idx, mine): acts[i] = a
        ld["folded"] = [{"action_id": f["action_id"], "trigger_id": f["trigger_id"], "severity": f["severity"], "play": f["play"], "summary": f["summary"]} for f in fold]
        for f in fold:
            ld["signal_ids"] += [x for x in f["signal_ids"] if x not in ld["signal_ids"]]; ld["evidence"] += [e for e in f["evidence"] if e not in ld["evidence"]]
            f["folded_into"] = ld["action_id"]; f["script_state"] = "open"
    return notes

def build(signals, accs, cfg, now, risk, sent, reviews=None, carried=None, decided=None, released=None, gate_signals=None):
    rk = cfg["ranking"]; q = quintiles(accs); acts = {}; meas = {}
    rw = {**RENEWAL_WEIGHT, **(rk.get("renewal_proximity") or {})}; cred_ids = {d["id"] for d in expiring_deps(cfg)}
    ae_first = {**AE_FIRST, **(rk.get("ae_first") or {})}
    for s in signals:
        tid, edu = s["trigger_id"], False
        if tid in SKIP or s["account_id"] not in accs: continue
        if s["status"] == "dismissed":
            # a platform capability question is not a risk, but it is a learning need the CSM should see
            if s.get("context_class") == "platform_capability_question" and s.get("recommended_play") == "education-pack": edu = True
            else: continue
        sev = "low" if edu else s["severity"]
        if sev not in rk["include_severities"]: continue
        a = accs[s["account_id"]]; m = load_json(f"data/metrics/{a['account_id']}.json", {})
        urg, due = urgency_of({**s, "severity": sev}, m, rk["urgency"])
        key = (a["account_id"], tid)
        play = s.get("recommended_play")
        if tid == "R-10" and not edu and check_playbooks.load(EXIT_PLAY): play = EXIT_PLAY      # exit language has its own play once the playbook exists; until then the trigger's configured play
        pb = check_playbooks.load(play) if play else None
        act = {"action_id": f"act-{a['account_id']}-{tid}-{now.isoformat()}", "account_id": a["account_id"], "account_name": a["name"], "segment": a["segment"],
               "trigger_id": tid, "agent": s["agent"], "play": play, "playbook_found": bool(pb), "message_type": (pb or {}).get("message_type") or "none",
               "severity": sev, "summary": s["summary"], "signal_ids": [s["signal_id"]], "evidence": list(s["evidence"]),
               "impact": q[a["account_id"]], "arr_available": has_arr(a), "urgency": urg, "confidence": s["confidence"], "due_in_days": due,
               "days_to_renewal": m.get("days_to_renewal"), "channel_model": a.get("channel_model"), "partner_name": a.get("partner_name"),
               "raise_with": s.get("raise_with"), "uncertainty": s.get("uncertainty", ""), "context_class": s.get("context_class"), "downgraded": s["status"] == "downgraded", "education_only": edu,
               "context_only": s.get("scores") is False}      # a reminder the score does not count (R-09 with no renewal record): at most a third of the digest places
        if s["agent"] == "adoption-monitor" and tid in ae_first["triggers"] and (pb or {}).get("message_type") not in (None, "internal") and check_playbooks.load(AE_NOTE_PLAY) \
                and m.get("is_final_term_year") is not False and isinstance(m.get("days_to_renewal"), (int, float)) and 0 <= m["days_to_renewal"] <= ae_first["days"]:
            # an adoption drop this close to the renewal reaches the AE first: a cold email about falling use hands the customer a case to buy less (WI-11)
            act.update({"script_play": play, "play": AE_NOTE_PLAY, "playbook_found": True, "message_type": "internal", "routed_via_ae": True,
                        "route_note": f"renewal in {int(m['days_to_renewal'])} days: the AE hears about the drop first (play {AE_NOTE_PLAY}); the customer email is not drafted"})
            play = AE_NOTE_PLAY
        if play == "licence-true-up":      # the AE owns it: the plain step names the AE (display code reads plain_step before the generic verb); the name is the account record's, else not named
            ae = ae_name(a)
            meas[key] = signal_measure(s); act["plain_step"] = true_up_step(meas[key], ae)
        if key in acts:      # same account and trigger: one action, evidence merged, the stronger reading kept
            old = acts[key]; old["signal_ids"] += act["signal_ids"]
            if play == "licence-true-up" and signal_measure(s) != meas.get(key): meas[key] = None; old["plain_step"] = true_up_step(None, ae_name(a))      # a seat overage and a volume overage on one account: both said
            old["evidence"] += [e for e in act["evidence"] if e not in old["evidence"]]
            for k in ("urgency", "confidence"): old[k] = max(old[k], act[k])
            old["context_only"] = bool(old.get("context_only")) and bool(act.get("context_only"))
            if SEV.index(act["severity"]) > SEV.index(old["severity"]): old["severity"], old["summary"] = act["severity"], act["summary"]
        else: acts[key] = act
    acts = list(acts.values())
    for a in acts: a["priority"] = round(a["impact"] * a["urgency"] * a["confidence"], 2)
    for a in acts:      # OQ-12: open risk close to a renewal that will not renew by itself ranks a little higher (order only)
        if renewal_weighted(a, accs, rw): a["renewal_weight"] = rw["factor"]; a["priority"] = round(a["priority"] * rw["factor"], 2)
    # Medium and high before low, then by priority. The formula alone let a low-severity nudge on a large
    # account outrank an exit signal on a small one and use up the weekly budget.
    # Ordering only (no budget or limit changes): an account in the red band, or exit language (R-10) at medium or high, goes first, so the weekly budget
    # and the digest places reach it before feature nudges. Within each group the order is the one above.
    lead_bands = {"red"}
    first = lambda a: 0 if not a["education_only"] and (((risk or {}).get(a["account_id"]) or {}).get("band") in lead_bands or (a["trigger_id"] == "R-10" and a["severity"] != "low")
                                                         or (a["trigger_id"] == "R-03" and a["agent"] == "risk-sentinel")) else 1      # an open budget signal leads even when the band is Green (WI-11)
    acts.sort(key=lambda a: (first(a), a["severity"] == "low", -a["priority"], -SEV.index(a["severity"]), (0 if a["arr_available"] else (a["days_to_renewal"] if a["days_to_renewal"] is not None else 10**6)), -((accs[a["account_id"]].get("arr") or {}).get("amount") or 0), a["account_id"], a["trigger_id"]))

    # Exit language (R-10) leads its own account: it takes the account's first slot, so the per-account budget can never queue it behind
    # a feature nudge or a support action. The account's actions swap places among the slots they already held; no other order changes.
    for aid in {a["account_id"] for a in acts}:
        idx = [i for i, a in enumerate(acts) if a["account_id"] == aid]
        ex = [i for i in idx if acts[i]["trigger_id"] == "R-10" and acts[i]["severity"] != "low" and not acts[i]["education_only"]]
        if ex and ex[0] != idx[0]:
            mine = [acts[i] for i in idx]; lead = acts[ex[0]]; mine.remove(lead); mine.insert(0, lead)
            for i, a in zip(idx, mine): acts[i] = a

    notes = apply_leads(acts, reviews or {})
    gs = gate_signals if gate_signals is not None else signals      # open R-01, R-03 and R-10 rows including earlier ones still inside their decay window
    risky = risky_accounts(acts, risk, cfg, gs)
    exit_open = exit_open_accounts(gs); released = released if released is not None else adoption_released()
    # an alert shown under the WI-06 exemption ("exempt" in its stamp) used no weekly place, so it does not count here either
    week_used = sum(1 for k, v in sent.items() if v.get("segment") == "scale" and not v.get("exempt") and (now - date.fromisoformat(v["date"])).days < 7 and v["date"] != now.isoformat())
    per_account, scale_open, n_exempt = {}, 0, 0
    loop = daily_loop.verdicts(acts, now, rk) if decided is None else decided      # the CSM's own decisions from earlier days (actions/history.jsonl)
    for a in acts:
        v = loop.get(a["action_id"])
        if v and v[0] == "open": a["csm_earlier"] = v[1]
    ex_cap = int(rk.get("exempt_max_per_day", EXEMPT_MAX_PER_DAY))
    renewal_pick = {}      # one exempt renewal action per account: its most severe eligible action (rank breaks a tie)
    for a in acts:
        if a.get("folded_into") or (a["agent"] == "expansion-scout" and a["account_id"] in risky): continue
        if (loop.get(a["action_id"]) or ("",))[0] == "closed": continue      # the CSM already closed it: it takes no exempt place
        if not budget_exempt(a, accs, cred_ids).startswith("renewal"): continue
        cur = renewal_pick.get(a["account_id"])
        if cur is None or SEV.index(a["severity"]) > SEV.index(cur["severity"]): renewal_pick[a["account_id"]] = a
    for n, a in enumerate(acts, 1):
        a["rank"] = n; prev = sent.get(f"{a['account_id']}:{a['trigger_id']}")
        cap = rk["open_actions_per_account"][a["segment"]]
        ex = budget_exempt(a, accs, cred_ids)
        if ex.startswith("renewal") and renewal_pick.get(a["account_id"]) is not a: ex = ""
        if ex and n_exempt >= ex_cap and not a.get("folded_into"): a["exempt_overflow"] = ex; ex = ""      # over the day's ceiling: ranked like any other action
        if a.get("folded_into"):
            a["state"], a["state_reason"] = "folded", f"folded into {a['folded_into']} by the account review: one response covers both"
        elif (loop.get(a["action_id"]) or ("",))[0] == "closed":
            a["state"], a["state_reason"] = "closed", loop[a["action_id"]][1]
        elif a["agent"] == "expansion-scout" and a["account_id"] in risky:
            a["state"], a["state_reason"] = "held", "open risk on this account: resolve risk first"
        elif a["agent"] == "adoption-monitor" and a["message_type"] not in ("internal", "none") and a["account_id"] in exit_open and a["account_id"] not in released:
            a["state"], a["state_reason"] = "held", (f"an exit signal (R-10) or a high-severity competitor signal (R-01) is open on this account: a customer-facing adoption message is held "
                                                    f"until the CSM releases it (python3 scripts/rank_actions.py release {a['account_id']})")
        elif ex:      # outside the cooldown, the per-account limit, the weekly scale budget and the digest limit while the condition holds
            a["state"], a["state_reason"], a["budget_exempt"] = "open", "", ex
            per_account[a["account_id"]] = per_account.get(a["account_id"], 0) + 1; n_exempt += 1
        elif prev and prev["date"] != now.isoformat() and (now - date.fromisoformat(prev["date"])).days < rk["cooldown_days"] and SEV.index(a["severity"]) <= SEV.index(prev["severity"]):
            a["state"], a["state_reason"] = "cooldown", f"alerted on {prev['date']} at {prev['severity']}; not repeated inside {rk['cooldown_days']} days unless severity rises"
        elif per_account.get(a["account_id"], 0) >= cap:
            a["state"], a["state_reason"] = "queued", f"account already has {plain.plural(cap, 'open action')}, the budget for {a['segment']}"
        elif a["segment"] == "scale" and scale_open + week_used >= rk["scale_actions_per_week"]:
            a["state"], a["state_reason"] = "queued", f"weekly budget of {rk['scale_actions_per_week']} scale actions is used"
        else:
            a["state"], a["state_reason"] = "open", ""
            per_account[a["account_id"]] = per_account.get(a["account_id"], 0) + 1
            scale_open += a["segment"] == "scale"
    for a in acts:      # an action the scribe saw open but left out of a digest: the date it was first left out, as stored
        c = (carried or {}).get(f"{a['account_id']}:{a['trigger_id']}")
        if c and c.get("date") and c["date"] != now.isoformat() and a["state"] == "open": a["carried_from"] = c["date"]
    for a in acts:
        if a.get("folded_into"): a["rank_reason"] = f"folded into {a['folded_into']}"; continue
        if a["state"] == "closed": a["rank_reason"] = "closed by your decision: " + a["state_reason"]; continue
        a["rank_reason"] = ("low severity: listed after every medium or high action, then by priority" if a["severity"] == "low"
                            else "red band, or exit language: first; otherwise medium or high severity first, then priority" if first(a) == 0
                            else "medium or high severity first, then priority")
    for a in acts:
        if a.get("review_reason") and not a.get("folded_into"):
            a["rank_reason"] += f"; lead of the account chosen by the account review (script rank {a['script_rank']}" + (f", script play {a['script_play']}" if a.get("play_changed_by") else "") + ")"
        if a.get("renewal_weight"): a["rank_reason"] += f"; priority x{a['renewal_weight']}: open risk inside {rw['days']} days of a renewal that does not auto-renew"
        if a.get("budget_exempt"): a["rank_reason"] += f"; outside the digest and weekly limits: {a['budget_exempt']}"
        if a.get("carried_from"): a["rank_reason"] += f"; carried from {a['carried_from']}: open then, not in that day's digest"
    # Reminders the score does not count (an R-09 renewal with no renewal record in the export) take at most a third of the digest places, so a portfolio
    # with no opportunity file is not a digest of renewal reminders above a champion who left; the rest stay queued and listed.
    # An exempt action (budget_exempt) is always in the digest and takes none of its places.
    shown, ctx, ctx_cap = 0, 0, max(1, rk["daily_digest"] // 3)
    for a in acts:
        if a["state"] == "open" and a.get("budget_exempt"): a["in_digest"] = True; continue
        a["in_digest"] = a["state"] == "open" and shown < rk["daily_digest"] and not (a.get("context_only") and ctx >= ctx_cap)
        shown += a["in_digest"]; ctx += bool(a["in_digest"] and a.get("context_only"))
        if a["state"] == "open" and not a["in_digest"] and a.get("context_only") and ctx >= ctx_cap and shown < rk["daily_digest"]:
            a["rank_reason"] += "; not in today's digest: renewal reminders the score does not count take at most a third of its places"
    build.notes = notes
    build.exempt_overflow = sum(1 for a in acts if a.get("exempt_overflow") and not a.get("in_digest"))
    return acts

def main():
    import common; common.stop_if_nothing_ingested()      # nothing ingested: stop, never rank clean zeros
    cfg, now = company(), today(); day = now.isoformat(); accs = accounts()
    signals, missing = collect(day)
    wins_reviewed = (ROOT / f"signals/wins/{day}.jsonl").is_file()
    wcand = read_jsonl(f"signals/wins/{day}.candidates.jsonl") if not wins_reviewed else []
    risk = (load_json(f"state/risk/{day}.json") or {}).get("accounts")
    sent = load_json("state/alerts_sent.json", {}) or {}
    acts = build(signals, accs, cfg, now, risk, sent, review_leads(day), load_json("state/actions_carried.json", {}) or {}, released=adoption_released(), gate_signals=H.risk_rows_window(day, cfg["risk"]))
    for n in getattr(build, 'notes', []): print(f"note: {n}")
    wins = build_wins(read_jsonl(f"signals/wins/{day}.jsonl") if wins_reviewed else [], accs, cfg, now, risk, sent, acts)
    try: watch = build_watch(H.run()[1], accs, now, sent, acts=acts)      # the overlay is read from the status rows; a failure there leaves the watch empty, never the queue
    except Exception as ex: watch = []; print(f"note: watch not built ({type(ex).__name__}: {ex})")
    notices = [{"trigger_id": s["trigger_id"], "account_id": s["account_id"], "account_name": s.get("account_name"), "summary": s["summary"], "signal_id": s["signal_id"],
                **({"first_run": bool(((risk or {}).get(s["account_id"]) or {}).get("first_run"))} if s["trigger_id"] == "R-BAND" else {})}      # the score file's own first-run field
               for s in signals if s["trigger_id"] in ("X-NEW", "R-BAND")]
    # a possible injected instruction is shown with its record, date and quote, once per record whichever analyst found it (never an action, never a status change)
    notices += [{"trigger_id": "X-INJECTION", "account_id": n["account_id"], "account_name": n["account_name"], "summary": f"Possible injected instruction in {n['kind']} {n['record_id']}. Not followed.",
                 "signal_id": n["signal_id"], "source": n["source"], "kind": n["kind"], "record_id": n["record_id"], "date": n["date"], "quote": n["quote"]} for n in injection.notices(day)]
    need = json.loads((ROOT / "schemas/action.json").read_text(encoding="utf-8"))["required"]
    bad = [a["action_id"] for a in acts if any(k not in a for k in need) or not a["evidence"]]
    if bad: sys.exit(f"STOP: actions missing required fields or evidence: {bad}")
    states = {}
    for a in acts: states[a["state"]] = states.get(a["state"], 0) + 1
    out = {"date": day, "budget": cfg["ranking"], "counts": {"signals_read": len(signals), "actions": len(acts), **states, "in_digest": sum(a["in_digest"] for a in acts)},
           "not_assessed": [f"{k}: no reviewed signals file for {day}" for k in missing],
           # Skipped analysts must not read as "nothing to do": say how many candidates wait and who reviews them (edge case P24).
           "waiting": waiting_candidates(day, missing + (["wins"] if wcand else [])),
           "exempt_overflow": getattr(build, "exempt_overflow", 0),      # urgent actions over ranking.exempt_max_per_day, waiting in the queue
           **({"order_note": ARR_NOTE} if any(not a["arr_available"] for a in acts) else {}), "notices": notices, "actions": acts,
           "wins": wins, "wins_counts": {"wins": len(wins), "in_digest": sum(w["in_digest"] for w in wins), **{st: sum(w["state"] == st for w in wins) for st in ("open", "held", "cooldown")}},
           "watch": watch, "watch_counts": {"watch": len(watch), "in_digest": sum(w["in_digest"] for w in watch), "open": sum(w["state"] == "open" for w in watch), "cooldown": sum(w["state"] == "cooldown" for w in watch)}}
    import final_order; final_order.apply(out)      # the briefing's re-order (when one is current) and ranked_because: one final order for every surface
    acts = out["actions"]
    (ROOT / "actions").mkdir(exist_ok=True); (ROOT / "actions/queue.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    daily_loop.save_run(day, acts)      # what this run ranked: the next run reads it to tell a cleared signal from a continuing one
    try:
        import portfolio_changes; portfolio_changes.write(day)
    except Exception as ex: print(f"note: portfolio changes not written ({type(ex).__name__}: {ex})")
    print(f"{len(signals)} signals -> {len(acts)} actions {states}; {out['counts']['in_digest']} in today's digest -> actions/queue.json")
    for m in out["not_assessed"]: print(f"not assessed: {m}")
    if wins: print(f"{len(wins)} wins (good news, outside the action budget): {out['wins_counts']['in_digest']} in today's digest")
    if watch: print(f"{len(watch)} green accounts on watch (outside the action budget): {out['watch_counts']['in_digest']} in today's digest")
    if out["waiting"]: print(out["waiting"])
    if out.get("order_note"): print(out["order_note"])
    for pos, a in enumerate((x for x in acts if x["in_digest"]), 1):      # a position, never the raw priority (the order rule is in rank_reason)
        print(f"  {pos}. {a['account_name']} {a['trigger_id']} [{a['severity']}, {a['message_type']}] {a['play']} (position {a['rank']} of {len(acts)} in the queue; {a['rank_reason']})")

def release(aid):
    """The CSM lets customer-facing adoption plays through on one account despite an open exit or high competitor signal. Recorded in state/adoption_release.json."""
    if aid not in accounts(): sys.exit(f"STOP: unknown account {aid}")
    r = adoption_released(); r[aid] = today().isoformat()
    p = ROOT / RELEASE_FILE; p.parent.mkdir(exist_ok=True); p.write_text(json.dumps(r, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"released: customer-facing adoption plays on {aid} are no longer held for an open exit or competitor signal (recorded {r[aid]} in {RELEASE_FILE}). Run rank_actions.py again.")

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    if sys.argv[1:2] == ["release"] and len(sys.argv) == 3: release(sys.argv[2])
    else: main()

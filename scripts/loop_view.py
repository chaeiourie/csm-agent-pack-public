"""The morning view's memory of yesterday (used by scripts/today.py): what changed since the last run, what is waiting on the CSM or due
today, and which of today's actions the CSM has already handled. Pure reading of files other scripts wrote; no date maths beyond comparing
ISO dates, no model.
"""
import json, re
from common import ROOT, load_json, read_jsonl
import daily_loop as L, plain

DRAFT_DAYS_BACK = 14
MARK = {"done": "done", "sent_unchanged": "sent unchanged", "sent_edited": "sent with edits", "dismissed": "dismissed", "wrong": "marked wrong", "snoozed": "parked"}      # earlier drafts with no decision are looked for in this many earlier run days


def prev_run(day):
    r = L.run_dates(before=day)
    return r[-1] if r else None


def _health(d):
    acc = (load_json(f"state/health/{d}.json") or {}).get("accounts") or {}
    try:      # an earlier day's file under today's ids (scripts/account_links.py)
        import account_links
        return {account_links.canon(k): v for k, v in acc.items()}
    except Exception: return acc


def status_moves(day, prev):
    """Accounts whose status differs from the previous run's status file, by name."""
    if not prev: return []
    a, b = _health(prev), _health(day)
    if not a or not b: return []
    out = []
    for aid, v in sorted(b.items(), key=lambda kv: kv[1].get("account_name", "")):
        o = a.get(aid)
        if o and o.get("status") != v.get("status"):
            out.append(f"{v.get('account_name', aid)}: {o.get('label') or o.get('status')} on {L.short(prev)}, now {v.get('label') or v.get('status')}")
    return out


def since_lines(day, queue):
    """'Since your last run': status moves, actions closed by you, actions the data closed, parked items, earlier drafts with no decision,
    and changes in the account list."""
    prev = prev_run(day)
    if not prev: return []
    out = [f"Your last run was on {L.short(prev)}."] + status_moves(day, prev)
    rows = L.history()
    mine = [r for r in rows if prev <= L.rec_date(r) < day]
    latest = L.latest_by_action(rows)
    for r in mine:
        if r.get("csm_decision") == "withdrawn" or latest.get(r.get("action_id")) is not r: continue
        out.append(f"Closed by you: {r.get('account_name') or r['account_id']}, '{plain.verb(r.get('play'))}': you {L.WORDS.get(r['csm_decision'], r['csm_decision'])} on {L.short(L.rec_date(r))}"
                   + (f" ({str(r.get('note'))[:80]})" if r.get("note") else ""))
    today_keys = {(a["account_id"], a["trigger_id"]) for a in (queue or {}).get("actions") or []} if (queue or {}).get("date") == day else None
    decided = L.latest(rows)
    if today_keys is not None:
        for a in L.load_run(prev).get("actions") or []:
            k = (a["account_id"], a["trigger_id"])
            if a.get("state") == "open" and k not in today_keys and k not in decided:
                out.append(f"Closed by the data: {a.get('account_name')}, '{plain.verb(a.get('play'))}': the signal is no longer there today")
    for k, r in sorted(decided.items(), key=lambda kv: str(kv[1].get("snooze_until") or "")):
        until = r.get("snooze_until")
        if not until and r.get("csm_decision") == "dismissed":
            continue
        if until and until > day and not r.get("via_lead"):
            out.append(f"Parked: {r.get('account_name') or r['account_id']}, '{plain.verb(r.get('play'))}': back on {L.short(until)}")
    out += earlier_drafts(day, latest)
    try:
        import portfolio_changes as PC
        out += PC.lines(load_json(f"state/portfolio_changes/{day}.json"))
    except Exception as ex: out.append(f"Changes in the account list could not be read ({type(ex).__name__}).")
    return out


def earlier_drafts(day, latest):
    """Drafts filed on an earlier run day (up to DRAFT_DAYS_BACK runs back) whose action has no decision from you yet."""
    out = []
    for d in L.run_dates(before=day)[-DRAFT_DAYS_BACK:]:
        for p in sorted((ROOT / f"drafts/{d}").glob("*.md")) if (ROOT / f"drafts/{d}").is_dir() else []:
            if p.name.endswith((".plan.md", ".prep.md")): continue
            try:
                m = re.match(r"\s*```json\s*\n(.*?)\n```", p.read_text(encoding="utf-8"), re.S); h = json.loads(m.group(1)) if m else {}
            except (ValueError, OSError): continue
            ids = h.get("action_ids") or []
            if ids and not any(i in latest for i in ids):
                a = L.find_action(ids[0]) or {}
                out.append(f"Earlier draft with no decision: {a.get('account_name') or h.get('account_id')}, {L.short(d)}: {p}. Tell /feedback whether you sent it (unchanged or with edits), did it another way, or dismissed it")
    return out


def waiting_lines(day):
    """'Waiting on you or due today': follow-ups due today or overdue, parked items that come back today, then the follow-ups still ahead."""
    dec = L.latest()
    due, ahead = [], []
    for k, r in dec.items():
        if r.get("via_lead"): continue
        name, what = r.get("account_name") or r["account_id"], plain.verb(r.get("play"))
        f = (r.get("follow_up") or {}).get("due")
        if f:
            if f < day: due.append((f, f"Overdue since {L.short(f)}: follow up with {name} on '{what}'" + (f" ({str(r.get('note'))[:80]})" if r.get("note") else "")))
            elif f == day: due.append((f, f"Due today: follow up with {name} on '{what}'" + (f" ({str(r.get('note'))[:80]})" if r.get("note") else "")))
            else: ahead.append((f, f"Waiting: follow up with {name} on {L.short(f)} ('{what}')"))
        if r.get("snooze_until") == day: due.append((day, f"Back today: {name}, '{what}' (you parked it on {L.short(L.rec_date(r))})"))
    return [t for _, t in sorted(due)] + [t for _, t in sorted(ahead)]


def handled_today(queue, day):
    """{action id: 'done by you 14 Nov'} for today's digest actions the CSM decided after the run."""
    rows = L.latest_by_action()
    out = {}
    for a in (queue or {}).get("actions") or []:
        r = rows.get(a.get("action_id"))
        if r and L.rec_date(r) >= str((queue or {}).get("date") or day):
            out[a["action_id"]] = f"{MARK.get(r['csm_decision'], r['csm_decision'])} by you, {L.short(L.rec_date(r))}"
    return out

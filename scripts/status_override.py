#!/usr/bin/env python3
"""The CSM's own status call, read in one place so every surface shows it the same way. No model; nothing is written here.

The call is recorded by scripts/status_feedback.py (reviews/status_feedback.jsonl). A call that differs from the status the
rules computed is a CSM override: it is shown BESIDE the computed status ("Yellow (computed) · Red (your call, 2 Dec)"), never
instead of it, and the computed status itself is not changed. It stays in force until the first of:
  - the computed status changes from what it was when the call was made (the next material change),
  - the date the CSM gave with --until, when there is one,
  - the CSM records "agree" for the account, takes the call back ("withdraw"), or records a newer call.
It still counts for tuning (tune_status.py reads the same log). A tuning moves the computed status of every account its lines reach,
override or not; the override stays shown beside the moved status (a move made only by tuning is not a material change), and
tune_status.py refuses to apply a list that contradicts a call unless the CSM says --over-my-calls.

Surfaces import this module: why.py, today.py, scribe.py (digest), briefing.py (writer context), build_board.py, risk_register.py,
tune_status.py. Nothing else reads the log to decide what to show.
"""
import json
from datetime import date
from common import ROOT, today, load_json, STATUS_PROFILE

LOG = ROOT / "reviews/status_feedback.jsonl"

def _rows():
    rows = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()] if LOG.is_file() else []
    try:      # a call on a renamed or re-keyed account stays with it (scripts/account_links.py)
        import account_links
        return [account_links.rekey(r) for r in rows] if account_links.links() else rows
    except Exception: return rows

def latest_calls():
    """{account_id: the latest recorded call}."""
    by = {}
    for r in _rows(): by[r["account_id"]] = r
    return by

def short_date(d):
    """'2 Dec' from an ISO date string; the text itself when it is not a date."""
    try: x = date.fromisoformat(str(d)[:10])
    except ValueError: return str(d)
    return f"{x.day} {x.strftime('%b')}"

def _tuned(aid, was, now):
    """True when the computed status moved from `was` to `now` only because the CSM applied a status tuning: that is not a change in the account."""
    m = tuning_move(aid)
    return bool(m and m["from"] == was and m["to"] == now)

def _live(c, computed, day):
    if c.get("csm_status") in (None, c.get("script_status")): return False        # "agree": the CSM gave the computed status itself
    if c.get("csm_status") == "withdrawn": return False                            # the CSM took the call back (status_feedback.py withdraw)
    if computed is not None and computed != c.get("script_status") and not _tuned(c.get("account_id"), c.get("script_status"), computed): return False  # moved since the call: a material change
    if computed is not None and computed == c["csm_status"]: return False         # the rules now say the same thing
    if c.get("until") and str(c["until"]) < day: return False
    return True

def _shape(c):
    return {"status": c["csm_status"], "reason": c.get("why") or None, "date": c["date"], "until": c.get("until") or None, "computed_then": c.get("script_status")}

def active(computed_by_id, day=None):
    """{account_id: override} for every account whose latest call still holds. computed_by_id is {account_id: computed status}
    (an id missing from it is not judged against a computed status)."""
    day = day or today().isoformat()
    return {aid: _shape(c) for aid, c in latest_calls().items() if _live(c, computed_by_id.get(aid), day)}

def from_health(h, day=None):
    """The same, read against a state/health/<day>.json dict."""
    return active({k: v["status"] for k, v in ((h or {}).get("accounts") or {}).items()}, day or (h or {}).get("date"))

def for_account(aid, computed, day=None):
    """The override for one account given its computed status, or None."""
    c = latest_calls().get(aid)
    return _shape(c) if c and _live(c, computed, day or today().isoformat()) else None

def pinned(h, day=None):
    """Account ids tuning must not move."""
    return set(from_health(h, day))

def beside(computed, ov, labels=None):
    """'Yellow (computed) · Red (your call, 2 Dec)'; just the computed word when there is no override."""
    lab = labels or {}
    w = lambda s: lab.get(s) or str(s).replace("_", " ").capitalize()
    if not ov: return w(computed)
    return f"{w(computed)} (computed) · {w(ov['status'])} (your call, {short_date(ov['date'])})"

def line(computed, ov, labels=None):
    """The beside text plus the CSM's reason and how long it holds; '' when there is no override."""
    if not ov: return ""
    hold = f"until {short_date(ov['until'])}" if ov.get("until") else "until the computed status changes"
    return f"{beside(computed, ov, labels)}: {ov['reason'] or 'no reason given'} (holds {hold}; the computed status itself is unchanged)"

def tuning_move(aid, status=None):
    """{'date', 'from', 'to'} when the latest applied tuning moved this account (and it still has the status the tuning gave it), else None."""
    prof = load_json(STATUS_PROFILE) or {}
    for e in reversed(prof.get("history") or []):
        if "moved" in e:
            m = next((x for x in e["moved"] if x["account_id"] == aid), None)
            return {"date": e.get("date") or str(e.get("at", ""))[:10], "from": m["from"], "to": m["to"]} if m and (status is None or status == m["to"]) else None
    return None

def tuning_text(aid, status=None):
    m = tuning_move(aid, status)
    return f"moved by tuning on {short_date(m['date'])} (was {m['from'].replace('_', ' + ')})" if m else ""

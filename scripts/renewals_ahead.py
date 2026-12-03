#!/usr/bin/env python3
"""Renewals in the next 30, 60 and 90 days, whatever the account's status. No model, no arithmetic of its own.

Usage: python3 scripts/renewals_ahead.py      prints the block (the same lines /today, the weekly page and the monthly renewal review show)

Every account whose days to renewal (data/metrics/<id>.json days_to_renewal, worked out by compute_metrics.py) is 0 to 90 is listed in one of
three groups, plus renewal dates on record that passed in the last 30 days (a record to confirm, not a countdown). Each line names the account,
its segment, its status word, whether it auto-renews (the account record's renewal.auto_renew), the renewal sentence plain.renewal_text gives,
and its open action from actions/queue.json or "no action". A green account renewing tomorrow is listed: the status does not decide it.
A metrics file dated another day than the run date gives no day count: those accounts are named as "not available (metrics dated X)".
"""
import sys
from common import ROOT, today, load_json, accounts
from common import plural as count_noun
import plain

# The same words quiet_risk.py reads auto_renew with.
OFF_WORDS, ON_WORDS = {"false", "no", "n", "0", "off", "f"}, {"true", "yes", "y", "1", "on", "t"}
BUCKETS = ((0, 30, "Next 30 days"), (31, 60, "In 31 to 60 days"), (61, 90, "In 61 to 90 days"))
PASSED = (-30, -1, "Renewal date passed in the last 30 days (confirm it closed)")
STATUS_WORD = {"red": "Red", "yellow": "Yellow", "green": "Green", "green_expansion": "Green + expansion"}

def auto_renews(acc):
    """True, False, or None when the account record does not say (renewal.auto_renew)."""
    v = str(((acc or {}).get("renewal") or {}).get("auto_renew") or "").strip().lower()
    return True if v in ON_WORDS else False if v in OFF_WORDS else None

def auto_words(flag):
    return {True: "auto-renews", False: "does not auto-renew", None: "auto-renew not on record"}[flag]

def _bucket(d):
    for lo, hi, title in (PASSED,) + BUCKETS:
        if lo <= d <= hi: return title
    return None

def rows(queue=None, health=None):
    """[{account_id, account_name, segment, status, days, group, auto_renew, term_months, renewal_text, action}], soonest first.
    `action` is the account's open action with the best queue rank, or None; `waiting` counts its actions that are queued, held or in cooldown."""
    acts = (queue or {}).get("actions") or []
    hacc = (health or {}).get("accounts") or {}
    out = []; rows.stale = {}; day = today().isoformat()
    for aid, a in accounts().items():
        m = load_json(f"data/metrics/{aid}.json", {}) or {}
        if m and m.get("as_of") != day:      # a day count worked out for another date is not today's: not available
            rows.stale.setdefault(str(m.get("as_of") or "an unknown date"), []).append(a.get("name") or aid); continue
        d = m.get("days_to_renewal")
        if not isinstance(d, (int, float)): continue
        group = _bucket(int(d))
        if not group: continue
        mine = sorted((x for x in acts if x.get("account_id") == aid), key=lambda x: x.get("rank") or 10**6)
        op = next((x for x in mine if x.get("state") == "open"), None)
        out.append({"account_id": aid, "account_name": a.get("name") or aid, "segment": a.get("segment"), "status": (hacc.get(aid) or {}).get("status"),
                    "days": int(d), "group": group, "auto_renew": auto_renews(a), "term_months": ((a.get("renewal") or {}).get("term_months")),
                    "renewal_text": plain.renewal_text(plain.renewal(aid)), "action": op,
                    "waiting": sum(1 for x in mine if x.get("state") in ("queued", "held", "cooldown"))})
    out.sort(key=lambda r: (r["group"] != PASSED[2], r["days"], r["account_name"]))
    return out

def action_text(r):
    a = r["action"]
    if a:
        return f"open action #{a.get('rank')}: {plain.verb(a.get('play'), a)}" + ("" if a.get("in_digest") else " (in the queue, not in today's digest)")
    return "no action" + (f" ({r['waiting']} queued, held or in cooldown)" if r["waiting"] else "")

def line(r):
    seg = str(r["segment"] or "segment not available").replace("_", " ")
    st = STATUS_WORD.get(r["status"], "status not available")
    term = r["term_months"]
    multi = f"; multi-year term ({int(term)} months): check whether this date ends the term" if isinstance(term, (int, float)) and term > 12 else ""
    return f"{r['account_name']} ({seg}, {st}, {auto_words(r['auto_renew'])}{multi}): {r['renewal_text']}. {action_text(r)[:1].upper() + action_text(r)[1:]}."

STALE_TITLE = "Days to renewal not available"

def stale_line(dated, names):
    return f"not available (metrics dated {dated}, not the run date) for {count_noun(len(names), 'account')}: say /scan in this chat to work the metrics out again"

def groups(queue=None, health=None):
    """[(title, [line, ...])] for every group that has a row, in order: passed, then 30, 60, 90 days. Accounts whose data/metrics file
    is dated another day than the run date are not placed in a group: one line says their days to renewal are not available."""
    rs = rows(queue, health); out = []
    if rows.stale: out.append((STALE_TITLE, [stale_line(d, ns) for d, ns in sorted(rows.stale.items())]))
    for title in [PASSED[2]] + [b[2] for b in BUCKETS]:
        ls = [line(r) for r in rs if r["group"] == title]
        if ls: out.append((title, ls))
    return out

def lines(queue=None, health=None):
    """The block as flat lines, each led by its group: what /today prints."""
    return [f"{title}: {l}" for title, ls in groups(queue, health) for l in ls]

def main():
    day = today().isoformat()
    queue = load_json("actions/queue.json"); health = load_json(f"state/health/{day}.json")
    print(f"Renewals in the next 30, 60 and 90 days (as of {day})")
    ls = lines(queue, health)
    print("\n".join(f"- {l}" for l in ls) if ls else "- No renewal date on record falls in the next 90 days.")
    return 0

if __name__ == "__main__":
    if any(a in ("-h", "--help") for a in sys.argv[1:]): sys.exit(__doc__)
    sys.exit(main())

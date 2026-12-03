#!/usr/bin/env python3
"""One final order for every surface (WI-23): the formula's ranking with the briefing-writer's re-order applied, and a `ranked_because` line on every action.

    python3 scripts/final_order.py        re-apply to actions/queue.json (idempotent), print one line per digest action

rank_actions.py writes the formula's order. The briefing-writer may re-order the digest's actions (state/briefing/<date>.json). This module
applies that order once, in code, so the board, /today, the digest and the queue file all read the same list: `rank` is the final place,
`formula_rank` is where the formula put it, and the digest's actions take places 1..n (the rest follow in the formula's order), so a
digest of seven is places 1 to 7 and "top 7" always lists seven.

`ranked_because` is built here, not by a model: "Ranked #n because <status>, <severity> severity, <segment>, <ARR text>" and, when the
briefing moved the action, "; moved by the morning briefing from #a: <its reason>". Only the reason is the model's words; the place, the
numbers and the ARR are copied from the data. No arithmetic beyond counting positions.
"""
import json
from common import ROOT, today, load_json, accounts

def arr_text(acc):
    a = (acc or {}).get("arr") or {}
    if a.get("amount") is None: return "ARR not available"
    return f"{a['amount']:,.0f} {a.get('currency') or ''} ARR".replace("  ", " ")

def status_text(aid, health):
    v = ((health or {}).get("accounts") or {}).get(aid)
    return f"status {v.get('label') or v.get('status')}" if v else "status not yet computed"

def because(a, n, health, accs, moved_from=None, reason=""):
    why = (a.get("rank_reason") or "the formula's order").strip().rstrip(".")      # the formula's own reason (rank_actions.py), not a list of attributes
    s = (f"Ranked #{n} because {why} ({status_text(a['account_id'], health)}, {a.get('severity')} severity, "
         f"{str(a.get('segment') or '').replace('_', ' ')}, {arr_text(accs.get(a['account_id']))})")
    if moved_from is not None and moved_from != n:
        s += f"; moved by the morning briefing from #{moved_from}" + (f": {reason.strip().rstrip('.')}" if reason.strip() else "")
    return s

def apply(queue, day=None):
    """Re-order queue['actions'] in place (digest actions first, in the briefing's order when it is current) and set rank, formula_rank, ranked_because."""
    import briefing
    day = day or queue.get("date") or today().isoformat()
    acts = queue.get("actions") or []
    for a in acts:
        a.setdefault("formula_rank", a.get("rank"))      # the formula's place, kept once
    acts.sort(key=lambda a: a["formula_rank"] if a.get("formula_rank") is not None else 10**6)
    digest = [a for a in acts if a.get("in_digest") and a.get("state") == "open"]
    b = None
    if digest and queue.get("date") == today().isoformat():
        b, _ = briefing.current(queue)
        by = {a["action_id"]: a for a in digest}
        if b and sorted(by) == sorted(b.get("order") or []): digest = [by[i] for i in b["order"]]
        else: b = None
    rest = [a for a in acts if a not in digest]
    health = load_json(f"state/health/{day}.json"); accs = accounts()
    reasons = (b or {}).get("order_reasons") or {}
    formula_pos = {a["action_id"]: i for i, a in enumerate(sorted(digest, key=lambda a: a["formula_rank"] if a.get("formula_rank") is not None else 10**6), 1)}
    for n, a in enumerate(digest + rest, 1):
        a["rank"] = n
        mv = formula_pos.get(a["action_id"]) if b else None
        a["moved_by_briefing"] = bool(b and mv != n)
        a["ranked_because"] = because(a, n, health, accs, mv, reasons.get(a["action_id"], ""))
    queue["actions"] = digest + rest
    queue["order"] = "briefing" if b else "formula"
    return queue

def refresh():
    p = ROOT / "actions/queue.json"
    q = load_json("actions/queue.json")
    if not q or not q.get("actions"): return None
    apply(q); p.write_text(json.dumps(q, indent=1) + "\n", encoding="utf-8"); return q

if __name__ == "__main__":
    q = refresh()
    if not q: raise SystemExit("no actions/queue.json to order")
    for a in q["actions"]:
        if a.get("in_digest"): print(f"  #{a['rank']} {a['account_name']}: {a['ranked_because']}")

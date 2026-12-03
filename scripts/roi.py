#!/usr/bin/env python3
"""The cost of a recurring problem, from the customer's own ticket count.

    annual_cost = tickets_per_year x minutes_per_ticket / 60 x loaded_hourly_cost

tickets_per_year is the customer's 90-day count annualised. The other two inputs come from
config/company.json (roi) unless the account record carries the customer's own figures, and
every assumed input is printed as "assumption, please confirm". The model never does this sum.

Minimum-value rule: when the result is under roi.min_annual_hours_for_customer_copy the case
is reported to the CSM only. A small number leading a pitch undermines it.

Usage: python3 scripts/roi.py --account <id> --play <a play named in config expansion.E-xx.play>
"""
import json, sys
from common import company, today, load_json, flag
import cluster_tickets

def U(cfg):
    u = (cfg or {}).get("unit") or {}
    return {"singular": u.get("singular", "unit"), "plural": u.get("plural", "units")}

def seat_overage_case(aid, cfg=None):
    """ROI rule for the licence true-up play (E-01): seats used over seats licensed, and what that is worth at the account's CURRENT ARR per
    licensed seat. Derived, never a price or a quote: for the CSM and the AE only, never customer copy (commercial play, CLAUDE.md never-rule 5).
    Used = activated seats, else active in the last 30 days. Assumption stated: the account's ARR is spread evenly over its licensed seats."""
    cfg = cfg or company(); m = load_json(f"data/metrics/{aid}.json", {}) or {}; a = load_json(f"data/accounts/{aid}.json", {}) or {}
    lic = m.get("licensed"); used = m.get("activated") if m.get("activated") is not None else m.get("active_30d"); basis = "activated" if m.get("activated") is not None else "active in the last 30 days"
    arr = (a.get("arr") or {}).get("amount"); cur = (a.get("arr") or {}).get("currency")
    if not lic or used is None: return {"play": "licence-true-up", "error": f"licensed or used {U(cfg)['plural']} counts are not available"}
    if used <= lic: return {"play": "licence-true-up", "error": f"{U(cfg)['plural']} used ({used:g}, {basis}) are not over {U(cfg)['plural']} licensed ({lic:g})"}
    over = round(used - lic, 1); out = {"play": "licence-true-up", "licensed": lic, "used": used, "used_basis": basis, "seats_over": over, "pct_over": round(over * 100 / lic, 1),
           "use_in_customer_copy": False, "label": "derived", "note": "For the CSM and the AE only. A figure of this kind is never a price or a quote and never goes to the customer."}
    if arr is None: out["summary"] = f"{over:g} {U(cfg)['plural']} over licence ({used:g} {basis} against {lic:g} licensed). Value at current ARR per {U(cfg)['singular']}: not available (no ARR on record)."
    else:
        per = round(arr / lic, 2); val = round(per * over)
        out.update({"arr_per_licensed_seat": per, "indicative_annual_value": val, "currency": cur, "assumptions": [{"input": f"ARR spread evenly over licensed {U(cfg)['plural']}", "label": "assumption, please confirm"}]})
        out["summary"] = f"{over:g} {U(cfg)['plural']} over licence ({used:g} {basis} against {lic:g} licensed). At the current ARR per licensed {U(cfg)['singular']} ({per:,.2f} {cur}) that is about {val:,} {cur} a year (derived, assumption: ARR spread evenly over licensed {U(cfg)['plural']}; not a price)."
    return out

def case(aid, play, cfg=None, clusters=None):
    if play == "licence-true-up": return seat_overage_case(aid, cfg)
    cfg = cfg or company(); r = cfg["roi"]
    rule = next((v for k, v in cfg["expansion"].items() if isinstance(v, dict) and v.get("play") == play), None)
    if not rule: return {"play": play, "error": f"no ROI rule for play '{play}'"}
    c = (clusters if clusters is not None else cluster_tickets.clusters()).get(aid, {}).get(rule["category"])
    if not c: return {"play": play, "error": f"no {rule['category']} tickets in the last {cluster_tickets.WINDOW} days"}
    own = (load_json(f"data/accounts/{aid}.json", {}) or {}).get("roi_inputs") or {}
    inputs, assumptions = {}, []
    for k in ("minutes_per_ticket", "loaded_hourly_cost"):
        inputs[k] = own.get(k, r[k])
        if k not in own: assumptions.append({"input": k, "value": r[k], "label": "assumption, please confirm"})
    per_year = round(c["count"] * 365 / cluster_tickets.WINDOW, 1)
    hours = round(per_year * inputs["minutes_per_ticket"] / 60, 1)
    cost = round(hours * inputs["loaded_hourly_cost"])
    ok = hours >= r["min_annual_hours_for_customer_copy"]
    return {"play": play, "category": rule["category"], "tickets_90d": c["count"], "tickets_per_year": per_year, "annual_hours": hours,
            "annual_cost": cost, "currency": r["currency"], "inputs": inputs, "assumptions": assumptions,
            "use_in_customer_copy": ok,
            "note": ("Every assumed input must be shown as an assumption; never present the result as the customer's own figure." if ok else
                     f"Below the minimum of {r['min_annual_hours_for_customer_copy']} hours a year: for the CSM only. Do not put this figure in customer copy; lead with the pattern, not the cost.")}

if __name__ == "__main__":
    aid, play = flag(sys.argv, "--account"), flag(sys.argv, "--play")
    if not aid or not play: sys.exit("usage: roi.py --account <id> --play <play>")
    print(json.dumps(case(aid, play), indent=1))

#!/usr/bin/env python3
"""Facts for the internal renewal plan (/prep <account> renewal plan). No model. The script gathers and counts; the drafter writes.

Usage: python3 scripts/renewal_plan.py "<account name or id>"          gather -> state/renewal_plan/<run date>/<id>.facts.json and print it
       python3 scripts/renewal_plan.py check "<account>"               check the written plan state/renewal_plan/<run date>/<id>.renewal-plan.md:
                                                                       every number and date in it must appear in the facts file

Facts: renewal position (date, days, ARR, term, auto-renew, term type, opportunities, channel, AE), stakeholder map (roles, last activity,
days since it, gaps such as no economic buyer or sponsor), risks (open reviewed risk signals with evidence, band, register row), competitors
on record, and the asks the facts support for the AE (each with the fact behind it). Mitigations are NOT here: they are the drafter's
proposals and are labelled "proposed" in the plan. No price, discount, term or date is ever promised.
"""
import json, re, sys
from datetime import date
from common import ROOT, today, load_json, read_jsonl, plural as count_noun
import plain, risk_register, owners

NA = "not available"
GAP_ROLES = {"Economic Buyer": "no economic buyer on record", "Executive Sponsor": "no executive sponsor on record", "Champion": "no champion on record"}

def _days_since(d, day):
    try: return (date.fromisoformat(day) - date.fromisoformat(str(d)[:10])).days
    except ValueError: return None

def gather(aid):
    day = today().isoformat(); a = load_json(f"data/accounts/{aid}.json") or {}; m = load_json(f"data/metrics/{aid}.json") or {}
    ren = plain.renewal(aid); rn = a.get("renewal") or {}
    opps = a.get("opportunities")
    contacts = a.get("contacts") or []
    roles = {c.get("role") for c in contacts}
    people = [{"name": f"{c.get('first_name') or ''} {c.get('last_name') or ''}".strip() or NA, "role": c.get("role") or NA, "title": c.get("title") or NA,
               "status": c.get("status") or NA, "last_activity": c.get("last_activity") or NA, "days_since_activity": _days_since(c.get("last_activity"), day) if c.get("last_activity") else None} for c in contacts]
    gaps = [t for r, t in GAP_ROLES.items() if r not in roles] if contacts else ["no contacts on record"]
    sigs = [s for s in read_jsonl(f"signals/risk/{day}.jsonl") if s.get("account_id") == aid and s.get("status") not in ("dismissed",)]
    if not sigs:
        fs = sorted((ROOT / "signals/risk").glob("*.jsonl")) if (ROOT / "signals/risk").is_dir() else []
        fs = [f for f in fs if "candidates" not in f.name]
        if fs: sigs = [s for s in read_jsonl(f"signals/risk/{fs[-1].name}") if s.get("account_id") == aid and s.get("status") not in ("dismissed",)]
    risk = [{"signal_id": s.get("signal_id"), "trigger": s.get("trigger_id"), "severity": s.get("severity"), "summary": plain.summary(s.get("summary", "")),
             "evidence": [{k: e.get(k) for k in ("source", "record_id", "date", "quote")} for e in (s.get("evidence") or [])[:2]]} for s in sigs if s.get("trigger_id")]
    rk = (load_json(f"state/risk/{day}.json") or {}).get("accounts", {}).get(aid) or {}
    reg = next((r for r in (load_json(f"state/risk_register/{day}.json") or {}).get("rows") or [] if r.get("account_id") == aid), None)
    asks = []
    if opps is None: asks.append({"ask": "Confirm whether the renewal is in motion in Salesforce", "because": "no opportunity export, so the renewal pipeline is unknown"})
    elif not opps: asks.append({"ask": "Open or confirm the renewal opportunity", "because": "no opportunity on record for this account"})
    if a.get("channel_model") in ("partner_led", "distributor", "unknown"): asks.append({"ask": "Align with the partner first", "because": f"channel is {str(a.get('channel_model')).replace('_', ' ')}" + (f", partner {a['partner_name']}" if a.get("partner_name") else "")})
    if m.get("is_final_term_year") is False: asks.append({"ask": "Treat this as an anniversary: annual value review, not a renewal motion", "because": "not in the last term year of a multi-year contract"})
    if "Economic Buyer" not in roles: asks.append({"ask": "Introduce us to the economic buyer", "because": "no economic buyer on record"})
    if m.get("p1_open"): asks.append({"ask": f"Escalate the open P1 ticket{'s' if m['p1_open'] != 1 else ''} before the renewal conversation", "because": f"{count_noun(m['p1_open'], 'open P1 ticket')}"})
    return {"as_of": day, "account_id": aid, "name": a.get("name") or aid,
            "position": {"renewal": plain.renewal_text(ren), "date": ren["date"] or NA, "days": ren["days"], "arr": a.get("arr"), "term_months": rn.get("term_months"),
                         "auto_renew": rn.get("auto_renew"), "contract_year": rn.get("contract_year"), "final_term_year": m.get("is_final_term_year"),
                         "opportunities": (None if opps is None else [{k: o.get(k) for k in ("name", "stage", "close_date", "amount", "type")} for o in opps]), "ae": a.get("ae_owner") or NA,
                         "csm_on_record": owners.csm_of(aid, a), "channel": a.get("channel_model") or NA, "partner": a.get("partner_name"), "segment": a.get("segment")},
            "stakeholders": {"people": people, "gaps": gaps}, "risks": {"band": rk.get("band") or NA, "score": rk.get("score"), "signals": risk,
                                                                             "register": ({k: reg.get(k) for k in ("owner", "plan", "due", "note")} if reg else None)},
            "competitors_on_record": a.get("competitors_present"), "usage": {"activation_pct": m.get("activation_pct"), "active_30d_pct": m.get("active_30d_pct"), "nps": m.get("nps")},
            "asks_for_ae": asks, "not_available": [x for x, v in (("opportunities", opps), ("competitors", a.get("competitors_present")), ("tickets", a.get("tickets"))) if v is None]}

def plan_path(aid, day=None): return ROOT / f"state/renewal_plan/{day or today().isoformat()}/{aid}.renewal-plan.md"

def check(aid):
    """Every number and date in the written plan must be in the facts file. Returns the list of stray tokens."""
    day = today().isoformat(); fp = ROOT / f"state/renewal_plan/{day}/{aid}.facts.json"; pp = plan_path(aid, day)
    if not fp.is_file(): return None, "no facts file: run renewal_plan.py first"
    if not pp.is_file(): return None, f"no plan at {pp.relative_to(ROOT)}"
    facts = fp.read_text(encoding="utf-8"); plan = pp.read_text(encoding="utf-8")
    tok = lambda t: set(re.findall(r"\d[\d,.:/-]*\d|\d", t))
    ftoks = tok(facts) | {x.replace(",", "") for x in tok(facts)} | {f"{int(float(x)):,}" for x in re.findall(r"\d+\.\d+", facts)}
    for d in re.findall(r"\d{4}-\d{2}-\d{2}", facts):
        ftoks.add(str(date.fromisoformat(d).year))      # "January 2027" may name the year of a date on record
    plan_no_dates = re.sub(r"\b\d{1,2} [A-Z][a-z]+ \d{4}\b", lambda mo: "", plan)
    stray = sorted(t for t in tok(plan_no_dates) if t.replace(",", "") not in ftoks and t not in ftoks)
    return stray, None

def main(argv):
    if not argv or any(a in ("-h", "--help") for a in argv): print(__doc__); return 0 if argv else 2
    chk = argv[0] == "check"; name = " ".join(a for a in (argv[1:] if chk else argv) if not a.startswith("--"))
    aid, _ = risk_register.resolve(name)
    if chk:
        stray, err = check(aid)
        if err: print("STOP: " + err); return 2
        print("PASS: every number in the plan is in the facts file." if not stray else "FAIL: numbers in the plan that are not in the facts file: " + ", ".join(stray)); return 1 if stray else 0
    g = gather(aid); p = ROOT / f"state/renewal_plan/{g['as_of']}/{aid}.facts.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(g, indent=1), encoding="utf-8"); print(json.dumps(g, indent=1)); print(f"\nFacts written to {p}. Write the plan to {plan_path(aid)}.")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

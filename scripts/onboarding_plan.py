#!/usr/bin/env python3
"""The onboarding plan record: milestones, owners, dates, success criteria and a time-to-value target, one per new account. No model.

Usage: python3 scripts/onboarding_plan.py create "<account>" [--start YYYY-MM-DD] [--ttv-days N] [--milestone "name|owner|YYYY-MM-DD"]...
                                                         [--criterion "text"]... [--owner "<CSM>"]
       python3 scripts/onboarding_plan.py show "<account>"
       python3 scripts/onboarding_plan.py done "<account>" "<milestone name or start of it>" [--date YYYY-MM-DD]
       python3 scripts/onboarding_plan.py board              accounts inside their onboarding window and where their plan stands

Stored as lines in reviews/onboarding_plans.jsonl (append-only; the newest create replaces an older one, a done line closes a milestone).
Defaults, all from config/company.json adoption: time-to-value target = onboarding_max_days after the start; four check milestones at day 30,
60 and 90 using day30_min_activated, day60_min_pct and day90_min_pct, plus a kickoff and the target date itself. Owners and success criteria are
the CSM's words: left "not set" unless given (success criteria are copied from the account's success plan when it has one, labelled so).
The start is --start, else the account's contract start. Dates are worked out here, never by the model.
"""
import json, sys
from datetime import date, timedelta
from common import ROOT, company, today, load_json, read_jsonl, flag, plural as count_noun
import risk_register

STORE = "reviews/onboarding_plans.jsonl"
NA = "not available"

def _all(argv, name): return [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == name]

def window(a, m, cfg):
    """Inside the onboarding window: the contract started no more than onboarding_max_days ago and Gainsight has no onboarding-completed date."""
    mx = (cfg.get("adoption") or {}).get("onboarding_max_days"); d = m.get("days_since_contract_start")
    done = ((a.get("gainsight") or {}).get("onboarding_completed"))
    return mx is not None and d is not None and 0 <= d <= mx and not done

def defaults(start, cfg):
    ad = cfg.get("adoption") or {}; mx = int(ad.get("onboarding_max_days") or 100)
    ms = [("Kickoff held", 0), ("Admin trained and data connected", 14),
          (f"Day 30: at least {ad.get('day30_min_activated', 1)} {(cfg.get('unit') or {}).get('singular', 'unit')} {(cfg.get('unit') or {}).get('live_word', 'live')}", 30),
          (f"Day 60: {ad.get('day60_min_pct', '?')}% {(cfg.get('unit') or {}).get('live_word', 'live')}", 60), (f"Day 90: {ad.get('day90_min_pct', '?')}% {(cfg.get('unit') or {}).get('live_word', 'live')}", 90),
          (f"Time-to-value target reached (day {mx})", mx)]
    return [{"name": n, "owner": "not set", "due": (start + timedelta(days=d)).isoformat(), "done": None} for n, d in ms], mx

def replay(aid):
    plan = None
    for e in read_jsonl(STORE):
        if e.get("account_id") != aid: continue
        if e.get("event") == "create": plan = e["plan"]
        elif e.get("event") == "done" and plan:
            for m in plan["milestones"]:
                if m["name"] == e["milestone"]: m["done"] = e["date"]
    return plan

def create(argv):
    aid, name = risk_register.resolve(" ".join(a for a in argv if not a.startswith("--") and a not in (flag(argv, "--start"), flag(argv, "--ttv-days"), flag(argv, "--owner")) and a not in _all(argv, "--milestone") + _all(argv, "--criterion")))
    a = load_json(f"data/accounts/{aid}.json") or {}; cfg = company()
    s = flag(argv, "--start") or a.get("contract_start")
    try: start = date.fromisoformat(str(s)[:10])
    except (ValueError, TypeError): raise SystemExit("STOP: no start date. Give --start YYYY-MM-DD (the account has no contract start on record). Nothing recorded.")
    ms, mx = defaults(start, cfg)
    if flag(argv, "--ttv-days"): mx = int(flag(argv, "--ttv-days"))
    given = []
    for t in _all(argv, "--milestone"):
        p = [x.strip() for x in t.split("|")]
        if len(p) != 3 or not p[0]: raise SystemExit(f"STOP: --milestone must be \"name|owner|YYYY-MM-DD\", not {t!r}. Nothing recorded.")
        try: date.fromisoformat(p[2])
        except ValueError: raise SystemExit(f"STOP: milestone date {p[2]!r} is not YYYY-MM-DD. Nothing recorded.")
        given.append({"name": p[0], "owner": p[1] or "not set", "due": p[2], "done": None})
    if given: ms = given
    crit = _all(argv, "--criterion"); src = "given by the CSM"
    if not crit:
        crit = [f"{o.get('objective')} (target {o.get('target') or NA})" for o in (a.get("success_plan") or [])]; src = "copied from the account's success plan" if crit else "not set"
    plan = {"account_id": aid, "account_name": name, "created": today().isoformat(), "start": start.isoformat(), "csm": flag(argv, "--owner") or "not set",
            "time_to_value_days": mx, "time_to_value_target": (start + timedelta(days=mx)).isoformat(), "milestones": ms,
            "success_criteria": crit or ["not set"], "success_criteria_source": src}
    p = ROOT / STORE; p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f: f.write(json.dumps({"event": "create", "account_id": aid, "plan": plan}) + "\n")
    return plan

def render(plan):
    d = today(); L = [f"# Onboarding plan: {plan['account_name']}", f"Start {plan['start']}; time-to-value target {plan['time_to_value_target']} (day {plan['time_to_value_days']}); CSM {plan['csm']}.", "", "## Milestones"]
    for m in plan["milestones"]:
        late = not m["done"] and date.fromisoformat(m["due"]) < d
        L.append(f"- {m['due']} {m['name']} (owner {m['owner']}): " + (f"done {m['done']}" if m["done"] else "overdue" if late else "open"))
    L += ["", f"## Success criteria ({plan['success_criteria_source']})"] + [f"- {c}" for c in plan["success_criteria"]]
    return "\n".join(L) + "\n"

def board():
    from common import accounts, metrics
    cfg = company(); L = []
    for aid, a in accounts().items():
        m = metrics(aid) or {}
        if not window(a, m, cfg): continue
        p = replay(aid); left = (cfg.get("adoption") or {}).get("onboarding_max_days") - m["days_since_contract_start"]
        if p:
            open_ms = [x for x in p["milestones"] if not x["done"]]; late = [x for x in open_ms if date.fromisoformat(x["due"]) < today()]
            L.append(f"{a.get('name')}: day {m['days_since_contract_start']}, {left} days to the time-to-value target; plan on record, {count_noun(len(open_ms), 'milestone')} open, {len(late)} overdue")
        else: L.append(f"{a.get('name')}: day {m['days_since_contract_start']}, {left} days to the time-to-value target; NO onboarding plan yet (create one)")
    return L

def main(argv):
    if not argv or any(a in ("-h", "--help") for a in argv): print(__doc__); return 0 if argv else 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "create": print(render(create(rest)), end=""); return 0
    if cmd == "show":
        aid, _ = risk_register.resolve(" ".join(rest)); p = replay(aid)
        print(render(p), end="") if p else print("No onboarding plan on record for this account. Create one: onboarding_plan.py create \"<account>\""); return 0
    if cmd == "done":
        aid, _ = risk_register.resolve(rest[0]); p = replay(aid)
        if not p: print("STOP: no plan on record."); return 2
        hit = [m for m in p["milestones"] if m["name"].lower().startswith(" ".join(rest[1:2]).lower())] if len(rest) > 1 else []
        if len(hit) != 1: print(f"STOP: name one milestone; matches: {[m['name'] for m in hit] or 'none'}. Nothing recorded."); return 2
        dt = flag(rest, "--date") or today().isoformat()
        with (ROOT / STORE).open("a", encoding="utf-8") as f: f.write(json.dumps({"event": "done", "account_id": aid, "milestone": hit[0]["name"], "date": dt}) + "\n")
        print(f"Recorded: {hit[0]['name']} done {dt}."); return 0
    if cmd == "board":
        L = board(); print("Accounts inside their onboarding window:" if L else "No account is inside its onboarding window."); [print("- " + x) for x in L]; return 0
    print("STOP: unknown command. create | show | done | board"); return 2

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

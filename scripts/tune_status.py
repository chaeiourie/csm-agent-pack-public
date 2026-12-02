#!/usr/bin/env python3
"""Propose account-status lines that match what the CSM actually calls each account, and rename the states.

Usage: python3 scripts/tune_status.py                      how well today's lines agree with the CSM's recorded calls, and a proposal
       python3 scripts/tune_status.py --apply               a person only, at a terminal: write the proposal to config/status_profile.json
       python3 scripts/tune_status.py --rename <state> "<term>"    a person only: call a state by your organisation's word
       python3 scripts/tune_status.py --show                 the profile in force

The calls come from scripts/status_feedback.py (reviews/status_feedback.jsonl); the latest call per account counts.
The script tries a small set of lines (where yellow starts, where red starts, how many expansion points make an
opportunity, whether an open P1 or a high-severity adoption signal alone makes yellow) and proposes the set that agrees
with the most calls, changing as little as possible. It proposes nothing below a minimum number of calls, and it lists
the calls no line can explain: those point at a trigger's points or at missing data, not at a threshold.

No agent applies a proposal. --apply and --rename refuse unless a person runs them in a terminal. The profile file holds
only the status words and lines (common.PROFILE_ALLOWED); every change is kept in its history with who, when and why.
"""
import getpass, json, sys
from datetime import datetime, timezone
from itertools import product
from common import ROOT, company, load_json, STATUS_PROFILE
import health_status as H, status_feedback

MIN_CALLS = 10; MIN_GAIN = 2
GRID = {"yellow_min": [15, 20, 25, 30], "red_min": [40, 50, 60], "exp_min": [20, 30, 40, 50], "count_adoption": [True, False], "count_p1": [True, False]}

def current(cfg):
    bands = {b["band"]: b["min"] for b in cfg["risk"]["bands"]}; h = cfg["health"]
    return {"yellow_min": bands["yellow"], "red_min": bands["orange"], "exp_min": h["expansion"]["min_points"],
            "count_adoption": bool(h["yellow_also"]["open_high_adoption"]), "count_p1": bool(h["yellow_also"]["open_p1"])}

def latest(calls):
    by = {}
    for c in calls: by[c["account_id"]] = c
    return [c for c in by.values() if c.get("csm_status") != "withdrawn"]      # a withdrawn call is taken back: the account has no call

def agreement(calls, s):
    return [c for c in calls if H.decide(c["features"], s["yellow_min"], s["red_min"], s["exp_min"], s["count_adoption"], s["count_p1"]) == c["csm_status"]]

def propose(calls, cur):
    """(best setting, calls it matches, calls today's lines match). Ties go to the setting that changes the fewest lines, then the smallest moves."""
    base = agreement(calls, cur); best, best_key = cur, (len(base), 0, 0)
    keys = list(GRID)
    for vals in product(*[GRID[k] for k in keys]):
        s = dict(zip(keys, vals))
        if s["yellow_min"] >= s["red_min"]: continue
        changed = sum(1 for k in keys if s[k] != cur[k]); move = sum(abs(s[k] - cur[k]) for k in ("yellow_min", "red_min", "exp_min"))
        key = (len(agreement(calls, s)), -changed, -move)
        if key > best_key: best, best_key = s, key
    return best, agreement(calls, best), base

def settings_from(s, cfg):
    bands = [dict(b) for b in cfg["risk"]["bands"]]
    for b in bands:
        if b["band"] == "yellow": b["min"] = s["yellow_min"]
        if b["band"] == "orange": b["min"] = s["red_min"]
        if b["band"] == "red": b["min"] = max(b["min"], s["red_min"] + 25)
    return {"risk": {"bands": bands}, "health": {"yellow_also": {"open_high_adoption": s["count_adoption"], "open_p1": s["count_p1"]}, "expansion": {"min_points": s["exp_min"]}}}

def describe(cur, new):
    names = {"yellow_min": "yellow starts at a risk score of", "red_min": "red starts at a risk score of", "exp_min": "an expansion opportunity needs points of at least",
             "count_adoption": "a high-severity adoption signal alone makes yellow:", "count_p1": "an open P1 ticket alone makes yellow:"}
    return [f"{names[k]} {new[k]} (was {cur[k]})" for k in cur if new[k] != cur[k]]

def person_only(what):
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit(f"REFUSED: {what} is a person's decision. Run this yourself in a terminal (on a Mac, open the Terminal app; on Windows, open PowerShell; go to the pack's folder first); an agent or scheduled session cannot.")

def save(prof, entry):
    prof.setdefault("history", []).append({"at": datetime.now(timezone.utc).isoformat(), "by": getpass.getuser(), **entry})
    (ROOT / STATUS_PROFILE).write_text(json.dumps(prof, indent=1) + "\n", encoding="utf-8")

def main():
    cfg = company(); prof = load_json(STATUS_PROFILE) or {"_about": "Status words and lines for this CSM or organisation. Written by scripts/tune_status.py; overrides config/company.json for the keys in common.PROFILE_ALLOWED only.", "settings": {}}
    if "--show" in sys.argv:
        print(json.dumps({"labels": H.labels(cfg), "lines": current(cfg), "history": prof.get("history", [])[-5:]}, indent=1)); return
    if "--rename" in sys.argv:
        i = sys.argv.index("--rename"); state, term = (sys.argv[i + 1 : i + 3] + [None, None])[:2]
        if state not in H.ORDER or not term or len(term) > 40: sys.exit(f"usage: tune_status.py --rename <{'|'.join(H.ORDER)}> \"<term, at most 40 characters>\"")
        person_only("renaming a status")
        prof["settings"].setdefault("health", {}).setdefault("labels", {})[state] = term; save(prof, {"change": f"renamed {state} to {term!r}"})
        print(f"{state} is now shown as {term!r}. The rules are unchanged."); return
    calls = latest(status_feedback.read()); cur = current(cfg)
    print(f"{len(calls)} account(s) with a recorded CSM call (reviews/status_feedback.jsonl; the latest call per account counts)")
    if not calls: print("Nothing to tune yet. Record calls with: python3 scripts/status_feedback.py <account> <red|yellow|green|green_expansion|agree> [why] --confirm"); return
    best, hit, base = propose(calls, cur)
    print(f"today's lines agree with {len(base)} of {len(calls)}")
    for c in calls:
        if c not in base: print(f"  differs: {c['account_name']}: the lines say {H.decide(c['features'], **{k: cur[k] for k in cur})}, the CSM says {c['csm_status']}" + (f" ({c['why']})" if c.get("why") else ""))
    if len(calls) < MIN_CALLS: print(f"No proposal: fewer than {MIN_CALLS} calls. A threshold moved on a handful of accounts would only fit those accounts."); return
    if len(hit) - len(base) < MIN_GAIN: print(f"No proposal: no set of lines agrees with at least {MIN_GAIN} more calls than today's."); return
    print(f"PROPOSAL: these lines agree with {len(hit)} of {len(calls)}:")
    for d in describe(cur, best): print(f"  - {d}")
    still = [c for c in calls if c not in hit]
    for c in still: print(f"  no line explains: {c['account_name']} (CSM says {c['csm_status']}; score {c['features']['risk_score']}, expansion points {c['features']['expansion_points']}). Look at the trigger's points or the data, not the threshold.")
    lost = [c for c in base if c not in hit]
    for c in lost: print(f"  would now differ: {c['account_name']} (CSM says {c['csm_status']})")
    if "--apply" not in sys.argv: print("Nothing was changed. To adopt it, a person runs: python3 scripts/tune_status.py --apply   (then rerun compute_risk.py score and health_status.py)"); return
    person_only("changing the status lines")
    new = settings_from(best, cfg)
    for top, val in new.items():
        for k, v in val.items():
            node = prof["settings"].setdefault(top, {})
            node[k] = {**node.get(k, {}), **v} if isinstance(v, dict) else v
    save(prof, {"change": "; ".join(describe(cur, best)), "agreed_before": len(base), "agreed_after": len(hit), "calls": len(calls)})
    print(f"Applied to {STATUS_PROFILE}. Rerun: python3 scripts/compute_risk.py score ; python3 scripts/health_status.py")

if __name__ == "__main__":
    main()

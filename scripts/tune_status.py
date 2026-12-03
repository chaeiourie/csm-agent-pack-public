#!/usr/bin/env python3
"""Propose account-status lines that match what the CSM actually calls each account, and rename the states.

Usage: python3 scripts/tune_status.py                      how well today's lines agree with the CSM's recorded calls, a proposal, every account whose
                                                            status it would change, and a list code that names exactly that list
       python3 scripts/tune_status.py --apply --reason "<why>" --list <code> [--over-my-calls]
                                                            a person only, with a one-time code: write the proposal to config/status_profile.json, then rebuild
                                                            risk, status and the board. <code> is the list code the preview printed
       python3 scripts/tune_status.py --rename <state> "<term>"    a person only: call a state by your organisation's word
       python3 scripts/tune_status.py --show                 the profile in force
       python3 scripts/tune_status.py --help                 this text

The calls come from scripts/status_feedback.py (reviews/status_feedback.jsonl); the latest call per account counts.
The script tries a small set of lines (where yellow starts, where red starts, how many expansion points make an
opportunity, whether an open P1 or a high-severity adoption signal alone makes yellow) and proposes the set that agrees
with the most calls, changing as little as possible. It proposes nothing below a minimum number of calls, and it lists
the calls no line can explain: those point at a trigger's points or at missing data, not at a threshold.

Before anything is applied the script lists every account whose status would change and flags each one that contradicts a call the CSM
recorded (a CSM override included: scripts/status_override.py). The computed status DOES move for such an account; the CSM's call
stays shown beside it. --apply refuses when any listed account contradicts a recorded call unless --over-my-calls is also given.
--apply needs --reason, and --list <code> from the preview: it refuses when the list it recomputes is not the list the code names.
It records who applied it, why and which accounts moved, and rebuilds risk, status and the board; if a rebuild step fails it undoes the
change and exits non-zero ("NOT rebuilt"). No agent applies a proposal: --apply and --rename need the person's one-time code
(scripts/person_gate.py). The profile file holds only the status words and lines (common.PROFILE_ALLOWED); every change is kept in its history with who, when and why.
"""
import getpass, json, sys
from datetime import datetime, timezone
from itertools import product
from common import ROOT, company, load_json, STATUS_PROFILE
from common import plural as count_noun
import health_status as H, status_feedback, status_override
import subprocess
from common import today, run_stamp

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
    """The person's one-time code (scripts/person_gate.py; a terminal check proved nothing, a pseudo-terminal wrapper fakes one)."""
    import person_gate
    argv, code = person_gate.take_code(sys.argv[1:])
    person_gate.require("tune_status:" + " ".join(argv), what, "python3 scripts/tune_status.py " + " ".join(argv), code)

FLAGS = {"--code": 1, "--apply": 0, "--reason": 1, "--list": 1, "--over-my-calls": 0, "--show": 0, "--rename": 2, "--help": 0, "-h": 0}

def check_args(argv):
    """Usage and exit before anything is read or written when a flag is unknown or a flag's value is missing (or is itself a flag)."""
    i = 1
    while i < len(argv):
        a = argv[i]
        if a not in FLAGS: sys.exit(f"unknown argument {a!r}\n\n{__doc__}")
        vals = argv[i + 1 : i + 1 + FLAGS[a]]
        if a != "--rename" and (len(vals) < FLAGS[a] or any(v.startswith("--") for v in vals)): sys.exit(f"{a} needs a value\n\n{__doc__}")
        i += 1 + FLAGS[a]
    if "--help" in argv or "-h" in argv: print(__doc__); sys.exit(0)

def list_code(best, ms):
    """A short code for exactly this proposal and this list of moves: the approval covers what was shown."""
    import hashlib
    return hashlib.sha256(json.dumps([sorted(best.items()), [[m["account_id"], m["from"], m["to"]] for m in ms]], sort_keys=True).encode()).hexdigest()[:8]

def value(argv, flag):
    return argv[argv.index(flag) + 1].strip() if flag in argv else ""

def moves(best, cur, h):
    """Every account whose status the proposed lines would change: [{account_id, name, from, to, override, call}], by name.
    call: the CSM's latest recorded call when it differs from `to`; override: that call is an active override. The computed status moves either way."""
    pins = status_override.pinned(h); calls = {c["account_id"]: c for c in latest(status_feedback.read())}; out = []
    for aid, v in (h or {}).get("accounts", {}).items():
        new = H.decide(v["features"], best["yellow_min"], best["red_min"], best["exp_min"], best["count_adoption"], best["count_p1"])
        if new == v["status"]: continue
        c = calls.get(aid); contra = c["csm_status"] if c and c["csm_status"] != new else None
        out.append({"account_id": aid, "name": v["account_name"], "from": v["status"], "to": new, "override": aid in pins, "call": contra})
    return sorted(out, key=lambda m: m["name"])

def move_lines(ms, lab):
    w = lambda s: lab.get(s, s)
    out = [f"WOULD CHANGE {count_noun(len(ms), 'account')}:" if ms else "It would change the status of no account today."]
    for m in ms:
        tail = (f"  CONTRADICTS your {'override' if m['override'] else 'recorded call'}: you called it {w(m['call'])}. The computed status would move; your call stays shown beside it" if m["call"] else "")
        out.append(f"  - {m['name']}: {w(m['from'])} -> {w(m['to'])}{tail}")
    return out

def rebuild():
    """Risk, status and the board, in the daily order, so nothing shows the old lines. Returns (lines to print, all steps ok)."""
    out = []; ok = True
    for s in (["compute_risk.py", "score"], ["health_status.py"], ["build_board.py"]):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / s[0]), *s[1:]], cwd=ROOT, capture_output=True, text=True)
        out.append(f"  {' '.join(s)}: " + ("ok" if r.returncode == 0 else "FAILED " + (r.stdout + r.stderr).strip()[-200:])); ok = ok and r.returncode == 0
        if not ok: break
    return out, ok

def save(prof, entry):
    prof.setdefault("history", []).append({**run_stamp(), "by": getpass.getuser(), **entry})
    (ROOT / STATUS_PROFILE).write_text(json.dumps(prof, indent=1) + "\n", encoding="utf-8")

def main():
    check_args(sys.argv)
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
    print(f"{count_noun(len(calls), 'account')} with a recorded CSM call (reviews/status_feedback.jsonl; the latest call per account counts)")
    if not calls: print("Nothing to tune yet. Record calls with: python3 scripts/status_feedback.py <account> <red|yellow|green|green_expansion|agree> [why] --confirm"); return
    best, hit, base = propose(calls, cur)
    print(f"today's lines agree with {len(base)} of {len(calls)}")
    for c in calls:
        if c not in base: print(f"  differs: {c['account_name']}: the lines say {H.decide(c['features'], **{k: cur[k] for k in cur})}, the CSM says {c['csm_status']}" + (f" ({c['why']})" if c.get("why") else ""))
    if len(calls) < MIN_CALLS: print(f"No proposal: fewer than {MIN_CALLS} calls. A threshold moved on a handful of accounts would only fit those accounts."); return
    if len(hit) - len(base) < MIN_GAIN: print(f"No proposal: no set of lines agrees with at least {MIN_GAIN} more calls than today's."); return
    h = load_json(f"state/health/{today().isoformat()}.json"); ms = moves(best, cur, h) if h else []
    print(f"PROPOSAL: these lines agree with {len(hit)} of {len(calls)}:")
    for d in describe(cur, best): print(f"  - {d}")
    still = [c for c in calls if c not in hit]
    for c in still: print(f"  no line explains: {c['account_name']} (CSM says {c['csm_status']}; score {c['features']['risk_score']}, expansion points {c['features']['expansion_points']}). Look at the trigger's points or the data, not the threshold.")
    lost = [c for c in base if c not in hit]
    for c in lost: print(f"  would now differ: {c['account_name']} (CSM says {c['csm_status']})")
    print("Accounts affected, today's status:" if h else "not available: no status file for today, so the accounts that would change cannot be listed (run health_status.py)")
    code = list_code(best, ms)
    if h:
        for l in move_lines(ms, H.labels(cfg)): print(l)
        clash = [m for m in ms if m["call"]]
        print(f"List code: {code}" + (f"   ({len(clash)} of these contradict a call you recorded: --apply refuses unless you also give --over-my-calls)" if clash else ""))
    if "--apply" not in sys.argv: print(f"Nothing was changed. To adopt it, a person runs in a terminal: python3 scripts/tune_status.py --apply --reason \"<why>\" --list {code}" + (" --over-my-calls" if h and clash else "") + "   (it rebuilds risk, status and the board itself)"); return
    if not h: sys.exit("REFUSED: today's status file is missing, so the accounts that would change cannot be shown. Run python3 scripts/health_status.py first.")
    reason = value(sys.argv, "--reason")
    if not reason: sys.exit("REFUSED: --apply needs --reason \"<why the CSM wants this>\"; it is kept in the history with who applied it.")
    person_only("changing the status lines")
    if value(sys.argv, "--list") != code: sys.exit(f"REFUSED: --apply needs --list {code}, the code of the list shown above, so the approval covers exactly that list (today's list is not the one you approved, or no code was given).")
    if any(m["call"] for m in ms) and "--over-my-calls" not in sys.argv: sys.exit("REFUSED: the list above moves accounts against a call you recorded. Add --over-my-calls only if you mean that; the computed status moves and your call stays shown beside it.")
    new = settings_from(best, cfg); old_text = (ROOT / STATUS_PROFILE).read_text(encoding="utf-8") if (ROOT / STATUS_PROFILE).is_file() else None
    for top, val in new.items():
        for k, v in val.items():
            node = prof["settings"].setdefault(top, {})
            node[k] = {**node.get(k, {}), **v} if isinstance(v, dict) else v
    save(prof, {"change": "; ".join(describe(cur, best)), "agreed_before": len(base), "agreed_after": len(hit), "calls": len(calls), "reason": reason, "via": "terminal", "date": today().isoformat(), "list_code": code, "over_my_calls": "--over-my-calls" in sys.argv,
                "moved": [{k: m[k] for k in ("account_id", "name", "from", "to", "override", "call")} for m in ms]})
    lines, ok = rebuild()
    if not ok:
        p = ROOT / STATUS_PROFILE
        if old_text is None: p.unlink()
        else: p.write_text(old_text, encoding="utf-8")
        sys.exit("NOT rebuilt: a step failed, so the change was undone and the status lines are as before.\n" + "\n".join(lines))
    print(f"Applied to {STATUS_PROFILE} (reason: {reason}). Rebuilt:"); [print(l) for l in lines]

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Run profiles (lite, standard, full) and the spending cap. No model.

Usage: python3 scripts/run_profile.py show               the profile in force, and the values it sets
       python3 scripts/run_profile.py compare            the three profiles side by side: what each runs, what it skips, the trade-off
       python3 scripts/run_profile.py set <lite|standard|full>   choose one (config/run_profile.local.json, git-ignored)
       python3 scripts/run_profile.py clear              forget the choice: the default applies (standard; lite above 100 accounts)
       python3 scripts/run_profile.py confirm [ask|bill-at-end]   no argument: show it. ask = the cost question before every scan (default);
                                                          bill-at-end = run without pausing, the bill comes when the run finishes (needs a cap)
       python3 scripts/run_profile.py cap [--tokens N] [--calls N] [--usd N] | cap --clear   a spending cap for a run (see scan_plan.py)

A profile sets only the keys listed in config/run_profiles.json, over config/company.json, for every script that reads the config
(scripts/common.py company()). It never touches a guard file and never sends anything. Choosing a profile changes how many agent
calls a scan makes; the unattended-run cap is separate and is enforced by scripts/run_cost.py check (tokens, calls) and, for
`claude -p`, by the --max-budget-usd flag that scan_plan.py --command prints.
Preview before choosing: python3 scripts/scan_plan.py --all
"""
import json, sys
from common import ROOT, load_json, run_choice, RUN_CHOICE, RUN_PROFILES, flag, default_run_profile

def profiles(): return load_json(RUN_PROFILES) or {}

def dig(cfg, dotted):
    for part in dotted.split("."):
        if not isinstance(cfg, dict) or part not in cfg: return "not set"
        cfg = cfg[part]
    return cfg

def read_choice():
    try: d = load_json(RUN_CHOICE)
    except (OSError, ValueError): d = None
    return d if isinstance(d, dict) else {}

def write_choice(d):
    d = {"_about": "Your own run profile and spending cap (scripts/run_profile.py). Git ignores this file; it is never committed. Delete it to go back to the shipped defaults.", **{k: v for k, v in d.items() if k != "_about"}}
    p = ROOT / RUN_CHOICE; p.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")

def base_config(): return load_json("config/company.json") or {}

def show():
    P = profiles(); ch = run_choice(); name = ch["run_profile"]; base = base_config()
    if name and name not in P.get("profiles", {}): print(f"STOP: the chosen profile {name!r} is not one of {', '.join(P['order'])}. Run: python3 scripts/run_profile.py set <name>"); return 1
    eff = name or default_run_profile()
    print(f"Run profile: {name} (chosen)" if name else f"Run profile: none chosen yet. Until you choose, the {eff} profile applies" + (" (lite, because the book is over 100 accounts)." if eff == "lite" and P["default_when_unset"] != "lite" else "."))
    pr = P["profiles"][eff]; print(f"  {pr['title']}: {pr['summary']}")
    for k, v in pr["settings"].items(): print(f"  {k} = {v}" + ("" if dig(base, k) in (v, "not set") else f"   (config/company.json has {dig(base, k)}; the profile wins)"))
    cap = ch["cap"]
    print("Spending cap: " + (", ".join(f"{k} {v}" for k, v in cap.items()) if cap else "none set. Set one before an unattended run: python3 scripts/run_profile.py cap --tokens N --calls N --usd N"))
    print("Before a scan: " + confirm_text(ch))
    return 0

def confirm_text(ch):
    if ch["confirm"] == "bill-at-end" and ch["cap"]: return "run without asking, bill at the end (confirm bill-at-end). To be asked again: python3 scripts/run_profile.py confirm ask"
    if ch["confirm"] == "bill-at-end": return "ask (you chose bill-at-end, but no spending cap is set, so the question stays until you set one: python3 scripts/run_profile.py cap)"
    return "ask the cost question first (confirm ask). To run without pausing and get the bill at the end: python3 scripts/run_profile.py confirm bill-at-end (needs a spending cap)"

def confirm(args):
    ch = run_choice()
    if not args: print("Before a scan: " + confirm_text(ch)); return 0
    if args[0] not in ("ask", "bill-at-end") or len(args) > 1: sys.exit("STOP: choose ask or bill-at-end (python3 scripts/run_profile.py confirm [ask|bill-at-end]).")
    if args[0] == "bill-at-end" and not ch["cap"]:
        print("Not changed: bill-at-end needs a spending cap first, so a run can never cost more than you chose. Set one in /profile (python3 scripts/run_profile.py cap --tokens N --calls N --usd N; the numbers are yours), then say it again. Until then each scan asks first."); return 2
    d = read_choice(); d["confirm"] = args[0]; write_choice(d)
    print("Before a scan: " + ("run without asking; the bill comes when the run finishes. " if args[0] == "bill-at-end" else "ask the cost question first. ") + "Saved in config/run_profile.local.json. Nothing was sent or written to any other system.")
    return 0

def compare():
    P = profiles(); out = []
    for n in P["order"]:
        p = P["profiles"][n]
        out += [f"== {p['title']} ({n}){'  <- applies until you choose' if n == default_run_profile() else ''}", f"  {p['summary']}", f"  Best for: {p['best_for']}",
                "  Runs: " + "; ".join(p["keeps"]), "  Skips: " + "; ".join(p["skips"]), f"  Trade-off: {p['trade_off']}",
                "  Sets: " + ", ".join(f"{k}={v}" for k, v in p["settings"].items()), ""]
    print("\n".join(out) + "How many agent calls each makes on your accounts: python3 scripts/scan_plan.py --all (an estimate until a real run is recorded).")

def set_profile(name):
    P = profiles()
    if name not in P.get("profiles", {}): sys.exit(f"STOP: choose one of {', '.join(P['order'])}.")
    base = base_config(); old = run_choice()["run_profile"]; d = read_choice(); d["run_profile"] = name; write_choice(d)
    print(f"Run profile set to {name}" + (f" (was {old})" if old else "") + ". It applies to every scan from now on; nothing was sent or written to any other system.")
    for k, v in P["profiles"][name]["settings"].items(): print(f"  {k}: {dig(base, k)} -> {v}")

def cap(args):
    d = read_choice()
    if "--clear" in args:
        from common import team_cap
        d.pop("cap", None); was = d.get("confirm") == "bill-at-end"
        if was and not team_cap(): d["confirm"] = "ask"
        write_choice(d); print("Your own spending cap cleared." + (" The team's cap in config/team_cap.json still applies." if team_cap() else "") + (" Without a cap, each scan asks first again (confirm ask)." if was and not team_cap() else "")); return
    new = {}
    for flagname, key, typ in (("--tokens", "max_tokens", int), ("--calls", "max_agent_calls", int), ("--usd", "max_usd", float)):
        v = flag(args, flagname)
        if v is None: continue
        try: new[key] = typ(v)
        except ValueError: sys.exit(f"STOP: {flagname} needs a number.")
        if new[key] <= 0: sys.exit(f"STOP: {flagname} must be more than zero.")
    if not new: sys.exit("usage: run_profile.py cap [--tokens N] [--calls N] [--usd N] | cap --clear")
    d["cap"] = {**(d.get("cap") or {}), **new}; write_choice(d)
    print("Spending cap: " + ", ".join(f"{k} {v}" for k, v in d["cap"].items()))
    from common import team_cap
    tc = team_cap(); above = [f"{k} {v} (team cap {tc[k]})" for k, v in d["cap"].items() if k in tc and v > tc[k]]
    if above: print("Your team's cap is lower and wins for: " + ", ".join(above) + ". Your own cap can only lower the team's, never raise it; ask your admin to change config/team_cap.json.")
    print("Tokens and calls are checked after every agent call (scripts/run_cost.py check). The dollar figure is used only in the `claude -p` command (python3 scripts/scan_plan.py --command): this repository does not turn tokens into money.")

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["show"]: sys.exit(show())
    elif a[:1] == ["compare"]: compare()
    elif a[:1] == ["set"] and len(a) == 2: set_profile(a[1])
    elif a[:1] == ["clear"]:
        d = read_choice(); d.pop("run_profile", None); write_choice(d); print("Run profile cleared: the default applies (standard, or lite above 100 accounts).")
    elif a[:1] == ["cap"]: cap(a[1:])
    elif a[:1] == ["confirm"]: sys.exit(confirm(a[1:]))
    else: sys.exit(__doc__)

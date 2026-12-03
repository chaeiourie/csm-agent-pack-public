#!/usr/bin/env python3
"""What a daily scan would ask of the agents on YOUR accounts, before the first run. No model, nothing written.

Usage: python3 scripts/scan_plan.py [--profile lite|standard|full] [--all] [--brief] [--command]

For one profile (the one in force, or --profile) it prints, per agent, the calls that always happen and the most that can happen, from
the number of accounts in data/accounts, the white-glove count and the config caps (watch, llm_read, account_review, ranking.daily_digest),
and the tokens those calls would use. --all prints the three profiles side by side. --command prints the `claude -p` line for an unattended
run with your cap. Run python3 scripts/ingest.py first so there are accounts to count; with none it says so and stops.

Tokens: if state/run_costs.jsonl holds a recorded call of an agent, that agent's recorded average is used and marked "measured". Otherwise
the only figure the pack has is one rehearsal's range from the harness, about 20 thousand to 62 thousand tokens a call, and every
figure from it is marked "estimate". Minutes are shown only from recorded calls. Tokens are not money; this repository holds no prices.
"""
import json, math, os, sys
from common import ROOT, company, accounts, read_jsonl, run_choice, apply_run_profile, flag, load_json, today
import run_profile

PRIOR = (20000, 62000)      # tokens per agent call: one rehearsal, from the harness (an estimate, not a measurement)
PRIOR_NOTE = "estimate: one rehearsal's range of about 20 to 62 thousand tokens per call"

def measured():
    rows = read_jsonl("state/run_costs.jsonl"); by = {}
    for r in rows:
        a = by.setdefault(r["agent"], {"calls": 0, "tokens": 0, "seconds": 0.0}); a["calls"] += 1; a["tokens"] += r["tokens"]; a["seconds"] += r["seconds"]
    return {k: {"calls": v["calls"], "tokens": v["tokens"] / v["calls"], "seconds": v["seconds"] / v["calls"]} for k, v in by.items()}

def lines_for(cfg, accts):
    """[(agent, floor calls, most calls, note)] for one scan, from counts and caps only."""
    n = len(accts); wg = sum(1 for a in accts.values() if a.get("segment") == "white_glove")
    b = 1 if n <= 40 else math.ceil(n / 10)          # the daily scan gives each analyst batches of 10 above 40 accounts
    dg = int((cfg.get("ranking") or {}).get("daily_digest") or 7)
    lr = {**{"enabled": True, "max_records_per_run": 40}, **(cfg.get("llm_read") or {})}
    ar = {**{"enabled": True, "max_accounts": 25}, **(cfg.get("account_review") or {})}
    watch = bool((cfg.get("watch") or {}).get("enabled"))
    L = []
    if watch: L.append(("change-watcher", 1, 1, "on: unchanged accounts are carried forward"))
    L += [("signal-triage", 0, b, "only candidates a rule left small"), ("adoption-monitor", b, b, f"{b} call(s) for {n} accounts")]
    if lr["enabled"]: L.append(("transcript-reader", 0, math.ceil(min(n, lr["max_records_per_run"]) / 10), f"up to {lr['max_records_per_run']} new records; none when nothing is new"))
    L += [("risk-sentinel", b + 1, b + 1, "the risk review, plus the quiet-risk review"), ("expansion-scout", b, b, "")]
    if ar["enabled"]: L.append(("account-reviewer", min(wg, ar["max_accounts"]), min(n, ar["max_accounts"]), f"one per account; white glove always, scale only when red or yellow (max {ar['max_accounts']})"))
    L += [("briefing-writer", 1, 1, ""), ("engagement-drafter", 0, 2 * dg, f"one per open action in the digest (up to {dg}); a failed check sends it back once"),
          ("evidence-verifier", 0, 2 * dg, "one per draft, again after a fix"), ("send-gatekeeper", 0, 1, "only when a send request exists; nothing sends by default"), ("systems-scribe", 1, 1, "")]
    return L, {"accounts": n, "white_glove": wg, "digest": dg}

def plan(name, accts, cfg=None, use_measured=True):
    """The plan for one profile. cfg: a config to read instead of this copy's (the showcase builds the plan for a sample company from its own config);
    the named profile's settings are applied over it. use_measured False ignores state/run_costs.jsonl, so a published figure never depends on one machine's runs."""
    if cfg is None:
        prev = os.environ.get("CSM_RUN_PROFILE"); os.environ["CSM_RUN_PROFILE"] = name
        try: cfg = company()
        finally:
            if prev is None: os.environ.pop("CSM_RUN_PROFILE", None)
            else: os.environ["CSM_RUN_PROFILE"] = prev
    else: apply_run_profile(cfg, name)
    L, facts = lines_for(cfg, accts); m = measured() if use_measured else {}; rows = []
    for agent, lo, hi, note in L:
        if agent in m: tlo = thi = m[agent]["tokens"]; src = f"measured, {m[agent]['calls']} recorded call(s)"
        else: tlo, thi = PRIOR; src = "estimate"
        rows.append({"agent": agent, "floor": lo, "most": hi, "tokens_floor": round(lo * tlo), "tokens_most": round(hi * thi), "note": note, "source": src})
    tot = {"floor": sum(r["floor"] for r in rows), "most": sum(r["most"] for r in rows), "tokens_floor": sum(r["tokens_floor"] for r in rows), "tokens_most": sum(r["tokens_most"] for r in rows),
           "all_measured": all(r["source"].startswith("measured") for r in rows)}
    return {"profile": name, "facts": facts, "rows": rows, "total": tot}

def fmt(p):
    f = p["facts"]; out = [f"Profile {p['profile']}: {f['accounts']} accounts ({f['white_glove']} white glove), up to {f['digest']} actions a day get a draft."]
    out.append(f"{'agent':20}{'calls':>9}   {'tokens':>19}   why")
    for r in p["rows"]:
        calls = f"{r['floor']}" if r["floor"] == r["most"] else f"{r['floor']} to {r['most']}"
        tok = f"{r['tokens_floor']:,} to {r['tokens_most']:,}" if r["tokens_floor"] != r["tokens_most"] else f"{r['tokens_most']:,}"
        out.append(f"{r['agent']:20}{calls:>9}   {tok:>19}   {r['note']} [{r['source']}]")
    t = p["total"]
    out.append(f"{'Total':20}{str(t['floor']) + ' to ' + str(t['most']):>9}   {t['tokens_floor']:,} to {t['tokens_most']:,}   ({'measured' if t['all_measured'] else PRIOR_NOTE}; the top is a ceiling, not a forecast)")
    return "\n".join(out)

def cap_note(p, cap):
    msgs = []
    if cap.get("max_agent_calls") and p["total"]["most"] > cap["max_agent_calls"]: msgs.append(f"the most this plan can ask for ({p['total']['most']} calls) is over your cap of {cap['max_agent_calls']} calls: a busy day would stop early")
    if cap.get("max_tokens") and p["total"]["tokens_most"] > cap["max_tokens"]: msgs.append(f"the ceiling ({p['total']['tokens_most']:,} tokens, estimate) is over your cap of {cap['max_tokens']:,}: a busy day would stop early")
    return msgs

def main():
    a = sys.argv[1:]; accts = accounts()
    if not accts: sys.exit("STOP: no accounts to count yet. Run python3 scripts/ingest.py (or /start) first; the plan counts your accounts.")
    P = run_profile.profiles(); order = P["order"]; ch = run_choice(); cur = ch["run_profile"] or P["default_when_unset"]; cap = ch["cap"]
    if "--command" in a:
        usd = cap.get("max_usd")
        print("An unattended run (your own scheduler, your own Claude account):")
        print(f'  claude -p "/scan daily"' + (f" --max-budget-usd {usd}" if usd else " --max-budget-usd <your cap in dollars>"))
        print("The dollar cap is Claude Code's own and stops the run when your account's spend reaches it; set yours with: python3 scripts/run_profile.py cap --usd N."
              + ("" if usd else " None is set yet."))
        print("Nothing sends on its own: an unattended run files drafts and a digest only. Permissions for unattended tools are yours to set; the pack's guards stay on."); return
    pick = [flag(a, "--profile")] if flag(a, "--profile") else (order if "--all" in a else [cur])
    for n in pick:
        if n not in P["profiles"]: sys.exit(f"STOP: choose one of {', '.join(order)}.")
    plans = [plan(n, accts) for n in pick]
    if "--brief" in a:      # one line for the digest and the daily scan
        for p in plans:
            t = p["total"]; print(f"Plan, profile {p['profile']}: {t['floor']} to {t['most']} agent calls on {p['facts']['accounts']} accounts, about {t['tokens_floor']:,} to {t['tokens_most']:,} tokens ({'measured' if t['all_measured'] else 'estimate'}; a ceiling, not a forecast)." + "".join(" Note: " + m + "." for m in cap_note(p, cap)))
        return
    for p in plans:
        print(fmt(p))
        for m in cap_note(p, cap): print(f"  Note: {m}")
        print()
    if len(plans) > 1:
        under = [p["profile"] for p in plans if not cap_note(p, cap)]
        print("Starting point: " + (f"{'standard' if 'standard' in under else under[0]} fits your cap." if cap and under else "standard, then read python3 scripts/run_cost.py summary after the first real run and move up or down." if not cap else "none of the three fits your cap; raise it or start with lite and run fewer actions."))
    print(f"In force: {ch['run_profile'] or 'none chosen (the shipped defaults, the full profile)'}. Choose: python3 scripts/run_profile.py set <lite|standard|full>. Nothing was run, sent or written.")

if __name__ == "__main__":
    import linewrap; linewrap.printed(main)      # the assistant pastes this output into its reply: lines stay under about 110 characters

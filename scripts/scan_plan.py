#!/usr/bin/env python3
"""What a daily scan would ask of the agents on YOUR accounts, before the first run. No model, nothing written.

Usage: python3 scripts/scan_plan.py [--profile lite|standard|full] [--all] [--brief] [--command]
       python3 scripts/scan_plan.py --accounts N [--white-glove M] [--all]   no ingest needed: the plan for a book of N accounts
       python3 scripts/scan_plan.py --gate [--unattended]   the question before any scan: "Run it? (about N agent calls, about $X, about M minutes)";
                                                            refuses (exit 2) when scans are paused, the kill switch is on, or an unattended run has no cap

For one profile (the one in force, or --profile) it prints, per agent, the calls that always happen and the most that can happen, from
the number of accounts in data/accounts, the white-glove count and the config caps (watch, llm_read, account_review, ranking.daily_digest),
and the tokens those calls would use. --all prints the three profiles side by side. --command prints the `claude -p` line for an unattended
run with your cap. Run python3 scripts/ingest.py first so there are accounts to count; with none it says so and stops.

Tokens: if state/run_costs.jsonl holds a recorded call of an agent, that agent's recorded average is used and marked "measured". Otherwise
the only figure the pack has is one rehearsal's range from the harness, about 20 thousand to 62 thousand tokens a call, and every
figure from it is marked "estimate". Minutes are shown only from recorded calls. Dollars: config/run_prices.json holds an ASSUMED price range with the date it was taken; every dollar figure is marked estimated and the CSM's plan may differ.
"""
import json, math, os, sys
from common import default_run_profile, ROOT, company, accounts, read_jsonl, run_choice, apply_run_profile, flag, load_json, today
from common import plural as count_noun
import run_profile

PRIOR = (20000, 62000)      # tokens per agent call: one rehearsal, from the harness (an estimate, not a measurement)
PRIOR_NOTE = "estimate: one rehearsal's range of about 20 to 62 thousand tokens per call"

def measured():
    rows = read_jsonl("state/run_costs.jsonl"); by = {}
    for r in rows:
        if r.get("unmeasured") or r.get("zero_tokens"): continue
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
    L += [("signal-triage", 0, b, "only candidates a rule left small"), ("adoption-monitor", b, b, f"{count_noun(b, 'call')} for {n} accounts")]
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
        if agent in m: tlo = thi = m[agent]["tokens"]; src = f"measured, {count_noun(m[agent]['calls'], 'recorded call')}"
        else: tlo, thi = PRIOR; src = "estimate"
        rows.append({"agent": agent, "floor": lo, "most": hi, "tokens_floor": round(lo * tlo), "tokens_most": round(hi * thi), "note": note, "source": src})
    tot = {"floor": sum(r["floor"] for r in rows), "most": sum(r["most"] for r in rows), "tokens_floor": sum(r["tokens_floor"] for r in rows), "tokens_most": sum(r["tokens_most"] for r in rows),
           "all_measured": all(r["source"].startswith("measured") for r in rows)}
    return {"profile": name, "facts": facts, "rows": rows, "total": tot}

def prices(): return load_json("config/run_prices.json") or {}

def money(tokens_lo, tokens_hi):
    """(low usd, high usd) from the assumed price table, or None when there is none."""
    pr = (prices().get("usd_per_million_tokens") or {})
    if not pr: return None
    return tokens_lo * pr["low"] / 1e6, tokens_hi * pr["high"] / 1e6

def usd_text(r):
    if r is None: return "dollars not available (no price table)"
    lo, hi = r; f = lambda v: f"${v:,.2f}" if v < 10 else f"${v:,.0f}"
    return f"about {f(lo)} to {f(hi)}"

def minutes(floor, most):
    m = prices().get("minutes_per_agent_call") or {}
    if not m: return None
    return floor * m["low"], most * m["high"]

def minutes_text(r):
    if r is None: return "minutes not available"
    return f"about {max(1, round(r[0]))} to {max(1, round(r[1]))} minutes"

def price_note():
    pr = prices()
    if not pr: return "No price table: dollars not available."
    return (f"Dollars are {pr.get('status', 'assumed')} (prices taken {pr.get('taken_on', 'date not available')}, config/run_prices.json) and your own plan may differ; "
            "agent calls and tokens are the firmer figures.")

def weekly(p):
    """(calls floor, calls most, tokens floor, tokens most): five daily scans plus the Monday plan counted as one more, so an upper bound."""
    n = (prices().get("scans_per_week") or {"daily": 5, "weekly_plan": 1}); k = n["daily"] + n["weekly_plan"]; t = p["total"]
    return t["floor"] * k, t["most"] * k, t["tokens_floor"] * k, t["tokens_most"] * k

def cost_lines(p):
    t = p["total"]; r = money(t["tokens_floor"], t["tokens_most"]); w = weekly(p); wr = money(w[2], w[3])
    return [f"Cost of one scan ({p['profile']}): {t['floor']} to {t['most']} agent calls, {usd_text(r)} (estimated), {minutes_text(minutes(t['floor'], t['most']))}.",
            f"Cost of a week (5 daily scans and the Monday plan): {w[0]} to {w[1]} agent calls, {usd_text(wr)} (estimated), {minutes_text(minutes(w[0], w[1]))}.",
            price_note()]

def gate_question(p):
    t = p["total"]
    return f"Run it? (about {t['floor']} to {t['most']} agent calls, {usd_text(money(t['tokens_floor'], t['tokens_most']))} estimated, {minutes_text(minutes(t['floor'], t['most']))})"

def bill_at_end_line(cap):
    return (f"Running now without asking (you chose: bill at the end; cap {', '.join(f'{k} {v}' for k, v in cap.items())}). "
            "The bill comes when the run finishes. To be asked again: /profile confirm ask.")

def fmt(p):
    f = p["facts"]; out = [f"Profile {p['profile']}: {f['accounts']} accounts ({f['white_glove']} white glove), up to {f['digest']} actions a day get a draft."]
    out.append(f"{'agent':20}{'calls':>9}   {'tokens':>19}   why")
    for r in p["rows"]:
        calls = f"{r['floor']}" if r["floor"] == r["most"] else f"{r['floor']} to {r['most']}"
        tok = f"{r['tokens_floor']:,} to {r['tokens_most']:,}" if r["tokens_floor"] != r["tokens_most"] else f"{r['tokens_most']:,}"
        out.append(f"{r['agent']:20}{calls:>9}   {tok:>19}   {r['note']} [{r['source']}]")
    t = p["total"]
    out.append(f"{'Total':20}{str(t['floor']) + ' to ' + str(t['most']):>9}   {t['tokens_floor']:,} to {t['tokens_most']:,}   ({'measured' if t['all_measured'] else PRIOR_NOTE}; the top is a ceiling, not a forecast)")
    if p["profile"] == "lite":      # WI-11: say plainly what the cheapest profile does not catch
        out.append("Trade-off: " + run_profile.profiles()["profiles"]["lite"]["trade_off"])
    return "\n".join(out)

def cap_note(p, cap):
    msgs = []
    if cap.get("max_agent_calls") and p["total"]["most"] > cap["max_agent_calls"]: msgs.append(f"the most this plan can ask for ({p['total']['most']} calls) is over your cap of {cap['max_agent_calls']} calls: a busy day would stop early")
    if cap.get("max_tokens") and p["total"]["tokens_most"] > cap["max_tokens"]: msgs.append(f"the ceiling ({p['total']['tokens_most']:,} tokens, estimate) is over your cap of {cap['max_tokens']:,}: a busy day would stop early")
    return msgs

def synthetic(n, wg):
    wg = min(wg, n); return {f"a{i}": {"segment": "white_glove" if i < wg else "scale"} for i in range(n)}

def gate(a, accts, cur, cap, confirm="ask"):
    """The question before a scan. Exit 2 with STOP when a scan may not start; else the plan, the cost lines and the question to put to the CSM."""
    import pause
    unattended = "--unattended" in a or os.environ.get("CSM_UNATTENDED") == "1" or os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "sdk-cli"      # sdk-cli is headless `claude -p`: nobody is there to answer
    k, l = pause.kill_line(), pause.line()
    if k or l: print("STOP: " + " ".join(x for x in (k, l) if x) + " No scan was started."); sys.exit(2)
    if unattended and not cap:
        print("STOP: this is an unattended run and no spending cap is set, so it will not start. A person sets one: /profile (tokens, calls or dollars). Nothing was run."); sys.exit(2)
    if not accts:
        print("No estimate yet: no account list has been read, so the accounts cannot be counted. Ask the CSM how many accounts they have and run scan_plan.py --accounts N --white-glove M, or say the estimate is not available.")
        print("Run it? (cost not available until the accounts are read)"); return
    p = plan(cur, accts); print(f"Profile {cur}: {p['facts']['accounts']} accounts ({p['facts']['white_glove']} white glove).")
    print("\n".join(cost_lines(p)))
    for m in cap_note(p, cap): print(f"Note: {m}.")
    if unattended: print(f"Unattended run: a cap is set ({', '.join(f'{k} {v}' for k, v in cap.items())}); go on without asking.")
    elif confirm == "bill-at-end" and cap: print(bill_at_end_line(cap) + " Go on without waiting; start the run now.")
    else:
        if confirm == "bill-at-end": print("You chose bill at the end, but no spending cap is set, so this scan asks first. Set a cap in /profile.")
        print(gate_question(p) + "  Say yes, no, or 'yes, and don't ask again' to run without pausing from now on and get the bill at the end. Wait for the answer; start nothing before it.")

def main():
    a = sys.argv[1:]; accts = accounts()
    if flag(a, "--accounts"):
        try: n = int(flag(a, "--accounts")); wg = int(flag(a, "--white-glove") or 0)
        except ValueError: sys.exit("STOP: --accounts and --white-glove need whole numbers.")
        if n < 1 or wg < 0: sys.exit("STOP: --accounts must be at least 1 and --white-glove cannot be negative.")
        accts = synthetic(n, wg)
    if "--gate" in a:
        ch = run_choice(); gate(a, accts, ch["run_profile"] or default_run_profile(len(accts)), ch["cap"], ch["confirm"]); return
    if not accts: sys.exit("STOP: no accounts to count yet. Run python3 scripts/ingest.py (or /start) first; the plan counts your accounts.")
    P = run_profile.profiles(); order = P["order"]; ch = run_choice(); cur = ch["run_profile"] or default_run_profile(len(accts)); cap = ch["cap"]
    if "--command" in a:
        usd = cap.get("max_usd")
        print("An unattended run (your own scheduler, your own Claude account):")
        print(f'  CSM_UNATTENDED=1 claude -p "/scan daily"' + (f" --max-budget-usd {usd}" if usd else " --max-budget-usd <your cap in dollars>"))
        print("The dollar cap is Claude Code's own and stops the run when your account's spend reaches it; set yours with: python3 scripts/run_profile.py cap --usd N."
              + ("" if usd else " None is set yet."))
        print("CSM_UNATTENDED=1 tells the pack no person is there: it then refuses to start without a spending cap and does not ask for a yes. Nothing sends on its own: an unattended run files drafts and a digest only. Permissions for unattended tools are yours to set; the pack's guards stay on."); return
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
        print("  " + "\n  ".join(cost_lines(p)))
        print()
    if len(plans) > 1:
        under = [p["profile"] for p in plans if not cap_note(p, cap)]
        print("Starting point: " + (f"{'standard' if 'standard' in under else under[0]} fits your cap." if cap and under else "standard, then read python3 scripts/run_cost.py summary after the first real run and move up or down." if not cap else "none of the three fits your cap; raise it or start with lite and run fewer actions."))
    print(f"In force: {ch['run_profile'] or 'none chosen yet (the default applies)'}. Choose: python3 scripts/run_profile.py set <lite|standard|full>. Nothing was run, sent or written.")

if __name__ == "__main__":
    import linewrap; linewrap.printed(main)      # the assistant pastes this output into its reply: lines stay under about 110 characters

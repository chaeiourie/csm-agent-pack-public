#!/usr/bin/env python3
"""What a run used, from the figures each agent call reports. Tokens and minutes only; no money.

Usage: python3 scripts/run_cost.py check [--day <date>]     against the spending cap (config/run_profile.local.json, set with scripts/run_profile.py cap): exit 2 and STOP when reached
       python3 scripts/run_cost.py record --agent <name> --model <m> --tokens <n> --seconds <s> [--accounts <k>] [--day <date>]
       python3 scripts/run_cost.py summary [--day <date>] [--run daily|weekly]   one run's calls (rows recorded before runs were tagged count as daily)
       python3 scripts/run_cost.py bill [--run daily|weekly] [--day <date>]   the bill at the end of a run: calls, tokens, minutes, estimated dollars, next to the preview, and the cap
       python3 scripts/run_cost.py from-transcript <subagent transcript .jsonl> --agent <name> [--agent-id <id>] [--day <date>]

record appends one line to state/run_costs.jsonl; the orchestrator calls it after each agent with what the call reported.
summary prints calls, tokens and minutes per agent and in total, as the calls reported them.
"""
import json, sys
from common import ROOT, today, read_jsonl, flag
from common import plural as count_noun

LOG = "state/run_costs.jsonl"

def run_tag(day=None, given=None):
    """Which run a call belongs to, said explicitly: --run, else CSM_RUN in the environment, else None (an untagged row counts as the daily's).
    Never inferred from which tracker file is newest. The daily scan and the weekly plan can share a date; the tag keeps their costs apart (WI-57)."""
    import os
    v = (given or os.environ.get("CSM_RUN") or "").strip().lower()
    return v if v in ("daily", "weekly") else None

def record(args):
    if "--unmeasured" in args:      # an honest "this call's cost was not measured" (hooks off, no figure reported): never recorded as 0 tokens
        why = flag(args, "--reason")
        if not why or not why.strip(): raise SystemExit("STOP: --unmeasured needs --reason \"<why no figure exists>\".")
        row = {"date": flag(args, "--day") or today().isoformat(), "agent": flag(args, "--agent") or "run", "model": flag(args, "--model") or "unknown", "tokens": 0, "seconds": 0.0, "unmeasured": True, "reason": why.strip()}
        p = ROOT / LOG; p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f: f.write(json.dumps(row) + "\n")
        print(f"recorded: {row['agent']} cost NOT MEASURED ({row['reason']}). It counts as no tokens and the digest says the cost was not measured."); return
    try:
        row = {"date": flag(args, "--day") or today().isoformat(), "agent": flag(args, "--agent"), "model": flag(args, "--model"),
               "tokens": int(flag(args, "--tokens")), "seconds": float(flag(args, "--seconds"))}
        if flag(args, "--accounts") is not None: row["accounts"] = int(flag(args, "--accounts"))
        tag = run_tag(row["date"], flag(args, "--run"))
        if tag: row["run"] = tag
    except (TypeError, ValueError): raise SystemExit("STOP: record needs --agent, --model, --tokens <whole number> and --seconds <number>.")
    if not row["agent"] or not row["model"] or row["tokens"] < 0 or row["seconds"] < 0: raise SystemExit("STOP: agent and model must be named; tokens and seconds cannot be negative.")
    if row["tokens"] == 0: row["zero_tokens"] = True      # a row with no figure is not a measured call: it never counts as a real run (summary, scribe)
    p = ROOT / LOG; p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f: f.write(json.dumps(row) + "\n")
    print(f"recorded: {row['agent']} {row['model']} {row['tokens']} tokens, {row['seconds']} s")
    if row["tokens"] == 0: print("WARNING: 0 tokens is no figure. The row is kept but flagged, and it does not count as a real run: the scribe still waits for a call with a real figure.")

def usage_from_transcript(path):
    """(model, new_tokens, cache_read_tokens, seconds) from one subagent transcript, or None when it holds no usage.
    A reply written in several blocks repeats its usage on every block, so each API message counts once (by message id).
    new_tokens = input + output + cache-creation tokens; cache reads are kept apart because the same cached context is re-read on every turn."""
    seen, stamps, model = {}, [], None
    with open(path, errors="replace", encoding="utf-8") as f:
        for line in f:
            try: r = json.loads(line)
            except ValueError: continue
            m = r.get("message") if isinstance(r, dict) else None
            if r.get("timestamp"): stamps.append(r["timestamp"])
            if isinstance(m, dict) and isinstance(m.get("usage"), dict):
                seen[m.get("id") or r.get("uuid")] = m["usage"]; model = m.get("model") or model
    if not seen: return None
    g = lambda u, k: u.get(k) if isinstance(u.get(k), int) else 0
    new = sum(g(u, "input_tokens") + g(u, "output_tokens") + g(u, "cache_creation_input_tokens") for u in seen.values())
    cached = sum(g(u, "cache_read_input_tokens") for u in seen.values())
    from datetime import datetime
    try:
        ts = [datetime.fromisoformat(s.replace("Z", "+00:00")) for s in stamps]; secs = (max(ts) - min(ts)).total_seconds()
    except ValueError: secs = 0.0
    return model or "unknown", new, cached, round(secs, 1)

def from_transcript(args):
    """Record one finished subagent call from its own transcript. Idempotent per agent id: a call that stops twice adds only what it used since the last row."""
    path = args[0] if args and not args[0].startswith("--") else None
    agent = flag(args, "--agent"); aid = flag(args, "--agent-id")
    if not path or not agent: raise SystemExit("STOP: from-transcript needs a transcript path and --agent <name>.")
    u = usage_from_transcript(path)
    if not u: print("nothing to record: no usage in that transcript"); return
    model, new, cached, secs = u
    prior = [r for r in read_jsonl(LOG) if aid and r.get("agent_id") == aid]
    new_d = new - sum(r["tokens"] for r in prior); cached_d = cached - sum(r.get("cache_read_tokens", 0) for r in prior); secs_d = max(0.0, secs - sum(r["seconds"] for r in prior))
    if new_d <= 0: print("already recorded"); return
    row = {"date": flag(args, "--day") or today().isoformat(), "agent": agent, "model": model, "tokens": new_d, "cache_read_tokens": max(cached_d, 0), "seconds": round(secs_d, 1), "source": "hook"}
    if aid: row["agent_id"] = aid
    tag = run_tag(row["date"], flag(args, "--run"))
    if tag: row["run"] = tag
    p = ROOT / LOG; p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f: f.write(json.dumps(row) + "\n")
    print(f"recorded: {agent} {model} {new_d} tokens (+{row['cache_read_tokens']} cache reads), {row['seconds']} s")

def in_run(r, run):
    """A row belongs to `run`: weekly rows only to the weekly; untagged rows (recorded before tagging, or with no tracker open) to the daily."""
    return run is None or (r.get("run") or "daily") == run

def summary(day=None, run=None):
    """{day, run, agents: [{agent, models, calls, tokens, minutes, accounts}], total: {calls, tokens, minutes}}. None when nothing was recorded.
    run=None counts every call of the day (the spending cap is per day); run="daily" or "weekly" counts only that run's calls."""
    day = day or today().isoformat(); rows = [r for r in read_jsonl(LOG) if r.get("date") == day and in_run(r, run) and r.get("tokens", 0) > 0]      # zero-token rows are flagged, not counted
    if not rows: return None
    by = {}
    for r in rows:
        a = by.setdefault(r["agent"], {"agent": r["agent"], "models": set(), "calls": 0, "tokens": 0, "seconds": 0.0, "accounts": 0})
        a["models"].add(r["model"]); a["calls"] += 1; a["tokens"] += r["tokens"]; a["seconds"] += r["seconds"]; a["accounts"] += r.get("accounts") or 0
    out = [{"agent": a["agent"], "models": sorted(a["models"]), "calls": a["calls"], "tokens": a["tokens"], "minutes": round(a["seconds"] / 60, 1),
            "accounts": a["accounts"] or None} for a in by.values()]
    tot = {"calls": sum(a["calls"] for a in out), "tokens": sum(a["tokens"] for a in out), "minutes": round(sum(r["seconds"] for r in rows) / 60, 1)}
    return {"day": day, "run": run, "agents": sorted(out, key=lambda a: -a["tokens"]), "total": tot}

def unmeasured(day=None):
    """The reasons of the day's rows recorded with --unmeasured (a call whose cost could not be measured)."""
    day = day or today().isoformat()
    return [r.get("reason") or "no reason given" for r in read_jsonl(LOG) if r.get("date") == day and r.get("unmeasured")]

def est_usd(tokens):
    """Estimated dollars for recorded tokens: the HIGH end of the assumed price table (config/run_prices.json), so a cap errs on the safe side. None without a table."""
    from common import load_json
    pr = ((load_json("config/run_prices.json") or {}).get("usd_per_million_tokens") or {}).get("high")
    return None if pr is None else tokens * pr / 1e6

def zero_rows(day=None):
    """How many rows for the day report 0 tokens (no figure). They are listed apart and never count as a recorded run."""
    day = day or today().isoformat()
    return sum(1 for r in read_jsonl(LOG) if r.get("date") == day and r.get("tokens", 0) <= 0 and not r.get("unmeasured"))

def cap_status(day=None):
    """{cap, calls, tokens, reached: [plain reasons]} for the run date against the CSM's cap; None when no cap is set. Tokens and calls, and the dollar cap through estimated dollars (assumed prices, labelled estimated)."""
    from common import run_choice
    cap = run_choice()["cap"]; cap = {k: v for k, v in cap.items() if k in ("max_tokens", "max_agent_calls", "max_usd")}
    if not cap: return None
    s = summary(day) or {"total": {"calls": 0, "tokens": 0}}; t = s["total"]; why = []; over = []
    if cap.get("max_agent_calls") and t["calls"] > cap["max_agent_calls"]: over.append(f"{t['calls']} agent calls recorded, cap {cap['max_agent_calls']}")
    if cap.get("max_tokens") and t["tokens"] > cap["max_tokens"]: over.append(f"{t['tokens']:,} tokens recorded, cap {cap['max_tokens']:,}")
    usd = est_usd(t["tokens"])
    if cap.get("max_usd") and usd is not None:      # the dollar cap the CSM typed: enforced on estimated dollars from the recorded tokens (assumed prices)
        if usd > cap["max_usd"]: over.append(f"about ${usd:,.2f} estimated from {t['tokens']:,} recorded tokens, cap ${cap['max_usd']:,.2f}")
        if usd >= cap["max_usd"]: why.append(f"about ${usd:,.2f} estimated from {t['tokens']:,} recorded tokens, cap ${cap['max_usd']:,.2f}")
    if cap.get("max_agent_calls") and t["calls"] >= cap["max_agent_calls"]: why.append(f"{t['calls']} agent calls recorded, cap {cap['max_agent_calls']}")
    if cap.get("max_tokens") and t["tokens"] >= cap["max_tokens"]: why.append(f"{t['tokens']:,} tokens recorded, cap {cap['max_tokens']:,}")
    return {"cap": cap, "calls": t["calls"], "tokens": t["tokens"], "reached": why, "exceeded": over}

def lines(s):
    """The digest's "What this run cost" lines: tokens and minutes as each call reported them."""
    L = [f"- {a['agent']} ({', '.join(a['models'])}): {a['tokens']:,} tokens, {a['minutes']} min" + (f", {a['accounts']} accounts" if a["accounts"] else "") for a in s["agents"]]
    t = s["total"]
    return L + [f"- Total: {t['tokens']:,} tokens, {t['minutes']} min across {count_noun(t['calls'], 'agent call')}"]

def bill(day=None, run=None):
    """Lines for the end of a run. Reuses summary(), cap_status() and scan_plan's money/usd helpers; no maths of its own."""
    import scan_plan
    from common import accounts, run_choice, default_run_profile
    day = day or today().isoformat(); s = summary(day, run); label = f"{run + ' ' if run else ''}run of {day}"
    if not s: return [f"Bill for the {label}: not available (no agent call was recorded; hooks may be off, or nothing ran)."]
    t = s["total"]; pr = scan_plan.prices()
    r = scan_plan.money(t["tokens"], t["tokens"]) if pr.get("usd_per_million_tokens") else None      # low-price and high-price figures for the recorded tokens
    L = [f"Bill for the {label}: {count_noun(t['calls'], 'agent call')}, {t['tokens']:,} tokens, {t['minutes']} minutes, {scan_plan.usd_text(r)} (estimated; prices assumed, taken {pr.get('taken_on', 'date not available')}, config/run_prices.json; your own plan may differ)."]
    accts = accounts()
    if accts and run != "weekly":
        p = scan_plan.plan(run_choice()["run_profile"] or default_run_profile(len(accts)), accts); pt = p["total"]
        L.append(f"Preview for comparison ({p['profile']}): {pt['floor']} to {pt['most']} agent calls, {scan_plan.usd_text(scan_plan.money(pt['tokens_floor'], pt['tokens_most']))} (estimated).")
    else: L.append("Preview for comparison: not available (" + ("the weekly plan's estimate is the week line of scan_plan.py --gate" if accts else "no account list read") + ").")
    c = cap_status(day)
    L.append("Cap: none set." if c is None else "Cap: " + ", ".join(f"{k} {v}" for k, v in c["cap"].items()) + (" REACHED (" + "; ".join(c["reached"]) + "): some steps may not have finished." if c["reached"] else "; not reached."))
    u = unmeasured(day); z = zero_rows(day)
    if u: L.append(f"Not measured: {count_noun(len(u), 'call')} reported no cost ({'; '.join(u)}); the figures above are a floor.")
    if z: L.append(f"Not counted: {count_noun(z, 'row')} reported 0 tokens.")
    return L

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["record"]: record(a[1:])
    elif a[:1] == ["check"]:
        c = cap_status(flag(a, "--day"))
        if c is None: print("no spending cap set (python3 scripts/run_profile.py cap): nothing to check")
        elif c["reached"]:
            print("STOP: your spending cap is reached (" + "; ".join(c["reached"]) + "). Make no further agent call in this run. Report what finished and what did not, "
                  "the scribe will not run once the cap is exceeded, so say what is unfinished, and tell the CSM to raise the cap (python3 scripts/run_profile.py cap) or choose a lighter profile to finish."); sys.exit(2)
        else: print(f"within your cap: {count_noun(c['calls'], 'agent call')}, {c['tokens']:,} tokens recorded against " + ", ".join(f"{k} {v:,}" for k, v in c["cap"].items()))
    elif a[:1] == ["bill"]: print("\n".join(bill(flag(a, "--day"), flag(a, "--run"))))
    elif a[:1] == ["from-transcript"]: from_transcript(a[1:])
    elif a[:1] == ["summary"]:
        s = summary(flag(a, "--day"), flag(a, "--run"))
        z = zero_rows(flag(a, "--day"))
        if not s: print(f"nothing recorded for {flag(a, '--day') or today().isoformat()}" + (f" ({flag(a, '--run')} run)" if flag(a, "--run") else "") + f" in {LOG}" + (f" ({count_noun(z, 'row')} with 0 tokens {'is' if z == 1 else 'are'} flagged and not counted)" if z else "")); sys.exit(0)
        print(f"What the {(s['run'] + ' ') if s['run'] else ''}run of {s['day']} used (figures as each agent call reported them)"); print("\n".join(lines(s)))
        if z: print(f"  Not counted: {count_noun(z, 'row')} reported 0 tokens (no figure).")
    else: sys.exit(__doc__)

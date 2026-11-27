#!/usr/bin/env python3
"""What a run used, from the figures each agent call reports. Tokens and minutes only; no money.

Usage: python3 scripts/run_cost.py record --agent <name> --model <m> --tokens <n> --seconds <s> [--accounts <k>] [--day <date>]
       python3 scripts/run_cost.py summary [--day <date>]

record appends one line to state/run_costs.jsonl; the orchestrator calls it after each agent with what the call reported.
summary prints calls, tokens and minutes per agent and in total, as the calls reported them.
"""
import json, sys
from common import ROOT, today, read_jsonl, flag

LOG = "state/run_costs.jsonl"

def record(args):
    try:
        row = {"date": flag(args, "--day") or today().isoformat(), "agent": flag(args, "--agent"), "model": flag(args, "--model"),
               "tokens": int(flag(args, "--tokens")), "seconds": float(flag(args, "--seconds"))}
        if flag(args, "--accounts") is not None: row["accounts"] = int(flag(args, "--accounts"))
    except (TypeError, ValueError): raise SystemExit("STOP: record needs --agent, --model, --tokens <whole number> and --seconds <number>.")
    if not row["agent"] or not row["model"] or row["tokens"] < 0 or row["seconds"] < 0: raise SystemExit("STOP: agent and model must be named; tokens and seconds cannot be negative.")
    p = ROOT / LOG; p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f: f.write(json.dumps(row) + "\n")
    print(f"recorded: {row['agent']} {row['model']} {row['tokens']} tokens, {row['seconds']} s")

def summary(day=None):
    """{day, agents: [{agent, models, calls, tokens, minutes, accounts}], total: {calls, tokens, minutes}}. None when nothing was recorded."""
    day = day or today().isoformat(); rows = [r for r in read_jsonl(LOG) if r.get("date") == day]
    if not rows: return None
    by = {}
    for r in rows:
        a = by.setdefault(r["agent"], {"agent": r["agent"], "models": set(), "calls": 0, "tokens": 0, "seconds": 0.0, "accounts": 0})
        a["models"].add(r["model"]); a["calls"] += 1; a["tokens"] += r["tokens"]; a["seconds"] += r["seconds"]; a["accounts"] += r.get("accounts") or 0
    out = [{"agent": a["agent"], "models": sorted(a["models"]), "calls": a["calls"], "tokens": a["tokens"], "minutes": round(a["seconds"] / 60, 1),
            "accounts": a["accounts"] or None} for a in by.values()]
    tot = {"calls": sum(a["calls"] for a in out), "tokens": sum(a["tokens"] for a in out), "minutes": round(sum(r["seconds"] for r in rows) / 60, 1)}
    return {"day": day, "agents": sorted(out, key=lambda a: -a["tokens"]), "total": tot}

def lines(s):
    """The digest's "What this run cost" lines: tokens and minutes as each call reported them."""
    L = [f"- {a['agent']} ({', '.join(a['models'])}): {a['tokens']:,} tokens, {a['minutes']} min" + (f", {a['accounts']} accounts" if a["accounts"] else "") for a in s["agents"]]
    t = s["total"]
    return L + [f"- Total: {t['tokens']:,} tokens, {t['minutes']} min across {t['calls']} agent call(s)"]

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["record"]: record(a[1:])
    elif a[:1] == ["summary"]:
        s = summary(flag(a, "--day"))
        if not s: print(f"nothing recorded for {flag(a, '--day') or today().isoformat()} in {LOG}"); sys.exit(0)
        print(f"What the run of {s['day']} used (figures as each agent call reported them)"); print("\n".join(lines(s)))
    else: sys.exit(__doc__)

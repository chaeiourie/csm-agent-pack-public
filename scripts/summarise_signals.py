#!/usr/bin/env python3
"""Count what is in a reviewed signals file, so no agent has to.

Usage: python3 scripts/summarise_signals.py signals/<kind>/<date>.jsonl
Prints totals by status, by trigger, by context class and by severity. Agents copy these lines into their
summaries; they never count lines themselves.
"""
import json, sys
from collections import Counter
from pathlib import Path

if len(sys.argv) != 2: sys.exit("usage: summarise_signals.py <signals file>")
rows = [json.loads(l) for l in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if l.strip()]
main = [r for r in rows if r["trigger_id"] not in ("R-BAND",)]
by = lambda k, rs=main: dict(sorted(Counter(r.get(k) or "none" for r in rs).items()))
print(f"file: {sys.argv[1]}")
print(f"signals reviewed (band lines aside): {len(main)}")
print(f"by status: {by('status')}")
print(f"by trigger: {by('trigger_id')}")
kw = [r for r in main if r.get("context_class")]
if kw: print(f"keyword hits by context class ({len(kw)}): {by('context_class', kw)}")
bm = [r for r in main if r["trigger_id"] in ("R-12", "R-13", "E-06")]
if bm:
    cls = lambda r: "context only (unscored)" if r.get("scores") is False else r["status"]
    c = {}
    for r in bm: c[cls(r)] = c.get(cls(r), 0) + 1
    print(f"brief-derived signals ({len(bm)}): {dict(sorted(c.items()))}")
ops = [r for r in main if r.get("brief_openers") or r.get("brief_support")]
if ops: print(f"signals carrying a brief item as preparation (opener or support): {len(ops)}")
print(f"by severity: {by('severity')}")
print(f"accounts with at least one signal that stands: {len({r['account_id'] for r in main if r['status'] in ('confirmed', 'downgraded')})}")
bands = [r for r in rows if r["trigger_id"] == "R-BAND"]
if bands: print(f"band changes written by the scorer: {len(bands)}: " + "; ".join(f"{r.get('account_name')} -> {r.get('band')}" for r in bands))
lab = Path(sys.argv[1]).with_name(Path(sys.argv[1]).stem + ".ticket_labels.json")
if lab.is_file():
    L = json.loads(lab.read_text(encoding="utf-8")); print(f"tickets labelled: {len(L)}; labelled by the agent: {sum(1 for v in L.values() if v['label_source'] == 'agent')}; label differs from the keyword guess: {sum(1 for v in L.values() if v['label'] != v['suggested'])}")

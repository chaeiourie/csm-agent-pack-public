#!/usr/bin/env python3
"""Record what the CSM did with a held message, on the review ledger.

Usage: python3 scripts/record_decision.py <ticket> <sent_unchanged|sent_edited|discarded> [note]
<ticket> is the 16-character ticket id shown in the digest (the start of the message hash).
This is the CSM's decision, recorded at the CSM's instruction (the /feedback command). An agent
never records a decision the CSM did not state.
"""
import json, sys
from common import ROOT

if len(sys.argv) < 3 or sys.argv[2] not in ("sent_unchanged", "sent_edited", "discarded"):
    sys.exit("usage: record_decision.py <ticket> <sent_unchanged|sent_edited|discarded> [note]")
p = ROOT / "state/review_ledger.jsonl"
rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []
hit = [r for r in rows if r["ticket"].startswith(sys.argv[1])]
if not hit: sys.exit(f"no ledger entry for ticket {sys.argv[1]}")
hit[-1]["csm_decision"] = sys.argv[2]; hit[-1]["csm_edit_summary"] = " ".join(sys.argv[3:]) or None
p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
print(f"recorded: {hit[-1]['ticket']} ({hit[-1].get('class_key')}) -> {sys.argv[2]}")

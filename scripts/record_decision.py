#!/usr/bin/env python3
"""Record what the CSM did with a held message, on the review ledger.

Usage: python3 scripts/record_decision.py <ticket> <sent_unchanged|sent_edited|discarded> [note] [--addressed <check,...>]
--addressed names the held checks the CSM's edit fixed (for example P3); --addressed none says it fixed none of them. With it, a check
she sent past without fixing counts as a false alarm in the learning review (scripts/review_outcomes.py). Without it, whether the edit
fixed a flag is not known, and that decision is left out of the false-alarm rate (never guessed either way).
<ticket> is the 16-character ticket id shown in the digest (the start of the message hash).
This is the CSM's decision, recorded at the CSM's instruction (the /feedback command). An agent
never records a decision the CSM did not state.
"""
import json, sys
from common import ROOT

USAGE = "usage: record_decision.py <ticket> <sent_unchanged|sent_edited|discarded> [note] [--addressed <check,...>|none]"

def parse(argv):
    """(ticket, decision, note, addressed or None). Stops with the usage line on anything it cannot read."""
    args = list(argv); addressed = None
    if "--addressed" in args:      # optional: which held checks the edit fixed
        i = args.index("--addressed")
        if i + 1 >= len(args) or args[i + 1].startswith("--"): sys.exit("STOP: --addressed needs the check ids (for example P3,P8) or none.\n" + USAGE)
        v = args[i + 1].strip(); addressed = [] if v.lower() == "none" else [x.strip() for x in v.split(",") if x.strip()]; del args[i:i + 2]
    if len(args) < 2 or args[1] not in ("sent_unchanged", "sent_edited", "discarded"): sys.exit(USAGE)
    return args[0], args[1], " ".join(args[2:]) or None, addressed

def main(argv):
    if any(a in ("-h", "--help") for a in argv): print(__doc__); return 0
    ticket, decision, note, addressed = parse(argv)
    p = ROOT / "state/review_ledger.jsonl"
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []
    hit = [r for r in rows if r["ticket"].startswith(ticket)]
    if not hit: sys.exit(f"no ledger entry for ticket {ticket}")
    hit[-1]["csm_decision"] = decision; hit[-1]["csm_edit_summary"] = note
    if addressed is not None: hit[-1]["addressed_checks"] = addressed
    else: hit[-1].pop("addressed_checks", None)
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(f"recorded: {hit[-1]['ticket']} ({hit[-1].get('class_key')}) -> {decision}")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

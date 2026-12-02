#!/usr/bin/env python3
"""Record what the CSM did with a held message, on the review ledger.

Usage: python3 scripts/record_decision.py <ticket> <sent_unchanged|sent_edited|discarded|withdrawn> [note]
<ticket> is the 16-character ticket id shown in the digest (the start of the message hash); at least its first 8 characters,
and they must match exactly one ticket. "withdrawn" takes your last decision on the ticket back.
This is the CSM's decision, recorded at the CSM's instruction (the /feedback command). An agent
never records a decision the CSM did not state. The same decision twice is recorded once; a changed decision replaces
the earlier one, says so, and the earlier one is kept in csm_decision_history. Never edit state/review_ledger.jsonl by hand.
"""
import json, os, re, sys
from datetime import datetime, timezone
from common import ROOT, run_stamp
import argcheck

argcheck.check(sys.argv, __doc__)
pos = argcheck.positional(sys.argv)
DECS = ("sent_unchanged", "sent_edited", "discarded", "withdrawn")
if len(pos) < 2 or pos[1] not in DECS:
    sys.exit("NOT RECORDED: usage: record_decision.py <ticket> <sent_unchanged|sent_edited|discarded|withdrawn> [note]")
tk, dec, note = pos[0].strip().lower(), pos[1], " ".join(pos[2:]) or None
if not re.fullmatch(r"[0-9a-f]{8,64}", tk):
    sys.exit(f"NOT RECORDED: {pos[0][:40]!r} is not a ticket. Give at least the first 8 characters of the 16-character ticket shown in the digest. Nothing was written.")
if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was recorded.")
p = ROOT / "state/review_ledger.jsonl"
rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []
hit = [r for r in rows if str(r.get("ticket") or "").startswith(tk)]
tickets = sorted({r["ticket"] for r in hit})
if not hit: sys.exit(f"NOT RECORDED: no ledger entry for ticket {tk}. Nothing was written.")
if len(tickets) > 1:
    sys.exit(f"NOT RECORDED: {tk} matches {len(tickets)} tickets ({', '.join(t[:16] for t in tickets[:5])}). Give the full 16 characters. Nothing was written.")
r = hit[-1]      # the newest entry for this ticket says where it stands
prev = r.get("csm_decision"); label = f"{r['ticket'][:16]} ({r.get('class_key')})"
if dec == "withdrawn":
    if not prev: sys.exit(f"NOT RECORDED: there is no decision on {label} to take back. Nothing was written.")
elif prev == dec:
    print(f"Already recorded: {label} -> {dec}. Nothing changed; the same decision counts once."); sys.exit(0)
stamp = run_stamp(); now = stamp["at"]
if prev: r.setdefault("csm_decision_history", []).append({"decision": prev, "note": r.get("csm_edit_summary"), "at": r.get("csm_decided_at"), "replaced_at": now})
r["csm_decision"] = None if dec == "withdrawn" else dec
r["csm_edit_summary"] = None if dec == "withdrawn" else note
r["csm_decided_at"] = None if dec == "withdrawn" else now; r["csm_decided_run_date"] = None if dec == "withdrawn" else stamp["run_date"]
tmp = p.with_suffix(".jsonl.tmp")
tmp.write_text("".join(json.dumps(x) + "\n" for x in rows), encoding="utf-8"); os.replace(tmp, p)      # one complete file or the old one, never half
if dec == "withdrawn": print(f"Taken back: your '{prev}' on {label} no longer counts; the message is waiting for your decision again.")
else:
    print(f"Recorded: {label} -> {dec}.")
    if prev: print(f"This replaces your earlier decision ({prev} -> {dec}). Your latest decision is the one that counts.")

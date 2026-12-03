#!/usr/bin/env python3
"""Record what the CSM did with a held message, on the review ledger.

Usage: python3 scripts/record_decision.py <ticket> <sent_unchanged|sent_edited|discarded|withdrawn> [note] [--addressed <check,...>|none]
<ticket> is the 16-character ticket id shown in the digest (the start of the message hash); at least its first 8 characters,
and they must match exactly one ticket. "withdrawn" takes your last decision on the ticket back.
--addressed names the held checks the CSM's edit fixed (for example P3); --addressed none says it fixed none of them. With it, a check
she sent past without fixing counts as a false alarm in the learning review (scripts/review_outcomes.py). Without it, whether the edit
fixed a flag is not known, and that decision is left out of the false-alarm rate (never guessed either way).
This is the CSM's decision, recorded at the CSM's instruction (the /feedback command). An agent
never records a decision the CSM did not state. The same decision twice is recorded once; a changed decision replaces
the earlier one, says so, and the earlier one is kept in csm_decision_history. Never edit state/review_ledger.jsonl by hand.
"""
import json, os, re, sys
from datetime import datetime, timezone
from common import ROOT, run_stamp
import argcheck

USAGE = "usage: record_decision.py <ticket> <sent_unchanged|sent_edited|discarded|withdrawn> [note] [--addressed <check,...>|none]"
DECS = ("sent_unchanged", "sent_edited", "discarded", "withdrawn")

def addressed_arg(argv):
    """The --addressed value as a list ([] for none), or None when it is not given. Stops when it has no value."""
    if "--addressed" not in argv: return None
    i = argv.index("--addressed")
    if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
        sys.exit("NOT RECORDED: --addressed needs the check ids (for example P3,P8) or none. Nothing was written.\n" + USAGE)
    v = argv[i + 1].strip()
    return [] if v.lower() == "none" else [x.strip() for x in v.split(",") if x.strip()]

def main(argv):
    full = ["record_decision.py"] + list(argv)
    if any(a in ("-h", "--help") for a in argv): print(__doc__.strip()); return 0
    addressed = addressed_arg(full)
    argcheck.check(full, __doc__, valued=("--addressed",))
    pos = argcheck.positional(full, valued=("--addressed",))
    if len(pos) < 2 or pos[1] not in DECS: sys.exit("NOT RECORDED: " + USAGE)
    tk, dec, note = pos[0].strip().lower(), pos[1], " ".join(pos[2:]) or None
    if not re.fullmatch(r"[0-9a-f]{8,64}", tk):
        sys.exit(f"NOT RECORDED: {pos[0][:40]!r} is not a ticket. Give at least the first 8 characters of the 16-character ticket shown in the digest. Nothing was written.")
    if dec == "withdrawn" and addressed is not None:
        sys.exit("NOT RECORDED: --addressed goes with a sent_edited, sent_unchanged or discarded decision, not with withdrawn. Nothing was written.")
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
    elif prev == dec and (addressed is None or r.get("addressed_checks") == addressed):
        print(f"Already recorded: {label} -> {dec}. Nothing changed; the same decision counts once."); return 0
    if note is None and prev == dec: note = r.get("csm_edit_summary")      # adding --addressed to the same decision keeps the CSM's note
    stamp = run_stamp(); now = stamp["at"]
    if prev:
        old = {"decision": prev, "note": r.get("csm_edit_summary"), "at": r.get("csm_decided_at"), "replaced_at": now}
        if "addressed_checks" in r: old["addressed_checks"] = r["addressed_checks"]
        r.setdefault("csm_decision_history", []).append(old)
    r["csm_decision"] = None if dec == "withdrawn" else dec
    r["csm_edit_summary"] = None if dec == "withdrawn" else note
    r["csm_decided_at"] = None if dec == "withdrawn" else now; r["csm_decided_run_date"] = None if dec == "withdrawn" else stamp["run_date"]
    if addressed is not None and dec != "withdrawn": r["addressed_checks"] = addressed
    elif dec == "withdrawn" or prev != dec: r.pop("addressed_checks", None)      # unknown: left out of the false-alarm rate, never guessed
    tmp = p.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(json.dumps(x) + "\n" for x in rows), encoding="utf-8"); os.replace(tmp, p)      # one complete file or the old one, never half
    if dec == "withdrawn": print(f"Taken back: your '{prev}' on {label} no longer counts; the message is waiting for your decision again.")
    else:
        print(f"Recorded: {label} -> {dec}." + (f" Checks your edit fixed: {', '.join(addressed) or 'none'}." if addressed is not None else ""))
        if prev and prev != dec: print(f"This replaces your earlier decision ({prev} -> {dec}). Your latest decision is the one that counts.")
        elif prev: print(f"This replaces your earlier record of the same decision ({prev}); the checks your edit fixed are updated.")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

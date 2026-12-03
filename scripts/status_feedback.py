#!/usr/bin/env python3
"""Record what the CSM would have called an account: the feedback the status thresholds learn from.

Usage: python3 scripts/status_feedback.py <account id or exact name> <red|yellow|green|green_expansion|agree> [why] [--until YYYY-MM-DD]
       python3 scripts/status_feedback.py --list

"agree" records that the status the script gave is the one the CSM would give. Each line is appended to
reviews/status_feedback.jsonl with a snapshot of what the script saw that day (score, open P1, adoption
signal, expansion points), so later tuning can replay it. A call that differs from the computed status is the CSM's own call
on that account (scripts/status_override.py): shown beside the computed status everywhere, until the computed status changes or
the --until date, whichever comes first. "agree" ends it. Nothing changes until a person runs
scripts/tune_status.py and applies a proposal. Record exactly what the CSM said; never infer a call.
"""
import json, sys
from datetime import date
from common import ROOT, today, load_json, company, run_stamp
import suggest
import health_status as H
import status_override as override

LOG = ROOT / "reviews/status_feedback.jsonl"

def read():
    return [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()] if LOG.is_file() else []

def pop_until():
    """--until YYYY-MM-DD (optional): how long the CSM's call holds. Removed from argv so the rest of the line is the reason."""
    if "--until" not in sys.argv: return None
    i = sys.argv.index("--until"); val = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
    try: date.fromisoformat(val)
    except ValueError: sys.exit("--until needs a date written YYYY-MM-DD, for example --until 2026-12-31")
    del sys.argv[i:i + 2]; return val

def main():
    until = pop_until()
    if "--list" in sys.argv:
        for r in read(): print(f"{r['date']} {r['account_name']}: script said {r['script_status']}, CSM says {r['csm_status']}" + (f" ({r['why']})" if r.get("why") else ""))
        print(f"{len(read())} call(s) on record"); return
    if len(sys.argv) < 3 or sys.argv[2] not in [k for k in H.ORDER if k != "not_assessed"] + ["agree"]: sys.exit(__doc__)      # Not assessed is no call a CSM makes
    day = today().isoformat(); h = load_json(f"state/health/{day}.json")
    if not h: sys.exit(f"STOP: state/health/{day}.json not found. Run python3 scripts/health_status.py first.")
    aid = next((k for k, v in h["accounts"].items() if sys.argv[1] in (k, v["account_name"])), None)
    if not aid:
        pr = [(k, v["account_name"]) for k, v in h["accounts"].items()]; aid = suggest.resolve(sys.argv[1], pr)
    if not aid:
        near = " or ".join(n for i, n in suggest.close(sys.argv[1], pr))
        sys.exit(f"account {sys.argv[1]!r} not found in today's status." + (f" Did you mean {near}?" if near else " Run python3 scripts/health_status.py --md to list the accounts."))
    v = h["accounts"][aid]; call = v["status"] if sys.argv[2] == "agree" else sys.argv[2]
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({**run_stamp(), "date": day, "account_id": aid, "account_name": v["account_name"], "segment": v["segment"],
                            "script_status": v["status"], "csm_status": call, "why": " ".join(sys.argv[3:]) or None, "until": until, "features": v["features"], "reasons": v["reasons"]}) + "\n")
    print(f"recorded: {v['account_name']}: script said {v['status']}, CSM says {call}. {len(read())} call(s) on record; tune with python3 scripts/tune_status.py")
    if call != v["status"]: print(f"Shown everywhere as: {override.beside(v['status'], override.for_account(aid, v['status']), H.labels(company()))}, until the computed status changes" + (f" or {until}" if until else "") + ".")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Cover for a colleague: /cover <csm>. No model; sends nothing; the guard identity (config/csm_identity.json and .local.json) is never touched.

Usage: python3 scripts/cover.py "<csm name>"     record "covering for <name>" in state/cover.json and print that CSM's accounts with
                                                 status, renewal and open actions
       python3 scripts/cover.py --off | --show
Drafts for those accounts still go to the covering CSM's own drafts; the line "covering for <name>" is what the CSM adds when they write.
Needs a CSM column in the Gainsight export (scripts/owners.py); without one it says "not available" and records nothing.
"""
import json, sys
from common import ROOT, today, load_json, plural as count_noun
import owners, plain

P = "state/cover.json"

def build(csm):
    day = today().isoformat(); q = load_json("actions/queue.json") or {}
    h = load_json(f"state/health/{day}.json") or {}
    rows = []
    for aid, name in owners.owned_by(csm):
        n = sum(1 for a in q.get("actions", []) if a.get("account_id") == aid and a.get("state") == "open")
        rows.append({"account_id": aid, "name": name, "status": ((h.get("accounts") or {}).get(aid) or {}).get("label", "not available"),
                     "renewal": plain.renewal_text(plain.renewal(aid)), "open_actions": n})
    return rows

def main(argv):
    if any(a in ("-h", "--help") for a in argv): print(__doc__); return 0
    p = ROOT / P
    if "--off" in argv:
        p.unlink(missing_ok=True); print("Cover is off."); return 0
    if "--show" in argv or not argv:
        c = load_json(P); print(f"Covering for {c['covering_for']} since {c['since']}." if c else "Not covering anyone."); return 0
    csm = " ".join(a for a in argv if not a.startswith("--")).strip()
    known = [k for k in owners.by_csm() if k != owners.NA]
    if not known: print(f"CSM owner: {owners.NA}. The Gainsight export has no CSM column, so there is no list of {csm}'s accounts. Nothing recorded."); return 0
    rows = build(csm)
    if not rows: print(f"STOP: no account has a CSM matching '{csm}'. Names on record: {', '.join(sorted(known))}. Nothing recorded."); return 2
    names = sorted({owners.csm_of(r['account_id']) for r in rows})
    if len(names) > 1: print(f"STOP: '{csm}' matches more than one CSM ({', '.join(names)}). Give the full name. Nothing recorded."); return 2
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"covering_for": names[0], "since": today().isoformat(), "accounts": [r["account_id"] for r in rows]}, indent=1), encoding="utf-8")
    print(f"Covering for {names[0]} ({len(rows)} accounts) as of {today().isoformat()}. This is a note, not a hand-over of ownership: no CRM field and no sending identity changed.")
    for r in sorted(rows, key=lambda r: (-r["open_actions"], r["name"])):
        print(f"- {r['name']}: {r['status']}; {r['renewal']}; {count_noun(r['open_actions'], 'open action')}. Pack: /prep {r['name']} handover")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

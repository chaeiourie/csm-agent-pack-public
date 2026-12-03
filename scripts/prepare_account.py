#!/usr/bin/env python3
"""Get one account ready for a draft without a full scan (E2E W-14): read the exports, compute its figures, and print its fact sheet.

Usage: python3 scripts/prepare_account.py --account <account id or part of its name> [--refresh]
  1. When the account is not in data/accounts/ yet (a new customer, or no run today), or with --refresh: python3 scripts/ingest.py and
     python3 scripts/compute_metrics.py (scripts only, no model, nothing sent; the same first two steps every scan takes).
  2. python3 scripts/fact_sheet.py --account <id> (drafts/<run date>/<id>.facts.json).
No analyst runs here, so the account's signals and status are those of the last scan, or "not available" when none ran: the fact sheet says
which. A name that matches more than one account stops with the list; nothing is guessed.
"""
import subprocess, sys
from common import ROOT, accounts, flag

def find(q):
    accs = accounts() or {}
    if q in accs: return q, []
    hits = [i for i, a in accs.items() if q.lower() in str(a.get("name") or "").lower()]
    return (hits[0], []) if len(hits) == 1 else (None, hits)

def run(*args):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / args[0]), *args[1:]], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()

def main():
    q = flag(sys.argv, "--account")
    if not q: sys.exit(__doc__)
    aid, many = find(q)
    if "--refresh" in sys.argv or (aid is None and not many):
        from common import inbox_setting
        rc, out = run("ingest.py", inbox_setting())
        if rc: sys.exit(f"STOP: reading the exports failed, so nothing was prepared:\n{out[-800:]}")
        print(next((l for l in out.splitlines() if l.startswith("ingested ")), "ingest ran"))
        rc, out = run("compute_metrics.py")
        if rc: sys.exit(f"STOP: computing the figures failed:\n{out[-800:]}")
        print("figures computed (compute_metrics.py)")
        aid, many = find(q)
    if many: sys.exit(f"STOP: {q!r} matches {len(many)} accounts: " + "; ".join(f"{(accounts()[i].get('name'))} ({i})" for i in many[:10]) + ". Name one by its id.")
    if aid is None: sys.exit(f"STOP: no account {q!r} in the exports in your inbox folder. Check the spelling, or add the account to the customer list export first.")
    rc, out = run("fact_sheet.py", "--account", aid)
    print(out)
    if rc: sys.exit(rc)
    print(f"\nReady to draft for {accounts()[aid].get('name')} ({aid}). No scan ran: signals and status are from the last scan, if any.")

if __name__ == "__main__":
    main()

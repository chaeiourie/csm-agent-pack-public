#!/usr/bin/env python3
"""Confirm the CSM's own email address for the safety guard. For a person only.

Usage: python3 scripts/confirm_csm_email.py [address] [--code <one-time code>]   (default address: the one set-up saved in config/company.json csm.email)

The guard treats a calendar event whose only attendee is this address as the CSM's own hold, and never counts it as a customer
recipient. So it must be the CSM's own address and no agent may set it: without --code the script writes a one-time code to a file only
the person can read (scripts/person_gate.py) and stops; the person runs it again with that code. (A terminal check proved nothing: a
pseudo-terminal wrapper such as `script -qec` fakes one.) It writes config/csm_identity.json, which agents cannot edit (.claude/settings.json).
config/company.json csm.email (what drafts and the digest show) is not trusted by the guard, because set-up and agents can rewrite it.
"""
import json, re, sys
from datetime import datetime, timezone
from common import ROOT, company
import person_gate

EMAIL = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

def main():
    args, code = person_gate.take_code(sys.argv[1:])
    if len(args) > 1: sys.exit("usage: confirm_csm_email.py [address] [--code <one-time code>]")
    addr = (args[0] if args else str(((company() or {}).get("csm") or {}).get("email") or "")).strip()
    if not addr: sys.exit("No address given and none saved by set-up. Run: python3 scripts/confirm_csm_email.py you@yourcompany.com")
    if not EMAIL.match(addr): sys.exit(f"{addr!r} does not look like an email address; nothing changed")
    print(f"The safety guard will treat {addr} as your own address: calendar holds with only this attendee are yours, and it is never counted as a customer.")
    person_gate.require(f"confirm_csm_email:{addr.lower()}", f"confirming {addr} as your own address", f"python3 scripts/confirm_csm_email.py {addr}", code)
    p = ROOT / "config/csm_identity.json"
    cur = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    cur.update(email=addr, confirmed_by="the CSM, with a one-time code", confirmed_at=datetime.now(timezone.utc).isoformat())
    p.write_text(json.dumps(cur, indent=1) + "\n", encoding="utf-8")
    print(f"Confirmed: {addr} (config/csm_identity.json).")

if __name__ == "__main__":
    main()

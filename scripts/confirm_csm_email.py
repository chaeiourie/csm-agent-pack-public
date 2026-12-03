#!/usr/bin/env python3
"""Confirm the CSM's own email address for the safety guard. For a person only.

Usage: python3 scripts/confirm_csm_email.py [address] [--code <one-time code>]   (default address: the one set-up saved in config/company.json csm.email)

The guard treats a calendar event whose only attendee is this address as the CSM's own hold, and never counts it as a customer
recipient. So it must be the CSM's own address and no agent may set it: without --code the script shows a one-time code on the person's own terminal only
the person can read (scripts/person_gate.py) and stops; the person runs it again with that code. (A terminal check proved nothing: a
pseudo-terminal wrapper such as `script -qec` fakes one.) It writes config/csm_identity.local.json, your own copy (git-ignored, so each CSM
on a team confirms their own), which agents cannot edit (.claude/settings.json and the path guard).
config/company.json csm.email (what drafts and the digest show) is not trusted by the guard, because set-up and agents can rewrite it.
"""
import json, re, sys
from datetime import datetime, timezone
from common import ROOT, IDENTITY_LOCAL_REL, company, accounts, csm_identity
import person_gate

FREE_MAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "icloud.com", "me.com", "proton.me", "protonmail.com", "aol.com", "gmx.com"}

def customer_match(addr):
    """Why `addr` belongs to a customer (a contact on any account, or a customer's own email domain), or None. WI-16 (UAT EC Top 4): a contact's
    address was confirmed as the CSM's own, after which calendar invites to that customer passed as self-holds (Never rule 3)."""
    a = addr.strip().lower(); dom = a.split("@")[-1]
    for aid, acc in (accounts() or {}).items():
        for c in acc.get("contacts") or []:
            e = str(c.get("email") or "").strip().lower()
            if e == a: return f"it is the address of a contact at {acc.get('name') or aid}"
            if e and e.split("@")[-1] == dom and dom not in FREE_MAIL: return f"its domain {dom} is the email domain of {acc.get('name') or aid}'s contacts"
        for k in ("domain", "website", "email_domain"):
            v = str(acc.get(k) or "").lower()
            v = v.split("//")[-1].split("/")[0].removeprefix("www.")
            if v and (dom == v or dom.endswith("." + v)): return f"its domain {dom} is {acc.get('name') or aid}'s own domain"
    return None

EMAIL = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

def main():
    args, code = person_gate.take_code(sys.argv[1:])
    if len(args) > 1: sys.exit("usage: confirm_csm_email.py [address] [--code <one-time code>]")
    addr = (args[0] if args else str(((company() or {}).get("csm") or {}).get("email") or "")).strip()
    if not addr: sys.exit("No address given and none saved by set-up. Run: python3 scripts/confirm_csm_email.py you@yourcompany.com")
    if not EMAIL.match(addr): sys.exit(f"{addr!r} does not look like an email address; nothing changed")
    why = customer_match(addr)
    if why: sys.exit(f"REFUSED: {addr} cannot be your own address: {why}. Calendar invites to it would pass as your own holds. Nothing changed.")
    print(f"The safety guard will treat {addr} as your own address: calendar holds with only this attendee are yours, and it is never counted as a customer.")
    person_gate.require(f"confirm_csm_email:{addr.lower()}", f"confirming {addr} as your own address", f"python3 scripts/confirm_csm_email.py {addr}", code)
    p = ROOT / IDENTITY_LOCAL_REL
    cur = {k: v for k, v in csm_identity().items() if k == "_about"}
    cur.update(email=addr, confirmed_by="the CSM, with a one-time code", confirmed_at=datetime.now(timezone.utc).isoformat())
    p.write_text(json.dumps(cur, indent=1) + "\n", encoding="utf-8")
    print(f"Confirmed: {addr} ({IDENTITY_LOCAL_REL}, yours only: git ignores it).")

if __name__ == "__main__":
    main()

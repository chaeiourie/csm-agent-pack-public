#!/usr/bin/env python3
"""The approved-recipient list for automatic sends (state/send_allowlist.json): a script proposes it, a person confirms it with a one-time code.

Usage: python3 scripts/allowlist.py propose     read-only on everything the guard reads: writes state/send_allowlist.proposed.json and says who is in it and who is left out, and why
       python3 scripts/allowlist.py confirm [--code <one-time code>]
                                                for a person: shows the proposal; without --code it writes a one-time code to a file only the person can read
                                                (scripts/person_gate.py) and stops; with that code it writes state/send_allowlist.json

Who is proposed: every active contact with an email at a SCALE account that has a country on record, who is not on config/do_not_contact.json. White-glove accounts are
never proposed (nothing is sent to them). Each entry carries the account, its country and the cadence tier worked out from ARR (config/send_policy.json).
Nothing changes who can be sent to until the person confirms; agents cannot confirm (the step needs a one-time code only the person can read; a terminal is not proof, a pseudo-terminal wrapper fakes one) and cannot edit the confirmed file
(.claude/settings.json denies it). The list is replaced as a whole on each confirm, so a contact who left drops off by itself.
"""
import hashlib, json, sys
from datetime import datetime, timezone
from common import ROOT, load_json, accounts
from common import plural as count_noun
import send_policy, status_words as sw, person_gate

PROPOSED, FINAL = ROOT / "state/send_allowlist.proposed.json", ROOT / "state/send_allowlist.json"

def propose():
    dnc = load_json("config/do_not_contact.json", {}) or {}
    skip_ids = set(dnc.get("account_ids") or []); skip_mail = {e.lower() for e in dnc.get("emails") or []}; skip_dom = {d.lower().lstrip("@") for d in dnc.get("domains") or []}
    accs = accounts(); tiers = send_policy.cadence_tiers([{"account_id": k, "arr": ((a.get("arr") or {}).get("amount")), "segment": a.get("segment")} for k, a in accs.items()], send_policy.load_policy())
    rec, left = {}, []
    for aid, a in sorted(accs.items()):
        if a.get("segment") != "scale": continue
        for c in a.get("contacts") or []:
            e = (c.get("email") or "").strip().lower()
            if not e: continue
            why = ("account is on the do-not-contact list" if aid in skip_ids else "address is on the do-not-contact list" if e in skip_mail else "domain is on the do-not-contact list" if e.split("@")[-1] in skip_dom
                   else "contact is not active" if not sw.contact_active(c) else "no country on the account record" if not a.get("country") else "account has no ARR tier" if aid not in tiers else "")
            if why: left.append({"email": e, "account": a.get("name"), "reason": why}); continue
            rec[e] = {"segment": "scale", "account_id": aid, "country": a["country"], "min_days_between_sends": tiers[aid]["min_days_between_sends"]}
    return rec, left

def main():
    argv, code = person_gate.take_code(sys.argv[1:])
    cmd = argv[0] if len(argv) == 1 else ""
    if cmd == "propose":
        rec, left = propose()
        PROPOSED.parent.mkdir(exist_ok=True); PROPOSED.write_text(json.dumps({"proposed_at": datetime.now(timezone.utc).isoformat(), "recipients": rec, "left_out": left}, indent=1) + "\n", encoding="utf-8")
        print(f"Proposed {count_noun(len(rec), 'recipient')} at scale accounts -> {PROPOSED.relative_to(ROOT)}; {len(left)} left out.")
        for why in sorted({x["reason"] for x in left}): print(f"  left out, {why}: {sum(1 for x in left if x['reason'] == why)}")
        print("Nothing has changed: no one can be sent to until you run  python3 scripts/allowlist.py confirm  yourself (it asks for a one-time code only you can read).")
    elif cmd == "confirm":
        p = load_json("state/send_allowlist.proposed.json")
        if not p or not p.get("recipients"): sys.exit("No proposal to confirm (or it is empty). Run  python3 scripts/allowlist.py propose  first.")
        n = len(p["recipients"]); cur = len((load_json("state/send_allowlist.json", {}) or {}).get("recipients") or {})
        print(f"This replaces the approved list ({cur} now) with {count_noun(n, 'recipient')} at {count_noun(len({v['account_id'] for v in p['recipients'].values()}), 'scale account')}. First five:")
        for e, v in list(p["recipients"].items())[:5]: print(f"  {e}  ({v['country']}, one message per {v['min_days_between_sends']} days)")
        digest = hashlib.sha256(json.dumps(p["recipients"], sort_keys=True).encode()).hexdigest()       # the code is for exactly this list
        person_gate.require(f"allowlist.confirm:{digest}", f"approving these {count_noun(n, 'recipient')} for automatic sends", "python3 scripts/allowlist.py confirm", code)
        FINAL.write_text(json.dumps({"recipients": p["recipients"], "confirmed_by": "the CSM, with a one-time code", "confirmed_at": datetime.now(timezone.utc).isoformat()}, indent=1) + "\n", encoding="utf-8")
        print(f"Confirmed: {count_noun(n, 'recipient')} in {FINAL.relative_to(ROOT)}. Automatic sending is still off until a person starts it in config/send_policy.json.")
    else: sys.exit("usage: allowlist.py propose | confirm [--code <one-time code>]")

if __name__ == "__main__":
    main()

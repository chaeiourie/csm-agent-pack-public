#!/usr/bin/env python3
"""The recipients the CSM has confirmed for ONE customer account (state/confirmed_recipients.json): a script proposes them from the contacts in the CSM's exports,
a person confirms each account with a one-time code. Send check P8 holds a draft whose recipient is not on its own account's confirmed list.

Usage: python3 scripts/confirm_recipients.py propose [<account>]    read-only on everything but state/confirmed_recipients.proposed.json: the active contacts with an email address
                                                                    the account record carries, minus the do-not-contact list, for one account or all of them
       python3 scripts/confirm_recipients.py status [<account>]     what is confirmed, what waits, and what changed in the record since (read-only)
       python3 scripts/confirm_recipients.py confirm <account> [--code <one-time code>]
                                                                    for a person: shows that account's proposed list; without --code it writes a one-time
                                                                    code to a file only the person can read (scripts/person_gate.py) and stops; with it, writes the list
       python3 scripts/confirm_recipients.py revoke <account>       removes that account's confirmed list (it only takes trust away, so it needs no terminal)

When it applies: only to an account whose record carries at least one contact with an email address. If the exports hold no contact data at all, nothing is proposed,
P8 says "not applicable" and the pack behaves as before. Nothing is trusted because a CRM says so: a contact found in an export is only PROPOSED; no address counts until the
CSM confirms that account's list. This list sits BESIDE state/send_allowlist.json (allowlist.py, the list for automatic sends); neither replaces the other. Agents cannot write the
confirmed file (.claude/settings.json denies it and the path guard refuses it in the shell) and `confirm` needs a one-time code only the person can read (a terminal is no proof: a pseudo-terminal wrapper fakes one).
"""
import hashlib, json, sys
from datetime import datetime, timezone
from common import ROOT, load_json, accounts
from common import plural as count_noun
import status_words as sw, person_gate

PROPOSED, FINAL = ROOT / "state/confirmed_recipients.proposed.json", ROOT / "state/confirmed_recipients.json"

def _dnc():
    d = load_json("config/do_not_contact.json", {}) or {}
    return set(d.get("account_ids") or []), {e.lower() for e in d.get("emails") or []}, {x.lower().lstrip("@") for x in d.get("domains") or []}

def contacts_with_email(acc):
    return [c for c in (acc.get("contacts") or []) if (c.get("email") or "").strip()]

def proposal(aid, acc, dnc=None):
    """(recipients, left_out) for one account: active contacts with an address, not on do-not-contact."""
    ids, mails, doms = dnc or _dnc(); rec, left = {}, []
    for c in contacts_with_email(acc):
        e = c["email"].strip().lower()
        why = ("account is on the do-not-contact list" if aid in ids else "address is on the do-not-contact list" if e in mails else "domain is on the do-not-contact list" if e.split("@")[-1] in doms
               else "contact is not active" if not sw.contact_active(c) else "")
        if why: left.append({"email": e, "reason": why})
        else: rec[e] = {"name": " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x) or None, "title": c.get("title") or c.get("role")}
    return rec, left

def confirmed():
    return (load_json("state/confirmed_recipients.json", {}) or {}).get("accounts") or {}

def p8(aid, acc, to):
    """Send check P8 for one message: (result, reason). 'ok' or 'flag'."""
    if not contacts_with_email(acc):
        return "ok", "no contact email on this account's record, so there is no per-account list to hold it to (not applicable)"
    mine = (confirmed().get(aid) or {}).get("recipients") or {}
    if not mine:
        return "flag", f"no confirmed recipient list for {aid} yet: the CSM runs  python3 scripts/confirm_recipients.py propose {aid}  and then  confirm {aid}  (with the one-time code it gives), and the check is run again"
    r = (to[0] if isinstance(to, (list, tuple)) and to else str(to or "")).strip().lower()
    if r in mine: return "ok", f"{r} is on the confirmed list for {aid}"
    return "flag", f"{r or 'no recipient'} is not on the confirmed recipient list for {aid} ({len(mine)} confirmed): the CSM adds a contact by running propose and confirm for the account again"

def _accs(arg):
    a = accounts() or {}
    if arg:
        if arg not in a: sys.exit(f"No account '{arg}' in the data. Known: {', '.join(sorted(a)[:8])}{' ...' if len(a) > 8 else ''}")
        return {arg: a[arg]}
    return a

def cmd_propose(arg):
    accs = _accs(arg); dnc = _dnc(); out, no_data = {}, 0
    for aid, acc in sorted(accs.items()):
        if not contacts_with_email(acc): no_data += 1; continue
        rec, left = proposal(aid, acc, dnc); out[aid] = {"recipients": rec, "left_out": left}
    if not out:
        print("No account record carries a contact with an email address, so nothing is proposed. Without contact data the pack behaves as before (send check P8: not applicable).")
        return 0
    old = load_json("state/confirmed_recipients.proposed.json", {}) or {}
    merged = {**(old.get("accounts") or {}), **out}
    PROPOSED.parent.mkdir(exist_ok=True)
    PROPOSED.write_text(json.dumps({"proposed_at": datetime.now(timezone.utc).isoformat(), "accounts": merged}, indent=1) + "\n", encoding="utf-8")
    print(f"Proposed lists for {count_noun(len(out), 'account')} -> state/confirmed_recipients.proposed.json ({count_noun(no_data, 'account')} with no contact email skipped).")
    for aid, v in out.items(): print(f"  {aid}: {len(v['recipients'])} proposed, {len(v['left_out'])} left out" + ("".join(f"\n      left out {x['email']}: {x['reason']}" for x in v['left_out'][:3])))
    print("Nothing is trusted yet. For each account you agree with, run yourself (it asks for a one-time code only you can read):  python3 scripts/confirm_recipients.py confirm <account>")
    return 0

def cmd_status(arg):
    accs = _accs(arg); conf = confirmed(); prop = (load_json("state/confirmed_recipients.proposed.json", {}) or {}).get("accounts") or {}; dnc = _dnc(); rows = 0
    for aid, acc in sorted(accs.items()):
        if not contacts_with_email(acc): continue
        rows += 1; mine = (conf.get(aid) or {}).get("recipients") or {}; now, _ = proposal(aid, acc, dnc)
        if not mine:
            print(f"{aid}: NOT confirmed ({count_noun(len(now), 'contact')} could be proposed){'; a proposal is waiting' if aid in prop else ''}. P8 holds every draft for it.")
            continue
        new, gone = sorted(set(now) - set(mine)), sorted(set(mine) - set(now))
        print(f"{aid}: {len(mine)} confirmed on {(conf[aid].get('confirmed_at') or 'date not available')[:10]}" + (f"; new in the record since: {', '.join(new)}" if new else "") +
              (f"; no longer active or listed in the record: {', '.join(gone)}" if gone else "") + ("" if new or gone else "; matches the record"))
    if not rows: print("No account record carries a contact email: nothing to confirm (P8 not applicable).")
    return 0

def cmd_confirm(aid, code=None):
    if not aid: sys.exit("usage: confirm_recipients.py confirm <account>")
    p = ((load_json("state/confirmed_recipients.proposed.json", {}) or {}).get("accounts") or {}).get(aid)
    if not p or not p.get("recipients"): sys.exit(f"No proposal for {aid} (or it is empty). Run  python3 scripts/confirm_recipients.py propose {aid}  first.")
    rec = p["recipients"]; n = len(rec); cur = len((confirmed().get(aid) or {}).get("recipients") or {})
    print(f"This replaces the confirmed list for {aid} ({cur} now) with {count_noun(n, 'recipient')}:")
    for e, v in rec.items(): print(f"  {e}  ({v.get('name') or 'name not available'}{', ' + v['title'] if v.get('title') else ''})")
    digest = hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()            # the code is for exactly this account's list
    person_gate.require(f"confirm_recipients.confirm:{aid}:{digest}", f"confirming these {count_noun(n, 'recipient')} for {aid}", f"python3 scripts/confirm_recipients.py confirm {aid}", code)
    data = load_json("state/confirmed_recipients.json", {}) or {}; accs = data.get("accounts") or {}
    accs[aid] = {"recipients": rec, "confirmed_by": "the CSM, with a one-time code", "confirmed_at": datetime.now(timezone.utc).isoformat()}
    FINAL.write_text(json.dumps({"accounts": accs}, indent=1) + "\n", encoding="utf-8")
    print(f"Confirmed: {count_noun(n, 'recipient')} for {aid} in state/confirmed_recipients.json. P8 now holds any draft for {aid} that is addressed to someone else.")
    return 0

def cmd_revoke(aid):
    if not aid: sys.exit("usage: confirm_recipients.py revoke <account>")
    data = load_json("state/confirmed_recipients.json", {}) or {}; accs = data.get("accounts") or {}
    if aid not in accs: print(f"{aid} has no confirmed list; nothing to revoke."); return 0
    del accs[aid]; FINAL.write_text(json.dumps({"accounts": accs}, indent=1) + "\n", encoding="utf-8")
    print(f"Revoked the confirmed list for {aid}. P8 holds every draft for it until it is confirmed again.")
    return 0

def main(argv):
    argv, code = person_gate.take_code(argv)
    if not argv or argv[0] not in ("propose", "status", "confirm", "revoke"): sys.exit("usage: confirm_recipients.py propose|status [<account>] | confirm <account> | revoke <account>")
    cmd, arg = argv[0], (argv[1] if len(argv) > 1 else None)
    if cmd == "confirm": return cmd_confirm(arg, code)
    return {"propose": cmd_propose, "status": cmd_status, "revoke": cmd_revoke}[cmd](arg)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""The auto-send readiness checklist, with one owner per step. No model; reads config and state, changes nothing, sends nothing.

Usage: python3 scripts/autosend_readiness.py [--owners]
The steps are CAVEATS.md section 10. Each line says done / not done / a person must confirm, WHO does it, and how. A step the script cannot see
(a written agreement, a scheduled session, a test send) says "a person confirms" and is never shown as done. --owners groups the open steps by owner.
"""
import sys
from common import ROOT, load_json, plural as count_noun

def steps():
    comp = load_json("config/compliance.json") or {}; sp = load_json("config/send_policy.json") or {}; ident = load_json("config/csm_identity.json") or {}
    grad = (load_json("state/graduated_classes.json") or {}).get("classes") or {}
    allow = (ROOT / "state/send_allowlist.json").is_file()
    cal = sp.get("calendar_verified_for_years") or []; ctry_sp = set((sp.get("countries") or {}).keys()); ctry_co = set((comp.get("countries") or {}).keys())
    both = ctry_sp & ctry_co
    key = lambda cond: "done" if cond else "not done"
    P = "a person confirms"
    return [
        ("Company agreed in writing that automatic sending is permitted", "Head of Customer Success (with Legal)", P, "no file records it"),
        ("Each country added to BOTH send_policy.json and compliance.json", "CSM with Legal", key(bool(both)), f"{count_noun(len(both), 'country')} in both" if both else "none in both"),
        ("compliance.json reviewed and signed by legal", "Legal", key(bool(comp.get("legal_signoff"))), "legal_signoff is filled" if comp.get("legal_signoff") else "legal_signoff is empty"),
        ("Gatekeeper key pair generated; private key only in the gatekeeper session", "IT or security (runs scripts/gatekeeper_keygen.py)", P, "the private key is deliberately not visible here"),
        ("Gatekeeper running as its own scheduled session", "IT or the CSM's admin", P, "a schedule outside this folder"),
        ("The year's holiday dates loaded and the year listed as verified", "CSM", key(bool(cal)), f"verified for {cal}" if cal else "calendar_verified_for_years is empty"),
        ("Workspace sending limits and admin restrictions confirmed", "Google Workspace admin", P, "no file records it"),
        ("Bounce, complaint and unsubscribe detection built and tested", "Engineering", "not done", "specified, not built (CAVEATS.md section 7)"),
        ("At least one message class graduated after 20 unchanged approvals", "CSM (terminal: scripts/graduate.py)", key(bool(grad)), f"{count_noun(len(grad), 'class')} graduated" if grad else "none graduated"),
        ("Approved-recipient list built and confirmed at a terminal", "CSM (scripts/allowlist.py propose, then confirm)", key(allow), "state/send_allowlist.json exists" if allow else "no confirmed list"),
        ("The CSM's own address confirmed for the guard", "CSM (terminal: scripts/confirm_csm_email.py)", key(bool(ident.get("confirmed_at"))), "confirmed" if ident.get("confirmed_at") else "confirmed_at is empty"),
        ("A test send to the CSM's own address to check how it renders", "CSM", P, "not recorded anywhere"),
        ("auto_send_started set to a date", "CSM (a guarded file: ask the maintainer to edit)", key(bool(sp.get("auto_send_started"))), f"set to {sp['auto_send_started']}" if sp.get("auto_send_started") else "empty"),
        ("The CSM knows how to stop it: state/SEND_PAUSE or state/KILL_SWITCH", "CSM", P, "a person confirms they know"),
    ]

def main(argv):
    if any(a in ("-h", "--help") for a in argv): print(__doc__); return 0
    S = steps(); done = sum(1 for s in S if s[2] == "done")
    if "--owners" in argv:
        by = {}
        for i, (t, o, st, why) in enumerate(S, 1):
            if st != "done": by.setdefault(o, []).append(f"{i}. {t} ({st})")
        for o, items in sorted(by.items()): print(o + ":"); [print("  " + x) for x in items]
        return 0
    print(f"Auto-send readiness: {done} of {len(S)} steps done. Automatic sending stays off until every step is done (and each one only a person can confirm is confirmed).")
    for i, (t, o, st, why) in enumerate(S, 1): print(f"{i}. [{st}] {t}. Owner: {o}. {why}.")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

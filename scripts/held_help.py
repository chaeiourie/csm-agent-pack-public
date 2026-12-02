#!/usr/bin/env python3
"""Read-only help for a draft that was held or not filed: what stopped it, in the check's own words, what the CSM can add, and how to run it again.

Usage: python3 scripts/held_help.py                 every draft written for the run date that was not filed, or was filed with a gatekeeper hold
       python3 scripts/held_help.py <draft.md>      one draft, whatever its state
It writes nothing and calls no connector. Each reason carries the words of the check that raised it (the verifier's must_fix line, the gatekeeper's flag,
the gate below), then "Add:" (what the CSM can supply) and "Re-run:" (the command that checks it again). It never edits a draft and never suggests
changing a guard file for the agents; the do-not-contact list and the compliance rules are the CSM's to maintain by hand.

The gates below are also what scribe.py applies before it files a draft (gates(...) is imported there), so this help and the filing cannot disagree:
  do-not-contact   the account, the recipient's address or the recipient's domain is on config/do_not_contact.json: never filed
  country          the account has no country on record, or the country has no rule in config/compliance.json: not filed until it has
  gatekeeper       the gatekeeper REJECTED the message (a privacy rule or a ban broken): not filed. A HOLD is still filed as a draft for the CSM, with its flags
                   listed, as before: a hold means "do not send automatically", and a draft in the CSM's own folder is where a held message goes.
"""
import json, sys
from pathlib import Path
from common import ROOT, load_json, accounts

RERUN = "python3 scripts/scribe.py"

def _recipients(to):
    items = to if isinstance(to, (list, tuple)) else str(to or "").replace(";", ",").split(",")
    return [x.strip().lower() for x in items if x and "@" in x]

def gates(draft):
    """Reasons a verified draft must not be filed: [{code, words, add, rerun}]. draft: {account_id, to, gatekeeper, flags}. Reads config and the account record only."""
    out = []; aid = draft.get("account_id") or ""
    dnc = load_json("config/do_not_contact.json", {}) or {}
    ids = set(dnc.get("account_ids") or []); mails = {e.lower() for e in dnc.get("emails") or []}; doms = {d.lower().lstrip("@") for d in dnc.get("domains") or []}
    for r in _recipients(draft.get("to")) or [""]:
        hit = ("the account is on the do-not-contact list" if aid in ids else "the recipient's address is on the do-not-contact list" if r and r in mails
               else "the recipient's domain is on the do-not-contact list" if r and r.split("@")[-1] in doms else "")
        if hit:
            out.append({"code": "do-not-contact", "words": f"{hit} (config/do_not_contact.json)",
                        "add": "Nothing to add. That list is kept by the CSM by hand; if the entry is out of date the CSM removes it, otherwise this message is not filed.", "rerun": RERUN}); break
    acc = (accounts() or {}).get(aid) or {}; country = acc.get("country"); comp = (load_json("config/compliance.json", {}) or {}).get("countries") or {}
    if not country:
        out.append({"code": "country", "words": "no country on the account record",
                    "add": "Add the country to the account in your CRM export, spelled as your other accounts have it, and ingest again; or ask the CSM which country the account is in.", "rerun": f"python3 scripts/ingest.py, then {RERUN}"})
    elif country not in comp or str(country).startswith("_"):
        out.append({"code": "country", "words": f"country '{country}' has no rule in config/compliance.json",
                    "add": f"Add a rule for '{country}' to config/compliance.json (a person edits that file), spelled as on the record.", "rerun": RERUN})
    if str(draft.get("gatekeeper") or "").startswith("reject"):
        flags = [str(f) for f in draft.get("flags") or []][:3]
        out.append({"code": "gatekeeper", "words": "the send-gatekeeper rejected it: " + ("; ".join(flags) if flags else "no flag recorded"),
                    "add": "Rewrite the message so the flagged problem is gone (the drafter does this); a rejected message is never filed as it stands.", "rerun": "draft again, then the verifier and the gatekeeper, then " + RERUN})
    return out

def reasons(s, held_too=True):
    """Every reason one drafts_status() row is not filed (or is filed under a hold). Each: {code, words, add, rerun}."""
    out = []; v = str(s.get("verdict") or "")
    if v == "pass":
        out += gates(s)
        if held_too and str(s.get("gatekeeper") or "").startswith("hold"):
            fl = [str(f) for f in s.get("flags") or []][:3]
            out.append({"code": "gatekeeper-hold", "words": "the send-gatekeeper held it: " + ("; ".join(fl) if fl else "no flag recorded") + " (it is filed as a draft only; nothing is sent)",
                        "add": "Read the flags, edit the draft if you agree, then record what you did.", "rerun": "python3 scripts/record_decision.py <ticket> <sent_unchanged|sent_edited|discarded>"})
        return out
    if v.startswith("unreadable"):
        out.append({"code": "unreadable", "words": v, "add": "The draft's header or separator is broken; the drafter writes it again.", "rerun": f"python3 scripts/draft_checks.py {s['draft']}"})
    elif v == "edited after verification":
        out.append({"code": "edited", "words": "the draft changed after the verifier passed it, so that pass no longer counts", "add": "Nothing to add: ask for it to be verified again.", "rerun": f"python3 scripts/draft_checks.py {s['draft']}, then the evidence-verifier, then {RERUN}"})
    elif v == "not verified":
        out.append({"code": "not-verified", "words": "no verifier verdict is saved beside the draft", "add": "Nothing to add: the evidence-verifier has to read it.", "rerun": f"python3 scripts/draft_checks.py {s['draft']}, then the evidence-verifier, then {RERUN}"})
    else:
        mf = [str(m)[:300] for m in s.get("must_fix") or []][:3]
        out.append({"code": "verifier-" + v, "words": f"the verifier said {v}" + (": " + " | ".join(mf) if mf else "") + ("; it failed twice and was dropped" if s.get("dropped") else ""),
                    "add": "Nothing to add unless the verifier names a missing fact; then add it to the account's data and have the drafter write it again.", "rerun": f"draft again, then the evidence-verifier, then {RERUN}"})
    return out

def main(argv):
    if argv and argv[0] in ("-h", "--help", "help"):          # usage and a clean exit: no draft is read
        print("\n".join(l for l in __doc__.splitlines() if l.startswith("Usage:") or l.startswith("       python3")))
        return 0
    import scribe
    from common import company, today
    day = today().isoformat(); rows = scribe.drafts_status(day, company())
    if argv:
        want = str(Path(argv[0]).resolve().relative_to(ROOT)) if Path(argv[0]).is_absolute() else argv[0]
        rows = [r for r in rows if r["draft"] == want]
        if not rows: print(f"{argv[0]}: not among today's drafts ({day}). Nothing to explain."); return 0
    shown = 0
    for s in rows:
        rs = reasons(s)
        if not rs and not argv: continue
        shown += 1
        print(f"{s['draft']}  to {s.get('to') or 'no recipient'}  ({'filed' if s.get('file_it') else 'NOT filed'})")
        if not rs: print("  Nothing is holding it: it passed the verifier and every gate.")
        for r in rs: print(f"  Held by {r['code']}: {r['words']}\n    Add: {r['add']}\n    Re-run: {r['rerun']}")
    if not shown and not argv: print(f"No held or unfiled draft for {day}.")
    print("Read-only: nothing was changed and nothing was sent.")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

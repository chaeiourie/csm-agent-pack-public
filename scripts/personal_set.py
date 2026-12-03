#!/usr/bin/env python3
"""Save your own name, address and time zone in config/personal.local.json (ignored by version control), so drafts, decks and the digest
sign with your name and not the name in the shared config/company.json. No model, nothing sent.

Usage: python3 scripts/personal_set.py --name "Ada Brook" [--email ada@example.com] [--timezone Europe/Berlin]
       python3 scripts/personal_set.py show

Used by `/setup personal` on a copy that was set up by someone else (a team roll-out) and by the demo, whose outputs would otherwise say
"Prepared by <the demo CSM>". It merges into the file set-up writes (common.personal), keeps the exports folder, and never touches
config/csm_identity.local.json: the safety guard trusts only the address you confirm with scripts/confirm_csm_email.py.
"""
import json, re, sys
from zoneinfo import ZoneInfo
from common import ROOT, PERSONAL, personal, flag

def clean(v, what, limit):
    v = " ".join(str(v).split())
    if not v or len(v) > limit or re.search(r"[<>{}\[\]`\\]", v): sys.exit(f"STOP: {what} must be plain text of at most {limit} characters. Nothing was saved.")
    return v

def main(a):
    if a[:1] == ["show"] or not a:
        p = personal(); c = p.get("csm") or {}
        print("Your own settings: " + (", ".join(f"{k} {c[k]}" for k in ("name", "email", "timezone") if c.get(k)) or "none saved (outputs use the name in config/company.json)")); return
    new = {}
    if flag(a, "--name"): new["name"] = clean(flag(a, "--name"), "the name", 80)
    if flag(a, "--email"):
        e = clean(flag(a, "--email"), "the address", 120)
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e): sys.exit("STOP: that does not look like an email address. Nothing was saved.")
        new["email"] = e
    if flag(a, "--timezone"):
        tz = clean(flag(a, "--timezone"), "the time zone", 60)
        try: ZoneInfo(tz)
        except Exception: sys.exit(f"STOP: {tz!r} is not a time zone name such as Europe/Berlin. Nothing was saved.")
        new["timezone"] = tz
    if not new: sys.exit(__doc__)
    path = ROOT / PERSONAL
    try: d = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError: d = {}
    if not isinstance(d, dict): d = {}
    d.setdefault("_about", "Your own settings. Ignored by version control, so updates to the pack never overwrite it and it is never committed. Read over config/company.json by scripts/common.py. The email is shown in drafts and the digest; the safety guard trusts only the address you confirm with scripts/confirm_csm_email.py.")
    csm = d.get("csm") if isinstance(d.get("csm"), dict) else {}
    d["csm"] = {**csm, **new}
    path.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Saved in config/personal.local.json: " + ", ".join(f"{k} {v}" for k, v in new.items()) + ". Drafts, decks and the digest use it from now on.")
    if "email" in new: print("The safety guard does not read this address. To let it treat the address as yours: python3 scripts/confirm_csm_email.py (once, in a terminal).")

if __name__ == "__main__":
    main(sys.argv[1:])

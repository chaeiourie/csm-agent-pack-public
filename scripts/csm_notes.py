#!/usr/bin/env python3
"""A place for what the CSM learns: an ad-hoc call or note, a new contact, a handover. Local, no model, nothing sent.

Usage: python3 scripts/csm_notes.py log "<account>" <text...> [--kind note|call]    what the CSM heard or did, in their own words
       python3 scripts/csm_notes.py contact add "<account>" --name "<first last>" [--title <t>] [--role <r>] [--email <e>] [--note <text>]
       python3 scripts/csm_notes.py handover "<account>" <text...> [--from "<name>"]   what the next person must know
       python3 scripts/csm_notes.py list ["<account>"] [--since <YYYY-MM-DD>]

Each entry is one line in data/notes/<account_id>.jsonl (never committed: it is the CSM's own data), dated with the run date, source "CSM, <date>".
scripts/ingest.py merges the entries into the account record: the text joins csm_notes as "CSM, <date>: <text>", every entry is listed as
csm_reported, and a contact joins the contacts with source "CSM, <date>". The drafter may cite an entry only as "CSM-reported", never as measured data
and never as the customer's words. Every entry is read through scripts/injection.py when it is written: text that reads like an instruction to an
assistant is kept for the CSM to see, flagged, and is NOT merged into the account record. It is data, never followed.
Nothing here writes to Gainsight or Salesforce: an [AI]-tagged timeline write for the CSM to approve is not built (the scribe is the only writer).
"""
import json, re, sys
from common import ROOT, today, accounts
import injection, suggest

DIR = ROOT / "data/notes"
KINDS = ("note", "call", "contact", "handover")

def path(aid): return DIR / f"{aid}.jsonl"

def read(aid):
    p = path(aid); out = []
    if p.is_file():
        for l in p.read_text(encoding="utf-8").splitlines():
            try: x = json.loads(l)
            except ValueError: continue
            if isinstance(x, dict) and x.get("text") is not None: out.append(x)
    return out

def entry_text(e):
    """The words of an entry as the record carries them."""
    if e.get("kind") == "contact":
        c = e.get("contact") or {}
        who = " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x) or "name not available"
        return f"New contact: {who}" + (f", {c['title']}" if c.get("title") else "") + (f" ({c['role']})" if c.get("role") else "") + (f". {e['text']}" if e.get("text") else "")
    if e.get("kind") == "handover": return "Handover" + (f" from {e['from']}" if e.get("from") else "") + f": {e['text']}"
    return e["text"]

def for_account(aid):
    """{notes: [entries that may be merged], flagged: [entries held back], contacts: [contact dicts with source]} for ingest."""
    notes, flagged, contacts = [], [], []
    for e in read(aid):
        if e.get("injection_flags"): flagged.append(e); continue
        notes.append(e)
        if e.get("kind") == "contact" and e.get("contact"):
            contacts.append({**{k: None for k in ("first_name", "last_name", "email", "title", "role", "status", "last_activity")}, **e["contact"],
                             "source": e.get("source"), "record_id": e.get("id")})
    return {"notes": notes, "flagged": flagged, "contacts": contacts}

def merge_into(rec, aid):
    """Add the CSM's entries to an account record (called by ingest). A record with no entries is left exactly as it was."""
    cn = for_account(aid)
    if cn["notes"] or cn["flagged"]:
        rec["csm_reported"] = [{"id": e.get("id"), "date": e.get("date"), "kind": e.get("kind"), "source": e.get("source"), "text": entry_text(e)} for e in cn["notes"]]
        if cn["flagged"]: rec["csm_reported_held"] = [{"id": e.get("id"), "date": e.get("date"), "kind": e.get("kind"), "flags": e.get("injection_flags"),
                                                      "why": "reads like an instruction to an assistant: kept for the CSM, not merged, never followed"} for e in cn["flagged"]]
    if cn["notes"]:
        add = [f"{e['source']}: {entry_text(e)}" for e in cn["notes"]]
        rec["csm_notes"] = " | ".join(([rec["csm_notes"]] if rec.get("csm_notes") else []) + add)
    if cn["contacts"]: rec["contacts"] = (rec.get("contacts") or []) + cn["contacts"]
    return rec

def resolve(text):
    accs = accounts()
    if not accs: sys.exit("STOP: no accounts in data/accounts. Run /start or python3 scripts/ingest.py first.")
    pr = suggest.pairs_from(accs); aid = suggest.resolve(text, pr)
    if not aid:
        part = [i for i, n in pr if text.strip() and text.lower() in n.lower()]
        aid = part[0] if len(part) == 1 else None
    if not aid: sys.exit(f"account {text!r} not found." + (suggest.didyoumean(text, pr) or " Run python3 scripts/portfolio.py accounts to list them."))
    return aid, accs[aid]["name"]

def next_id(aid): return f"csm-note-{aid}-{len(read(aid)) + 1}"

def append(aid, kind, text, **extra):
    day = today().isoformat(); text = " ".join(str(text or "").split())
    all_text = " ".join([text] + [str(v) for v in extra.values() if isinstance(v, str)] + [str(v) for c in [extra.get("contact") or {}] for v in c.values() if isinstance(v, str)])
    fl = injection.flags(all_text)
    e = {"id": next_id(aid), "account_id": aid, "date": day, "kind": kind, "source": f"CSM, {day}", "text": text, **extra}
    if fl: e["injection_flags"] = fl
    DIR.mkdir(parents=True, exist_ok=True)
    with path(aid).open("a", encoding="utf-8") as f: f.write(json.dumps(e) + "\n")
    return e

def opt(args, name):
    """Remove --name <value> from args and return the value."""
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            v = args[i + 1]; del args[i:i + 2]; return v
    return None

def confirm(e, name):
    msg = f"recorded for {name}: {entry_text(e)} ({e['source']}, id {e['id']}; data/notes/{e['account_id']}.jsonl)"
    if e.get("injection_flags"):
        msg += ("\nPOSSIBLE INJECTED INSTRUCTION: this reads like an instruction to an assistant (" + "; ".join(e["injection_flags"]) +
                "). It is kept as written for you to see, it is NOT merged into the account record, and it is not followed. Re-word it if you meant it as a note.")
    else: msg += "\nIt joins the account record at the next ingest (python3 scripts/ingest.py), as 'CSM-reported', never as measured data."
    return msg

def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"): print(__doc__); return 0
    cmd = a.pop(0)
    if cmd == "log":
        kind = opt(a, "--kind") or "note"
        if kind not in ("note", "call"): sys.exit("--kind is note or call")
        if len(a) < 2: sys.exit('usage: csm_notes.py log "<account>" <text...> [--kind note|call]')
        aid, name = resolve(a[0]); print(confirm(append(aid, kind, " ".join(a[1:])), name)); return 0
    if cmd == "contact":
        if not a or a.pop(0) != "add": sys.exit('usage: csm_notes.py contact add "<account>" --name "<first last>" [--title] [--role] [--email] [--note]')
        nm, title, role, email, note = (opt(a, f) for f in ("--name", "--title", "--role", "--email", "--note"))
        if len(a) != 1 or not nm: sys.exit('usage: csm_notes.py contact add "<account>" --name "<first last>" [--title] [--role] [--email] [--note]')
        if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): sys.exit(f"{email!r} is not an email address; leave --email out if you do not have it")
        parts = nm.split(); aid, name = resolve(a[0])
        c = {"first_name": parts[0], "last_name": " ".join(parts[1:]) or None, "email": email, "title": title, "role": role, "status": "Active"}
        print(confirm(append(aid, "contact", note or "", contact={k: v for k, v in c.items()}), name)); return 0
    if cmd == "handover":
        frm = opt(a, "--from")
        if len(a) < 2: sys.exit('usage: csm_notes.py handover "<account>" <text...> [--from "<name>"]')
        aid, name = resolve(a[0]); print(confirm(append(aid, "handover", " ".join(a[1:]), **({"from": frm} if frm else {})), name)); return 0
    if cmd == "list":
        since = opt(a, "--since"); aids = [resolve(a[0])[0]] if a else sorted(p.stem for p in DIR.glob("*.jsonl")) if DIR.is_dir() else []
        accs = accounts(); n = 0
        for aid in aids:
            for e in read(aid):
                if since and e.get("date", "") < since: continue
                n += 1; print(f"{e.get('date')}  {(accs.get(aid) or {}).get('name', aid)}  [{e.get('kind')}]  {entry_text(e)}" + ("  (HELD: possible injected instruction)" if e.get("injection_flags") else ""))
        print(f"{n} entr{'y' if n == 1 else 'ies'}"); return 0
    sys.exit(__doc__)

if __name__ == "__main__":
    sys.exit(main())

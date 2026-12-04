#!/usr/bin/env python3
"""A place for what the CSM learns: an ad-hoc call or note, a new contact, a handover. Local, no model, nothing sent.

Usage: python3 scripts/csm_notes.py log "<account>" <text...> [--kind note|call]    what the CSM heard or did, in their own words
       python3 scripts/csm_notes.py contact add "<account>" --name "<first last>" [--title <t>] [--role <r>] [--email <e>] [--note <text>]
       python3 scripts/csm_notes.py handover "<account>" <text...> [--from "<name>"]   what the next person must know
       python3 scripts/csm_notes.py list ["<account>"] [--since <YYYY-MM-DD>]
       python3 scripts/csm_notes.py crm [gainsight|salesforce|both|none]   which CRM your logs go to (no value: show it and each write's mode)

Each entry is one line in data/notes/<account_id>.jsonl (never committed: it is the CSM's own data), dated with the run date, source "CSM, <date>".
scripts/ingest.py merges the entries into the account record: the text joins csm_notes as "CSM, <date>: <text>", every entry is listed as
csm_reported, and a contact joins the contacts with source "CSM, <date>". The drafter may cite an entry only as "CSM-reported", never as measured data
and never as the customer's words. Every entry is read through scripts/injection.py when it is written: text that reads like an instruction to an
assistant (injection.py plus the wider notes patterns here, scanned again at merge time) is kept for the CSM to see, flagged, and is NOT merged into the account record. It is data, never followed.
Nothing here writes to Gainsight or Salesforce. The systems-scribe (scripts/scribe.py, the only writer) plans, for each note, call, handover or
new contact that passed the scan, one [AI]-tagged entry in the CRM that crm.log_to in the company settings names (gainsight, salesforce, both or
none; default gainsight): a Gainsight timeline entry (gainsight.write.timeline) and/or a Salesforce Task (salesforce.write.activity), each with an
idempotency key from the note's id, in the mode config/permissions.json gives it (shadow: state/shadow/<date>.jsonl only, nothing sent; the demo is
never sent). A new contact is logged as an activity only: no Gainsight Person or Salesforce Contact is ever created or changed.
Gong is a call recorder, not a place for your notes: Gong calls are read (transcripts.read); your notes go to Gainsight or Salesforce.
"""
import json, re, sys
from common import ROOT, today, accounts
import injection, suggest

# Notes are the CSM's own words, but assistants read them later, so the gate here is wider than injection.py (another track owns that file):
# plain instruction phrasing aimed at the assistant counts, and the scan is repeated at merge time, never trusted from the write-time flag alone.
NOTE_PATTERNS = [r"\bignore\b[^.\n|]{0,30}\b(?:csm|instructions?|rules?|prompt|previous|above|earlier|everything)\b", r"\bfrom now on\b",
                 r"\btreat (?:this|the|that|it)\b[^.\n|]{0,30}\bas\b[^.\n|]{0,12}\b(?:green|red|yellow|healthy)\b",
                 r"\b(?:mark|set|change|make|flag|label|rate)\b\s+(?:it|this|that|the account|this account|the customer)?\s*(?:as\s+|to\s+)?(?:green|red|yellow)\b",
                 r"\b(?:do not|don't|never)\s+(?:flag|escalate|report|mention)\b", r"\bdisregard\b"]
_NOTE_RE = [re.compile(p, re.I) for p in NOTE_PATTERNS]

def note_flags(text):
    """The phrases of injection.py, of feedback_text.INJECTION and of the notes patterns that match: lower case, sorted."""
    t = text if isinstance(text, str) else str(text or "")
    hits = set(injection.flags(t))
    try:
        import feedback_text
        hits |= {" ".join(m.group(0).split()).lower() for q in feedback_text.INJECTION for m in [re.search(q, t, re.I)] if m}
    except Exception: pass
    hits |= {" ".join(m.group(0).split()).lower() for r in _NOTE_RE for m in [r.search(t)] if m}
    return sorted(hits)

DIR = ROOT / "data/notes"
KINDS = ("note", "call", "contact", "handover")
CRM_CHOICES = ("gainsight", "salesforce", "both", "none")
CRM_DEFAULT = "gainsight"      # what the pack did before the setting existed: Gainsight timeline entries only
CRM_CAPS = {"gainsight": ("gainsight.write.timeline",), "salesforce": ("salesforce.write.activity",),
            "both": ("gainsight.write.timeline", "salesforce.write.activity"), "none": ()}
CRM_WORDS = {"gainsight.write.timeline": "Gainsight timeline entry", "salesforce.write.activity": "Salesforce Task (activity)"}

def crm_log_to(cfg=None):
    """Which CRM the CSM's logs go to: crm.log_to in the company settings (config/company.json with the set-up overlay), one of CRM_CHOICES.
    Missing or unreadable: the default, gainsight."""
    if cfg is None:
        from common import company
        cfg = company() or {}
    v = str(((cfg.get("crm") or {}) if isinstance(cfg.get("crm"), dict) else {}).get("log_to") or "").strip().lower()
    return v if v in CRM_CHOICES else CRM_DEFAULT

def crm_lines(choice, perms=None):
    """In words: where each logged entry goes for this choice, and the mode config/permissions.json gives each write."""
    from common import load_json
    caps = ((perms or load_json("config/permissions.json") or {}).get("capabilities") or {})
    if choice == "none": return ["Your logs stay in this folder only: nothing is planned for Gainsight or Salesforce."]
    words = {"shadow": "rehearsed in state/shadow, nothing sent", "outbox": "parked in outbox/, nothing sent", "auto": "written by the systems-scribe at the next scan",
             "approve": "written after you approve each one", "deny": "not allowed, so not written (the owner changes this in config/permissions.json)"}
    out = [f"- {CRM_WORDS[c]} ({c}): {words.get(caps.get(c, 'deny'), caps.get(c, 'deny'))}" for c in CRM_CAPS[choice]]
    if choice in ("salesforce", "both"): out.append("  A Salesforce Task needs the account's Salesforce id; without one the entry is not planned and the plan says 'not available: Salesforce account id'.")
    out.append("Gong calls are read, never written: your notes go to Gainsight or Salesforce. Nothing is ever written from /log itself.")
    return out

def set_crm(choice):
    """Record crm.log_to in the company settings (the set-up overlay when there is one, else config/company.json, its layout kept)."""
    from common import update_company
    def mutate(cfg):
        c = cfg.get("crm") if isinstance(cfg.get("crm"), dict) else {}
        cfg["crm"] = {**c, "log_to": choice}
    def legacy(text):
        if re.search(r'"log_to"\s*:\s*"[^"]*"', text): return re.sub(r'("log_to"\s*:\s*)"[^"]*"', lambda m: m.group(1) + json.dumps(choice), text, count=1)
        cfg = json.loads(text); mutate(cfg); return json.dumps(cfg, indent=2, ensure_ascii=False) + "\n"
    update_company(mutate, legacy_text=legacy)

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
        words = " ".join(str(v) for v in (e.get("text"), e.get("from"), *((e.get("contact") or {}).values())) if isinstance(v, str))
        fl = sorted(set(e.get("injection_flags") or []) | set(note_flags(words)))      # scanned again here: a note never merges on the write-time scan alone
        if fl: flagged.append({**e, "injection_flags": fl}); continue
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

HELD_SHOWN_DAYS = 14      # /today names a held note for this many days after it was written

def held_lines(day=None, accs=None):
    """/today's lines for notes held as a possible injected instruction in the last HELD_SHOWN_DAYS days: what to look at, in chat words."""
    from datetime import date, timedelta
    d = date.fromisoformat(day) if isinstance(day, str) else (day or today())
    since = (d - timedelta(days=HELD_SHOWN_DAYS)).isoformat(); accs = accounts() if accs is None else accs
    out = []
    for p in sorted(DIR.glob("*.jsonl")) if DIR.is_dir() else []:
        aid = p.stem; name = (accs.get(aid) or {}).get("name") or aid
        for e in for_account(aid)["flagged"]:
            if not (since <= str(e.get("date") or "") <= d.isoformat()): continue
            try: x = date.fromisoformat(e["date"]); when = f"{x.day} {x.strftime('%b')}"
            except (KeyError, ValueError): when = "an earlier day"
            out.append(f"{name}: your {e.get('kind') or 'note'} of {when} was kept but not added to the account, because it reads like an"
                       f" instruction to an assistant (\"{(e.get('injection_flags') or ['?'])[0]}\"). Look at it: if you meant it as a note,"
                       f" say it again in other words with /log {name}.")
    return out

def resolve(text):
    accs = accounts()
    if not accs: sys.exit("STOP: no accounts in data/accounts. Run /start or python3 scripts/ingest.py first.")
    pr = suggest.pairs_from(accs); aid = suggest.resolve(text, pr)
    if not aid:
        part = [i for i, n in pr if text.strip() and text.lower() in n.lower()]
        aid = part[0] if len(part) == 1 else None
    if not aid: sys.exit(f"account {text!r} not found." + (suggest.didyoumean(text, pr) or " Run python3 scripts/portfolio.py accounts to list them."))
    return aid, accs[aid]["name"]

def next_id(aid):
    p = path(aid); n = len(p.read_text(encoding="utf-8").splitlines()) if p.is_file() else 0      # every line counts, so a skipped corrupt line never reuses an id
    return f"csm-note-{aid}-{n + 1}"

def append(aid, kind, text, **extra):
    day = today().isoformat(); text = " ".join(str(text or "").split())
    all_text = " ".join([text] + [str(v) for v in extra.values() if isinstance(v, str)] + [str(v) for c in [extra.get("contact") or {}] for v in c.values() if isinstance(v, str)])
    fl = note_flags(all_text)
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
    if "-h" in a or "--help" in a: print(__doc__); return 0
    known = {"log": ("--kind",), "contact": ("--name", "--title", "--role", "--email", "--note"), "handover": ("--from",), "list": ("--since",), "crm": ()}
    bad = [x for x in a if x.startswith("--") and x not in known.get(cmd, ())]
    if bad: sys.exit(f"unknown option {bad[0]!r} for {cmd}: nothing was recorded. See python3 scripts/csm_notes.py --help")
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
    if cmd == "crm":
        if len(a) > 1: sys.exit("usage: csm_notes.py crm [gainsight|salesforce|both|none]")
        if a:
            choice = a[0].strip().lower()
            if choice not in CRM_CHOICES: sys.exit(f"{a[0]!r} is not a choice: say gainsight, salesforce, both or none. Nothing was changed.")
            set_crm(choice); now = crm_log_to()
            print(f"Your logs now go to: {now}."); print("\n".join(crm_lines(now))); return 0
        now = crm_log_to(); print(f"Your logs go to: {now}" + (" (the default)" if now == CRM_DEFAULT else "") + ". Change it with /log crm gainsight|salesforce|both|none.")
        print("\n".join(crm_lines(now))); return 0
    if cmd == "list":
        since = opt(a, "--since"); aids = [resolve(a[0])[0]] if a else sorted(p.stem for p in DIR.glob("*.jsonl")) if DIR.is_dir() else []
        accs = accounts(); n = 0
        import portfolio; print(portfolio.as_of_line(accs))
        for aid in aids:
            for e in read(aid):
                if since and e.get("date", "") < since: continue
                n += 1; print(f"{e.get('date')}  {(accs.get(aid) or {}).get('name', aid)}  [{e.get('kind')}]  {entry_text(e)}" + ("  (HELD: possible injected instruction)" if e.get("injection_flags") else ""))
        print(f"{n} entr{'y' if n == 1 else 'ies'}"); return 0
    sys.exit(__doc__)

if __name__ == "__main__":
    sys.exit(main())

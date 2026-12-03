#!/usr/bin/env python3
"""The AE hand-off record for an expansion: what, why, evidence, the ask, the due date, plus a copy-for-AE export. No model. Sends nothing,
writes nothing to Salesforce (the pack has no write access there); the CSM pastes the export into an email or a Salesforce note.

Usage: python3 scripts/ae_handoff.py create "<account>" --what "<text>" --ask "<text>" [--due YYYY-MM-DD] [--play <play>] [--action <action id>]
       python3 scripts/ae_handoff.py show "<account>"
       python3 scripts/ae_handoff.py export "<account>"      the text to copy to the AE

Stored in reviews/ae_handoffs.jsonl (append-only; newest per account wins). "Why" and "evidence" come from the account's open action (the
--action id, else the open expansion action for the --play, else the top open expansion action); licence-overage figures from scripts/roi.py
(play licence-true-up). Refused: any price, discount, term, roadmap or SLA wording in --what or --ask (CLAUDE.md never-rule 5).
"""
import json, re, sys
from common import ROOT, company, today, load_json, read_jsonl, flag
import risk_register, plain, owners

STORE = "reviews/ae_handoffs.jsonl"
NA = "not available"

def banned(text):
    cfg = company(); words = (cfg.get("drafts") or {}).get("banned_phrases") or []
    extra = ["term", "contract length", "quote", "renewal price", "roadmap"]
    low = " ".join(str(text).lower().split())
    return [w for w in list(words) + extra if re.search(r"(?<![a-z])" + re.escape(w.lower()) + r"(?![a-z])", low) and w not in ("risk score", "risk band", "health score", "our AI")]

def pick_action(aid, play=None, action_id=None):
    q = load_json("actions/queue.json") or {}
    acts = [x for x in q.get("actions", []) if x.get("account_id") == aid and x.get("state") == "open"]
    if action_id: return next((x for x in acts if x.get("action_id") == action_id), None)
    if play: acts = [x for x in acts if x.get("play") == play]
    else: acts = [x for x in acts if str(x.get("agent")) == "expansion-scout"]
    return sorted(acts, key=lambda x: x.get("rank") or 10**6)[0] if acts else None

def create(argv):
    names = {flag(argv, k) for k in ("--what", "--ask", "--due", "--play", "--action")}
    aid, name = risk_register.resolve(" ".join(a for a in argv if not a.startswith("--") and a not in names))
    what, ask = flag(argv, "--what"), flag(argv, "--ask")
    if not what or not ask: raise SystemExit("STOP: give --what and --ask. Nothing recorded.")
    bad = banned(what + " " + ask)
    if bad: raise SystemExit(f"STOP: the hand-off text contains {bad}. The pack never promises or states price, discount, term or roadmap; the AE owns that conversation. Reword and run again. Nothing recorded.")
    due = flag(argv, "--due")
    if due:
        from datetime import date
        try: date.fromisoformat(due)
        except ValueError: raise SystemExit(f"STOP: --due must be YYYY-MM-DD, not {due!r}. Nothing recorded.")
    act = pick_action(aid, flag(argv, "--play"), flag(argv, "--action"))
    a = load_json(f"data/accounts/{aid}.json") or {}
    rec = {"date": today().isoformat(), "account_id": aid, "account_name": name, "ae": a.get("ae_owner") or NA, "what": what.strip(), "ask": ask.strip(), "due": due or "not set",
           "why": plain.summary(act.get("summary", "")) if act else NA, "play": (act or {}).get("play") or flag(argv, "--play") or NA, "action_id": (act or {}).get("action_id"),
           "evidence": [{k: e.get(k) for k in ("source", "record_id", "date", "quote")} for e in ((act or {}).get("evidence") or [])[:3]],
           "renewal": plain.renewal_text(plain.renewal(aid))}
    if rec["play"] == "licence-true-up":
        import roi
        rec["roi"] = roi.case(aid, "licence-true-up")
    p = ROOT / STORE; p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f: f.write(json.dumps(rec) + "\n")
    return rec

def latest(aid):
    rows = [e for e in read_jsonl(STORE) if e.get("account_id") == aid]
    return rows[-1] if rows else None

def export(r):
    L = [f"Hand-off to {r['ae']}: {r['account_name']}", f"Date: {r['date']}. Renewal: {r['renewal']}.", f"What: {r['what']}", f"Why: {r['why']}"]
    for e in r["evidence"]: L.append(f"Evidence: {e.get('source')} {e.get('record_id')} {e.get('date')}" + (f": \"{e['quote']}\"" if e.get("quote") else ""))
    roi = r.get("roi")
    if roi and not roi.get("error"): L.append(f"Licence overage: {roi['summary']}")
    elif roi: L.append(f"Licence overage figures: {NA} ({roi['error']})")
    L += [f"Ask of you: {r['ask']}", f"Due: {r['due']}", "No price, discount or term has been discussed or promised with the customer."]
    return "\n".join(L) + "\n"

def main(argv):
    if not argv or any(a in ("-h", "--help") for a in argv): print(__doc__); return 0 if argv else 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "create": r = create(rest); print("Recorded.\n\n" + export(r), end=""); return 0
    if cmd in ("show", "export"):
        aid, _ = risk_register.resolve(" ".join(a for a in rest if not a.startswith("--"))); r = latest(aid)
        if not r: print("No AE hand-off on record for this account."); return 0
        print(export(r), end="") if cmd == "export" else print(json.dumps(r, indent=1)); return 0
    print("STOP: unknown command. create | show | export"); return 2

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

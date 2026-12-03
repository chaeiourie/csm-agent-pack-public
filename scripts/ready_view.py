#!/usr/bin/env python3
"""One screen per draft, for the CSM: who it goes to, the subject, the body, what to check before sending, and what the checks said, in plain words.

Usage: python3 scripts/ready_view.py [--account <id>] [--day <YYYY-MM-DD>]
  -> drafts/<day>/ready/<account-name>-<recipient>-<what>.md, one per draft or internal note, and drafts/<day>/ready/index.md listing them.
The draft files themselves (json header, ---, body) and their machine files (.checks.json, .verdict.json, .facts.json, .review.json ...) stay where
they are, for the agents and the scripts; the ready/ folder holds only pages a person reads, named by account name and recipient, never a record id.
An internal note's page opens with an INTERNAL banner, and splits the note to its reader from the CSM's own checklist.
Nothing here sends anything: a draft email's page carries a link that opens a new message in the CSM's own mail app, only once the
evidence-verifier passed it. White-glove mail and internal notes are never sent by the pack. The daily scan, /prep and write_verdict.py run it.
"""
import sys
from urllib.parse import quote
from common import ROOT, today, flag
from common import plural as count_noun
import draft_lib

INTERNAL_BANNER = "> **INTERNAL: not for the customer.** For {who} only. Never forward it to anyone at {account}."

def low(t): return t[:1].lower() + t[1:]

def page(s):
    L = [f"# {s['kind']}: {s['account_name']}", ""]
    if s["internal"]: L += [INTERNAL_BANNER.format(who=s["recipient"], account=s["account_name"]), ""]
    L += [f"**To:** {s['recipient']}  ", f"**Subject:** {s['subject'] or 'not available'}  ", f"**Status:** {s['verdict_words']}"]
    if s.get("gatekeeper"): L += [f"  \n**Send check:** {s['gatekeeper']}"]
    L.append("")
    if s["failures"]: L += ["## What the check found", ""] + [f"{i}. {f}" for i, f in enumerate(s["failures"], 1)] + [""]
    L += ["## Before you send, check", ""] + ([f"- [ ] {c}" for c in s["must_check"]] or ["- [ ] Nothing was listed: read it once as the customer would."]) + [""]
    if s["internal"]:
        note, steps = draft_lib.split_internal(s["body"])
        L += [f"## The note, to {s['recipient']}", "", note, ""]
        if steps: L += ["## Your checklist (for you, not part of the note)", ""] + steps + [""]
    else:
        L += ["## The email", "", s["body"], ""]
    if s.get("deck"): L += [f"Deck: {s['deck']}", ""]
    L += ["## Next step", ""]
    if s["internal"]: L.append(f"Copy the note into a message to {s['recipient']} yourself; the pack never sends it.")
    elif s["verdict"] == "checked":
        L.append(f"Tick the checks above, then send it yourself from your own mail. "
                 f"[Open it as a new message in your mail app](mailto:{quote(s['email'] or '')}?subject={quote(s['subject'])}&body={quote(s['body'])})"
                 + (" (white glove: the pack never sends it)" if s.get("segment") == "white_glove" else "")
                 + (" The send-gatekeeper held it from automatic sending, so the decision is yours." if s.get("gatekeeper", "") and s["gatekeeper"].startswith("Held") else ""))
    else: L.append("Not ready to send. Fix what the check found or ask me for a new draft; the send link appears once the check passes.")
    L += ["", f"Draft file (for the agents): {s['path']}"]
    return "\n".join(L).rstrip() + "\n"

def build(day=None, account=None):
    day = day or today().isoformat(); out = ROOT / f"drafts/{day}/ready"; rows = []
    for p in sorted((ROOT / f"drafts/{day}").glob("*.md")) if (ROOT / f"drafts/{day}").is_dir() else []:
        if not draft_lib.is_draft_file(p): continue
        s = draft_lib.draft_summary(p)
        if not s or (account and s["account_id"] != account): continue
        out.mkdir(parents=True, exist_ok=True); (out / s["ready_name"]).write_text(page(s), encoding="utf-8"); rows.append(s)
    if out.is_dir():
        alls = [draft_lib.draft_summary(p) for p in sorted((ROOT / f"drafts/{day}").glob("*.md")) if draft_lib.is_draft_file(p)]
        alls = [s for s in alls if s]
        order = {"checked": 0, "held": 1, "failed": 2, "not_checked": 3, "dropped": 4}
        idx = [f"# Drafts for {day}", "", "One page per draft: who it is for, what to check, what the checks said. Ready ones first.", ""]
        for s in sorted(alls, key=lambda s: (order.get(s["verdict"], 9), s["account_name"])):
            idx.append(f"- [{s['account_name']}: {low(s['kind'])} to {s['recipient_name']}]({s['ready_name']}): {s['verdict_words']}"
                       + (f" {count_noun(len(s['must_check']), 'thing')} to check." if s["must_check"] else ""))
        (out / "index.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    return day, rows

def one(path):
    """Rebuild the page of one draft (write_verdict.py calls it after a verdict). Never raises."""
    try:
        from pathlib import Path
        p = Path(path); day = p.parent.name; s = draft_lib.draft_summary(p)
        if s: build(day, s["account_id"])
    except Exception: pass

if __name__ == "__main__":
    if any(a in ("-h", "--help") for a in sys.argv[1:]): sys.exit(__doc__)
    day, rows = build(flag(sys.argv, "--day"), flag(sys.argv, "--account"))
    if not rows: print(f"No drafts filed under drafts/{day}" + (f" for {flag(sys.argv, '--account')}" if flag(sys.argv, "--account") else "") + "."); sys.exit(0)
    print(f"{count_noun(len(rows), 'ready page')} in drafts/{day}/ready/ (index: drafts/{day}/ready/index.md)")
    for s in rows: print(f"  {s['account_name']}: {low(s['kind'])} to {s['recipient_name']}: {s['verdict_words']} -> drafts/{day}/ready/{s['ready_name']}")

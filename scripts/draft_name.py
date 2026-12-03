#!/usr/bin/env python3
"""The file name of a draft, a deck or an internal note, made from the play and the action id (WI-14). No model.

The OQ UAT saw the same draft get three different file names across runs (-accounting-sync, -accounting-sync-renewal,
-accounting-sync-reconnect), so a rerun could not be compared with the last one and a stale file could sit beside a new one.
The name is now worked out here, never chosen by the drafter:
  customer draft   drafts/<day>/<account_id>-<play>-<trigger>-<date>.md  (the lead action's play, then its action id after act-<account>-)
  deck             decks/<day>/<account_id>-<play>-<trigger>-<date>.deck.json
  internal note    drafts/<day>/<account_id>-internal-<audience>.md      (one note per audience)

Usage: python3 scripts/draft_name.py <action_id>                          the customer draft's path
       python3 scripts/draft_name.py <action_id> --deck                   the deck spec's path
       python3 scripts/draft_name.py <action_id> --internal <audience>    the internal note's path (ae, support, marketing, self)
       python3 scripts/draft_name.py check <draft.md>                     exit 1 when the file's name is not the one its header's first
                                                                          action id gives
"""
import re, sys
from pathlib import Path
from common import ROOT, load_json, today

AUDIENCES = ("ae", "support", "marketing", "self")

def _slug(t): return re.sub(r"[^a-z0-9]+", "-", str(t).lower()).strip("-")

def action(action_id):
    q = load_json("actions/queue.json") or {}
    for a in (q.get("actions") or []) + (q.get("wins") or []) + (q.get("watch") or []):
        if isinstance(a, dict) and a.get("action_id") == action_id: return a
    return None

def stem(action_id, play=None):
    """<account_id>-<play>-<rest of the action id> (act-<account>-<trigger>-<date> gives <trigger>-<date>): the same action always gives the
    same name, and two actions never share one."""
    a = action(action_id)
    if a is None:
        m = re.fullmatch(r"act-(.+?)-([A-Z]-[A-Z0-9]+)-(\d{4}-\d{2}-\d{2})", str(action_id))
        if not m or not play: raise SystemExit(f"STOP: {action_id} is not in actions/queue.json; name the draft from an action the ranking wrote.")
        aid = m.group(1)
    else: aid, play = a["account_id"], a.get("play") or play
    if not play: raise SystemExit(f"STOP: {action_id} has no play.")
    rest = str(action_id)[len(f"act-{aid}-"):] if str(action_id).startswith(f"act-{aid}-") else str(action_id)
    return f"{aid}-{_slug(play)}-{_slug(rest)}"

def path(action_id, kind="email", audience=None, day=None):
    day = day or today().isoformat()
    if kind == "internal":
        if audience not in AUDIENCES: raise SystemExit(f"STOP: audience must be one of {', '.join(AUDIENCES)}.")
        a = action(action_id); aid = a["account_id"] if a else (re.match(r"act-(.+?)-[A-Z]-", str(action_id)) or [None, None])[1]
        if not aid: raise SystemExit(f"STOP: {action_id} is not in actions/queue.json.")
        return f"drafts/{day}/{aid}-internal-{audience}.md"
    if kind == "deck": return f"decks/{day}/{stem(action_id)}.deck.json"
    return f"drafts/{day}/{stem(action_id)}.md"

def check(p):
    """'' when the draft's file name is the one its header gives; else the reason."""
    import draft_lib
    p = Path(p); h, _ = draft_lib.parse_draft(p)
    ids = h.get("action_ids") or []
    if not ids: return "the header has no action_ids, so the name cannot be checked"
    day = p.parent.name
    want = path(ids[0], "internal", h.get("audience"), day) if draft_lib.is_internal_note(h) else f"drafts/{day}/{stem(ids[0], h.get('play'))}.md"
    return "" if p.name == Path(want).name else f"the name is {p.name}; it should be {Path(want).name} (python3 scripts/draft_name.py {ids[0]})"

def main(a):
    if not a or a[0] in ("-h", "--help"): print(__doc__); return 0
    if a[0] == "check" and len(a) == 2:
        why = check(a[1]); print("name ok" if not why else f"NAME {why}"); return 1 if why else 0
    aid = a[0]
    if "--internal" in a:
        i = a.index("--internal"); print(path(aid, "internal", a[i + 1] if len(a) > i + 1 else None)); return 0
    print(path(aid, "deck" if "--deck" in a else "email")); return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

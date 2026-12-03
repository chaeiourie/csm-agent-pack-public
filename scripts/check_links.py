#!/usr/bin/env python3
"""Check every link in a draft or send request: it must be in config/resources.json (not broken,
not a placeholder outside the dummy profile) or on the customer's own site, and written in full.

Usage: python3 scripts/check_links.py <draft.md | send_request.json> [--account <id>]
"""
import json, sys
from pathlib import Path
from common import flag
from common import plural as count_noun
import draft_lib

if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit("usage: check_links.py <draft.md | send_request.json> [--account <id>]")
    p = Path(sys.argv[1]); aid = flag(sys.argv, "--account")
    if p.suffix == ".md": h, body = draft_lib.parse_draft(p); aid = aid or h["account_id"]; text = h["subject"] + "\n" + body
    else:
        req = json.loads(p.read_text(encoding="utf-8")); text = req["subject"] + "\n" + req["body"]
        if not aid:
            md = Path(str(p).replace(".send_request.json", ".md")); aid = draft_lib.parse_draft(md)[0]["account_id"] if md.is_file() else None
    if not aid: sys.exit("cannot tell which account this is for; pass --account <id>")
    bad = draft_lib.link_check(text, aid)
    for b in bad: print(f"LINK: {b}")
    print("links ok" if not bad else f"{count_noun(len(bad), 'link problem')}")
    sys.exit(1 if bad else 0)

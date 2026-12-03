#!/usr/bin/env python3
"""Write the exact message that would be sent, from a draft, so nobody retypes it.

Usage: python3 scripts/make_send_request.py <draft.md>   -> <draft>.send_request.json {"to": [..], "subject", "body"}
Scale accounts only: white-glove mail is never sent, so no send request is ever made for it.
The gatekeeper's release is tied to the hash of this file; any later edit to the draft needs a new review.
"""
import json, sys
from pathlib import Path
from common import load_json
import draft_lib, check_playbooks

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"): sys.exit(__doc__)      # --help prints the usage, never a traceback
    p = Path(sys.argv[1]).resolve(); h, body = draft_lib.parse_draft(p)
    if draft_lib.is_internal_note(h): sys.exit("refused: an internal note is for the CSM or a colleague. It is never a send request.")
    a = load_json(f"data/accounts/{h['account_id']}.json")
    if not a or a["segment"] != "scale" or h.get("segment") != "scale": sys.exit("refused: a send request exists only for a scale account. White-glove mail is a draft a person sends.")
    pb = check_playbooks.load(h.get("play", ""))
    if not pb or pb["message_type"] != "service":
        sys.exit(f"refused: play '{h.get('play')}' is {pb['message_type'] if pb else 'not a known playbook'}, not a service message. Only service messages can ever be proposed for automatic sending; this draft goes to the CSM as a draft.")
    out = Path(str(p)[:-3] + ".send_request.json"); out.write_text(json.dumps(draft_lib.send_request(h, body), indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out.name}: to {h['to']}, subject \"{h['subject']}\"")

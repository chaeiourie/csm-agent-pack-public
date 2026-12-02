#!/usr/bin/env python3
"""Graduate (or demote) a message class for automatic sending. For a person only.

Usage: python3 scripts/graduate.py <class_key> [--code <one-time code>]           e.g. accounting-sync-renewal/v1/en
       python3 scripts/graduate.py --demote <class_key> [--code <one-time code>]

This is the CSM's decision and no agent may take it: without --code the script writes a one-time code
to a file only the person can read (scripts/person_gate.py) and stops; the person runs it again with it. Graduation also requires
a current proposal from scripts/review_outcomes.py (the last 20 held messages of the class sent
unchanged). Even then nothing is sent until legal has signed config/compliance.json, a person
has started auto-send in config/send_policy.json, and the gatekeeper session holds its key.
"""
import json, sys
from datetime import datetime, timezone
from common import ROOT, load_json
import person_gate

argv, code = person_gate.take_code(sys.argv[1:])
args = [a for a in argv if a != "--demote"]; demote = "--demote" in argv
if len(args) != 1: sys.exit("usage: graduate.py [--demote] <class_key> [--code <one-time code>]")
cls = args[0]
p = ROOT / "state/graduated_classes.json"; data = load_json("state/graduated_classes.json") or {"classes": {}}
if demote:
    if cls not in data["classes"]: sys.exit(f"{cls} is not graduated")
else:
    props = (load_json("state/graduation_proposals.json") or {}).get("graduation_proposals", [])
    if cls not in [x["class_key"] for x in props]: sys.exit(f"REFUSED: no current graduation proposal for {cls}. Run scripts/review_outcomes.py; a class qualifies only after its last 20 held messages were sent unchanged.")
verb = "demote" if demote else "graduate"
person_gate.require(f"graduate:{verb}:{cls}", f"{'demoting' if demote else 'graduating'} the class {cls}", f"python3 scripts/graduate.py {'--demote ' if demote else ''}{cls}", code)
if demote: data["classes"].pop(cls)
else: data["classes"][cls] = {"graduated_at": datetime.now(timezone.utc).isoformat(), "by": "the CSM, with a one-time code"}
p.parent.mkdir(exist_ok=True); p.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
print(f"{cls} {'demoted' if demote else 'graduated'}.")

#!/usr/bin/env python3
"""Graduate (or demote) a message class for automatic sending. For a person, at a terminal.

Usage: python3 scripts/graduate.py <class_key>            e.g. accounting-sync-renewal/v1/en
       python3 scripts/graduate.py --demote <class_key>

This is the CSM's decision and no agent may take it: the script refuses unless it is run from
an interactive terminal and the class name is typed again to confirm. Graduation also requires
a current proposal from scripts/review_outcomes.py (the last 20 held messages of the class sent
unchanged). Even then nothing is sent until legal has signed config/compliance.json, a person
has started auto-send in config/send_policy.json, and the gatekeeper session holds its key.
"""
import json, sys
from datetime import datetime, timezone
from common import ROOT, load_json

args = [a for a in sys.argv[1:] if a != "--demote"]; demote = "--demote" in sys.argv
if len(args) != 1: sys.exit("usage: graduate.py [--demote] <class_key>")
cls = args[0]
if not (sys.stdin.isatty() and sys.stdout.isatty()):
    sys.exit("REFUSED: graduating or demoting a class is a person's decision. Run this yourself in a terminal (on a Mac, open the Terminal app; on Windows, open PowerShell; go to the pack's folder first); an agent or scheduled session cannot.")
p = ROOT / "state/graduated_classes.json"; data = load_json("state/graduated_classes.json") or {"classes": {}}
if demote:
    if cls not in data["classes"]: sys.exit(f"{cls} is not graduated")
else:
    props = (load_json("state/graduation_proposals.json") or {}).get("graduation_proposals", [])
    if cls not in [x["class_key"] for x in props]: sys.exit(f"REFUSED: no current graduation proposal for {cls}. Run scripts/review_outcomes.py; a class qualifies only after its last 20 held messages were sent unchanged.")
if input(f"Type the class name again to {'demote' if demote else 'graduate'} it: ").strip() != cls: sys.exit("not confirmed; nothing changed")
if demote: data["classes"].pop(cls)
else: data["classes"][cls] = {"graduated_at": datetime.now(timezone.utc).isoformat(), "by": "CSM at a terminal"}
p.parent.mkdir(exist_ok=True); p.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
print(f"{cls} {'demoted' if demote else 'graduated'}.")

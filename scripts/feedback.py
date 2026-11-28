#!/usr/bin/env python3
"""Record what the CSM did with a ranked action: done, dismissed or wrong.

Usage: python3 scripts/feedback.py <action_id> <done|dismissed|wrong> [note]
Appends to actions/history.jsonl. The dismissed rate per trigger is what tells the CSM a threshold is
wrong (above 40% dismissed means the trigger needs tuning); the system-maintainer reads this file.
"""
import json, sys
from datetime import datetime, timezone
from common import ROOT, load_json

if len(sys.argv) < 3 or sys.argv[2] not in ("done", "dismissed", "wrong"): sys.exit("usage: feedback.py <action_id> <done|dismissed|wrong> [note]")
q = load_json("actions/queue.json") or {"actions": []}
a = next((x for x in q["actions"] if x["action_id"] == sys.argv[1]), None)
if not a: sys.exit(f"no action {sys.argv[1]} in actions/queue.json")
with (ROOT / "actions/history.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "action_id": a["action_id"], "account_id": a["account_id"], "trigger_id": a["trigger_id"], "play": a["play"],
                        "severity": a["severity"], "csm_decision": sys.argv[2], "note": " ".join(sys.argv[3:]) or None}) + "\n")
print(f"recorded: {a['action_id']} -> {sys.argv[2]}")

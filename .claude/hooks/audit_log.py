#!/usr/bin/env python3
"""PostToolUse audit: one line in state/writes.jsonl for every connector call that ran.

Stores the tool, the capability it mapped to, recipient addresses and a hash of
the input. It does not store message bodies.
"""
import hashlib, json, re, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
try:
    call = json.load(sys.stdin); tool = call.get("tool_name", "")
    if tool.startswith("mcp__"):
        perms = json.loads((ROOT / "config/permissions.json").read_text())
        raw = json.dumps(call.get("tool_input", {}), sort_keys=True)
        cap = next((m["capability"] for m in perms["tool_map"] if re.search(m["pattern"], tool)), "unmapped")
        entry = {"at": datetime.now(timezone.utc).isoformat(), "tool": tool, "capability": cap,
                 "recipients": sorted({a.lower() for a in EMAIL.findall(raw)}), "input_sha256": hashlib.sha256(raw.encode()).hexdigest()[:16],
                 "session": call.get("session_id", "")}
        (ROOT / "state").mkdir(exist_ok=True)
        with (ROOT / "state/writes.jsonl").open("a") as f: f.write(json.dumps(entry) + "\n")
except Exception as e:                       # never break a run because logging failed, but say so
    print(f"audit_log warning: {e}", file=sys.stderr)
sys.exit(0)

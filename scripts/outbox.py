#!/usr/bin/env python3
"""Park an outbound item in the repo instead of sending it.

Used while a capability is in outbox or shadow mode (see config/permissions.json).
Usage: python3 scripts/outbox.py <kind> <file>     kind: email | slack | calendar | shadow
The file is copied to outbox/<date>/<kind>/ (or state/shadow/<date>/) and logged.
Nothing leaves the repository.
"""
import json, shutil, sys
from datetime import datetime, timezone
from pathlib import Path
from common import today

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); __import__("common").stop_if_killed("Nothing was parked")      # the shared kill-switch check (WI-15)
KINDS = {"email", "slack", "calendar", "shadow"}
if len(sys.argv) != 3 or sys.argv[1] not in KINDS:
    sys.exit(f"usage: outbox.py <{'|'.join(sorted(KINDS))}> <file>")
kind, src = sys.argv[1], Path(sys.argv[2]).resolve()
if not src.is_file() or ROOT not in src.parents:
    sys.exit("file must exist inside the repository")
now = datetime.now(timezone.utc)
dest_dir = ROOT / ("state/shadow" if kind == "shadow" else f"outbox/{kind}") / today().isoformat()      # WI-05: the run date, like every other dated folder
dest_dir.mkdir(parents=True, exist_ok=True)
dest = dest_dir / src.name
shutil.copy2(src, dest)
with (ROOT / "state/outbox.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"run_date": today().isoformat(), "at": now.isoformat(), "kind": kind, "file": str(dest.relative_to(ROOT))}) + "\n")
print(f"parked, not sent: {dest.relative_to(ROOT)}")

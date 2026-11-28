"""A record of failures that were caught so one broken step does not stop the run.

A caught failure is still a failure: every stage notes it here (state/faults.jsonl) and the publish check fails
when the sweep or the build noted any. `python3 faultlog.py --clear <phase>` starts a phase with an empty record.
"""
from __future__ import annotations

import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sentinel_paths import STATE

LOG = STATE / "faults.jsonl"


def note(where: str, exc: BaseException) -> None:
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "where": where, "error": f"{type(exc).__name__}: {exc}",
                                 "trace": traceback.format_exc(limit=3)[-600:]}) + "\n")
    except OSError:
        pass


def read() -> list[dict]:
    try:
        return [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()]
    except FileNotFoundError:
        return []


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--clear":
        LOG.unlink(missing_ok=True)
    else:
        for f in read():
            print(f"{f['at']} {f['where']}: {f['error']}")

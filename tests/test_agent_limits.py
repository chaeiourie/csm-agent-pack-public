#!/usr/bin/env python3
"""Every agent has a turn ceiling (a runaway call is bounded), and the gatekeeper and verifier stay on Opus (CAVEATS: the Sonnet verifier eval did not hold)."""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; fails = 0
def check(n, ok, d=""):
    global fails; print(("PASS  " if ok else "FAIL  ") + n + (f"  [{d}]" if d and not ok else "")); fails += 0 if ok else 1
for p in sorted((ROOT / ".claude/agents").glob("*.md")):
    t = p.read_text(encoding="utf-8"); head = t.split("---", 2)[1]
    m = re.search(r"^maxTurns: (\d+)$", head, re.M)
    check(f"{p.stem}: maxTurns is set between 20 and 150", bool(m) and 20 <= int(m.group(1)) <= 150, head[:200])
for a in ("evidence-verifier", "send-gatekeeper"):
    check(f"{a} stays on opus", re.search(r"^model: opus$", (ROOT / f".claude/agents/{a}.md").read_text(encoding="utf-8"), re.M) is not None)
print("\nall passed" if not fails else f"\n{fails} FAILED"); sys.exit(1 if fails else 0)

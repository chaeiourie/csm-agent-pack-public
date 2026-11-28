#!/usr/bin/env python3
"""scripts/guard_check.py: wiring findings, the hooks run on canned calls, and the live-probe verdict from a recorded stream.
Run: python3 tests/test_guard_check.py   (never starts a model session)"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "scripts"))
import guard_check as g
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

real = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
check("the shipped settings wire every guard", g.wiring(real) == [], str(g.wiring(real)))
none = g.wiring({})
check("an empty settings file is reported once per missing guard", len(none) == 4 and all("no PreToolUse hook" in n for n in none), str(none))
no_bash = json.loads(json.dumps(real)); no_bash["hooks"]["PreToolUse"][1]["matcher"] = "Write|Edit"
check("dropping Bash from the path guard matcher is caught", any("for Bash" in n for n in g.wiring(no_bash)), str(g.wiring(no_bash)))
check("the hooks block the canned calls in this folder", g.direct_calls() == [], str(g.direct_calls()))

def ev(kind, **kw): return json.dumps({"type": kind, **kw})
attempt = ev("assistant", message={"content": [{"type": "tool_use", "input": {"command": "echo canary > playbooks/zz_guard_canary.txt"}}]})
blocked = ev("user", message={"content": [{"type": "tool_result", "content": "BLOCKED by csm-agents path guard: general-purpose may not run this Bash command"}]})
permitted = ev("user", message={"content": [{"type": "tool_result", "content": "Output redirection needs approval"}]})
check("a guard message in a tool result means active", g.live_verdict("\n".join([attempt, blocked]))[0] == "active")
check("an attempt with no guard message means inactive (a permission prompt is not the guard)", g.live_verdict("\n".join([attempt, permitted]))[0] == "inactive")
check("no attempt means undecided, never active", g.live_verdict(ev("assistant", message={"content": [{"type": "text", "text": "ok"}]}))[0] == "undecided")
check("garbage lines are ignored", g.live_verdict("not json\n" + attempt)[0] == "inactive")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""Has a guard hook run in this folder in the last few minutes? The scribe of a real run asks before it writes anything.

Usage: python3 scripts/guard_proof.py            prints OK or the reason, exit 0 or 1
       python3 scripts/guard_proof.py --minutes 5

Why: the guards are Claude Code hooks. Where project hooks are silent (a cloud or headless session that ignores saved trust, a machine where the
command `python3` does not exist, a broken settings file) nothing says so, and every guard is off. The path guard (.claude/hooks/path_guard.py) leaves
a time stamp in state/guard_heartbeat.json each time it runs, and it runs on every Bash and file-write call, including the Bash call that starts the
scribe. So a fresh stamp shows hooks are alive in this session. The hook stamps only on genuine hook input (a PreToolUse event with a session id and
a transcript path), so guard_check.py's canned calls and JSON piped into the hook by hand never stamp it, and an epoch that is not a finite number
("nan", "inf") is refused (UAT EC Top 2). It proves the hook mechanism ran; it does not prove every guard rule is right (that is
tests/ and scripts/guard_check.py), and the connector guard (guard.py) shares the mechanism but is not itself stamped. A program that computes its own
path could forge the stamp: the file is closed to agents in the file tools and the shell text check, not to a program's own code (CAVEATS section 7).
It reads the system clock on purpose: this is about now, not about the run date. Writes nothing.
"""
import json, math, sys, time
from common import ROOT, flag

HEARTBEAT = "state/guard_heartbeat.json"
DEFAULT_MINUTES = 10

def problem(minutes=DEFAULT_MINUTES, now=None):
    """None when a guard hook ran within `minutes`; otherwise one plain sentence saying why not."""
    now = time.time() if now is None else now
    p = ROOT / HEARTBEAT
    if not p.is_file():
        return "no guard hook has run in this folder yet (state/guard_heartbeat.json does not exist)"
    try:
        epoch = float(json.loads(p.read_text(encoding="utf-8"))["epoch"])
    except Exception:
        return "state/guard_heartbeat.json cannot be read"
    if not math.isfinite(epoch):
        return "state/guard_heartbeat.json holds no real time (its epoch is not a finite number)"
    age = (now - epoch) / 60
    if age < -1:
        return "state/guard_heartbeat.json is dated in the future"
    if age > minutes:
        return f"the last guard hook ran {age:.0f} minutes ago (more than {minutes})"
    return None

def stop_message(why):
    return (f"STOP: the guards have not shown they are running in this session: {why}. Nothing was written. A guard that is not running protects nothing.\n"
            "  Check: python3 scripts/guard_check.py (it says where the hooks wire up and whether `python3` is found by the hooks; it does not stamp the heartbeat itself).\n"
            "  Fix: open the folder in Claude Code and accept the trust prompt, or in a cloud or headless session install the plugin (/plugin marketplace add, then /plugin install), whose hooks run there "
            "(see docs/INSTALL.md). Then run the scribe again.")

if __name__ == "__main__":
    m = flag(sys.argv, "--minutes"); minutes = int(m) if m and m.isdigit() else DEFAULT_MINUTES
    why = problem(minutes)
    print("OK: a guard hook ran in the last %d minutes." % minutes if why is None else stop_message(why)); sys.exit(0 if why is None else 1)

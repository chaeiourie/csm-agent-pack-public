#!/usr/bin/env python3
"""The one allow-list for an unattended run (WI-13), read by the schedule recipe (scripts/schedule.py) and the health check (scripts/doctor.py). No model.

Usage: python3 scripts/unattended.py [--help]     says which of the rules .claude/settings.json already carries, and the exact lines a person adds

The pack's agents run only `python3 scripts/<name>.py` in Bash (the system-maintainer also runs `python3 tests/...` and `python3 evals/...`), and
read files with Read, Grep and Glob, so an unattended run needs exactly these rules in permissions.allow of .claude/settings.json
(the command-reference skill, "Unattended runs"):
  every run:              Bash(python3 scripts/*)   Bash(python3 tests/*)
  the scheduled /maintain: Bash(python3 evals/*)    (its health check runs evals/run.py)
Nothing wider. .claude/settings.json is a guarded file: this script only reads it; a person adds a missing line after reading CLAUDE.md "Always 8".
A `claude -p` line from the schedule recipe grants its own rules with --allowedTools, so a cron run does not depend on the file; a Claude Code
scheduled task uses the project's settings, so for it a missing rule means a permission prompt nobody answers and the run stalls.
"""
import json, os, sys

SCRIPTS, TESTS, EVALS = "Bash(python3 scripts/*)", "Bash(python3 tests/*)", "Bash(python3 evals/*)"
ALLOW = (SCRIPTS, TESTS)                 # every unattended session (WI-13)
MAINTAINER = (EVALS,)                    # the system-maintainer's health check, on top of ALLOW


def bash_rules(run_id):
    """The Bash rules a scheduled run is granted: the pack's scripts for every run; the maintainer's tests and evals for /maintain only
    (no other run calls a test or an eval, so none is given them)."""
    return [SCRIPTS] + ([TESTS, *MAINTAINER] if run_id == "maintain" else [])


def settings_allow(root):
    """permissions.allow of root/.claude/settings.json, or None when the file cannot be read."""
    try:
        with open(os.path.join(str(root), ".claude", "settings.json"), encoding="utf-8") as f: return list(((json.load(f).get("permissions") or {}).get("allow")) or [])
    except Exception: return None


def missing(root, maintain=True):
    """The rules of the allow-list that .claude/settings.json does not carry (all of them when it cannot be read)."""
    want = list(ALLOW) + (list(MAINTAINER) if maintain else [])
    have = settings_allow(root)
    return want if have is None else [r for r in want if r not in have]


def line(root):
    """One plain line on the allow-list in .claude/settings.json, for /schedule and the task recipe."""
    m = missing(root)
    if not m: return "Allow-list for unattended runs (.claude/settings.json): complete (" + ", ".join(list(ALLOW) + list(MAINTAINER)) + ")."
    return ("Allow-list for unattended runs (.claude/settings.json): missing " + ", ".join(m) + ". A scheduled task (which uses that file) would stop on a "
            "permission prompt" + (" in the /maintain health check" if set(m) <= set(MAINTAINER) else "") + "; the claude -p lines grant their own rules. "
            "Only you add it: it is a guarded file (see the command-reference skill, Unattended runs).")


def main(argv):
    if any(a in ("-h", "--help") for a in argv): print(__doc__.strip()); return 0
    if argv: print(f"STOP: unknown option {argv[0]!r}. Use --help."); return 2
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    print(line(root))
    for r in missing(root): print(f'  add to permissions.allow: "{r}"')
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

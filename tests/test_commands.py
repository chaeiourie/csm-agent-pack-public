#!/usr/bin/env python3
"""The slash commands: five entry points that reach every procedure, and nothing that names a missing file.
Run: python3 tests/test_commands.py   (reads .claude/commands/ only)
"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

CMD = ROOT / ".claude/commands"; files = {p.stem: p.read_text(encoding="utf-8") for p in sorted(CMD.glob("*.md"))}
ENTRY = ["scan", "prep", "review", "feedback", "setup"]
OLD = ["daily-scan", "weekly-plan", "account-prep", "qbr-prep", "renewal-review", "onboard-account", "maintain", "learn-from-reviews", "graduate", "accept-lesson", "feedback", "tune-status", "connect"]
def front(t):
    m = re.match(r"---\n(.*?)\n---\n", t, re.S)
    return dict(l.split(":", 1) for l in m.group(1).splitlines() if ":" in l) if m else {}

no_desc = [n for n, t in files.items() if not front(t).get("description", "").strip()]
check(f"every command file has a description ({len(files)} files)", not no_desc, str(no_desc))
check("every old command still exists, so the old names keep working", all(n in files for n in OLD), str([n for n in OLD if n not in files]))
check("the five entry points and the two new commands exist", all(n in files for n in ENTRY + ["why", "start"]))

# commands only the CSM may start: the model must not start them itself (graduating a class, accepting a lesson, set-up, connecting data)
CSM_ONLY = ["accept-lesson", "graduate", "review", "setup", "connect", "start", "profile", "feedback", "tune-status"]
check("CSM-only commands carry disable-model-invocation, so the model cannot start them on its own",
      all(front(files[n]).get("disable-model-invocation", "").strip() == "true" for n in CSM_ONLY), str([n for n in CSM_ONLY if front(files[n]).get("disable-model-invocation", "").strip() != "true"]))
check("the scan, prep and report commands stay available to the model", not any("disable-model-invocation" in front(files[n]) for n in ["scan", "prep", "today", "why"] if n in files))

missing = []
for n, t in files.items():
    for line in t.splitlines():
        for s in re.findall(r"scripts/([\w-]+\.py)", line):
            if not (ROOT / "scripts" / s).is_file() and "not built" not in line: missing.append(f"{n}: scripts/{s}")
check("every script a command names exists (or the line says it is not built)", not missing, str(missing))
bad_ref = [f"{n}: {r}" for n, t in files.items() for r in re.findall(r"\.claude/commands/([\w-]+)\.md", t) if r not in files]
check("every command file a command points to exists", not bad_ref, str(bad_ref))
agents = {p.stem for p in (ROOT / ".claude/agents").glob("*.md")}
bad_agent = [f"{n}: {a}" for n, t in files.items() for a in re.findall(r"\*\*([a-z]+(?:-[a-z]+)+)\*\* agent", t) if a not in agents]
check("every agent a command calls exists", not bad_agent, str(bad_agent))

def reaches(t): return {n for n in files if re.search(r"(\.claude/commands/" + re.escape(n) + r"\.md|(?<![\w./-])/" + re.escape(n) + r"(?![\w-]))", t)}
reach = {e: reaches(files[e]) | {e} for e in ENTRY}
everything = set(files) - set(ENTRY) | {"feedback"}
unreached = sorted(everything - set().union(*reach.values()))
check(f"the five entry points between them reach all {len(everything)} procedures", not unreached, str(unreached))
for e, want in {"scan": {"daily-scan", "weekly-plan", "renewal-review"}, "prep": {"account-prep", "qbr-prep", "renewal-review", "onboard-account"},
                "review": {"learn-from-reviews", "accept-lesson", "graduate"}, "feedback": {"tune-status", "why"}, "setup": {"start", "connect", "maintain"}}.items():
    check(f"/{e} reaches {', '.join(sorted(want))}", want <= reach[e], str(sorted(want - reach[e])))
check("an entry point never takes a CSM-only decision itself: graduation stays at a person's terminal", "no agent graduates" in files["review"] and "graduate.py" not in files["review"])
check("/why and /start run their scripts and add nothing of their own", "scripts/why.py" in files["why"] and "Add nothing of your own" in files["why"] and "scripts/start.py" in files["start"])
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)

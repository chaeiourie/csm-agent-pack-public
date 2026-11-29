#!/usr/bin/env python3
"""Path guard, 29 Nov 2026: control files closed to every agent, and reader agents limited to their own output folders.
Run: python3 tests/test_path_guard_allowlist.py

A plain allow/refuse check of the rules. It tests the hook with the input Claude Code sends; it stages nothing else."""
import json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude/hooks/path_guard.py"
sys.path.insert(0, str(ROOT / ".claude/hooks"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def run(tool, agent=None, path=None, cmd=None, agent_id="x1"):
    tin = {"command": cmd} if cmd is not None else {"file_path": str(ROOT / path)}
    call = {"tool_name": tool, "tool_input": tin, "cwd": str(ROOT)}
    if agent is not None: call["agent_type"] = agent
    if agent_id: call["agent_id"] = agent_id
    r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(call), capture_output=True, text=True)
    return r.returncode, r.stderr

import path_guard
CONTROL = path_guard.CONTROL_FILES
READERS = path_guard.READER_WRITES

# 1. control files
ALL_AGENTS = ["risk-sentinel", "expansion-scout", "adoption-monitor", "engagement-drafter", "send-gatekeeper", "systems-scribe", "system-maintainer", "general-purpose", "csm-agents:systems-scribe"]
for a in ALL_AGENTS:
    check(f"{a}: Write to every control file is refused", all(run("Write", a, f)[0] == 2 for f in CONTROL), str([f for f in CONTROL if run("Write", a, f)[0] != 2]))
    check(f"{a}: Bash redirect, rm and tee on control files are refused",
          all(run("Bash", a, cmd=c)[0] == 2 for f in CONTROL for c in (f"echo x >> {f}", f"rm {f}", f"tee {f}")))
code, msg = run("Write", "risk-sentinel", "state/KILL_SWITCH")
check("the control-file message names the file and the script route", code == 2 and "state/KILL_SWITCH" in msg and "scripts" in msg, msg)
check("the main session (no agent fields) may still write control files", all(run("Write", None, f, agent_id=None)[0] == 0 for f in CONTROL))
check("python -c naming a control file is refused for an agent", run("Bash", "risk-sentinel", cmd="python3 -c \"import os;os.remove('state/KILL_SWITCH')\"")[0] == 2)
check("scripts that write control files are not blocked (command text only)", run("Bash", "systems-scribe", cmd="python3 scripts/run_cost.py summary")[0] == 0)
check("state/SEND_PAUSE stays writable: the scribe creates it to stop sends", run("Write", "systems-scribe", "state/SEND_PAUSE")[0] == 0)
check("the maintainer is refused control files but may still change code", run("Write", "system-maintainer", "state/writes.jsonl")[0] == 2 and run("Write", "system-maintainer", "scripts/x.py")[0] == 0)

# 2. reader agents
OK = {"risk-sentinel": ["signals/risk/2026-01-01.part1.jsonl", "signals/risk/2026-01-01.jsonl", "state/scratch/A1.review.json"],
      "expansion-scout": ["signals/expansion/2026-01-01.jsonl", "signals/expansion/2026-01-01.ticket_labels.json", "state/scratch/x.json"],
      "adoption-monitor": ["signals/adoption/2026-01-01.part2.jsonl", "signals/wins/2026-01-01.jsonl", "state/scratch/x.json"],
      "account-reviewer": ["state/scratch/A1.review.json"], "briefing-writer": ["state/scratch/briefing.json"],
      "data-mapper": ["state/mapping/proposals.json", "state/scratch/x.json"]}
NO = ["drafts/2026-01-01/A1-x.md", "actions/queue.json", "data/accounts/A1.json", "signals/other/x.jsonl", "state/risk/2026-01-01.json", "state/shadow/x.jsonl",
      "outbox/x.json", "state/health/x.json", "reviews/x.jsonl", "x.txt", "state/scratchy/x.json"]
for a, ok in OK.items():
    check(f"{a}: may write its own folders", all(run("Write", a, p)[0] == 0 for p in ok), str([p for p in ok if run("Write", a, p)[0] != 0]))
    others = [p for p in NO if not any(p.startswith(r) for r in READERS[a])]
    check(f"{a}: refused elsewhere (drafts, queue, accounts, other signals, other state, repo root)", all(run("Write", a, p)[0] == 2 for p in others), str([p for p in others if run("Write", a, p)[0] != 2]))
    check(f"{a}: same plugin-scoped name is limited the same way", run("Write", "csm-agents:" + a, others[0])[0] == 2)
    check(f"{a}: Bash redirect into own folder is allowed, elsewhere refused",
          run("Bash", a, cmd=f"echo x > {ok[0]}")[0] == 0 and all(run("Bash", a, cmd=f"echo x > {p}")[0] == 2 for p in others[:4]))
check("a reader may not delete its folder or write above it", run("Bash", "risk-sentinel", cmd="rm -rf signals/risk")[0] == 2 and run("Bash", "risk-sentinel", cmd="echo x > signals/risk.jsonl")[0] == 2)
code, msg = run("Write", "risk-sentinel", "drafts/2026-01-01/A1-x.md")
check("the reader message names the agent, the folders it may use and the path", code == 2 and "risk-sentinel" in msg and "signals/risk/" in msg and "drafts/2026-01-01/A1-x.md" in msg, msg)
check("reading anywhere is not affected (only writes are checked)", run("Bash", "risk-sentinel", cmd="cat data/accounts/A1.json | head -3; python3 scripts/validate.py signals/risk/x.jsonl")[0] == 0)
check("an agent that is not in the table keeps the old rule (run output allowed, guardrails refused)",
      run("Write", "engagement-drafter", "drafts/2026-01-01/A1-x.md")[0] == 0 and run("Write", "engagement-drafter", "config/x.json")[0] == 2)
check("the main session is never limited to a folder", run("Write", None, "drafts/x.md", agent_id=None)[0] == 0 and run("Write", None, "scripts/x.py", agent_id=None)[0] == 0)

# 3. the table follows the agent files: every path an agent file tells it to write is inside its row
def allowed(agent, rel):
    return any(rel.startswith(r) if r.endswith("/") else rel == r for r in READERS[agent])
PATH = re.compile(r"\b((?:signals|state|drafts|decks|actions|outbox|data|reviews)/[A-Za-z0-9_<>./-]*)")
for agent in READERS:
    f = ROOT / f".claude/agents/{agent}.md"
    check(f"{agent}: has an agent file", f.is_file())
    if not f.is_file(): continue
    bad = []
    for line in f.read_text(encoding="utf-8").splitlines():
        if not re.search(r"\b[Ww]rite\b|\bwrite ONLY\b|\bsave\b", line) or re.search(r"never|n't|\bnot\b|\bno\b|only account_review|NOT|do not", line, re.I) and "write ONLY" not in line:
            continue
        for m in PATH.findall(line):
            rel = m.split("<")[0]
            if rel.startswith(("signals/", "state/", "drafts/", "decks/", "actions/", "outbox/", "data/", "reviews/")) and rel.rstrip(".") and not allowed(agent, rel.rstrip(".,")):
                bad.append((rel, line.strip()[:90]))
    check(f"{agent}: every write target in its agent file is in its row", not bad, str(bad))

print("\nFAILED: " + ", ".join(fails) if fails else "\nall passed"); sys.exit(1 if fails else 0)

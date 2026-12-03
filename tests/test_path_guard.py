#!/usr/bin/env python3
"""Path guard: only a person's main session or the system-maintainer may change code or guardrails.
Run: python3 tests/test_path_guard.py"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude/hooks/path_guard.py"
sys.path.insert(0, str(ROOT / ".claude/hooks"))
from path_guard import READER_WRITES, CONTROL_FILES
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def run(path, tool="Write", key="file_path", cwd=None, raw=None, **agent):
    payload = raw if raw is not None else json.dumps({"tool_name": tool, "tool_input": {key: path}, "cwd": str(cwd or ROOT), **agent})
    r = subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True)
    return r.returncode, r.stderr

PROTECTED = ["scripts/validate.py", "tests/test_x.py", "config/thresholds.json", "config/permissions.json", "playbooks/renewal.md",
             ".claude/hooks/guard.py", ".claude/settings.json", ".claude/agents/risk-sentinel.md", "evals/adoption/expected.json", "evals/check_risk_run.py",
             "CLAUDE.md", "CAVEATS.md", "schemas/signal.json"]
OUTPUT = ["signals/risk/2026-01-01.jsonl", "signals/adoption/2026-01-01.part1.jsonl", "state/scratch/A1.review.json", "state/maintainer_report/2026-01-01.md",
          "drafts/2026-01-01/A1-x.md", "decks/2026-01-01/A1.json", "data/metrics/A1.json", "actions/queue.json", "reviews/risk_register.jsonl"]
abs_ = lambda rel: str(ROOT / rel)

# the person's main session: neither field
check("main session may edit every protected path", all(run(abs_(p))[0] == 0 for p in PROTECTED), str([p for p in PROTECTED if run(abs_(p))[0] != 0]))
check("main session may write run output", all(run(abs_(p))[0] == 0 for p in OUTPUT))
# the maintainer
M = {"agent_type": "system-maintainer", "agent_id": "a1"}
check("maintainer may change code", all(run(abs_(p), **M)[0] == 0 for p in ("scripts/validate.py", "tests/test_x.py", "schemas/signal.json", "config/data_contract.json")))
bad = ["config/thresholds.json", "config/permissions.json", "config/send_policy.json", "playbooks/renewal.md", ".claude/hooks/guard.py", ".claude/settings.json",
       ".claude/agents/risk-sentinel.md", "evals/adoption/expected.json", "evals/check_risk_run.py", "CLAUDE.md", "CAVEATS.md"]
check("maintainer is blocked on guardrails, thresholds, prompts, playbooks and expected answers", all(run(abs_(p), **M)[0] == 2 for p in bad), str([p for p in bad if run(abs_(p), **M)[0] != 2]))
check("maintainer may write run output", all(run(abs_(p), **M)[0] == 0 for p in OUTPUT))
check("a plugin-scoped maintainer name counts as the maintainer", run(abs_("scripts/x.py"), agent_type="csm-agents:system-maintainer", agent_id="a1")[0] == 0)
check("a look-alike name is not the maintainer", run(abs_("scripts/x.py"), agent_type="system-maintainer-2", agent_id="a1")[0] == 2 and run(abs_("scripts/x.py"), agent_type="evil:system-maintainerx", agent_id="a1")[0] == 2)
# every other agent
for agent in ("risk-sentinel", "adoption-monitor", "account-reviewer", "briefing-writer", "engagement-drafter", "send-gatekeeper", "systems-scribe", "general-purpose", "transcript-reader"):
    A = {"agent_type": agent, "agent_id": "x9"}
    check(f"{agent}: blocked on every protected path", all(run(abs_(p), **A)[0] == 2 for p in PROTECTED))
    own = [p for p in OUTPUT if not (agent in READER_WRITES) or any(p.startswith(r) for r in READER_WRITES[agent])]   # a reader writes its own folders only: tests/test_path_guard_allowlist.py
    check(f"{agent}: allowed on run output" + (" (its own folders)" if agent in READER_WRITES else ""), all(run(abs_(p), **A)[0] == 0 for p in own))
code, msg = run(abs_("scripts/validate.py"), agent_type="risk-sentinel", agent_id="x")
check("the block message names the agent and the path and says who may change it", code == 2 and "risk-sentinel" in msg and "scripts/validate.py" in msg and "person" in msg, msg)
check("agent_id without agent_type is blocked on protected paths, allowed on output", run(abs_("scripts/x.py"), agent_id="x")[0] == 2 and run(abs_("signals/x.jsonl"), agent_id="x")[0] == 0)
check("a --agent session (agent_type, no agent_id) that is not the maintainer is blocked", run(abs_("config/x.json"), agent_type="risk-sentinel")[0] == 2)
check("empty-string agent fields count as absent only when both are empty", run(abs_("scripts/x.py"), agent_type="", agent_id="")[0] == 0 and run(abs_("scripts/x.py"), agent_type="", agent_id="x")[0] == 2)
# how the path is written
A = {"agent_type": "engagement-drafter", "agent_id": "x"}
check("relative path resolved against cwd", run("scripts/x.py", cwd=ROOT, **A)[0] == 2 and run("x.py", cwd=ROOT / "scripts", **A)[0] == 2 and run("x.jsonl", cwd=ROOT / "signals", **A)[0] == 0)
check("dot-dot cannot walk out of an output directory into a protected one", run(abs_("signals/../scripts/x.py"), **A)[0] == 2 and run("../config/x.json", cwd=ROOT / "state", **A)[0] == 2)
tmp = Path(tempfile.mkdtemp())
link = ROOT / "signals" / "_pg_test_link"
try:
    os.symlink(ROOT / "config", link)
    check("a symlink inside an output directory to a protected one is blocked", run(str(link / "x.json"), **A)[0] == 2)
finally:
    link.unlink(missing_ok=True)
check("a subagent write outside the pack folder is blocked (WI-19: customer data stays in the pack), the main session is not", run(str(tmp / "scratch.txt"), **A)[0] == 2 and run(str(tmp / "scratch.txt"))[0] == 0)
check("a look-alike directory name is not protected", run(abs_("scripts_notes/x.md"), **A)[0] == 0 and run(abs_("CLAUDE.md.bak"), **A)[0] == 0)
check("NotebookEdit uses notebook_path", run(abs_("scripts/n.ipynb"), tool="NotebookEdit", key="notebook_path", **A)[0] == 2 and run(abs_("signals/n.ipynb"), tool="NotebookEdit", key="notebook_path", **A)[0] == 0)
# fails closed
check("no path in an agent call blocks", run("", **A)[0] == 2)
check("garbage input blocks", run(None, raw="not json")[0] == 2)
check("wrong-typed agent field blocks", run(abs_("signals/x"), raw=json.dumps({"tool_input": {"file_path": abs_("signals/x")}, "agent_id": 5}))[0] == 2)
# wiring and the agents' real output paths
s = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
hooks = [(h["matcher"], x["command"]) for h in s["hooks"]["PreToolUse"] for x in h["hooks"]]
wired = [m for m, c in hooks if "path_guard.py" in c]
check("settings.json wires path_guard.py to Write, Edit and NotebookEdit", len(wired) == 1 and all(t in wired[0].split("|") for t in ("Write", "Edit", "NotebookEdit")), str(hooks))
check("the connector guard is still wired", any("guard.py" in c and "path_guard" not in c for _, c in hooks))
mentioned = set()
for f in (ROOT / ".claude/agents").glob("*.md"):
    if f.stem == "system-maintainer" or f.stem in READER_WRITES: continue      # readers: tests/test_path_guard_allowlist.py checks their write targets
    text = f.read_text(encoding="utf-8")
    tools = re.search(r"^tools:(.*)$", text, re.M).group(1)
    if re.search(r"\b(Write|Edit)\b", tools):
        for m in re.findall(r"`?((?:signals|state|drafts|decks|actions|data|reviews)/[\w./<>{}-]+)", text): mentioned.add((f.stem, m))
_denied = {d[d.index("(") + 1:-1] for d in json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["deny"] if "*" not in d}   # named to be read, or to say "never write"
leaks = [(a, m) for a, m in mentioned if m not in _denied and re.sub(r"[.>]+$", "", m) not in CONTROL_FILES and run(abs_(re.sub(r"<[^>]*>", "x", m)), agent_type=a, agent_id="z")[0] != 0]
check("every run-output path a writing agent's prompt names stays writable for that agent", not leaks and len(mentioned) > 10, str(leaks))
# single files settings.json denies: the Write and Edit tools are refused for every agent by the hook too (settings.json alone is not live-tested), the person's main session is not
_deny = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
_files = sorted({m.group(1) for d in _deny for m in [re.fullmatch(r"(?:Edit|Write)\(([^*?]+)\)", d)] if m})
check("the hook blocks every file settings.json denies, for every agent and the maintainer (drift test)", _files and all(run(abs_(f), agent_type=a, agent_id="q")[0] == 2 for f in _files for a in ("risk-sentinel", "systems-scribe", "system-maintainer")), str(_files))
check("the main session may still write them", all(run(abs_(f))[0] == 0 for f in _files))
for _f in ("state/send_allowlist.json", "state/graduated_classes.json", "state/release_tickets.json"):
    check(f"{_f} is guarded", _f in _files and run(abs_(_f), agent_type="risk-sentinel", agent_id="q")[0] == 2)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

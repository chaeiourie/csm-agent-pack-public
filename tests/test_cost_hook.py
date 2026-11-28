#!/usr/bin/env python3
"""The SubagentStop cost hook: one row per finished pack agent, read from its own transcript, never blocking, nothing else touched."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; fails = 0
def check(n, ok, d=""):
    global fails; print(("PASS  " if ok else "FAIL  ") + n + (f"  [{d}]" if d and not ok else "")); fails += 0 if ok else 1
tmp = Path(tempfile.mkdtemp()); (tmp / "scripts").mkdir(); (tmp / ".claude/agents").mkdir(parents=True); (tmp / "state").mkdir()
for f in ("cost_hook.py", "run_cost.py", "common.py"): shutil.copy(ROOT / "scripts" / f, tmp / "scripts" / f)
shutil.copytree(ROOT / "config", tmp / "config"); (tmp / "data").mkdir()
for n in ("engagement-drafter", "evidence-verifier"): (tmp / f".claude/agents/{n}.md").write_text("---\nname: %s\n---\n" % n, encoding="utf-8")
def row(i, ts, mid, new, out, cc, cr, model="claude-sonnet-5-5"):
    return json.dumps({"type": "assistant", "uuid": i, "timestamp": ts, "message": {"id": mid, "model": model, "usage": {"input_tokens": new, "output_tokens": out, "cache_creation_input_tokens": cc, "cache_read_input_tokens": cr}}})
tr = tmp / "agent-a1.jsonl"
tr.write_text("\n".join([row("u1", "2026-11-28T08:00:00.000Z", "m1", 2, 100, 1000, 0), row("u2", "2026-11-28T08:00:01.000Z", "m1", 2, 100, 1000, 0),   # same API message, second block
                         row("u3", "2026-11-28T08:00:30.000Z", "m2", 2, 50, 500, 1000), "not json"]) + "\n", encoding="utf-8")
def hook(d, **kw):
    return subprocess.run([sys.executable, str(tmp / "scripts/cost_hook.py")], input=json.dumps(d), capture_output=True, text=True, cwd=tmp, env={**os.environ, "CSM_IGNORE_PERSONAL": "1"})
rows = lambda: [json.loads(l) for l in (tmp / "state/run_costs.jsonl").read_text(encoding="utf-8").splitlines()] if (tmp / "state/run_costs.jsonl").exists() else []
r = hook({"agent_type": "engagement-drafter", "agent_id": "a1", "agent_transcript_path": str(tr)})
rs = rows()
check("a finished pack agent writes one row and the hook exits 0", r.returncode == 0 and len(rs) == 1, r.stderr)
check("a reply split in blocks counts once: tokens are input + output + cache creation of each API message", rs and rs[0]["tokens"] == (2 + 100 + 1000) + (2 + 50 + 500), rs)
check("cache reads are kept apart, the model and seconds come from the transcript, the row says it came from the hook", rs and rs[0]["cache_read_tokens"] == 1000 and rs[0]["model"] == "claude-sonnet-5-5" and rs[0]["seconds"] == 30.0 and rs[0]["source"] == "hook" and rs[0]["agent"] == "engagement-drafter")
hook({"agent_type": "engagement-drafter", "agent_id": "a1", "agent_transcript_path": str(tr)})
check("the same call stopping twice adds nothing", len(rows()) == 1)
with tr.open("a", encoding="utf-8") as f: f.write(row("u4", "2026-11-28T08:01:00.000Z", "m3", 2, 10, 90, 1500) + "\n")
hook({"agent_type": "engagement-drafter", "agent_id": "a1", "agent_transcript_path": str(tr)}); rs = rows()
check("a call resumed after it stopped adds only what it used since", len(rs) == 2 and rs[1]["tokens"] == 102 and rs[1]["seconds"] == 30.0, rs)
r = hook({"agent_type": "Explore", "agent_id": "x", "agent_transcript_path": str(tr)})
check("an agent that is not one of the pack's is not recorded", r.returncode == 0 and len(rows()) == 2)
r = hook({"agent_type": "evidence-verifier", "agent_id": "b", "agent_transcript_path": "/nonexistent.jsonl"})
check("a missing transcript never fails or blocks the run: exit 0, a line on stderr, no row", r.returncode == 0 and "nothing recorded" in r.stderr and len(rows()) == 2)
r = subprocess.run([sys.executable, str(tmp / "scripts/cost_hook.py")], input="not json", capture_output=True, text=True, cwd=tmp)
check("garbage on stdin exits 0", r.returncode == 0)
check("a summary reads the hook's rows like any others", subprocess.run([sys.executable, str(tmp / "scripts/run_cost.py"), "summary", "--day", rs[0]["date"]], capture_output=True, text=True, cwd=tmp).stdout.count("engagement-drafter") == 1)
code = (ROOT / "scripts/cost_hook.py").read_text(encoding="utf-8") + (ROOT / "scripts/run_cost.py").read_text(encoding="utf-8")
import re
check("the hook makes no network call and runs no shell", not re.search(r"urllib|requests|http\.client|socket|subprocess|os\.system|curl", code))
st = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
cmds = [h["command"] for g in st["hooks"].get("SubagentStop", []) for h in g["hooks"]]
check("settings.json runs scripts/cost_hook.py on SubagentStop, and only that", cmds == ['python3 "$CLAUDE_PROJECT_DIR/scripts/cost_hook.py"'], cmds)
check("the daily scan says the hook records each call and never to record a call both ways", "SubagentStop hook" in (ROOT / ".claude/commands/daily-scan.md").read_text(encoding="utf-8") and "Never record a call both ways" in (ROOT / ".claude/commands/daily-scan.md").read_text(encoding="utf-8"))
shutil.rmtree(tmp, ignore_errors=True)
print("\nall passed" if not fails else f"\n{fails} FAILED"); sys.exit(1 if fails else 0)

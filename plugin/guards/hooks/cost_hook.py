#!/usr/bin/env python3
"""SubagentStop hook: write one row to state/run_costs.jsonl from the finished subagent's own transcript.

Reads the hook's JSON from stdin (agent_id, agent_type, agent_transcript_path or the session's transcript_path). It reads that one
transcript file and appends one row through scripts/run_cost.py. No network, no model call, nothing else is read or written,
and it never blocks or fails the run: every problem exits 0 with one line on stderr.
Only the pack's own agents (the names in .claude/agents/) are recorded; a built-in helper agent is not.
"""
import json, os, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if not (ROOT / ".claude/agents").is_dir():
    # Run from the plugin folder (hooks/cost_hook.py): the project is the folder Claude Code is working in, as the guards find it.
    ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(HERE))

def transcript(d):
    p = d.get("agent_transcript_path")
    if p and Path(p).is_file(): return Path(p)
    t, aid = d.get("transcript_path"), d.get("agent_id")      # fallback: <session>/subagents/agent-<id>.jsonl beside the session file
    if t and aid:
        q = Path(t).with_suffix("") / "subagents" / f"agent-{aid}.jsonl"
        if q.is_file(): return q
    return None

def main():
    try:
        d = json.loads(sys.stdin.read() or "{}")
        agent = d.get("agent_type") or ""
        if agent not in {p.stem for p in (ROOT / ".claude/agents").glob("*.md")}: return
        p = transcript(d)
        if not p or p.suffix != ".jsonl": print("cost_hook: no subagent transcript found, nothing recorded", file=sys.stderr); return
        import run_cost
        run_cost.from_transcript([str(p), "--agent", agent] + (["--agent-id", d["agent_id"]] if d.get("agent_id") else []))
    except SystemExit as e: print(f"cost_hook: {e}", file=sys.stderr)
    except Exception as e: print(f"cost_hook: {type(e).__name__}: {e}", file=sys.stderr)

if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]): print((__doc__ or "").strip()); sys.exit(0)      # usage, before anything is read or written
    main(); sys.exit(0)

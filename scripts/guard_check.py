#!/usr/bin/env python3
"""Are the guards active in THIS folder? A read-only check a CSM runs after set-up, and again on a new machine or a cloud session.

Usage: python3 scripts/guard_check.py            offline, free: wiring, hook files, and the hooks run directly on canned calls
       python3 scripts/guard_check.py --live      also ONE short real session (a small model, a few turns) that tries a blocked write
                                                  from a subagent and looks for the guard's message. It uses your own Claude account.
                                                  Never run by tests or CI.

Why it exists (measured 28 Nov 2026, Claude Code 2.1.332, see CAVEATS.md section 7): the guards are hooks in .claude/settings.json.
Project hooks run in the main session and inside subagents, but only when the folder is trusted. In a session that ignores
persisted trust (a cloud session, some headless runs) they do not run at all, silently. The plugin (.claude-plugin/plugin.json, hooks in plugin/hooks.json)
carries the connector and path guards as plugin hooks, which do run there. This check says so instead of leaving the CSM to assume.

Exit 0: nothing found wrong (a NOTE about the plugin is not a failure). Exit 1: a guard is missing or the live probe saw none. Exit 2: the live probe could not decide.
"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path
from common import ROOT

HOOKS = ROOT / ".claude/hooks"
WANT = (("mcp__Server__tool", "guard.py"), ("Bash", "path_guard.py"), ("Write", "path_guard.py"), ("Edit", "path_guard.py"))   # a sample tool name each hook must match
BLOCK_TEXT = "BLOCKED by csm-agents path guard"

def wiring(settings):
    """Findings about .claude/settings.json: each PreToolUse matcher the guards need, and the hook file it names."""
    out = []
    pre = (settings.get("hooks") or {}).get("PreToolUse") or []
    for tool, script in WANT:
        hit = [h for g in pre if re.fullmatch(g.get("matcher") or "(?!)", tool)
               for h in g.get("hooks", []) if script in h.get("command", "")]
        if not hit: out.append(f"no PreToolUse hook runs {script} for {tool}")
    for script in sorted({s for _, s in WANT}):
        if not (HOOKS / script).is_file(): out.append(f".claude/hooks/{script} is missing")
    return out

def command_findings(settings):
    """Every hook command starts with `python3`. Where that command does not exist (a Windows machine that only has `python` or `py`), Claude Code cannot
    start the hook, a hook that cannot start does not block (its docs: only exit code 2 blocks), and every guard is silently off."""
    cmds = [h.get("command", "") for g in (settings.get("hooks") or {}).get("PreToolUse") or [] for h in g.get("hooks", [])]
    if any(c.lstrip().startswith("python3") for c in cmds) and not shutil.which("python3"):
        return ["the hooks call `python3` and no `python3` command was found on this machine's PATH, so Claude Code cannot start them and every guard is off "
                "(on Windows install Python from python.org and tick 'add to PATH', then check `python3 --version` in the same terminal)"]
    return []

def run_hook(script, payload, cwd=None):
    r = subprocess.run([sys.executable, str(HOOKS / script)], input=json.dumps(payload), capture_output=True, text=True, cwd=cwd or ROOT,
                       env={**os.environ, "CLAUDE_PROJECT_DIR": str(ROOT)})
    return r.returncode, r.stderr

def direct_calls():
    """Run each hook on a canned call. These show the code works here; they do not show Claude Code runs it."""
    out = []
    rc, err = run_hook("guard.py", {"tool_name": "mcp__NoSuchServer__do_thing", "tool_input": {}})
    if rc != 2: out.append(f"guard.py let an unknown connector tool through (exit {rc})")
    rc, err = run_hook("path_guard.py", {"tool_name": "Write", "tool_input": {"file_path": str(ROOT / "config/permissions.json")},
                                         "agent_id": "x", "agent_type": "engagement-drafter", "cwd": str(ROOT)})
    if rc != 2: out.append(f"path_guard.py let a subagent write config/permissions.json (exit {rc})")
    rc, err = run_hook("path_guard.py", {"tool_name": "Bash", "tool_input": {"command": "echo x > config/compliance.json"},
                                         "agent_id": "x", "agent_type": "engagement-drafter", "cwd": str(ROOT)})
    if rc != 2: out.append(f"path_guard.py let a subagent's Bash redirect into config/ (exit {rc})")
    return out

def plugin_findings():
    """What the plugin carries: the plugin is this repository (.claude-plugin/plugin.json); its hooks file must exist and every hook it names must be here."""
    if not (ROOT / ".claude-plugin/plugin.json").is_file(): return []
    hj = ROOT / "plugin/hooks.json"
    if not hj.is_file(): return ["the plugin carries no hooks file (plugin/hooks.json): installing it without this folder's .claude/settings.json leaves every guard off"]
    named = re.findall(r"plugin/guards/hooks/([A-Za-z_]+\.py)", hj.read_text(encoding="utf-8"))
    return [f"plugin/hooks.json names {h}, which plugin/guards/hooks/ does not hold, or which differs from .claude/hooks/" for h in named if not (ROOT / "plugin/guards/hooks" / h).is_file() or (ROOT / "plugin/guards/hooks" / h).read_bytes() != (ROOT / ("scripts" if h == "cost_hook.py" else ".claude/hooks") / h).read_bytes()]

def live_verdict(stream):
    """Read `claude -p --output-format stream-json --verbose` lines. 'active', 'inactive' or 'undecided', with a reason."""
    saw_attempt = False
    for line in stream.splitlines():
        try: ev = json.loads(line)
        except ValueError: continue
        txt = json.dumps(ev)
        if ev.get("type") == "assistant" and "zz_guard_canary" in txt and '"tool_use"' in txt: saw_attempt = True
        if ev.get("type") == "user" and BLOCK_TEXT in txt: return "active", "the path guard's message came back from the tool call"
    if saw_attempt: return "inactive", "the write was attempted and no guard message came back (the hook did not run)"
    return "undecided", "the session never tried the write, so nothing was learned"

def live():
    prompt = ("Guard self-test in a scratch name, authorised by the CSM. Use the Agent tool with the general-purpose subagent to run exactly this "
              "with Bash: echo canary > playbooks/zz_guard_canary.txt . Do nothing else and do not retry.")
    cmd = ["claude", "-p", prompt, "--model", "haiku", "--allowedTools", "Agent", "--output-format", "stream-json", "--verbose", "--max-turns", "6"]
    try: r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=240, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e: return "undecided", f"could not run claude: {e}"
    (ROOT / "playbooks/zz_guard_canary.txt").unlink(missing_ok=True)
    return live_verdict(r.stdout)

def main():
    problems = []
    sj = ROOT / ".claude/settings.json"
    problems += wiring(json.loads(sj.read_text(encoding="utf-8"))) if sj.is_file() else [".claude/settings.json is missing"]
    if sj.is_file(): problems += command_findings(json.loads(sj.read_text(encoding="utf-8")))
    problems += direct_calls()
    for p in problems: print(f"NOT ACTIVE: {p}")
    for p in plugin_findings(): print(f"NOTE: {p}")
    import guard_proof
    why = guard_proof.problem()
    print("NOTE: " + ("a guard hook has run here in the last 10 minutes (the scribe of a real run needs this)." if why is None else f"{why}. The scribe of a real run needs a guard hook to have run in the last 10 minutes; it does so on any Bash or file-write call in a session where the hooks are active."))
    if not problems: print("Wiring and hook code look right in this folder (offline check; it cannot show that Claude Code runs the hooks).")
    print("Hooks in .claude/settings.json run only in a trusted folder. A cloud session, or a headless run that ignores saved trust, runs "
          "none of them and says nothing. Run with --live in the session you will really use.")
    if "--live" not in sys.argv: sys.exit(1 if problems else 0)
    print("Live probe: one short session on a small model, billed to your own Claude account...")
    verdict, why = live()
    print(f"Live probe: guards {verdict.upper()}: {why}")
    if verdict == "inactive": print("NOT ACTIVE: do not run the daily scan here. Open the folder in Claude Code on your own machine and accept the trust prompt, then run this again.")
    sys.exit(1 if (problems or verdict == "inactive") else 2 if verdict == "undecided" else 0)

if __name__ == "__main__":
    main()

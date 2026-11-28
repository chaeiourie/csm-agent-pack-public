#!/usr/bin/env python3
"""PreToolUse guard for Write, Edit, MultiEdit and NotebookEdit: only a person (the main session) or the
system-maintainer may change code or guardrails. Every other agent may write run output only.

Claude Code puts `agent_id` in the hook input for a call made inside a subagent (or in-process teammate), and
`agent_type` when the call is inside a subagent or the session was started with `claude --agent <name>`
(https://code.claude.com/docs/en/hooks, common input fields). So:
  - neither field                       the person's main session: allowed everywhere
  - agent_type is system-maintainer     allowed on code (scripts/, tests/, schemas/, config/data_contract.json),
                                        blocked on every other protected path (guardrails, thresholds, prompts, expected answers)
  - any other agent_type, or agent_id without agent_type    blocked on protected paths
Run-output paths (signals/, state/, drafts/, decks/, actions/, data/, reviews/, ...) are not protected and stay writable.

Paths are resolved (symlinks and `..` followed) before they are compared, relative paths against the hook's cwd.
Exit 0 lets the call run; exit 2 blocks it and prints the reason to stderr. Unexpected input blocks (fails closed).
Bash: the same rule applies to the command text (bash_check.py): a command that would write, delete, move or overwrite a path
the caller may not change is blocked. It reads text only, so a script that computes its target path is not caught: see CAVEATS.md.
"""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

def _project_root():
    """The project folder. In the repository this is two levels above the hook; when the hook is carried in the plugin
    (the plugin folder has no config/permissions.json) it is the folder Claude Code runs in: CLAUDE_PROJECT_DIR, else cwd."""
    here = Path(__file__).resolve().parents[2]
    if (here / "config/permissions.json").is_file(): return here
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()

ROOT = _project_root()
PROTECTED_DIRS = ("scripts", "schemas", ".claude", "config", "playbooks", "tests", "evals")
PROTECTED_FILES = ("CLAUDE.md", "CAVEATS.md")
MAINTAINER = "system-maintainer"
MAINTAINER_DIRS = ("scripts", "tests", "schemas")                 # system-maintainer.md: "Change only code"
MAINTAINER_FILES = ("config/data_contract.json",)                 # alias lists
PATH_KEYS = ("file_path", "notebook_path", "path")

def block(reason, hint=""):
    print(f"BLOCKED by csm-agents path guard: {reason}" + (f" Do this instead: {hint}" if hint else "") +
          " Do not try another tool or route to achieve the same effect.", file=sys.stderr)
    sys.exit(2)

def rel_to_root(raw, cwd):
    p = Path(raw)
    if not p.is_absolute(): p = Path(cwd or ROOT) / p
    try: return Path(os.path.realpath(p)).relative_to(os.path.realpath(ROOT)).as_posix()
    except ValueError: return None                                   # outside the repository

def protected(rel):
    return rel in PROTECTED_FILES or rel.split("/")[0] in PROTECTED_DIRS

def maintainer_may(rel):
    return rel in MAINTAINER_FILES or rel.split("/")[0] in MAINTAINER_DIRS

def is_maintainer(agent_type):
    return agent_type == MAINTAINER or agent_type.endswith(":" + MAINTAINER)      # plugin-scoped name

def bash(command, cwd, agent_type):
    """Block a shell command whose text would change a path this caller may not change; return to let it run."""
    if not isinstance(command, str) or not command.strip():
        block("the Bash call has no command text, so it cannot be checked.")
    import bash_check
    may = (lambda rel: maintainer_may(rel)) if agent_type and is_maintainer(agent_type) else (lambda rel: False)
    why = bash_check.violation(command, cwd, ROOT, protected, may)
    if why is None:
        sys.exit(0)
    who = agent_type or "an agent without a type"
    block(f"{who} may not run this Bash command: {why}. Code and guardrails are changed by a person" +
          (" or the system-maintainer (code only)" if not (agent_type and is_maintainer(agent_type)) else " (the system-maintainer may change code only)") + ".",
          "write run output (signals/, state/, drafts/, decks/, actions/), use a script from scripts/, or report the problem in your reply.")

def main():
    try:
        call = json.load(sys.stdin)
        tin = call.get("tool_input") or {}
        agent_id, agent_type = call.get("agent_id"), call.get("agent_type")
        if not isinstance(tin, dict) or any(x is not None and not isinstance(x, str) for x in (agent_id, agent_type)):
            raise ValueError("unexpected input shape")
    except Exception as e:
        block(f"could not read the tool call ({e}).")
    if not agent_id and not agent_type:
        sys.exit(0)                                                  # the person's main session
    if call.get("tool_name") == "Bash":
        bash(tin.get("command"), call.get("cwd"), agent_type)
    raw = next((tin[k] for k in PATH_KEYS if isinstance(tin.get(k), str) and tin[k]), None)
    if raw is None:
        block("the call names no file path, so it cannot be checked.")
    rel = rel_to_root(raw, call.get("cwd"))
    if rel is None or not protected(rel):
        sys.exit(0)
    who = agent_type or "an agent without a type"
    if agent_type and is_maintainer(agent_type):
        if maintainer_may(rel): sys.exit(0)
        block(f"{who} may change code only (scripts/, tests/, schemas/, config/data_contract.json); '{rel}' is a guardrail, threshold, prompt, playbook or expected answer.",
              "describe the fault in state/maintainer_report/ or state/maintainer_proposals.md for a person to decide.")
    block(f"{who} may not change '{rel}': code and guardrails are changed by a person or the system-maintainer only.",
          "write run output (signals/, state/, drafts/, decks/, actions/) or report the problem in your reply.")

if __name__ == "__main__":
    try: main()
    except SystemExit: raise
    except Exception as e: block(f"path guard error ({type(e).__name__}: {e}).")

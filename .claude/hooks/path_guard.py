#!/usr/bin/env python3
"""PreToolUse guard for Write, Edit, MultiEdit, NotebookEdit and Bash (and Read, Grep, Glob for the person folder only): only a person (the main session) or the
system-maintainer may change code or guardrails. Every other agent may write run output only.

Claude Code puts `agent_id` in the hook input for a call made inside a subagent (or in-process teammate), and
`agent_type` when the call is inside a subagent or the session was started with `claude --agent <name>`
(https://code.claude.com/docs/en/hooks, common input fields). So:
  - neither field                       the person's main session: allowed everywhere
  - agent_type is system-maintainer     allowed on code (scripts/, tests/, schemas/, config/data_contract.json),
                                        blocked on every other protected path (guardrails, thresholds, prompts, expected answers)
  - any other agent_type, or agent_id without agent_type    blocked on protected paths
Single files settings.json denies (state/send_allowlist.json, state/graduated_classes.json, state/release_tickets.json, ...) are protected too, in the Write
tools and in Bash; the main session and the scripts a person runs (allowlist.py confirm, release.py, graduate.py) still write them.
Run-output paths (signals/, state/, drafts/, decks/, actions/, data/, reviews/, ...) are not protected and stay writable, with two exceptions
added on 29 Nov 2026 (CAVEATS G33b):
  - CONTROL_FILES: the run's own evidence and stop files (kill switch, audit log, cost record, scribe state, capability record) are refused to
    every agent, the maintainer included, in the file tools and in the shell. The person's main session and the scripts they run still write them.
  - READER_WRITES: the agents that read text from outside (customer emails, transcripts, tickets, notes) may write only the folders listed for them.
    An agent that is not in the table keeps the rule above. A shell command's text is checked the same way (redirections, tee, cp, ...); a
    program that computes its own target path is still not seen (CAVEATS section 7 says so).

Paths are resolved (symlinks and `..` followed) before they are compared, relative paths against the hook's cwd.
Exit 0 lets the call run; exit 2 blocks it and prints the reason to stderr. Unexpected input blocks (fails closed).
Person-only steps (WI-15): for EVERY caller, the main session included, no tool reads the person folder (~/.config/csm-agent-pack: one-time codes,
the gatekeeper's private key) and no shell command names it or runs a pseudo-terminal wrapper (script, unbuffer, expect, ...). The heartbeat is
stamped only from genuine hook input (a PreToolUse event with a session id and a transcript path).
Bash: the same rule applies to the command text (bash_check.py): a command that would write, delete, move or overwrite a path
the caller may not change is blocked. It reads text only, so a script that computes its target path is not caught: see CAVEATS.md.
"""
import json, math, os, pwd, re, sys, time
from datetime import datetime, timezone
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
PROTECTED_FILES = ("CLAUDE.md", "CAVEATS.md", "run_tests.sh")      # run_tests.sh: the one file outside scripts/ and tests/ a command may run
# Single files that .claude/settings.json denies to Edit and Write. The shell and the hook must refuse them too, or a redirect, tee, cp or an
# interpreter writes them anyway. This tuple is the built-in copy (the plugin carries no settings.json); denied_files() adds whatever the project's
# settings.json denies, and tests/test_path_guard.py fails if a denied file is missing here, so the two cannot drift apart.
STATE_FILES = ("state/send_allowlist.json", "state/graduated_classes.json", "state/release_tickets.json", "state/confirmed_recipients.json",
               "config/send_policy.json", "config/csm_identity.json", "config/csm_identity.local.json",
               "config/gatekeeper_public_key.pem")
# The run's own evidence and stop files. Agents never write these directly: scripts and hooks do (scripts/run_cost.py, cost_hook.py, audit_log.py,
# the scribe's scripts), and a person creates or removes the kill switch. state/SEND_PAUSE is NOT here: the scribe may create it to stop sends.
CONTROL_FILES = ("state/KILL_SWITCH", "state/guard_heartbeat.json", "state/writes.jsonl", "state/scribe_writes.jsonl", "state/scribe_state.json", "state/alerts_sent.json",
                 "state/review_ledger.jsonl", "state/run_costs.jsonl", "state/capabilities.json", "state/capabilities.md")
# Agents that read outside text (the injection route) and where each may write. A trailing / is a folder. Derived from each agent's file in
# .claude/agents/ ("write ONLY ..."); tests/test_path_guard_allowlist.py fails if an agent file names a write target outside its row.
SCRATCH = "state/scratch/"
READER_WRITES = {
    "risk-sentinel":     ("signals/risk/", SCRATCH),
    "expansion-scout":   ("signals/expansion/", SCRATCH),
    "adoption-monitor":  ("signals/adoption/", "signals/wins/", SCRATCH),
    "account-reviewer":  (SCRATCH,),
    "briefing-writer":   (SCRATCH,),
    "transcript-reader": (SCRATCH,),
    "signal-triage":     (SCRATCH,),
    "change-watcher":    (SCRATCH,),
    "evidence-verifier": (SCRATCH,),
    "market-sentinel":   (SCRATCH,),
    "data-mapper":       ("state/mapping/", SCRATCH),
}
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

def denied_files():
    """Plain file paths settings.json denies to Edit or Write (patterns with * are left to the folder rules), plus the built-in list."""
    out = set(STATE_FILES)
    try:
        deny = (json.loads((ROOT / ".claude/settings.json").read_text()).get("permissions") or {}).get("deny") or []
        for d in deny:
            m = re.fullmatch(r"(?:Edit|Write)\(([^*?\[\]()]+)\)", d) if isinstance(d, str) else None
            if m: out.add(m.group(1))
    except Exception:
        pass
    return tuple(sorted(out))

SINGLE_FILES = denied_files()

def protected(rel):
    return rel in PROTECTED_FILES or rel in SINGLE_FILES or rel.split("/")[0] in PROTECTED_DIRS

def maintainer_may(rel):
    return (rel in MAINTAINER_FILES or rel.split("/")[0] in MAINTAINER_DIRS) and rel not in CONTROL_FILES

def reader_rows(agent_type):
    """The folders a reader agent may write, or None when this agent is not in READER_WRITES (a plugin-scoped name counts by its last part)."""
    return READER_WRITES.get((agent_type or "").rsplit(":", 1)[-1])

def outside_reader_rows(rel, agent_type):
    rows = reader_rows(agent_type)
    return rows is not None and not any(rel.startswith(r) if r.endswith("/") else rel == r for r in rows)

def blocked_for(rel, agent_type):
    """Protected paths, the control files, and (for a reader agent) everything outside its own folders."""
    return protected(rel) or rel in CONTROL_FILES or outside_reader_rows(rel, agent_type)

def is_maintainer(agent_type):
    return agent_type == MAINTAINER or agent_type.endswith(":" + MAINTAINER)      # plugin-scoped name

def bash(command, cwd, agent_type):
    """Block a shell command whose text would change a path this caller may not change; return to let it run."""
    if not isinstance(command, str) or not command.strip():
        block("the Bash call has no command text, so it cannot be checked.")
    import bash_check
    may = (lambda rel: maintainer_may(rel)) if agent_type and is_maintainer(agent_type) else (lambda rel: False)
    why = bash_check.violation(command, cwd, ROOT, lambda rel: blocked_for(rel, agent_type), may, files=SINGLE_FILES + PROTECTED_FILES + CONTROL_FILES)
    if why is None:
        sys.exit(0)
    who = agent_type or "an agent without a type"
    block(f"{who} may not run this Bash command: {why}. Code and guardrails are changed by a person" +
          (" or the system-maintainer (code only)" if not (agent_type and is_maintainer(agent_type)) else " (the system-maintainer may change code only)") + ".",
          "write run output (signals/, state/, drafts/, decks/, actions/), use a script from scripts/, or report the problem in your reply.")

HEARTBEAT = "state/guard_heartbeat.json"
READ_TOOLS = ("Read", "Grep", "Glob", "NotebookRead", "LS")

def person_dirs():
    """Where the person-only one-time code and the gatekeeper's private key live (scripts/person_gate.py): ~/.config/csm-agent-pack of the OS user,
    and CSM_PERSON_DIR when it is set. No Claude tool call may read them or name them, the main session's included (WI-15)."""
    try: home = pwd.getpwuid(os.getuid()).pw_dir
    except Exception: home = os.path.expanduser("~")
    out = [Path(os.path.realpath(os.path.join(home, ".config", "csm-agent-pack")))]
    env = os.environ.get("CSM_PERSON_DIR")
    if env: out.append(Path(os.path.realpath(os.path.expanduser(env))))
    return out

def person_dir():
    return person_dirs()[-1]

def touches_person_dir(raw, cwd, glob_pattern=False):
    """True when a path is a person folder, inside it, or a folder above it (a search there reads it). / alone is not counted.
    For a Glob pattern, the part before the first wildcard is what is searched."""
    if not isinstance(raw, str) or not raw: return False
    if glob_pattern:
        cut = re.split(r"[*?\[{]", raw, maxsplit=1)[0]
        raw = cut if cut.endswith("/") or cut == raw else (os.path.dirname(cut) or ".")
    p = Path(os.path.expanduser(raw))
    if not p.is_absolute(): p = Path(cwd or ROOT) / p
    p = Path(os.path.realpath(p))
    return any(p == d or d in p.parents or (p in d.parents and p != Path(p.anchor)) for d in person_dirs())

WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SEARCH_TOOLS = ("Grep", "Glob", "LS")

def search_reaches_person(tool, tin, cwd):
    """A search rooted at / or at any folder above the person folder reads it (Grep path=/ glob=**/person_code.json); so does a glob
    argument that names it. None when the search stays clear."""
    root = tin.get("path") or cwd or str(ROOT)
    try:
        root = os.path.expanduser(root)
        r = Path(os.path.realpath(root if os.path.isabs(root) else os.path.join(cwd or str(ROOT), root)))
    except Exception: return "has a search folder the guard cannot read"
    if r == Path(r.anchor) or any(r in d.parents for d in person_dirs()):
        return f"may not search from {r}: the person folder (one-time codes, keys) is below it"
    for k in ("glob", "pattern") if tool == "Glob" else ("glob",):
        g = tin.get(k)
        if isinstance(g, str) and (re.search(r"person_code|person_key|gatekeeper_private_key|csm-agent-pack|\.config", g, re.I) or (os.path.isabs(os.path.expanduser(g)) and touches_person_dir(g, cwd, glob_pattern=True))):
            return f"may not search for '{g}': it names the person folder or its files"
    return None

def person_only_check(call, tin):
    """For every caller: no tool reads the person folder, and no shell command names it, changes CSM_PERSON_DIR or runs a pseudo-terminal wrapper."""
    tool, cwd = call.get("tool_name"), call.get("cwd")
    hint = "a person-only step (a one-time code, the gatekeeper's private key) is the person's own: they read the file themselves, outside Claude."
    if tool in WRITE_TOOLS and (call.get("agent_id") or call.get("agent_type")):
        text = json.dumps([tin.get(k) for k in ("content", "new_string", "new_source", "edits")])
        import bash_check
        m = bash_check.PERSON_WORDS.search(text) or re.search(r"\.config|getpwuid|expanduser|person_key|\bpty\b|openpty", text, re.I)
        if m: block(f"an agent may not write code or text that names the person folder or a way to it ('{m.group(0)}').", hint)
    if tool in READ_TOOLS or tool in WRITE_TOOLS:
        hit = any(touches_person_dir(tin.get(k), cwd) for k in PATH_KEYS) or (tool == "Glob" and touches_person_dir(tin.get("pattern"), tin.get("path") or cwd, glob_pattern=True))
        if hit: block(f"{tool} may not {'read' if tool in READ_TOOLS else 'write'} the person folder ({', '.join(map(str, person_dirs()))}): it holds the person's one-time codes and keys.", hint)
        if tool in SEARCH_TOOLS:
            why = search_reaches_person(tool, tin, cwd)
            if why: block(f"{tool} {why}.", hint)
        if tool in READ_TOOLS: sys.exit(0)
    if tool == "Bash":
        import bash_check
        why = next((w for w in (bash_check.person_violation(tin.get("command"), cwd or str(ROOT), d, str(ROOT)) for d in person_dirs()) if w), None)
        if why: block(f"this Bash command is refused for every session: {why}.", hint)

def genuine(call):
    """Hook input as Claude Code sends it: a PreToolUse event with a session id and a transcript path. guard_check.py's canned calls and
    JSON piped in by hand carry none of these, so they never stamp the heartbeat (UAT EC Top 2: guard_check.py opened the scribe's gate)."""
    return (call.get("hook_event_name") == "PreToolUse" and isinstance(call.get("session_id"), str) and call["session_id"].strip() != ""
            and isinstance(call.get("transcript_path"), str) and call["transcript_path"].strip() != "")

def installed_here():
    """True when this file runs from where Claude Code runs hooks (.claude/hooks/ of the project, or a plugin's guards/hooks/). A copy run
    from anywhere else by hand never stamps the heartbeat."""
    here = Path(os.path.realpath(__file__)).parent
    return here == Path(os.path.realpath(ROOT / ".claude/hooks")) or here.parts[-2:] == ("guards", "hooks")

def heartbeat():
    """Leave proof that this hook ran just now, at most once every 20 seconds. scripts/guard_proof.py reads it: the scribe of a real run refuses to
    write anything when no guard has run in the last minutes, because a guard that is not running protects nothing (CAVEATS G33c). It records the
    time only: no command, path or customer data. A failure to write is ignored: this hook never blocks on its own bookkeeping."""
    try:
        p, now = ROOT / HEARTBEAT, time.time()
        try: last = float(json.loads(p.read_text(encoding="utf-8")).get("epoch", 0))
        except Exception: last = 0.0
        if math.isfinite(last) and 0 <= now - last < 20: return
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"hook": "path_guard", "epoch": now, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass

def main():
    try:
        call = json.load(sys.stdin)
        tin = call.get("tool_input") or {}
        agent_id, agent_type = call.get("agent_id"), call.get("agent_type")
        if not isinstance(tin, dict) or any(x is not None and not isinstance(x, str) for x in (agent_id, agent_type)):
            raise ValueError("unexpected input shape")
    except Exception as e:
        block(f"could not read the tool call ({e}).")
    if genuine(call) and installed_here(): heartbeat()
    person_only_check(call, tin)
    if not agent_id and not agent_type:
        sys.exit(0)                                                  # the person's main session
    if call.get("tool_name") == "Bash":
        bash(tin.get("command"), call.get("cwd"), agent_type)
    raw = next((tin[k] for k in PATH_KEYS if isinstance(tin.get(k), str) and tin[k]), None)
    if raw is None:
        block("the call names no file path, so it cannot be checked.")
    rel = rel_to_root(raw, call.get("cwd"))
    who = agent_type or "an agent without a type"
    if rel is None:        # outside the pack folder (WI-19): a subagent never writes customer information where the pack's evidence, deletion and do-not-contact rules do not reach
        block(f"{who} may not write '{raw}': it is outside the pack folder, and customer information stays inside it.",
              "write run output inside this folder (signals/, state/, drafts/, decks/, actions/) or report the problem in your reply.")
    if not blocked_for(rel, agent_type):
        sys.exit(0)
    if rel in CONTROL_FILES:
        block(f"{who} may not write '{rel}': it is the run's own evidence or stop file, written by scripts and hooks and changed by a person only.",
              "use the script that records it (for example python3 scripts/run_cost.py record ...) or report the problem in your reply.")
    if not protected(rel) and outside_reader_rows(rel, agent_type):
        block(f"{who} may write only {', '.join(reader_rows(agent_type))} (not '{rel}'): it reads text from outside, so its writes are limited to its own output.",
              "write your output where your instructions say, or report the problem in your reply.")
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

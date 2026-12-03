#!/usr/bin/env python3
"""Read before you trust a folder: what would run on your machine, and is it what the pack ships? A read-only check for a fresh clone or a fork.

Usage: python3 scripts/clone_check.py            plain findings, exit 0 when nothing unexpected, exit 1 otherwise
       python3 scripts/clone_check.py --list     also print every hook command and permission rule it saw

Why: Claude Code runs a folder's hooks (.claude/settings.json) once you accept the trust prompt, and agents then run python3 scripts/... A changed fork
can add a hook that sends your files away, a permission that lets Bash run anything, or a connector you did not choose. This check looks at exactly
those places and says what differs from the pack's own list. It cannot prove the code under scripts/ is harmless: for a fork, also read what changed
against the original (git diff <original>/main -- .claude config scripts plugin requirements.txt requirements.lock .github). Writes nothing, opens no
network connection.
"""
import json, re, sys
from pathlib import Path
from common import ROOT
from common import plural as count_noun

# What the pack ships. A new hook or permission is added here, with a test, when it is added to the pack (tests/test_clone_check.py runs this on the pack itself).
HOOK = re.compile(r'^python3 "(?:\$CLAUDE_PROJECT_DIR|\$\{CLAUDE_PLUGIN_ROOT\})/(?:\.claude/hooks|hooks|scripts)/(?:guard|path_guard|audit_log|cost_hook|greet_hook)\.py"$')
# The plugin carries exactly three hooks: the connector guard, the path guard and the cost counter (no audit log), run from copies under plugin/guards/hooks.
PLUGIN_HOOK = re.compile(r'^python3 "\$\{CLAUDE_PLUGIN_ROOT\}/plugin/guards/hooks/(?:guard|path_guard|cost_hook)\.py"$')
SETTINGS_KEYS = {"permissions", "hooks"}
PERMISSION_KEYS = {"deny", "ask", "allow"}
ALLOW = {"Bash(python3 scripts/*)", "Bash(python3 tests/*)", "Bash(python3 evals/*)", "Bash(python3 -m pytest*)", "Bash(git status*)", "Bash(git diff*)", "Bash(git add*)", "Bash(git commit*)"}
RISKY = re.compile(r"curl|wget|\bnc\b|ncat|netcat|ssh|scp|sudo|\bsh\b|bash -c|eval|base64|powershell|Invoke-|pip install|npm |npx|http", re.I)
NETWORK_IMPORT = re.compile(r"^\s*(?:import|from)\s+(?:socket|urllib|http|requests|ftplib|smtplib|telnetlib|xmlrpc|asyncio|ssl|websockets?|aiohttp|httpx)\b", re.M)
CODE_RUN = re.compile(r"\b(?:subprocess|os\.system|os\.popen|os\.exec\w*|eval\(|exec\(|__import__|importlib|pickle|marshal|ctypes)\b")
HOOK_FILES = (".claude/hooks/guard.py", ".claude/hooks/path_guard.py", ".claude/hooks/audit_log.py", ".claude/hooks/bash_check.py", "scripts/cost_hook.py", "scripts/greet_hook.py",
              "plugin/guards/hooks/guard.py", "plugin/guards/hooks/path_guard.py", "plugin/guards/hooks/bash_check.py", "plugin/guards/hooks/cost_hook.py")

def load(rel):
    p = ROOT / rel
    if not p.is_file(): return None
    try: return json.loads(p.read_text(encoding="utf-8"))
    except ValueError: return "unreadable"

def hook_commands(settings):
    out = []
    for event, groups in (settings.get("hooks") or {}).items():
        for g in groups or []:
            for h in (g or {}).get("hooks") or []:
                out.append((event, (g or {}).get("matcher", ""), h.get("type"), h.get("command") or h.get("url") or ""))
    return out

def settings_findings(rel, listing):
    s = load(rel)
    if s is None: return []
    if s == "unreadable" or not isinstance(s, dict): return [f"{rel} cannot be read as settings"]
    out = []
    for k in sorted(set(s) - SETTINGS_KEYS):
        out.append(f"{rel} sets '{k}', which the pack does not use (it can run programs, change who you sign in as, or switch on connectors from the folder)")
    for event, matcher, typ, cmd in hook_commands(s):
        if listing: print(f"  hook  {rel}  {event} [{matcher}] {typ}: {cmd}")
        if typ != "command": out.append(f"{rel}: a {event} hook of type '{typ}' (the pack uses command hooks only): {cmd}")
        elif not HOOK.match(cmd): out.append(f"{rel}: a {event} hook runs something the pack does not ship: {cmd}")
    perms = s.get("permissions") or {}
    for k in sorted(set(perms) - PERMISSION_KEYS):
        out.append(f"{rel} sets permissions.{k} (the pack sets deny, ask and allow only)" + (": bypassPermissions skips every prompt" if "bypass" in json.dumps(perms.get(k)).lower() else ""))
    for a in perms.get("allow") or []:
        if listing: print(f"  allow {rel}  {a}")
        if a not in ALLOW: out.append(f"{rel} allows '{a}' without asking" + (" (it can reach the network or run arbitrary programs)" if RISKY.search(a) or a in ("Bash", "Bash(*)") else " (not in the pack's list)"))
    return out

def plugin_findings(listing):
    h = load("plugin/hooks.json")
    if h is None: return []
    if h == "unreadable" or not isinstance(h, dict): return ["plugin/hooks.json cannot be read"]
    out = []
    for event, matcher, typ, cmd in hook_commands(h):
        if listing: print(f"  hook  plugin/hooks.json  {event} [{matcher}] {typ}: {cmd}")
        if typ != "command" or not PLUGIN_HOOK.match(cmd): out.append(f"plugin/hooks.json: a {event} hook runs something the pack does not ship: {cmd}")
    return out

PLUGIN_KEYS = {"$schema", "name", "displayName", "version", "description", "author", "homepage", "repository", "license", "keywords", "metadata", "commands", "hooks"}

def plugin_manifest_findings(listing):
    """The plugin is this repository, so a fork's manifest decides what Claude Code loads at install. It may load the two plugin commands and the guard hooks file, nothing else."""
    out = []
    for rel in ("hooks/hooks.json", ".mcp.json", "settings.json", "agents", "skills", "commands", "bin", "monitors", "workflows", "output-styles"):
        if (ROOT / rel).exists(): out.append(f"{rel} sits at the repository root, which is the plugin root: Claude Code would load it when the plugin is installed")
    for h, orig in (("guard.py", ".claude/hooks"), ("path_guard.py", ".claude/hooks"), ("bash_check.py", ".claude/hooks"), ("cost_hook.py", "scripts")):
        a, b = ROOT / "plugin/guards/hooks" / h, ROOT / orig / h
        if a.is_file() and b.is_file() and a.read_bytes() != b.read_bytes(): out.append(f"plugin/guards/hooks/{h} is not the same file as {orig}/{h}: the plugin would run a different hook than the folder's own")
    m = load(".claude-plugin/plugin.json")
    if m is None: return out
    if m == "unreadable" or not isinstance(m, dict): return out + [".claude-plugin/plugin.json cannot be read"]
    if listing: print(f"  plugin .claude-plugin/plugin.json  commands {m.get('commands')} hooks {m.get('hooks')}")
    for k in sorted(set(m) - PLUGIN_KEYS): out.append(f".claude-plugin/plugin.json sets '{k}', which the pack's plugin does not use (it can load code or servers)")
    if m.get("hooks") != "./plugin/hooks.json": out.append(f".claude-plugin/plugin.json loads hooks from {m.get('hooks')!r}, not ./plugin/hooks.json")
    if m.get("commands") != ["./plugin/commands"]: out.append(f".claude-plugin/plugin.json loads commands from {m.get('commands')!r}, not ['./plugin/commands']")
    mk = load(".claude-plugin/marketplace.json")
    if isinstance(mk, dict):
        for pl in mk.get("plugins") or []:
            if listing: print(f"  plugin .claude-plugin/marketplace.json  {pl.get('name')} from {pl.get('source')}")
            if pl.get("source") not in ("./", "."): out.append(f".claude-plugin/marketplace.json lists plugin '{pl.get('name')}' from {pl.get('source')!r}: the pack's marketplace offers only this repository")
            if set(pl) & {"hooks", "mcpServers", "commands", "agents", "skills", "lspServers", "settings"}: out.append(f".claude-plugin/marketplace.json entry '{pl.get('name')}' adds components of its own")
    elif mk == "unreadable": out.append(".claude-plugin/marketplace.json cannot be read")
    return out

def mcp_findings(listing):
    out = []
    for rel in (".mcp.json", ".claude/.mcp.json"):
        m = load(rel)
        if m is None: continue
        if m == "unreadable": out.append(f"{rel} cannot be read"); continue
        for name, spec in ((m.get("mcpServers") or {}) if isinstance(m, dict) else {}).items():
            where = (spec or {}).get("url") or " ".join([str((spec or {}).get("command", ""))] + [str(x) for x in (spec or {}).get("args", [])])
            if listing: print(f"  mcp   {rel}  {name}: {where}")
            out.append(f"{rel} adds the connector '{name}' ({where.strip() or 'no address'}): a fresh clone has no such file, so it was added by someone; keep only servers your company approved")
    return out

def hook_code_findings():
    out = []
    for rel in HOOK_FILES:
        p = ROOT / rel
        if not p.is_file(): continue
        t = p.read_text(encoding="utf-8")
        n = sorted({m.group(0).split()[-1] for m in NETWORK_IMPORT.finditer(t)})
        if n: out.append(f"{rel} imports a network module ({', '.join(n)}): the pack's hooks work on local files only")
        c = sorted(set(CODE_RUN.findall(t)))
        if c: out.append(f"{rel} starts or builds code at run time ({', '.join(c)}): the pack's hooks do not")
    return out

def dependency_findings():
    out = []
    req = ROOT / "requirements.txt"
    if req.is_file():
        for line in req.read_text(encoding="utf-8").splitlines():
            code = line.split("#")[0].strip()
            if not code: continue
            if re.search(r"://|^-[-\w]*(index-url|find-links|e\b)|\bgit\+|@\s*\S+://", code, re.I): out.append(f"requirements.txt line '{code}' installs from somewhere other than the normal package index")
    lock = ROOT / "requirements.lock"
    if not lock.is_file(): out.append("requirements.lock is missing: without it pip installs whatever version is newest that day, with no hash check")
    else:
        t = lock.read_text(encoding="utf-8")
        pins = re.findall(r"^([A-Za-z0-9_.-]+)==", t, re.M)
        blocks = re.split(r"\n(?=[A-Za-z0-9_.-]+==)", t)
        nohash = [b.split("==")[0].split("\n")[-1] for b in blocks if re.match(r"[A-Za-z0-9_.-]+==", b) and "--hash=sha256:" not in b]
        if not pins: out.append("requirements.lock names no packages")
        if nohash: out.append(f"requirements.lock has no hash for: {', '.join(nohash)}")
        if re.search(r"://|--index-url|--extra-index-url|--find-links", t): out.append("requirements.lock points pip at another package index or a web address")
    return out

def workflow_findings():
    out = []
    for f in sorted((ROOT / ".github/workflows").glob("*.y*ml")) if (ROOT / ".github/workflows").is_dir() else []:
        code = "\n".join(l for l in f.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#"))
        if "pull_request_target" in code: out.append(f".github/workflows/{f.name} uses pull_request_target (a pull request from a fork would run with your repository's secrets)")
    return out

def run(listing=False):
    out = []
    for rel in (".claude/settings.json", ".claude/settings.local.json"): out += settings_findings(rel, listing)
    out += plugin_findings(listing) + plugin_manifest_findings(listing) + mcp_findings(listing) + hook_code_findings() + dependency_findings() + workflow_findings()
    return out

if __name__ == "__main__":
    findings = run("--list" in sys.argv)
    if not findings:
        print("Nothing unexpected: the hooks, permissions, connectors, dependency files and workflows are the ones the pack ships.\n"
              "This does not prove the code under scripts/ is harmless. For a fork, also read: git diff <original>/main -- .claude config scripts plugin requirements.txt requirements.lock .github")
        sys.exit(0)
    print(f"{count_noun(len(findings), 'thing')} to read before you trust this folder:")
    for f in findings: print(f"  - {f}")
    print("\nIf you did not add these yourself, do not accept the Claude Code trust prompt for this folder; read docs/BEFORE_YOU_TRUST_A_CLONE.md.")
    sys.exit(1)

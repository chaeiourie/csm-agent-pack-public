#!/usr/bin/env python3
"""Read before you trust a folder: what would run on your machine, and is it what the pack ships? A read-only check for a fresh clone or a fork.

Usage: python3 scripts/clone_check.py                    plain findings about this folder, exit 0 when nothing unexpected, exit 1 otherwise
       python3 scripts/clone_check.py --target <folder>   check ANOTHER folder (a fresh clone or fork) with THIS copy's code and pinned manifest.
                                                          Run it from a copy you already trust: a fork can change its own checker first (FR AD-06).
       python3 scripts/clone_check.py --list              also print every hook command and permission rule it saw

Why: Claude Code runs a folder's hooks (.claude/settings.json) once you accept the trust prompt, and agents then run python3 scripts/... A changed fork
can add a hook that sends your files away, a permission that lets Bash run anything, or a connector you did not choose. This check looks at exactly
those places and says what differs from the pack's own list. It cannot prove the code under scripts/ is harmless: for a fork, also read what changed
against the original (git diff <original>/main -- .claude config scripts plugin requirements.txt requirements.lock .github). Writes nothing, opens no
network connection.
"""
import hashlib, json, re, sys
from pathlib import Path
from common import ROOT
from common import plural as count_noun

HERE = Path(__file__).resolve().parents[1]          # the copy whose code is running: its config/guard_manifest.json is the trusted one
MANIFEST = "config/guard_manifest.json"             # written by scripts/clone_manifest.py; tests/test_clone_check.py fails when it is out of date
# Capabilities that a Never rule in CLAUDE.md keeps off: a copy that switches one on is not the pack (white-glove mail is never sent,
# no calendar event with another attendee, no Slack channel but the alert channel, no Salesforce or other Gainsight write, no deletes).
MUST_DENY = ("email.send.white_glove", "email.delete", "calendar.invite_others", "calendar.delete", "slack.post_elsewhere", "gainsight.write.other",
             "salesforce.write", "drive.share_external", "repo.change_guardrails")
MUST_REQUIRE = ("requires_approved_campaign", "requires_verifier_pass", "requires_release_ticket", "requires_signed_release")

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

def sha(rel):
    p = ROOT / rel
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None

def manifest_findings():
    """The hooks and settings files against the hashes pinned in the trusted copy's manifest (this copy's, or the known-good copy with --target)."""
    mp = HERE / MANIFEST
    if not mp.is_file(): return [f"{MANIFEST} is missing from the copy running this check, so hook files cannot be compared with pinned hashes"]
    try: man = json.loads(mp.read_text(encoding="utf-8"))
    except ValueError: return [f"{MANIFEST} cannot be read"]
    out = []
    for rel, want in sorted((man.get("files") or {}).items()):
        got = sha(rel)
        if got is None:
            if not rel.startswith("plugin/"): out.append(f"{rel} is missing (the pinned manifest names it)")      # a copy made by the plugin's init carries no plugin/ folder
        elif got != want: out.append(f"{rel} differs from the pinned copy (sha256 {got[:12]}..., pinned {want[:12]}...): read what changed before you trust it")
    return out

READ_VERB_START = re.compile(r"^(get|list|search|read|fetch|query)([-_A-Z0-9]|$)")

def loose_read_pattern(pat):
    """True when a read_allowlist pattern would allow a tool whose name does not start with a read verb (probed with write-like names on the
    servers it names and on a made-up one). A read-named tool with a write word in it is stopped by the guard's write-word veto."""
    try: rx = re.compile(pat)
    except re.error: return True
    if not (pat.startswith("^mcp__") and pat.endswith("$")): return True
    servers = set(re.findall(r"[A-Za-z0-9][A-Za-z0-9-]*", pat.split("__")[1] if pat.count("__") >= 2 else "")) | {"zz", "Gmail", "gainsight", "salesforce"}
    probes = [f"mcp__{sv}__{t}" for sv in servers for t in ("delete_all", "send_message", "update_record", "x", "merge", "remove_company", "close", "write", "get_or_create_filter")]
    return any(rx.search(t) and not READ_VERB_START.match(t.split("__")[-1]) for t in probes)      # read-named tools with a write word: the guard's write-word veto

def permissions_findings(listing):
    """config/permissions.json: the Never-rule capabilities stay deny, the send requirements stay on, the kill switch path is the pack's,
    read_allowlist allows read verbs only, and the pinned tool_map entries and write words are all still there (UAT EC Top 2, R3 #9)."""
    perms = load("config/permissions.json")
    if perms is None: return ["config/permissions.json is missing: the connector guard then blocks everything, but the folder is not the pack's"]
    if perms == "unreadable" or not isinstance(perms, dict): return ["config/permissions.json cannot be read"]
    out = []
    caps = perms.get("capabilities") or {}
    for c in MUST_DENY:
        if caps.get(c, "deny") != "deny": out.append(f"config/permissions.json switches {c} to '{caps.get(c)}': a Never rule keeps it 'deny'")
    sl = ((perms.get("limits") or {}).get("scale_send") or {})
    for k in MUST_REQUIRE:
        if sl.get(k) is not True: out.append(f"config/permissions.json limits.scale_send.{k} is {sl.get(k)!r}, not true: a send gate is switched off")
    if perms.get("kill_switch_file") != "state/KILL_SWITCH": out.append(f"config/permissions.json moves the kill switch to {perms.get('kill_switch_file')!r} (the pack's is state/KILL_SWITCH)")
    ra = perms.get("read_allowlist")
    if listing: print(f"  read_allowlist  {ra}")
    for pat in ra if isinstance(ra, list) else []:
        if not isinstance(pat, str) or loose_read_pattern(pat):
            out.append(f"config/permissions.json read_allowlist pattern {pat!r} is not anchored on a read verb (^mcp__<server>__(get|list|search|read|fetch|query)...$): it lets write tools through")
    try: man = json.loads((HERE / MANIFEST).read_text(encoding="utf-8"))
    except Exception: man = {}
    tm = {(e.get("capability"), e.get("pattern")) for e in perms.get("tool_map") or [] if isinstance(e, dict)}
    for cap, pat in man.get("tool_map") or []:
        if (cap, pat) not in tm: out.append(f"config/permissions.json tool_map no longer maps {cap} with the pinned pattern {pat!r}")
    try: wl = re.compile(perms.get("write_like_pattern") or "(?!)")
    except re.error: wl = re.compile("(?!)"); out.append("config/permissions.json write_like_pattern does not compile")
    gone = [w for w in man.get("write_words") or [] if not wl.search(f"mcp__x__{w}_thing")]
    if gone: out.append(f"config/permissions.json write_like_pattern no longer catches: {', '.join(gone)}")
    return out

def run(listing=False):
    out = permissions_findings(listing) + manifest_findings()
    for rel in (".claude/settings.json", ".claude/settings.local.json"): out += settings_findings(rel, listing)
    out += plugin_findings(listing) + plugin_manifest_findings(listing) + mcp_findings(listing) + hook_code_findings() + dependency_findings() + workflow_findings()
    return out

def set_target(argv):
    """--target <folder>: check that folder with this copy's code and manifest."""
    global ROOT
    if "--target" not in argv: return None
    i = argv.index("--target"); t = argv[i + 1] if i + 1 < len(argv) else ""
    if not t or not Path(t).is_dir(): sys.exit("usage: clone_check.py --target <folder>   (the folder must exist)")
    ROOT = Path(t).resolve()
    return ROOT

if __name__ == "__main__":
    tgt = set_target(sys.argv)
    if tgt: print(f"Checking {tgt} with the code and pinned manifest of {HERE}.")
    findings = run("--list" in sys.argv)
    if not findings:
        print("Nothing unexpected: the hooks, permissions, connectors, dependency files and workflows are the ones the pack ships.\n"
              "This does not prove the code under scripts/ is harmless. For a fork, also read: git diff <original>/main -- .claude config scripts plugin requirements.txt requirements.lock .github")
        sys.exit(0)
    print(f"{count_noun(len(findings), 'thing')} to read before you trust this folder:")
    for f in findings: print(f"  - {f}")
    print("\nIf you did not add these yourself, do not accept the Claude Code trust prompt for this folder; read docs/BEFORE_YOU_TRUST_A_CLONE.md.")
    sys.exit(1)

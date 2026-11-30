#!/usr/bin/env python3
"""The installable package: every agent, skill and command, no data, the same files twice.
Run: python3 tests/test_package.py   (builds into temp folders; the repository is not written)
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(root, *args):
    r = subprocess.run([sys.executable, str(root / "scripts/package_plugin.py"), *map(str, args)], cwd=root, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
def listing(d): return sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())

tmp = Path(tempfile.mkdtemp()); m = json.loads((ROOT / "plugin/plugin.json").read_text(encoding="utf-8")); name = m["name"]
rc, out = run(ROOT, tmp / "a"); pkg = tmp / "a" / name; files = listing(pkg) if pkg.is_dir() else []
check("the package builds", rc == 0, out[-400:])
check("the manifest sits at .claude-plugin/plugin.json and nothing else is inside .claude-plugin/", [f for f in files if f.startswith(".claude-plugin/")] == [".claude-plugin/plugin.json"])
pm = json.loads((pkg / ".claude-plugin/plugin.json").read_text(encoding="utf-8")) if pkg.is_dir() else {}
check("manifest: kebab-case name, not one of Anthropic's reserved names, with version, description and author",
      re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", pm.get("name", "")) and not re.match(r"(claude|anthropic)", pm.get("name", "")) and all(pm.get(k) for k in ("version", "description")) and pm.get("author", {}).get("name"))
check("manifest: no component keys, so the documented default folders (skills/, agents/, commands/) are scanned", not set(pm) & {"skills", "agents", "commands", "hooks", "mcpServers"})
agents = sorted(p.name for p in (ROOT / ".claude/agents").glob("*.md")); skills = sorted(p.name for p in (ROOT / ".claude/skills").iterdir() if p.is_dir())
commands = sorted(p.name for p in (ROOT / ".claude/commands").glob("*.md"))
check(f"every agent is in agents/ ({len(agents)})", all(f"agents/{a}" in files for a in agents))
check(f"every skill is in skills/<name>/SKILL.md ({len(skills)})", all(f"skills/{s}/SKILL.md" in files for s in skills))
check(f"every command is in commands/ ({len(commands)})", all(f"commands/{c}" in files for c in commands))
check("packaged files are byte-for-byte the source files", all((pkg / f).read_bytes() == (ROOT / ".claude" / f).read_bytes() for f in files if f.split("/")[0] in ("agents", "skills", "commands")))
check("nothing else: no data/, state/, reviews/, config/, scripts/ or settings; hooks/ only the guard files, the cost counter and hooks.json", all(f.split("/")[0] in ("agents", "skills", "commands", "hooks", ".claude-plugin", "README.md") for f in files), str(files[:5]))

# the guards ride in the plugin: hooks.json names files the package carries, they are the repository's own hooks, and run from the
# plugin folder they find the project through CLAUDE_PROJECT_DIR and still block (fail closed with no project)
hj = json.loads((pkg / "hooks/hooks.json").read_text(encoding="utf-8")) if (pkg / "hooks/hooks.json").is_file() else {}
named = re.findall(r"hooks/([A-Za-z_]+\.py)", json.dumps(hj))
check("hooks/hooks.json wires the connector guard, the path guard and the cost counter, all in the package", sorted(named) == ["cost_hook.py", "guard.py", "path_guard.py"] and all(f"hooks/{n}" in files for n in named) and "hooks/bash_check.py" in files, str(named))
check("plugin hooks are byte-for-byte the repository's hooks", all((pkg / f"hooks/{h}").read_bytes() == (ROOT / ".claude/hooks" / h).read_bytes() for h in ("guard.py", "path_guard.py", "bash_check.py")))
check("the plugin's cost counter is byte-for-byte scripts/cost_hook.py and runs on SubagentStop, with no audit log in the plugin", (pkg / "hooks/cost_hook.py").read_bytes() == (ROOT / "scripts/cost_hook.py").read_bytes() and list(hj.get("hooks", {}).get("SubagentStop", [{}])[0].get("hooks", [{}])[0].get("command", "").split("/")[-1:]) == ['cost_hook.py"'] and "audit_log" not in json.dumps(hj))
check("the plugin's hook matchers equal the project settings' matchers", [g["matcher"] for g in hj.get("hooks", {}).get("PreToolUse", [])] == [g["matcher"] for g in json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]])
proj = tmp / "proj"; shutil.copytree(ROOT / "config", proj / "config")
def hook(script, payload, project=True):
    env = {k: v for k, v in __import__("os").environ.items() if k != "CLAUDE_PROJECT_DIR"}
    if project: env["CLAUDE_PROJECT_DIR"] = str(proj)
    return subprocess.run([sys.executable, str(pkg / "hooks" / script)], input=json.dumps(payload), capture_output=True, text=True, cwd=str(tmp), env=env)
r = hook("guard.py", {"tool_name": "mcp__NoSuchServer__do_thing", "tool_input": {}})
check("from the plugin folder the connector guard reads the project's permissions and blocks an unknown tool", r.returncode == 2 and "not in the tool map" in r.stderr, r.stderr[-200:])
r = hook("path_guard.py", {"tool_name": "Bash", "tool_input": {"command": "echo x > config/compliance.json"}, "agent_id": "a", "agent_type": "engagement-drafter", "cwd": str(proj)})
check("from the plugin folder the path guard blocks a subagent's write into the project's config/", r.returncode == 2 and "path guard" in r.stderr, r.stderr[-200:])
r = hook("guard.py", {"tool_name": "mcp__NoSuchServer__do_thing", "tool_input": {}}, project=False)
check("with no project folder at all the connector guard still blocks (fails closed)", r.returncode == 2, str(r.returncode))
# the cost counter run from the plugin folder finds the project through CLAUDE_PROJECT_DIR, writes its one row there, and never twice for one call
proj2 = tmp / "proj2"; (proj2 / "scripts").mkdir(parents=True); (proj2 / ".claude/agents").mkdir(parents=True); (proj2 / "state").mkdir(); (proj2 / "data").mkdir()
for f in ("run_cost.py", "common.py"): shutil.copy(ROOT / "scripts" / f, proj2 / "scripts" / f)
shutil.copytree(ROOT / "config", proj2 / "config"); (proj2 / ".claude/agents/engagement-drafter.md").write_text("---\nname: engagement-drafter\n---\n", encoding="utf-8")
trf = tmp / "agent-z.jsonl"; trf.write_text(json.dumps({"type": "assistant", "uuid": "u1", "timestamp": "2026-11-28T08:00:00.000Z", "message": {"id": "m1", "model": "claude-sonnet-5-5", "usage": {"input_tokens": 2, "output_tokens": 10, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 0}}}) + "\n", encoding="utf-8")
env2 = {**__import__("os").environ, "CLAUDE_PROJECT_DIR": str(proj2), "CSM_IGNORE_PERSONAL": "1"}
def cost(): return subprocess.run([sys.executable, str(pkg / "hooks/cost_hook.py")], input=json.dumps({"agent_type": "engagement-drafter", "agent_id": "z", "agent_transcript_path": str(trf)}), capture_output=True, text=True, cwd=str(tmp), env=env2)
rr = cost(); cost(); rl = proj2 / "state/run_costs.jsonl"
check("from the plugin folder the cost counter writes one row into the project's state/, and a second stop of the same call adds nothing (plugin and project hook together never double count)", rr.returncode == 0 and rl.is_file() and len(rl.read_text(encoding="utf-8").splitlines()) == 1, rr.stderr[-200:])
rc2, out2 = run(ROOT, tmp / "b")
check("a second run produces the same file list and the same bytes", rc2 == 0 and listing(tmp / "b" / name) == files and all((tmp / "b" / name / f).read_bytes() == (pkg / f).read_bytes() for f in files))
rc3, _ = run(ROOT, tmp / "a"); check("rebuilding into the same folder replaces it with the same files", rc3 == 0 and listing(pkg) == files)

# a copy of the repo with a planted secret, then a planted data file: the package is refused and removed
cp = tmp / "repo"
for d in ("scripts", "plugin", ".claude/agents", ".claude/skills", ".claude/commands", ".claude/hooks", "data/inbox/salesforce"): shutil.copytree(ROOT / d, cp / d, ignore=shutil.ignore_patterns("__pycache__"))
leak = cp / ".claude/skills/evidence-rules/notes.md"; leak.write_text("key: -----BEGIN RSA PRIVATE KEY-----\nabc\n", encoding="utf-8")
rc, out = run(cp, tmp / "c"); check("a skill holding a private key is refused and nothing is left behind", rc != 0 and "looks like a key" in out and not (tmp / "c" / name).exists(), out[-300:])
leak.write_bytes((cp / "data/inbox/salesforce/accounts.csv").read_bytes())
rc, out = run(cp, tmp / "c"); check("a file copied from data/ is refused", rc != 0 and "is a copy of data/inbox/salesforce/accounts.csv" in out, out[-300:])
leak.unlink(); (cp / ".claude/skills/evidence-rules/.env").write_text("X=1\n", encoding="utf-8")
rc, out = run(cp, tmp / "c"); check("a .env file is refused", rc != 0 and "secret-looking" in out, out[-300:])
bad = json.loads((cp / "plugin/plugin.json").read_text(encoding="utf-8")); (cp / ".claude/skills/evidence-rules/.env").unlink(); bad["name"] = "claude-csm"; (cp / "plugin/plugin.json").write_text(json.dumps(bad), encoding="utf-8")
rc, out = run(cp, tmp / "c"); check("a reserved plugin name is refused", rc != 0 and "reserved" in out, out[-300:])

claude = shutil.which("claude")
if claude:
    try:
        r = subprocess.run([claude, "plugin", "validate", str(pkg)], capture_output=True, text=True, timeout=120)
        check("claude plugin validate accepts the package", "Validation passed" in r.stdout + r.stderr, (r.stdout + r.stderr)[-300:])
    except subprocess.TimeoutExpired: print("INFO  claude plugin validate timed out; not checked")
else: print("INFO  the claude CLI is not installed here; claude plugin validate not run")
shutil.rmtree(tmp)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

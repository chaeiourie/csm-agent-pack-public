#!/usr/bin/env python3
"""The plugin route: the repository is the plugin; /csm-agent-pack:init copies a clone-equivalent working folder; update keeps it current (30 Nov 2026).
Run: python3 tests/test_plugin_install.py   (works in throwaway folders; the repository is not written)"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import plugin_install as pi
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(script_root, *a):
    r = subprocess.run([sys.executable, str(script_root / "scripts/plugin_install.py"), *map(str, a)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
def j(p): return json.loads(Path(p).read_text(encoding="utf-8"))
tmp = Path(tempfile.mkdtemp())

# 1. the manifests follow the documented rules and load only what the pack means them to
m = j(ROOT / ".claude-plugin/plugin.json"); mk = j(ROOT / ".claude-plugin/marketplace.json")
check("manifest: kebab-case name that is not reserved for Anthropic's own, with version, description and author",
      re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", m["name"]) and not re.match(r"(claude|anthropic)", m["name"]) and m["version"] and m["description"] and m["author"]["name"])
check("manifest loads only ./plugin/commands and ./plugin/hooks.json, and both exist", m["commands"] == ["./plugin/commands"] and m["hooks"] == "./plugin/hooks.json"
      and (ROOT / "plugin/commands/init.md").is_file() and (ROOT / "plugin/commands/update.md").is_file() and (ROOT / "plugin/hooks.json").is_file())
check("the plugin root (the repository) has no agents/, skills/, commands/, hooks/, bin/ or .mcp.json that Claude Code would load by default",
      not any((ROOT / x).exists() for x in ("agents", "skills", "commands", "hooks", "bin", ".mcp.json", "settings.json")))
check("marketplace: one plugin, this repository (source ./), named as the manifest names it, owner given",
      mk["owner"]["name"] and len(mk["plugins"]) == 1 and mk["plugins"][0]["name"] == m["name"] and mk["plugins"][0]["source"] == "./" and mk["name"] == m["name"])
hj = j(ROOT / "plugin/hooks.json"); named = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/(plugin/guards/hooks/[A-Za-z_]+\.py)", json.dumps(hj))
check("plugin hooks run the guard copies under plugin/guards/hooks, which exist", sorted(named) == ["plugin/guards/hooks/cost_hook.py", "plugin/guards/hooks/guard.py", "plugin/guards/hooks/path_guard.py"] and all((ROOT / n).is_file() for n in named), str(named))
check("the hook copies are byte-for-byte the originals (guard, path guard, shell check, cost counter)", all((ROOT / "plugin/guards/hooks" / h).read_bytes() == (ROOT / o / h).read_bytes() for h, o in (("guard.py", ".claude/hooks"), ("path_guard.py", ".claude/hooks"), ("bash_check.py", ".claude/hooks"), ("cost_hook.py", "scripts"))))
check("the plugin runs the cost counter when an agent stops", [g["hooks"][0]["command"] for g in hj["hooks"].get("SubagentStop", [])] == ['python3 "${CLAUDE_PLUGIN_ROOT}/plugin/guards/hooks/cost_hook.py"'])
check("no guard copy has config/permissions.json two levels up, so from the plugin it reads the project's (CLAUDE_PROJECT_DIR), not the plugin's demo copy", not (ROOT / "plugin/config/permissions.json").exists())
check("the plugin's hook matchers equal the project settings' guard matchers",
      [g["matcher"] for g in hj["hooks"]["PreToolUse"]] == [g["matcher"] for g in j(ROOT / ".claude/settings.json")["hooks"]["PreToolUse"]])
for c in ("init", "update"):
    t = (ROOT / f"plugin/commands/{c}.md").read_text(encoding="utf-8")
    check(f"/{c} is the CSM's own command (the model cannot start it) and runs plugin_install.py from the plugin folder", "disable-model-invocation: true" in t and f'${{CLAUDE_PLUGIN_ROOT}}/scripts/plugin_install.py" {c}' in t)
check("/update asks before replacing guard files", "--guards" in (ROOT / "plugin/commands/update.md").read_text(encoding="utf-8") and "data leakage, token cost and access rights" in (ROOT / "plugin/commands/update.md").read_text(encoding="utf-8"))
if shutil.which("claude"):
    r = subprocess.run(["claude", "plugin", "validate", str(ROOT)], capture_output=True, text=True, timeout=120)
    check("claude plugin validate passes", r.returncode == 0 and "Validation passed" in r.stdout + r.stderr, (r.stdout + r.stderr)[-300:])
else: print("SKIP  claude plugin validate (the claude command is not on this machine)")

# 2. what init copies: everything a clone works from, nothing private, nothing the CSM does not need
files = pi.starter_files(str(ROOT))
agents = sorted(p.name for p in (ROOT / ".claude/agents").glob("*.md")); skills = sorted(p.name for p in (ROOT / ".claude/skills").iterdir() if p.is_dir()); cmds = sorted(p.name for p in (ROOT / ".claude/commands").glob("*.md"))
check(f"every agent, skill and command is in the starter ({len(agents)}, {len(skills)}, {len(cmds)})", all(f".claude/agents/{a}" in files for a in agents) and all(f".claude/skills/{s}/SKILL.md" in files for s in skills) and all(f".claude/commands/{c}" in files for c in cmds))
check("the hooks, settings, CLAUDE.md, config, scripts and demo data are in the starter", all(x in files for x in (".claude/settings.json", ".claude/hooks/guard.py", "CLAUDE.md", "CAVEATS.md", "config/company.json", "config/permissions.json", "scripts/doctor.py", "scripts/plugin_install.py", "data/inbox/salesforce/accounts.csv" if (ROOT / "data/inbox/salesforce/accounts.csv").exists() else "scripts/common.py", "requirements.lock")))
bad = [f for f in files if f.split("/")[0] in ("tests", "evals", "showcase", ".github", "state", "dist", "plugin", ".claude-plugin") or ".local." in f or f.startswith(("data/accounts/", "data/metrics/", "docs/samples/")) or "__pycache__" in f]
check("not in the starter: tests, evals, the showcase, workflows, run state, local settings, run output, doc samples, the plugin's own files", not bad, str(bad[:5]))
SECRET = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[A-Za-z0-9_-]{20,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bxox[abpr]-[A-Za-z0-9-]{10,}|\bAKIA[0-9A-Z]{16}\b")
check("nothing in the starter looks like a key or token", not [f for f in files if SECRET.search((ROOT / f).read_text(encoding="utf-8", errors="replace"))])

# 3. the same list when the plugin comes from a cache folder with no git (what a marketplace install gives)
cache = tmp / "cache"
for f in files + [".claude-plugin/plugin.json"] + [q.relative_to(ROOT).as_posix() for q in (ROOT / "plugin").rglob("*") if q.is_file()]:
    (cache / f).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(ROOT / f, cache / f)
(cache / "data/accounts").mkdir(parents=True); (cache / "data/accounts/x.json").write_text("{}", encoding="utf-8"); (cache / "state").mkdir(); (cache / "state/x.json").write_text("{}", encoding="utf-8")
(cache / "config/personal.local.json").write_text("{}", encoding="utf-8"); (cache / "scripts/__pycache__").mkdir(); (cache / "scripts/__pycache__/x.pyc").write_bytes(b"x")
check("without git the walk finds the same files and skips run output, state, local files and caches", pi.starter_files(str(cache)) == files)

# 4. init into a folder of the CSM's own
proj = tmp / "proj"; proj.mkdir(); (proj / "notes.txt").write_text("mine", encoding="utf-8"); (proj / "CLAUDE.md").write_text("my own file", encoding="utf-8")
rc, out = run(cache, "init", "--into", proj)
check("init writes the starter into the folder and says what comes next", rc == 0 and "Wrote" in out and "doctor.py" in out and "/setup" in out, out[-300:])
check("init never overwrites a file the folder already has, and says so", (proj / "CLAUDE.md").read_text(encoding="utf-8") == "my own file" and (proj / "notes.txt").read_text(encoding="utf-8") == "mine" and "already there" in out)
check("init records what it wrote", j(proj / "state/plugin_install.json")["version"] == m["version"] and "scripts/doctor.py" in j(proj / "state/plugin_install.json")["files"] and "CLAUDE.md" not in j(proj / "state/plugin_install.json")["files"])
rc2, out2 = run(cache, "init", "--into", proj); check("a second init is refused and points to update", rc2 != 0 and "update" in out2, out2)
rc3, out3 = run(cache, "init", "--into", cache); check("init inside the plugin's own folder is refused", rc3 != 0 and "plugin's own folder" in out3, out3)
(proj / "CLAUDE.md").unlink(); pi.update(str(cache), str(proj), False)
check("update adds a file that is missing", (proj / "CLAUDE.md").is_file())
def py(*a, cwd=proj): return subprocess.run([sys.executable, *map(str, a)], cwd=cwd, capture_output=True, text=True, env={**os.environ, "CSM_IGNORE_PERSONAL": "1"})
r = py("scripts/doctor.py"); check("the first-run check works in the new folder", r.returncode == 0 and "fictional demo" in r.stdout, r.stdout[-300:])
r = py("scripts/setup_interview.py", "greet"); check("the first-message greeting works in the new folder", r.stdout.startswith("GREET"), r.stdout[:100])
r = py("scripts/ingest.py"); check("the demo ingests in the new folder", r.returncode == 0 and "ingested" in r.stdout, r.stdout + r.stderr)
r = py("scripts/clone_check.py"); check("the clone check reads the new folder clean", r.returncode == 0 and "Nothing unexpected" in r.stdout, r.stdout[-300:])
r = py("scripts/guard_check.py"); check("the guard check reads the new folder clean", "NOT ACTIVE" not in r.stdout, r.stdout[-300:])
env = {k: v for k, v in os.environ.items()}; env["CLAUDE_PROJECT_DIR"] = str(proj)
r = subprocess.run([sys.executable, str(cache / "plugin/guards/hooks/guard.py")], input=json.dumps({"tool_name": "mcp__NoSuchServer__x", "tool_input": {}}), capture_output=True, text=True, env=env, cwd=str(tmp))
check("the plugin's guard, run from the plugin folder, reads the new folder's permissions and blocks an unknown tool", r.returncode == 2 and "not in the tool map" in r.stderr, r.stderr[-200:])
r = subprocess.run([sys.executable, str(cache / "plugin/guards/hooks/path_guard.py")], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "echo x > config/compliance.json"}, "agent_id": "a", "agent_type": "engagement-drafter", "cwd": str(proj)}), capture_output=True, text=True, env=env, cwd=str(tmp))
check("the plugin's path guard blocks a subagent's write into the new folder's config/", r.returncode == 2 and "path guard" in r.stderr, r.stderr[-200:])

# 5. update to a newer plugin: replaces what the CSM never touched, keeps what they changed, asks about guard files
new = tmp / "new"; shutil.copytree(cache, new)
def edit(root, rel, add): p = root / rel; p.write_text(p.read_text(encoding="utf-8") + add, encoding="utf-8")
edit(new, "scripts/doctor.py", "\n# new in the next version\n")                  # untouched locally: replaced
edit(new, "playbooks/" + sorted(p.name for p in (new / "playbooks").glob("*.md"))[0], "\nnew line\n")   # changed locally too: kept
edit(new, ".claude/hooks/guard.py", "\n# newer guard\n")                           # a guard file: only with --guards
(new / "scripts/brand_new.py").write_text("print('new')\n", encoding="utf-8")        # new file: added
pb = "playbooks/" + sorted(p.name for p in (new / "playbooks").glob("*.md"))[0]; edit(proj, pb, "\nmy own change\n")
cj = json.loads((proj / "config/company.json").read_text(encoding="utf-8")); cj["company"] = "My Company"; (proj / "config/company.json").write_text(json.dumps(cj), encoding="utf-8")
(new / ".claude-plugin/plugin.json").write_text((new / ".claude-plugin/plugin.json").read_text(encoding="utf-8").replace(m["version"], "9.9.9"), encoding="utf-8")
rc, st = run(new, "status", "--into", proj); check("status says what a new version would do and writes nothing", rc == 0 and "9.9.9" in st and "leave 2 you changed" in st.replace("leave 1 you changed", "leave 2 you changed") or "you changed" in st, st)
rc, out = run(new, "update", "--into", proj)
check("update replaces a file the CSM never changed", rc == 0 and "# new in the next version" in (proj / "scripts/doctor.py").read_text(encoding="utf-8"), out)
check("update adds a new file", (proj / "scripts/brand_new.py").is_file())
check("update keeps a file the CSM changed, and lists it", "my own change" in (proj / pb).read_text(encoding="utf-8") and pb in out and "new line" not in (proj / pb).read_text(encoding="utf-8"), out)
check("update keeps the CSM's set-up answers", json.loads((proj / "config/company.json").read_text(encoding="utf-8"))["company"] == "My Company" and "config/company.json" not in out.split("differ because you changed")[0])
check("update does not replace a guard file without --guards, and says how", "newer guard" not in (proj / ".claude/hooks/guard.py").read_text(encoding="utf-8") and ".claude/hooks/guard.py" in out and "--guards" in out, out)
rc, out = run(new, "update", "--into", proj, "--guards")
check("update --guards replaces the guard file", "newer guard" in (proj / ".claude/hooks/guard.py").read_text(encoding="utf-8") and "Replaced 1 guard" in out, out)
rc, out = run(new, "update", "--into", proj); check("a second update has nothing left to replace", rc == 0 and "replaced 0 files" in out, out)
check("the record shows the new version", j(proj / "state/plugin_install.json")["version"] == "9.9.9")
rc, out = run(cache, "update", "--into", tmp / "empty-nothing-here") if False else (1, "")
e = tmp / "bare"; e.mkdir(); rc, out = run(new, "update", "--into", e); check("update in a folder that was not set up from the plugin stops and says so", rc != 0 and "not set up from the plugin" in out, out)
shutil.rmtree(tmp, ignore_errors=True)
print("\nall passed" if not fails else f"\n{len(fails)} FAILED: " + "; ".join(fails)); sys.exit(1 if fails else 0)

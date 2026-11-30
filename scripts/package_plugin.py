#!/usr/bin/env python3
"""Assemble the agents, skills and commands into a Claude Code plugin, with no data, state, reviews or secrets.

Usage: python3 scripts/package_plugin.py [out_dir]          default out: dist/
Writes <out_dir>/<name>/ in the standard plugin layout (see code.claude.com/docs/en/plugins and its
manifest reference): .claude-plugin/plugin.json (from plugin/plugin.json), skills/<name>/SKILL.md,
agents/*.md, commands/*.md, README.md. The user's data, config and scripts stay in their own project folder; the
guards and the cost counter are carried as plugin hooks (hooks/); the folder's own .claude/settings.json keeps them too.
Then checks: every agent, skill and command is in the package; no path or file content comes from data/, state/ or
reviews/; nothing looks like a secret; the manifest follows the documented rules. Any failure removes the package
and exits 1. Run twice, it produces the same files.
"""
import hashlib, json, re, shutil, sys
from pathlib import Path
from common import ROOT

PARTS = {"agents": ".claude/agents", "skills": ".claude/skills", "commands": ".claude/commands"}
GUARD_HOOKS = ("guard.py", "path_guard.py", "bash_check.py")   # carried at plugin level: plugin hooks run where project hooks do not (CAVEATS section 7)
PRIVATE = ("data", "state", "reviews")
SECRET_FILES = re.compile(r"(^|/)(\.env[^/]*|.*\.(pem|key|p12|pfx)|id_rsa[^/]*|credentials[^/]*)$", re.I)
SECRET_TEXT = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[A-Za-z0-9_-]{20,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bxox[abpr]-[A-Za-z0-9-]{10,}|\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{30,}")
RESERVED = re.compile(r"^(claude|anthropic|anthropics|cc-plugin)-|^(claude|anthropic|anthropics|claude-code|claude-mods)$", re.I)
AGENT_IGNORED = ("permissionMode", "hooks", "mcpServers", "initialPrompt")      # fields the docs say a plugin agent ignores

def sources():
    """{path inside the package: source file} for every agent, skill file and command."""
    out = {}
    for part, src in PARTS.items():
        for p in sorted((ROOT / src).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts: out[f"{part}/{p.relative_to(ROOT / src).as_posix()}"] = p
    for h in GUARD_HOOKS: out[f"hooks/{h}"] = ROOT / ".claude/hooks" / h
    out["hooks/cost_hook.py"] = ROOT / "scripts/cost_hook.py"      # the cost counter: one local row per finished agent, no network
    out["hooks/hooks.json"] = ROOT / "plugin/hooks.json"
    return out

def check_manifest(m, pkg):
    errs = []
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", m.get("name", "")): errs.append(f"manifest name '{m.get('name')}' is not kebab-case")
    if RESERVED.search(m.get("name", "")): errs.append(f"manifest name '{m.get('name')}' is reserved for Anthropic's own plugins")
    for k in ("version", "description"):
        if not m.get(k): errs.append(f"manifest has no {k}")
    if not (m.get("author") or {}).get("name"): errs.append("manifest author needs a name")
    for k in ("skills", "commands", "agents", "hooks", "mcpServers"):
        for v in ([m[k]] if isinstance(m.get(k), str) else m.get(k) if isinstance(m.get(k), list) else []):
            if isinstance(v, str) and (not v.startswith("./") or ".." in v or not (pkg / v).exists()): errs.append(f"manifest {k} path '{v}' must start with ./, stay inside the plugin and exist")
    return errs

def build(out):
    manifest = json.loads((ROOT / "plugin/plugin.json").read_text(encoding="utf-8")); name = manifest["name"]
    pkg = out / name; shutil.rmtree(pkg, ignore_errors=True)
    files = sources()
    for rel, src in files.items():
        (pkg / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, pkg / rel)
    (pkg / ".claude-plugin").mkdir(parents=True); (pkg / ".claude-plugin/plugin.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    n = {p: sum(1 for r in files if r.startswith(p + "/") and (p != "skills" or r.endswith("/SKILL.md"))) for p in PARTS}
    (pkg / "README.md").write_text(f"# {manifest.get('displayName', name)}\n\n{manifest['description']}\n\n"
        f"Contains {n['agents']} agents, {n['skills']} skills and {n['commands']} commands, plus three hooks: the connector guard, the path guard and the cost counter. Nothing else.\n\n"
        "The agents run the project's own `scripts/` and read its `config/` and `data/`: install the plugin in a project folder that holds those "
        "(a copy of the source repository), keep the guard hooks in that folder's `.claude/settings.json`, and read `CLAUDE.md` there. "
        "The plugin carries the connector guard and the path guard as plugin hooks, and the cost counter (one local row per finished agent, no network), which run in the main session and in every agent, including where a folder's own hooks do not (an untrusted folder, a cloud session). They find the project folder from CLAUDE_PROJECT_DIR. Run `python3 scripts/guard_check.py --live` in that folder before the first scan. "
        "Commands run as `/" + name + ":<command>`.\n", encoding="utf-8")
    return pkg, manifest, files

def verify(pkg, manifest, files):
    errs = []
    got = sorted(p.relative_to(pkg).as_posix() for p in pkg.rglob("*") if p.is_file())
    missing = sorted(set(files) - set(got))
    if missing: errs.append(f"missing from the package: {', '.join(missing)}")
    extra = sorted(set(got) - set(files) - {".claude-plugin/plugin.json", "README.md"})
    if extra: errs.append(f"unexpected files in the package: {', '.join(extra)}")
    for part, src in PARTS.items():
        want = {p.relative_to(ROOT / src).parts[0] for p in (ROOT / src).iterdir() if not p.name.startswith((".", "__"))}
        have = {Path(r).relative_to(part).parts[0] for r in got if r.startswith(part + "/")}
        if want - have: errs.append(f"{part} not packaged: {', '.join(sorted(want - have))}")
    bad = [r for r in got if r.split("/")[0] in PRIVATE or SECRET_FILES.search(r)]
    if bad: errs.append(f"private or secret-looking paths: {', '.join(bad)}")
    private = {hashlib.sha256(p.read_bytes()).hexdigest(): str(p.relative_to(ROOT)) for d in PRIVATE if (ROOT / d).is_dir() for p in (ROOT / d).rglob("*") if p.is_file()}
    for r in got:
        b = (pkg / r).read_bytes(); h = hashlib.sha256(b).hexdigest()
        if b and h in private: errs.append(f"{r} is a copy of {private[h]}")
        if SECRET_TEXT.search(b.decode("utf-8", "replace")): errs.append(f"{r} contains something that looks like a key or token")
    errs += check_manifest(manifest, pkg)
    warns = []
    for r in got:
        if r.startswith("agents/"):
            head = (pkg / r).read_text(encoding="utf-8").split("---")[1] if (pkg / r).read_text(encoding="utf-8").startswith("---") else ""
            warns += [f"{r}: '{k}' in the frontmatter is ignored in a plugin" for k in AGENT_IGNORED if re.search(rf"^{k}:", head, re.M)]
    return got, errs, warns

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = (Path(args[0]) if args and Path(args[0]).is_absolute() else ROOT / (args[0] if args else "dist")).resolve()
    pkg, manifest, files = build(out); got, errs, warns = verify(pkg, manifest, files)
    shown = pkg.relative_to(ROOT) if pkg.is_relative_to(ROOT) else pkg
    for w in warns: print(f"warning: {w}")
    if errs:
        shutil.rmtree(pkg, ignore_errors=True)
        sys.exit("STOP: package removed.\n" + "\n".join(f"  - {e}" for e in errs))
    print(f"plugin {manifest['name']} {manifest['version']} -> {shown}: {len(got)} files "
          f"({sum(1 for r in got if r.startswith('agents/'))} agents, {sum(1 for r in got if r.endswith('/SKILL.md'))} skills, {sum(1 for r in got if r.startswith('commands/'))} commands); "
          "no data, state, reviews or secrets; manifest follows the documented rules")
    print(f"try it: claude --plugin-dir {shown}    validate: claude plugin validate {shown}")

if __name__ == "__main__":
    main()

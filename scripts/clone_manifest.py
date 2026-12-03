#!/usr/bin/env python3
"""The pinned manifest scripts/clone_check.py compares a clone against (config/guard_manifest.json).

Usage: python3 scripts/clone_manifest.py           say whether config/guard_manifest.json matches this folder (exit 0 or 1); writes nothing
       python3 scripts/clone_manifest.py --write   (a person, when the pack's hooks or permissions change on purpose) write it from this folder

It pins the sha256 of every hook file and settings file, every tool_map entry of config/permissions.json and the words its write_like_pattern
must catch. tests/test_clone_check.py fails when the manifest is out of date, so a hook cannot change without the pin changing with it.
"""
import hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "config/guard_manifest.json"
FILES = (".claude/settings.json", "plugin/hooks.json", ".claude/hooks/guard.py", ".claude/hooks/path_guard.py", ".claude/hooks/audit_log.py",
         ".claude/hooks/bash_check.py", "scripts/cost_hook.py", "scripts/greet_hook.py", "plugin/guards/hooks/guard.py", "plugin/guards/hooks/path_guard.py",
         "plugin/guards/hooks/bash_check.py", "plugin/guards/hooks/cost_hook.py")
WRITE_WORDS = ("send", "post", "create", "update", "upsert", "delete", "trash", "write", "insert", "reply", "forward", "share", "invite", "publish", "merge",
               "close", "remove", "archive", "purge", "set", "assign", "upload", "filter", "patch", "move", "import", "add", "edit", "modify", "cancel", "revoke")

def build():
    perms = json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8"))
    wl = re.compile(perms["write_like_pattern"])
    return {"_about": "Pinned by scripts/clone_manifest.py --write. scripts/clone_check.py (and --target <folder> from a trusted copy) compares a folder against it.",
            "files": {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in FILES if (ROOT / rel).is_file()},
            "tool_map": [[e["capability"], e["pattern"]] for e in perms["tool_map"]],
            "write_words": [w for w in WRITE_WORDS if wl.search(f"mcp__x__{w}_thing")]}

if __name__ == "__main__":
    new = build()
    if "--write" in sys.argv:
        OUT.write_text(json.dumps(new, indent=1) + "\n", encoding="utf-8"); print(f"wrote {OUT.relative_to(ROOT)}"); sys.exit(0)
    cur = json.loads(OUT.read_text(encoding="utf-8")) if OUT.is_file() else None
    ok = cur is not None and {k: cur.get(k) for k in ("files", "tool_map", "write_words")} == {k: new[k] for k in ("files", "tool_map", "write_words")}
    print("config/guard_manifest.json matches this folder." if ok else "config/guard_manifest.json is missing or out of date: a person runs python3 scripts/clone_manifest.py --write after checking the change.")
    sys.exit(0 if ok else 1)

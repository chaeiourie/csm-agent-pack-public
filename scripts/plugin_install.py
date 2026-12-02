#!/usr/bin/env python3
"""Put the pack's working files into the CSM's own folder, from the installed plugin, and keep them up to date.

A Claude Code plugin is loaded from a cache folder that is replaced on every update, so nothing the CSM owns (config, customer data,
run state) can live there. This script copies the pack into the folder the CSM opens, once, so that folder works exactly like a clone:
the same commands, agents, skills, scripts, config and demo data, with no git history. Nothing is sent anywhere and nothing is
downloaded: it copies files from the plugin's own folder.

Usage: python3 plugin_install.py init   --into <folder> [--from <pack root>]
       python3 plugin_install.py update --into <folder> [--from <pack root>] [--guards]
       python3 plugin_install.py status --into <folder> [--from <pack root>]

init    copies the starter files. A file that already exists in the folder is never overwritten. Refuses a folder that already holds a
        pack (use update) and a folder inside the plugin itself.
update  brings the pack's own files up to the new version. A file you changed is never replaced: it is listed, with where the new copy is.
        A file that is missing is added. Your config, data and run state are never removed. The guard files (.claude/hooks,
        .claude/settings.json) are replaced only with --guards, which the command asks the CSM about first.
status  says which version the folder has and which files differ. It writes nothing.
It records what it wrote (a hash for each file) in state/plugin_install.json; that is how it tells a file you changed from one you did not.
Written to run on an old Python too, with no packages beyond the standard library.
"""
import hashlib, json, os, shutil, subprocess, sys

RECORD = "state/plugin_install.json"
TOP_FILES = ["CLAUDE.md", "CAVEATS.md", "SECURITY.md", "README.md", "requirements.txt", "requirements.lock", ".gitignore", ".mcp.json.example"]
TOP_DIRS = [".claude", "scripts", "config", "data", "apps", "playbooks", "schemas", "signals", "site"]
SKIP_PARTS = ("__pycache__", ".git")
SKIP_SUFFIX = (".pyc",)
SKIP_PREFIX = ("apps/sentinel/state/", "state/", ".claude/settings.local.json", "config/personal.local.json", "config/run_profile.local.json",
               "config/no_trace_terms.local.txt", "data/accounts/", "data/metrics/", "data/history/", "data/trends/", "data/memory/", "data/inbox_brief_pack/", "site/weekly.html")
GUARDS = (".claude/hooks/", ".claude/settings.json")    # the files that decide what an agent may do: replaced only with --guards (CLAUDE.md rule 8)

def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f: h.update(f.read())
    return h.hexdigest()

def version(src):
    try:
        with open(os.path.join(src, ".claude-plugin", "plugin.json"), encoding="utf-8") as f: return json.load(f).get("version", "unknown")
    except Exception: return "unknown"

def starter_files(src):
    """Relative paths (with /) of every file the CSM's folder should hold. From a git work tree: the tracked files only."""
    rels = []
    if os.path.isdir(os.path.join(src, ".git")):
        try:
            out = subprocess.run(["git", "-C", src, "ls-files", "-z"], capture_output=True, check=True).stdout.decode("utf-8")
            rels = [r for r in out.split("\0") if r]
        except Exception: rels = []
    if not rels:
        for top in TOP_FILES:
            if os.path.isfile(os.path.join(src, top)): rels.append(top)
        for top in TOP_DIRS + ["docs"]:
            for d, _, fs in os.walk(os.path.join(src, top)):
                rels += [os.path.relpath(os.path.join(d, f), src).replace(os.sep, "/") for f in fs]
    keep = []
    for r in sorted(set(rels)):
        top = r.split("/")[0]
        wanted = r in TOP_FILES or top in TOP_DIRS or (top == "docs" and r.count("/") == 1 and r.endswith(".md"))
        if not wanted or any(p in SKIP_PARTS for p in r.split("/")) or r.endswith(SKIP_SUFFIX) or r.startswith(SKIP_PREFIX): continue
        if os.path.isfile(os.path.join(src, r)): keep.append(r)
    return keep

def load_record(dst):
    try:
        with open(os.path.join(dst, RECORD), encoding="utf-8") as f: return json.load(f)
    except Exception: return None

def save_record(dst, ver, files):
    p = os.path.join(dst, RECORD); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f: json.dump({"version": ver, "files": files}, f, indent=1, sort_keys=True)

def copy(src, dst, rel):
    t = os.path.join(dst, rel); os.makedirs(os.path.dirname(t), exist_ok=True)
    shutil.copy2(os.path.join(src, rel), t)

def inside(a, b):
    a, b = os.path.realpath(a), os.path.realpath(b)
    return a == b or a.startswith(b + os.sep)

def init(src, dst):
    if inside(dst, src): sys.exit("STOP: this folder is the plugin's own folder. Open a folder of your own (an empty one is best) and run this there.")
    if os.path.isfile(os.path.join(dst, "config", "company.json")) and os.path.isdir(os.path.join(dst, "scripts")):
        sys.exit("STOP: this folder already holds the pack. To bring it up to date run: /csm-agent-pack:update (or plugin_install.py update).")
    files = starter_files(src); written, kept, rec = 0, [], {}
    for rel in files:
        if os.path.exists(os.path.join(dst, rel)): kept.append(rel); continue
        copy(src, dst, rel); rec[rel] = sha(os.path.join(src, rel)); written += 1
    save_record(dst, version(src), rec)
    print("Wrote %d files into %s (pack version %s)." % (written, dst, version(src)))
    if kept: print("Left %d files that were already there untouched: %s%s" % (len(kept), ", ".join(kept[:8]), " ..." if len(kept) > 8 else ""))
    print("This folder now works like a clone: the commands (/setup, /scan, /prep ...), agents, skills, scripts, config and the fictional demo company.")
    print("Next: python3 scripts/doctor.py (it says what to install), then restart Claude Code in this folder and say /setup, or /start with one customer list.")

def plan(src, dst):
    rec = load_record(dst)
    if rec is None: sys.exit("STOP: this folder was not set up from the plugin (no %s). Run init first, or it is a clone: update it with git." % RECORD)
    old = rec.get("files", {}); res = {"add": [], "replace": [], "kept": [], "guards": [], "same": 0}
    for rel in starter_files(src):
        new_h = sha(os.path.join(src, rel)); here = os.path.join(dst, rel)
        if not os.path.exists(here): res["add"].append(rel); continue
        cur = sha(here)
        if cur == new_h: res["same"] += 1; continue
        if rel in old and cur == old[rel]:
            (res["guards"] if rel.startswith(GUARDS) else res["replace"]).append(rel)
        else: res["kept"].append(rel)
    return rec, old, res

def update(src, dst, guards):
    if inside(dst, src): sys.exit("STOP: this folder is the plugin's own folder.")
    rec, old, res = plan(src, dst); files = dict(old)
    for rel in res["add"] + res["replace"] + (res["guards"] if guards else []):
        copy(src, dst, rel); files[rel] = sha(os.path.join(src, rel))
    for rel in starter_files(src):                           # a file you changed to exactly the new copy counts as current
        here = os.path.join(dst, rel)
        if os.path.exists(here) and sha(here) == sha(os.path.join(src, rel)): files[rel] = sha(here)
    save_record(dst, version(src), files)
    print("Pack version %s -> %s." % (rec.get("version", "unknown"), version(src)))
    print("Added %d missing files, replaced %d files you had not changed, %d already current." % (len(res["add"]), len(res["replace"]), res["same"]))
    if guards: print("Replaced %d guard files (you asked for it)." % len(res["guards"]))
    if res["guards"] and not guards:
        print("%d guard files have a newer version and were NOT replaced (they decide what an agent may do, so you decide): %s" % (len(res["guards"]), ", ".join(res["guards"])))
        print("To replace them run update again with --guards, after reading what changed.")
    if res["kept"]:
        print("%d files differ because you changed them; they were left alone. The new copy is in the plugin folder (%s) if you want to compare:" % (len(res["kept"]), src))
        for r in res["kept"]: print("  " + r)

def status(src, dst):
    rec, old, res = plan(src, dst)
    print("Folder has pack version %s; the installed plugin is %s." % (rec.get("version", "unknown"), version(src)))
    print("A new version would add %d files, replace %d, need your say on %d guard files, and leave %d you changed." % (len(res["add"]), len(res["replace"]), len(res["guards"]), len(res["kept"])))

def main(argv):
    args = argv[1:]; cmd = args[0] if args and not args[0].startswith("--") else ""
    if "--help" in args or "-h" in args or cmd == "help":       # usage and a clean exit: no install, no status read
        print("\n".join(l for l in __doc__.splitlines() if l.startswith("Usage:") or l.startswith("       python3")) or "usage: plugin_install.py init|update|status --into <folder>")
        return 0
    def opt(name, default=None):
        return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default
    src = os.path.abspath(opt("--from", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    dst = opt("--into")
    if cmd not in ("init", "update", "status") or not dst: sys.exit(__doc__.split("\n\n")[2] if len(__doc__.split("\n\n")) > 2 else "usage: plugin_install.py init|update|status --into <folder>")
    dst = os.path.abspath(dst)
    if not os.path.isdir(dst): sys.exit("STOP: %s is not a folder." % dst)
    {"init": lambda: init(src, dst), "update": lambda: update(src, dst, "--guards" in args), "status": lambda: status(src, dst)}[cmd]()

if __name__ == "__main__":
    main(sys.argv)

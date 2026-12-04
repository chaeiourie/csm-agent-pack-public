#!/usr/bin/env python3
"""A throwaway copy of the pack for evals/run.py, holding no run state from the working folder (WI-54, UAT E2E 14g).

evals/run.py used to run every suite in the live folder when the profile was the demo, so a demo copy holding a finished scan
(state/, data/metrics, drafts/, a rewritten signals/ day file ...) made 35 checks fail that had nothing to do with the code.
Now every suite runs in a copy made here:

  - in a git checkout: the files git knows about (tracked, plus new files git does not ignore) as they are in the working folder,
    so a code change is scored before it is committed. Ignored run state (state/, data/accounts, data/metrics, drafts/, decks/,
    actions/, the CSM's local config ...) is never copied. The demo's tracked run data (signals/, site/board.html, site/brief/,
    data/inbox ... RUN_DATA) comes from git's index instead of the working folder, so a scan that rewrote those files, or left a new
    file there, changes nothing; a change you staged (git add) is scored.
  - outside a git checkout (a zip download, a plugin folder): the folder minus the run-state paths in RUN_STATE.

The copy is then made a git repository of its own (one commit), because some suites read git (the edge cases archive HEAD).
Usage (evals/run.py calls it):  python3 evals/isolate.py <dest>     makes the copy and prints its path
"""
import os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# tracked files a run of the demo rewrites (the scan's signals, the board, the brief pages, the regenerated demo exports)
RUN_DATA = ["signals", "site", "data/inbox", "data/inbox_sparse", "data/dummy", "data/brief_pack", "data/inbox_manifest.json"]
# never copied outside a git checkout: run output, the CSM's own files and settings, other copies of the pack
RUN_STATE = {".git", "state", "actions", "drafts", "decks", "outbox", "reviews", "setup_backup", "data/accounts", "data/metrics", "data/history",
             "data/trends", "data/memory", "data/notes", "data/inbox_scale", "site/weekly.html", "site/board.html", "apps/sentinel/state", "demo/_runtime",
             "config/personal.local.json", "config/company.local.json", "config/run_profile.local.json", "config/csm_identity.local.json",
             "CLAUDE.local.md", ".claude/settings.local.json", ".claude/worktrees", ".mcp.json"}

def _git(root, *a, **kw):
    return subprocess.run(["git", *a], cwd=root, capture_output=True, **kw)

def is_checkout(root):
    r = _git(root, "rev-parse", "--show-toplevel", text=True)
    try: return r.returncode == 0 and Path(r.stdout.strip()).resolve() == Path(root).resolve()
    except OSError: return False

def _under(rel, prefixes):
    return any(rel == p or rel.startswith(p + "/") for p in prefixes)

def _skip(rel):
    """Never copied: byte code, other worktrees, and a CSM's own exports folder (data/inbox_<name>/; data/inbox_sparse is the demo's)."""
    parts = rel.split("/")
    if "__pycache__" in parts or rel.endswith(".pyc") or _under(rel, [".claude/worktrees"]): return True
    return len(parts) > 2 and parts[0] == "data" and parts[1].startswith("inbox_") and parts[1] != "inbox_sparse"

def isolated_copy(src, dest):
    """Copy the pack at `src` into `dest` (created) without its run state, as the module docstring says. Returns dest."""
    src, dest = Path(src).resolve(), Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    if is_checkout(src):
        out = _git(src, "ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout.decode("utf-8", "surrogateescape")
        for rel in sorted(set(x for x in out.split("\0") if x and not x.endswith("/"))):
            if _skip(rel) or _under(rel, RUN_DATA): continue
            p = src / rel
            if not p.is_file() and not p.is_symlink(): continue          # a tracked file deleted in the working folder
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest / rel, follow_symlinks=False)
        idx = [x for x in _git(src, "ls-files", "-z", "--cached", "--", *RUN_DATA).stdout.decode("utf-8", "surrogateescape").split("\0") if x]
        if idx:
            r = _git(src, "checkout-index", "-z", "--stdin", f"--prefix={dest}{os.sep}", input="\0".join(idx).encode("utf-8", "surrogateescape"))
            if r.returncode: sys.exit(f"STOP: could not copy the demo's run data from git's index: {r.stderr.decode(errors='replace').strip()}")
    else:
        def ignore(d, names):
            rel = Path(d).resolve().relative_to(src).as_posix()
            out = set()
            for n in names:
                r = n if rel == "." else f"{rel}/{n}"
                if n == "__pycache__" or r in RUN_STATE or _skip(r) or (Path(d, n).is_dir() and r.startswith("data/inbox_") and r != "data/inbox_sparse"): out.add(n)
            return out
        shutil.copytree(src, dest, ignore=ignore, symlinks=True, dirs_exist_ok=True)
    g = lambda *a: _git(dest, "-c", "user.name=evals", "-c", "user.email=evals@example.invalid", "-c", "commit.gpgsign=false", *a)
    g("init", "-q", "-b", "main"); g("add", "-A"); g("commit", "-q", "-m", "isolated copy for evals/run.py")
    return dest

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__.strip()); sys.exit(0 if len(sys.argv) == 2 else 2)
    print(isolated_copy(ROOT, Path(sys.argv[1])))

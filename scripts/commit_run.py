#!/usr/bin/env python3
"""Commit the run's output to the `runtime` branch (daily-scan step 9, tracker id `commit`). Agents have no `git add` or `git commit` of their own.

Usage:
  python3 scripts/commit_run.py [--owner-asked] [-m "<message>"]

What it does, and nothing more:
  - stages, with `git add -f` (these folders are git-ignored on code branches), only the run-output paths that exist:
    data/accounts, data/metrics, data/trends, data/memory, signals, actions, drafts, decks and state, never state/writes.jsonl;
    data/history only when the CSM chose the runtime branch for history (`python3 scripts/history.py status`); a history kept in
    the CSM's own folder is never added to git;
  - commits only those paths (`git commit -m <message> -- <paths>`), so anything else already staged stays staged and uncommitted;
  - with nothing to commit it says so and exits 0.
It refuses (a STOP line, exit 2, nothing staged or committed) when the current branch is not `runtime`, and in the demo profile
("dummy") unless --owner-asked is given (step 9: the demo's run output is not committed unless the owner asked). It never pushes,
never switches branch and never touches main. The kill switch stops it like every other script that acts.
"""
import subprocess, sys
from common import ROOT, is_demo_copy, stop_if_killed, today

BRANCH = "runtime"
RUN_OUTPUT = ("data/accounts", "data/metrics", "data/trends", "data/memory", "signals", "actions", "drafts", "decks", "state")
NEVER = "state/writes.jsonl"          # the scribe's write log stays on the machine (.gitignore), never committed
EXCLUDE = f":(exclude){NEVER}"

def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)

def stop(msg):
    print(f"STOP: {msg} Nothing was staged or committed.")
    sys.exit(2)

def history_on_runtime_branch():
    """True only when the CSM chose the runtime branch for history and the store is data/history inside this copy."""
    try:
        import history_store as hs
        return hs.mode() == "runtime_branch" and hs.root().resolve() == (ROOT / "data/history").resolve()
    except Exception:
        return False

def paths():
    out = [p for p in RUN_OUTPUT if (ROOT / p).exists()]
    if history_on_runtime_branch() and (ROOT / "data/history").exists(): out.insert(2, "data/history")
    return out

def main(argv):
    owner_asked = "--owner-asked" in argv
    msg = None
    if "-m" in argv:
        i = argv.index("-m")
        if i + 1 >= len(argv) or not argv[i + 1].strip(): stop("-m needs a message.")
        msg = argv[i + 1]
    unknown = [a for i, a in enumerate(argv) if a not in ("--owner-asked", "-m") and not (i > 0 and argv[i - 1] == "-m")]
    if unknown: stop(f"unknown option {unknown[0]}; usage: python3 scripts/commit_run.py [--owner-asked] [-m \"<message>\"].")
    stop_if_killed("Nothing was staged or committed")
    r = git("rev-parse", "--abbrev-ref", "HEAD")
    if r.returncode != 0: stop("this folder is not a git checkout, so there is no runtime branch to commit to.")
    branch = r.stdout.strip()
    if branch != BRANCH:
        stop(f"the current branch is '{branch}', not '{BRANCH}'. Run output is committed to the runtime branch only, never to main or a code branch. "
             f"A person switches to the runtime branch (git switch {BRANCH}) and runs the scan there; this script never switches branch.")
    if is_demo_copy() and not owner_asked:
        stop("this copy is the demo (profile dummy): its run output is not committed unless the owner asked. If the owner asked, run it again with --owner-asked.")
    ps = paths()
    if not ps:
        print("Nothing to commit: none of the run-output folders exists yet."); return 0
    r = git("add", "-f", "--", *ps, EXCLUDE)
    if r.returncode != 0: stop(f"git add failed: {(r.stderr or r.stdout).strip()[:300]}")
    staged = [p for p in ps if git("diff", "--cached", "--name-only", "--", p, EXCLUDE).stdout.strip()]
    if not staged:
        print("Nothing to commit: the run output is the same as the last commit."); return 0
    msg = msg or f"Run output {today().isoformat()}"
    r = git("commit", "-q", "-m", msg, "--", *staged, EXCLUDE)
    if r.returncode != 0: stop(f"git commit failed: {(r.stderr or r.stdout).strip()[:300]}")
    sha = git("rev-parse", "--short", "HEAD").stdout.strip()
    print(f"Committed run output to {BRANCH} ({sha}): {', '.join(staged)}. Not pushed.")
    return 0

if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]): print((__doc__ or "").strip()); sys.exit(0)
    sys.exit(main(sys.argv[1:]))

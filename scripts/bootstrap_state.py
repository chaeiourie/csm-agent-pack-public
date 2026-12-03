#!/usr/bin/env python3
"""Rebuild the run state the tests read (state/risk) on a fresh checkout, without touching tracked files.

Run output is git-ignored, so a new clone has the stored reviewed signals but not the score file computed from them.
This scores them in a throwaway copy and brings back only state/risk. It does nothing when the file is already there.
Usage: python3 scripts/bootstrap_state.py      (run_tests.sh and evals/run.py call it)
"""
import shutil, subprocess, sys, tempfile
from pathlib import Path
from common import ROOT, today

def stale(day):
    """True when the stored scores belong to other signals than the committed ones. Only then is the file rebuilt, and only
    when signals/ is exactly what git holds: a live run's own (uncommitted) output is never rescored behind the eval's back."""
    g = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)
    if g("rev-parse", "--git-dir").returncode or g("diff", "--quiet", "--", "signals").returncode or g("ls-files", "--error-unmatch", f"signals/risk/{day}.jsonl").returncode: return False
    if not (ROOT / "data/metrics").is_dir(): return False
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t) / "repo"
        for d in ("scripts", "config", "data/accounts", "data/metrics", "signals"):
            shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
        if subprocess.run([sys.executable, "scripts/compute_risk.py", "score"], cwd=tmp, capture_output=True).returncode: return False
        fresh = (tmp / f"state/risk/{day}.json").read_bytes()
    if fresh == (ROOT / f"state/risk/{day}.json").read_bytes(): return False
    print(f"bootstrap_state: state/risk/{day}.json is from another run than the committed signals; rebuilding it"); return True

def main():
    day = today().isoformat()
    if (ROOT / f"state/risk/{day}.json").is_file() and not stale(day): health(day); return board(day)
    if not (ROOT / "data/metrics").is_dir() or not (ROOT / f"signals/risk/{day}.jsonl").is_file():
        sys.exit("bootstrap_state: run scripts/ingest.py and scripts/compute_metrics.py first (and the stored signals must exist)")
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t) / "repo"
        for d in ("scripts", "config", "data/accounts", "data/metrics", "signals"):
            shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
        r = subprocess.run([sys.executable, "scripts/compute_risk.py", "score"], cwd=tmp, capture_output=True, text=True, env={**__import__("os").environ, "CSM_INJECTION_LOOKUP": "off"})      # the temp copy has no inbox, so flagged lines cannot be read there: the stored rows were validated when written
        if r.returncode: sys.exit("bootstrap_state: scoring failed\n" + (r.stdout + r.stderr)[-600:])
        (ROOT / "state").mkdir(exist_ok=True); shutil.copytree(tmp / "state/risk", ROOT / "state/risk", dirs_exist_ok=True)
    print(f"bootstrap_state: rebuilt state/risk for {day} from the stored reviewed signals")
    health(day); board(day)

def health(day):
    """The status file is derived from the score file and the stored signals; it writes only under state/."""
    if (ROOT / f"state/health/{day}.json").is_file(): return
    r = subprocess.run([sys.executable, "scripts/health_status.py"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode: sys.exit("bootstrap_state: health_status failed\n" + (r.stdout + r.stderr)[-600:])
    print(f"bootstrap_state: rebuilt state/health for {day}")

def board(day):
    """The board with next steps: ranking first, then the status table, then the page (a board built before the ranking says 'no ranked action list')."""
    if (ROOT / f"actions/queue.json").is_file() and (ROOT / f"state/board/{day}.json").is_file(): return
    for script in ("rank_actions.py", "health_status.py", "build_board.py"):
        r = subprocess.run([sys.executable, f"scripts/{script}"], cwd=ROOT, capture_output=True, text=True)
        if r.returncode: sys.exit(f"bootstrap_state: {script} failed\n" + (r.stdout + r.stderr)[-600:])
    print(f"bootstrap_state: ranked the actions and built the board for {day}")

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    main()

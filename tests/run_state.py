"""Build the run state a test needs inside its own throwaway copy, from the tracked demo exports and stored signals (not a test suite itself).

build(tmp) runs, in the copy: ingest, metrics, the risk score from the stored reviewed signals, ranking, the status and the brief match, so a
test does not depend on what an earlier suite left in the repository's own state/ (a fresh clone has none). Nothing outside `tmp` is written.
"""
import shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COPY = ("scripts", "config", "playbooks", "schemas", "data/inbox", "signals")
STEPS = (("scripts/ingest.py",), ("scripts/compute_metrics.py",), ("scripts/compute_risk.py", "score"), ("scripts/rank_actions.py",),
         ("scripts/health_status.py",), ("scripts/brief_match.py",))

def copy_repo(tmp, extra=()):
    for d in COPY + tuple(extra):
        if (ROOT / d).exists(): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp / "state").mkdir(exist_ok=True)

def build(tmp, env=None):
    """Run the no-model steps in order; stop with the failing step's output."""
    for s in STEPS:
        r = subprocess.run([sys.executable, *s], cwd=tmp, capture_output=True, text=True, env=env)
        if r.returncode: raise SystemExit(f"run_state: {' '.join(s)} failed in the test copy:\n{(r.stdout + r.stderr)[-1500:]}")

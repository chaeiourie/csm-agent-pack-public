#!/usr/bin/env python3
"""The scorecard: every test and every stored-run eval, one line each.

Usage: python3 evals/run.py            prints the scorecard, appends counts to state/health.jsonl
Run it on every change to an agent prompt, skill, threshold or model. The evals score the latest stored
run of each agent (signals/<kind>/<date>.jsonl and evals/runs/<date>/); rerun an agent and store its
output before reading its line as a verdict on a new prompt or model. Exit 1 if any suite fails.
"""
import json, os, re, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
os.environ["CSM_IGNORE_PERSONAL"] = "1"      # no check depends on one person's config/personal.local.json
if subprocess.run([sys.executable, str(ROOT / "scripts/setup_interview.py"), "is-demo"], cwd=ROOT).returncode:   # set up for a real company: score the shipped demo in a throwaway copy
    sys.exit(subprocess.run([sys.executable, str(ROOT / "scripts/setup_interview.py"), "sandbox", "--append-back", "state/health.jsonl", "--", sys.executable, "evals/run.py", *sys.argv[1:]], cwd=ROOT).returncode)
SUITES = [("tests", p) for p in ("test_harness", "test_adoption", "test_fictional", "test_paths", "test_risk", "test_expansion", "test_ranking", "test_drafts", "test_scribe", "test_stacks", "test_health")] + \
         [("evals", p) for p in ("check_adoption_run", "check_risk_run", "check_expansion_run", "check_drafter_run", "check_judgement_run", "check_verifier_run", "check_gatekeeper_run", "check_scribe_run", "check_maintainer_run", "check_watcher_run", "check_mapper_run", "check_stability_run")]
extra = sorted(p.stem for p in (ROOT / "tests").glob("test_*.py") if p.stem not in [s for _, s in SUITES])
rows, total_p, total_f = [], 0, 0
for kind, name in SUITES + [("tests", e) for e in extra]:
    r = subprocess.run([sys.executable, str(ROOT / kind / f"{name}.py")], cwd=ROOT, capture_output=True, text=True)
    if name == "test_adoption":      # it rebuilt data/accounts and data/metrics; a fresh checkout still lacks the score file the later suites read
        subprocess.run([sys.executable, str(ROOT / "scripts/bootstrap_state.py")], cwd=ROOT, capture_output=True, text=True)
    out = r.stdout + r.stderr; p, f = len(re.findall(r"^PASS ", out, re.M)), len(re.findall(r"^FAIL ", out, re.M))
    crashed = r.returncode != 0 and f == 0
    rows.append({"suite": f"{kind}/{name}", "pass": p, "fail": f, "crashed": crashed, "failing": re.findall(r"^FAIL  (.+?)(?:  \[|$)", out, re.M)[:5]})
    total_p += p; total_f += f + crashed
    print(f"{'ok  ' if r.returncode == 0 else 'FAIL'}  {kind}/{name:<24} {p:>3} passed, {f} failed" + (" (crashed before finishing)" if crashed else ""))
    for x in rows[-1]["failing"]: print(f"        - {x}")
print(f"\n{total_p} checks passed, {total_f} failed, across {len(rows)} suites")
(ROOT / "state").mkdir(exist_ok=True)
with (ROOT / "state/health.jsonl").open("a", encoding="utf-8") as fh:
    fh.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "passed": total_p, "failed": total_f, "suites": rows}) + "\n")
sys.exit(1 if total_f else 0)

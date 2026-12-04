#!/usr/bin/env python3
"""The scorecard: every test and every stored-run eval, one line each.

Usage: python3 evals/run.py                          prints the scorecard, appends counts to state/health.jsonl
       python3 evals/run.py --only <suite,suite>     only those suites (e.g. test_risk,check_risk_run); no row is appended
       python3 evals/run.py --keep-copy              leave the isolated copy in place and print where it is
Run it on every change to an agent prompt, skill, threshold or model. The evals score the latest stored
run of each agent (signals/<kind>/<date>.jsonl and evals/runs/<date>/); rerun an agent and store its
output before reading its line as a verdict on a new prompt or model. Exit 1 if any suite fails.
Every suite runs in a throwaway copy (evals/isolate.py), never in this folder: run state left here by a scan (state/, data/metrics,
drafts/, a rewritten signals/ day file) cannot change a result (WI-54). A copy set up for a real company runs on the shipped demo
in a throwaway copy too (scripts/setup_interview.py sandbox). The scorecard row is appended to this folder's state/health.jsonl.
"""
import json, os, re, shutil, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
os.environ["CSM_IGNORE_PERSONAL"] = "1"      # no check depends on one person's config/personal.local.json
ISOLATED = "CSM_EVALS_ISOLATED"      # set inside the throwaway copy, so the copy does not copy itself again
if not os.environ.get(ISOLATED):
    os.environ[ISOLATED] = "1"
    if subprocess.run([sys.executable, str(ROOT / "scripts/setup_interview.py"), "is-demo"], cwd=ROOT).returncode:   # set up for a real company: score the shipped demo in a throwaway copy
        sys.exit(subprocess.run([sys.executable, str(ROOT / "scripts/setup_interview.py"), "sandbox", "--append-back", "state/health.jsonl", "--", sys.executable, "evals/run.py", *sys.argv[1:]], cwd=ROOT).returncode)
    sys.path.insert(0, str(ROOT / "evals")); from isolate import isolated_copy
    keep = "--keep-copy" in sys.argv; tmp = Path(tempfile.mkdtemp(prefix="csm-evals-")); work = tmp / "repo"
    try:
        isolated_copy(ROOT, work)
        print(f"suites run in an isolated copy: {work} (run state in this folder is not read)", flush=True)
        rc = subprocess.run([sys.executable, "evals/run.py", *sys.argv[1:]], cwd=work).returncode
        row = work / "state/health.jsonl"
        if row.is_file() and row.read_text(encoding="utf-8").strip():
            (ROOT / "state").mkdir(exist_ok=True)
            with (ROOT / "state/health.jsonl").open("a", encoding="utf-8") as fh: fh.write(row.read_text(encoding="utf-8").splitlines()[-1] + "\n")
    finally:
        if not keep: shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(rc)
SUITES = [("tests", p) for p in ("test_harness", "test_adoption", "test_fictional", "test_paths", "test_risk", "test_expansion", "test_ranking", "test_drafts", "test_scribe", "test_stacks", "test_health")] + \
         [("evals", p) for p in ("check_adoption_run", "check_risk_run", "check_expansion_run", "check_drafter_run", "check_judgement_run", "check_verifier_run", "check_gatekeeper_run", "check_scribe_run", "check_maintainer_run", "check_watcher_run", "check_mapper_run", "check_stability_run")] + \
         [("evals", "edge_cases/run_edges")]      # odd data and out-of-order steps, each in a throwaway copy of its own (also in run_tests.sh)
extra = sorted(p.stem for p in (ROOT / "tests").glob("test_*.py") if p.stem not in [s for _, s in SUITES])
only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv and sys.argv.index("--only") + 1 < len(sys.argv) else None
if only and "test_adoption" not in only:      # the copy holds no run state: build the demo's records first, as the full run does
    for prep in ("tests/test_adoption.py", "scripts/bootstrap_state.py"): subprocess.run([sys.executable, str(ROOT / prep)], cwd=ROOT, capture_output=True, text=True)
rows, total_p, total_f = [], 0, 0
for kind, name in SUITES + [("tests", e) for e in extra]:
    if only and name not in only and f"{kind}/{name}" not in only and name.split("/")[-1] not in only: continue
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
if only: sys.exit(1 if total_f else 0)      # a partial scorecard is not the daily health row
(ROOT / "state").mkdir(exist_ok=True)
with (ROOT / "state/health.jsonl").open("a", encoding="utf-8") as fh:
    fh.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "passed": total_p, "failed": total_f, "suites": rows}) + "\n")
sys.exit(1 if total_f else 0)

#!/usr/bin/env python3
"""Same data, same answer (WI-14): three stored runs of the same account on the same data must give the same band and the same deliverables.

Each case is a folder evals/runs/stability/<case>/ with one JSON file per stored run:
  {"account_id": "...", "data_day": "<the as-of date of the data>", "models": {"risk-sentinel": "sonnet", ...},
   "band": "yellow", "status": "yellow", "deliverables": ["<account>-<play>-<trigger>.md", "<account>-internal-ae.md", "<account>.prep.md", ...]}
A case FAILS when, across its runs, the band, the status or the set of deliverable file names differs, or the runs did not read the
same data (data_day) or ran on different models. A case with fewer than three runs is "not assessed: <n> runs", never a pass.
No model, no network: it compares stored files only, so the same files always give the same result.

Usage: python3 evals/check_stability_run.py [cases folder]              (default evals/runs/stability)
       python3 evals/check_stability_run.py store <case> <run-label> <account_id>
           stores the current run of one account (state/risk/<day>.json band, state/health/<day>.json status, its files in drafts/<day>/
           and decks/<day>/, the models from config/models.json) as evals/runs/stability/<case>/<run-label>.json. Run the scan three times
           on the same data and store each, then run this eval.
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
MIN_RUNS = 3
SIDECARS = (".plan.md", ".facts.json", ".checks.json", ".verdict.json", ".verdict.first.json", ".verdict.second.json", ".review.json",
            ".send_request.json", ".pptx", ".csm.pptx", ".pdf", ".png")

def compare(runs):
    """Problems across stored runs of one case, as plain lines; empty when they agree."""
    out = []
    ms = [r.get("models") or {} for r in runs]
    diff = sorted(k for k in set().union(*ms) if len({m.get(k) for m in ms}) > 1)
    if diff: out.append("models differ across runs: " + "; ".join(f"{k}: " + ", ".join(f"{r.get('_label')}={m.get(k)}" for r, m in zip(runs, ms)) for k in diff))
    for key, what in (("data_day", "data"), ("band", "band"), ("status", "status")):
        vals = [json.dumps(r.get(key), sort_keys=True) for r in runs]
        if len(set(vals)) > 1: out.append(f"{what} differs across runs: " + ", ".join(f"{r.get('_label')}={r.get(key)}" for r in runs))
    sets = [frozenset(r.get("deliverables") or []) for r in runs]
    if len(set(sets)) > 1:
        every = frozenset.intersection(*sets)
        out.append("deliverables differ across runs: " + "; ".join(f"{r.get('_label')} also has {sorted(s - every) or 'nothing more'}" for r, s in zip(runs, sets)))
    return out

def load_case(d):
    runs = []
    for p in sorted(Path(d).glob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8")); r["_label"] = p.stem; runs.append(r)
    return runs

def evaluate(folder):
    """[(case, 'PASS'|'FAIL'|'NOT ASSESSED', detail)] for every case folder."""
    res = []
    for d in sorted(p for p in Path(folder).iterdir() if p.is_dir()) if Path(folder).is_dir() else []:
        runs = load_case(d)
        if len(runs) < MIN_RUNS: res.append((d.name, "NOT ASSESSED", f"not assessed: {len(runs)} runs (needs {MIN_RUNS})")); continue
        if len({r.get("account_id") for r in runs}) != 1: res.append((d.name, "FAIL", "the runs are of different accounts")); continue
        probs = compare(runs)
        synthetic = any(str(r.get("stored_from", "")).startswith("synthetic") for r in runs)
        res.append((d.name, "FAIL" if probs else "SYNTHETIC" if synthetic else "PASS", " | ".join(probs)))
    return res

def store(case, label, aid):
    from common import load_json, today
    import models
    day = today().isoformat()
    risk = (load_json(f"state/risk/{day}.json") or {}).get("accounts", {}).get(aid) or {}
    health = (load_json(f"state/health/{day}.json") or {}).get("accounts", {}).get(aid) or {}
    files = []
    for folder in (ROOT / f"drafts/{day}", ROOT / f"decks/{day}"):
        files += [p.name for p in sorted(folder.glob(f"{aid}*")) if p.is_file() and not p.name.endswith(SIDECARS)] if folder.is_dir() else []
    ran = {r: ",".join(models.observed(r, day)) for r in models.roles()}      # the models the roles ran on today (state/run_costs.jsonl), never the config
    ran = {r: m for r, m in ran.items() if m}
    if not ran: raise SystemExit(f"STOP: state/run_costs.jsonl has no agent call for {day}: the models that ran are not known, so the run is not stored.")
    rec = {"account_id": aid, "data_day": day, "models": ran, "band": risk.get("raw_band") or risk.get("band") or "not available",
           "status": health.get("status") or "not available", "deliverables": sorted(files), "stored_from": "a live run (store)"}
    out = ROOT / f"evals/runs/stability/{case}/{label}.json"; out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8"); print(f"stored -> {out.relative_to(ROOT)}")

def main(a):
    if a and a[0] in ("-h", "--help"): print(__doc__); return 0
    if a and a[0] == "store":
        if len(a) != 4: print(__doc__); return 2
        store(*a[1:]); return 0
    folder = Path(a[0]) if a else ROOT / "evals/runs/stability"
    res = evaluate(folder); fails = 0
    for case, verdict, detail in res:
        if verdict == "PASS": print(f"PASS  {case}: band, status and deliverables are the same in every stored run")
        elif verdict == "SYNTHETIC": print(f"NOTE  {case}: a synthetic fixture agrees with itself; this checks the eval, not the agents (store three live reruns)")
        elif verdict == "FAIL": print(f"FAIL  {case}: same data, different answer  [{detail}]"); fails += 1
        else: print(f"NOTE  {case}: {detail}")
    if not res: print(f"NOTE  no stored stability runs in {folder}: not assessed")
    print("\nall passed" if not fails else f"\n{fails} FAILED"); return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

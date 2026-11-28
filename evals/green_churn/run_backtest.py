#!/usr/bin/env python3
"""Replay the green-churn watch on a fictional cohort and print the report.

  python3 evals/green_churn/run_backtest.py --seed <n> [--accounts 80] [--save] [--variants current,Q-13,...,all] [--cutoffs 240,180,120] [--workers n]

Builds a pack in a temporary folder (scripts/generate_backtest_pack.py: weekly exports, outcomes.csv, an answer key), replays it
(scripts/backtest_watch.py) and prints the report. The answer key is read here, after the replay, only to show how the watch did on each kind
of account the sample world made (loud churners, quiet churners, churners with no sign, ...); the replay itself never sees it.
With --save writes evals/runs/green_churn/backtest_seed<n>.json (report, per-account records, the by-kind table).

The churn behind every sign in the sample world is an assumption (evals/green_churn/backtest_world.json). The result tests the machinery and
shows how the report reads; it does not show that a sign predicts real churn. Replay your own renewals for that (docs/GREEN_CHURN.md 7.3).
Exit status 1 when a pipeline stage failed during the replay.
"""
import argparse, json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import backtest_watch as bw

def by_kind(result, key):
    """{cutoff: {kind: {accounts, churned, green, watched, watched_churners}}} for the current variant (counts only; the script does the arithmetic)."""
    out = {}
    for c in result["cutoffs"]:
        t = {}
        for r in result["accounts"]:
            x = r["cutoffs"].get(str(c)) or {}
            if x.get("status") is None: continue
            kind = (key["accounts"].get(r["account_id"]) or {}).get("kind", "unknown")
            row = t.setdefault(kind, {"accounts": 0, "churned": 0, "green": 0, "watched": 0, "watched_churners": 0, "yellow_or_red": 0})
            row["accounts"] += 1; row["churned"] += 1 if r["churn"] else 0
            if x.get("green"):
                row["green"] += 1
                v = (x.get("variants") or {}).get("current") or {}
                if v.get("watched"): row["watched"] += 1; row["watched_churners"] += 1 if r["churn"] else 0
            else: row["yellow_or_red"] += 1
        out[str(c)] = t
    return out

def main(argv=None):
    ap = argparse.ArgumentParser(description="Replay the green-churn watch on a fictional cohort.")
    ap.add_argument("--seed", required=True, type=int); ap.add_argument("--accounts", type=int, default=80); ap.add_argument("--save", action="store_true")
    ap.add_argument("--variants", default="current,Q-13,Q-14,Q-15,Q-16,Q-17,all"); ap.add_argument("--cutoffs", default="240,180,120"); ap.add_argument("--workers", type=int)
    a = ap.parse_args(argv)
    tmp = Path(tempfile.mkdtemp(prefix=f"backtest-pack-{a.seed}-"))
    try:
        pack = tmp / "pack"
        r = subprocess.run([sys.executable, str(ROOT / "scripts/generate_backtest_pack.py"), str(pack), "--seed", str(a.seed), "--accounts", str(a.accounts)], capture_output=True, text=True)
        print(r.stdout.strip() + r.stderr.strip())
        if r.returncode: return 1
        cutoffs = [int(x) for x in a.cutoffs.split(",")]
        result = bw.run_replay(pack, bw.load_outcomes(pack / "outcomes.csv"), cutoffs, bw.parse_variants(a.variants), workers=a.workers)
        rep = bw.make_report(result); rep["errors"] = result["errors"]; rep["runtime_s"] = result["runtime_s"]; rep["shadow_counting"] = result["shadow_counting"]
        bw.show(rep)
        key = json.loads((pack / "ANSWER_KEY.json").read_text(encoding="utf-8"))
        kinds = by_kind(result, key)
        print("\nBy kind of account (current variant; counts: accounts, churned, green at cutoff, watched, of those churned, not green):")
        for c, t in kinds.items():
            print(f"  cutoff {c}: " + "; ".join(f"{k}: {v['accounts']}/{v['churned']}/{v['green']}/{v['watched']}/{v['watched_churners']}/{v['yellow_or_red']}" for k, v in sorted(t.items())))
        if result["errors"]: print(f"\n{len(result['errors'])} stage error(s); first: {result['errors'][0]}")
        print(f"\nruntime: {result['runtime_s']} s for {len(result['accounts'])} accounts, {len(result['cutoffs'])} cutoffs, {len(result['variants'])} variants")
        if a.save:
            for rec in result["accounts"]:
                k = key["accounts"].get(rec["account_id"]) or {}
                rec["kind"] = k.get("kind"); rec["world_signs"] = {s: v["onset"] for s, v in (k.get("signs") or {}).items()}
            out = ROOT / f"evals/runs/green_churn/backtest_seed{a.seed}.json"; out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({"seed": a.seed, "accounts_requested": a.accounts, "world": "evals/green_churn/backtest_world.json (assumed)", "report": rep, "by_kind": kinds, "accounts": result["accounts"]}, indent=1) + "\n", encoding="utf-8")
            print(f"saved: {out.relative_to(ROOT)}")
        return 1 if result["errors"] else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

if __name__ == "__main__":
    sys.exit(main())

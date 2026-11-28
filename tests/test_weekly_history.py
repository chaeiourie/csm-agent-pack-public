#!/usr/bin/env python3
"""The weekly one-CSV path feeds the history store (docs/HISTORY.md, situation S3: static data, one file a week).
Runs weekly.py in a throwaway copy of the repository with CSM_HISTORY, CSM_HISTORY_DIR and CSM_TODAY; the repository is never written.
Two runs a week apart leave two telemetry points per account; with history off nothing is stored and the outputs are the same.
Run: python3 tests/test_weekly_history.py
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

base = Path(tempfile.mkdtemp()); FIX = ROOT / "tests/fixtures"
def make_copy(name):
    t = base / name
    for d in ("scripts", "config", "schemas"): shutil.copytree(ROOT / d, t / d, ignore=shutil.ignore_patterns("__pycache__"))
    (t / "data/inbox/brief").mkdir(parents=True); shutil.copy(ROOT / "data/inbox/brief/week.json", t / "data/inbox/brief/week.json")
    return t
CLEAN = {k: v for k, v in os.environ.items() if not k.startswith("CSM_")}
def weekly(t, csv, day, **env):
    r = subprocess.run([sys.executable, "scripts/weekly.py", str(csv)], cwd=t, capture_output=True, text=True, env={**CLEAN, "CSM_TODAY": day, **env})
    return r.returncode, r.stdout + r.stderr
def tree(t, sub): return {str(p.relative_to(t)): p.read_bytes() for p in (t / sub).rglob("*") if p.is_file()} if (t / sub).is_dir() else {}

week1, week2 = "2026-11-02", "2026-11-09"
src = (FIX / "weekly_rich.csv").read_text(encoding="utf-8")
assert ",2100,1850," in src
(base / "week1.csv").write_text(src, encoding="utf-8")
(base / "week2.csv").write_text(src.replace("2400,2100,1850", "2400,1900,1850", 1), encoding="utf-8")     # BHF-01: activated 2100 -> 1900
AID = "BHF-01"
repo_files = lambda: {p: p.stat().st_mtime_ns for p in (ROOT / "config").glob("*.json")}
before = repo_files(); had_store = (ROOT / "data/history").exists()

# 1. history on: two weekly runs, one week apart
store = base / "store"; t = make_copy("on"); env = {"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store)}
rc1, o1 = weekly(t, base / "week1.csv", week1, **env)
check("week 1 runs to the end with history on", rc1 == 0 and "Traceback" not in o1, o1[-400:])
check("week 1 says history is on and where it is kept", "History: on" in o1 and str(store) in o1, o1[:600])
rc2, o2 = weekly(t, base / "week2.csv", week2, **env)
check("week 2 runs to the end", rc2 == 0 and "Traceback" not in o2, o2[-400:])
os.environ.update(env); sys.path.insert(0, str(ROOT / "scripts"))
import history_store as hs
pts = hs.telemetry_history(AID)
check("the account has two telemetry points, one per week", [p["date"] for p in pts] == [week1, week2], str(pts))
check("the second point carries the changed activated count", len(pts) == 2 and pts[0]["activated"] == 2100 and pts[1]["activated"] == 1900, str(pts))
check("every account in the file has two points", all(len(hs.telemetry_history(p.stem)) == 2 for p in (t / "data/accounts").glob("*.json")))
check("the trend file for the account exists", (t / f"data/trends/{AID}.json").is_file())
check("the trend candidates file for the day exists", (t / f"signals/trend/{week2}.candidates.jsonl").is_file())
check("account memory was rebuilt", (t / "data/memory").is_dir() and any((t / "data/memory").iterdir()))
check("the store is outside the copy and the repository", not (t / "data/history").exists() and (ROOT / "data/history").exists() == had_store)
on_accounts = tree(t, "data/accounts")

# 2. history off: nothing stored, same outputs
for name, extra in (("off", {"CSM_HISTORY": "0", "CSM_HISTORY_DIR": str(base / "store_off")}), ("unset", {})):
    t2 = make_copy(name); rc, o = weekly(t2, base / "week2.csv", week2, **extra)
    check(f"history {name}: the run finishes", rc == 0 and "Traceback" not in o, o[-300:])
    check(f"history {name}: one line says history is off and how to choose", "History: off" in o and "python3 scripts/history.py status" in o, o[:600])
    check(f"history {name}: nothing is stored", not (base / "store_off").exists() and not (t2 / "data/history").exists() and not (t2 / "data/trends").exists()
          and not (t2 / "data/memory").exists() and not (t2 / "signals/trend").exists())
    if name == "off": off_accounts, off_metrics = tree(t2, "data/accounts"), tree(t2, "data/metrics"); off_out = o
    else:
        check("history off and history unset give the same account records and metrics", tree(t2, "data/accounts") == off_accounts and tree(t2, "data/metrics") == off_metrics)
        check("history off and unset print the same report", o == off_out)
import json
def bare(d):      # history on adds telemetry.history and a history summary; everything else must match
    out = {}
    for k, v in d.items():
        r = json.loads(v); (r.get("telemetry") or {}).pop("history", None); r.pop("history", None); out[k] = r
    return out
check("the account records match with history on or off, apart from the history fields", bare(on_accounts) == bare(off_accounts))
check("the repository's config files were not touched", repo_files() == before)
shutil.rmtree(base, ignore_errors=True)
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

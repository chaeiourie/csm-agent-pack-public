#!/usr/bin/env python3
"""Ingest, metrics and the adoption trigger layer, checked against the answer key.
Run: python3 tests/test_adoption.py     (regenerates dummy data; no dependencies)

The deterministic layer is what is tested here. Cases that need the agent's
judgement (seasonality) are checked for the right flag, not the final verdict.
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr

# A candidate rebuild moves the day's final signals file aside (state/superseded); this test rebuilds in the real folder, so keep the stored sample and put it back at the end.
_kept = {f: f.read_bytes() for f in (ROOT / "signals").glob("*/*.jsonl") if not f.name.endswith(".candidates.jsonl")}
import atexit; atexit.register(lambda: [f.write_bytes(b) for f, b in _kept.items()])
rc, out = run("scripts/generate_dummy_data.py"); check("dummy data generates", rc == 0, out)
rc, out = run("scripts/ingest.py"); check("ingest runs on the full export", rc == 0, out)
rc, out = run("scripts/compute_metrics.py"); check("metrics compute", rc == 0, out)
rc, out = run("scripts/adoption_triggers.py", "--force"); check("adoption triggers run", rc == 0, out)
cand_file = sorted((ROOT / "signals/adoption").glob("*.candidates.jsonl"))[-1]
rc, out = run("scripts/validate.py", str(cand_file)); check("every candidate passes validation", rc == 0, out)

cands = [json.loads(l) for l in cand_file.read_text(encoding="utf-8").splitlines()]
fired = {}
for c in cands: fired.setdefault(c["account_id"], {})[c["trigger_id"]] = c
key = json.loads((ROOT / "data/dummy/SCENARIOS.json").read_text(encoding="utf-8"))["scenarios"]

for s in key:
    got = fired.get(s["account_id"], {})
    for t in [t for t in s["should_fire"] if t.startswith("A-")]:
        check(f"{s['scenario']} {s['account']}: {t} fires", t in got)
    for t in [t for t in s["should_not_fire"] if t.startswith("A-")]:
        c = got.get(t)
        if s["scenario"] == "S21":
            check("S21: A-05 candidate is flagged for a seasonality judgement, not raised as fact", c is not None and "seasonality_note_present" in c["needs_judgement"])
        else:
            check(f"{s['scenario']} {s['account']}: {t} does not fire", c is None)

seeded = {s["account_id"] for s in key if any(t.startswith("A-") for t in s["should_fire"] + s["should_not_fire"])}
stray = [(c["account_name"], c["trigger_id"]) for c in cands if c["severity"] in ("high", "medium") and c["account_id"] not in seeded]
check("no high or medium adoption candidate on an account that was not seeded", not stray, str(stray))
check("every candidate carries evidence with numbers and a date", all(c["evidence"] and all(e.get("date") and e.get("quote") for e in c["evidence"]) for c in cands))
lumen = next(s["account_id"] for s in key if s["scenario"] == "S02")
check("S02: the expired payroll-sync key appears next to the low activation", {"A-02", "A-15"} <= set(fired[lumen]))
tanjong = next(s["account_id"] for s in key if s["scenario"] == "S04")
check("S04: a recent drop is reported once (A-04), not also as A-03", "A-03" not in fired[tanjong])
pebble = next(s["account_id"] for s in key if s["scenario"] == "S01")
check("S01: zero activation at day 35 is A-01 only, not shelfware or missing-certification noise", set(fired[pebble]) == {"A-01"}, str(set(fired[pebble])))

m = json.loads((ROOT / "data/metrics" / f"{lumen}.json").read_text(encoding="utf-8"))
check("metrics: Lumen day 62, 39.3%", m["days_since_contract_start"] == 62 and m["activation_pct"] == 39.3, f"{m['days_since_contract_start']} {m['activation_pct']}")
check("metrics: payroll-sync key expired 20 days ago", m["payroll_key_days_to_expiry"] == -20)

# --- thin export: the same pipeline must finish and be honest about its limits
tmp = Path(tempfile.mkdtemp())
rc, out = run("scripts/profile_data.py", "data/inbox_sparse"); check("profile of the thin export", rc == 0, out)
rc, out = run("scripts/ingest.py", "data/inbox_sparse", "--out", str(tmp / "acc")); check("ingest runs on the thin export", rc == 0, out)
rc, out = run("scripts/compute_metrics.py", "--accounts", str(tmp / "acc"), "--out", str(tmp / "met")); check("metrics on the thin export", rc == 0, out)
rc, out = run("scripts/adoption_triggers.py", "--accounts", str(tmp / "acc"), "--metrics", str(tmp / "met"), "--caps", "state/capabilities.inbox_sparse.json", "--out", str(tmp / "c.jsonl"))
check("adoption triggers on the thin export", rc == 0, out)
sp = [json.loads(l) for l in (tmp / "c.jsonl").read_text(encoding="utf-8").splitlines()]
ids = {c["trigger_id"] for c in sp}
check("thin: the activation drop is still caught (needs only seat counts)", any(c["trigger_id"] == "A-04" and c["account_id"] == tanjong for c in sp))
check("thin: triggers whose data is missing never fire", not ids & {"A-05", "A-06", "A-07", "A-08", "A-11", "A-13", "A-14", "A-15", "A-16", "A-17"}, str(ids))
check("thin: the run says what it did not assess", "not assessed:" in out and "A-05" in out and "A-14" in out)
acc = json.loads((tmp / "acc" / f"{lumen}.json").read_text(encoding="utf-8"))
check("thin: missing sources are null, not empty", acc["gainsight"] is None and acc["products_owned"] is None and acc["calls"] is None)
check("thin: segment is marked as assumed", acc["segment_source"].startswith("assumed"))
check("thin: contract start is marked as estimated", acc["contract_start_source"].startswith(("estimated", "minimum")))
day_based = [c for c in sp if c["trigger_id"] in ("A-01", "A-02", "A-03")]
check("thin: any day-count trigger states that the day count is estimated and lowers confidence", all("estimated" in c["uncertainty"] and c["confidence"] <= 0.75 for c in day_based), str(len(day_based)))
old = json.loads((tmp / "met" / f"{tanjong}.json").read_text(encoding="utf-8"))
check("thin: a long-standing customer's age is a minimum, not a guess", old["days_is_minimum"] is True)
shutil.rmtree(tmp)

# --- a required column missing stops the run rather than guessing
tmp = Path(tempfile.mkdtemp()); (tmp / "salesforce").mkdir()
(tmp / "salesforce/accounts.csv").write_text("Account Name,ARR\nNo Id Co,1000\n", encoding="utf-8")
r = subprocess.run([sys.executable, "scripts/ingest.py", str(tmp), "--out", str(tmp / "o")], cwd=ROOT, capture_output=True, text=True)
check("an export with names and no account id column: the id is made from the name, and it says so (a spreadsheet's first export)",
      r.returncode == 0 and "each account's id is made from its name" in r.stdout and (tmp / "o/no-id-co.json").is_file(), r.stdout + r.stderr)
(tmp / "salesforce/accounts.csv").write_text("ARR,Industry\n1000,Retail\n", encoding="utf-8")
r = subprocess.run([sys.executable, "scripts/ingest.py", str(tmp), "--out", str(tmp / "o")], cwd=ROOT, capture_output=True, text=True)
check("an export with neither an id nor a name stops with a clear message", r.returncode != 0 and "account.id" in (r.stdout + r.stderr), r.stdout + r.stderr)
shutil.rmtree(tmp)

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

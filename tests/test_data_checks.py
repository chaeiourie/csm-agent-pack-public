#!/usr/bin/env python3
"""Data warnings printed at ingest reach state/data_checks.json, the capabilities file, the digest and the board.
Run: python3 tests/test_data_checks.py   (throwaway copies; the repository itself is never written)
"""
import csv, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

TMP = Path(tempfile.mkdtemp())
ACC, TEL = "data/inbox/salesforce/accounts.csv", "data/inbox/telemetry/seat_counts.csv"

def sh(r, *args):
    p = subprocess.run([sys.executable, *args], cwd=r, capture_output=True, text=True, timeout=600, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return p.returncode, p.stdout + p.stderr

def make(name):
    r = TMP / name
    shutil.copytree(ROOT, r, ignore=shutil.ignore_patterns(".git", "__pycache__", ".claude", "dist"))
    return r

def append_row(p, edit):
    with open(p, newline="", encoding="utf-8-sig") as fh: rs = list(csv.DictReader(fh))
    row = edit(rs)
    with open(p, "a", newline="", encoding="utf-8") as fh: csv.DictWriter(fh, fieldnames=list(rs[0].keys())).writerow(row)

def run_all(r):
    for a in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/adoption_triggers.py", "--force"], ["scripts/compute_trends.py"], ["scripts/trend_triggers.py"],
              ["scripts/account_history.py"], ["scripts/compute_risk.py", "candidates", "--force"], ["scripts/rank_actions.py"], ["scripts/health_status.py"], ["scripts/build_board.py"]):
        rc, o = sh(r, *a)
        if rc: return False, f"{a}: {o}"
    rc, dg = sh(r, "scripts/scribe.py", "--dry")
    return rc == 0, dg

def parts(r):
    j = json.loads((r / "state/data_checks.json").read_text(encoding="utf-8"))
    return j, (r / "state/capabilities.md").read_text(encoding="utf-8"), (r / "site/board.html").read_text(encoding="utf-8"), json.loads(next((r / "state/board").glob("*.json")).read_text(encoding="utf-8"))

# ---- dirty data
r = make("dirty")
append_row(r / ACC, lambda rs: dict(rs[0], Name=rs[0]["Name"] + " (old)"))
append_row(r / TEL, lambda rs: dict(rs[-1], snapshot_date="2027-02-01"))
ok, dg = run_all(r); check("pipeline runs on dirty data", ok, dg)
j, caps, board, bjson = parts(r)
kinds = {c["kind"]: c for c in j["checks"]}
check("data_checks.json carries the run date", j["date"] == "2026-11-14", j["date"])
check("duplicate id recorded, fix in the CRM", "duplicate_id" in kinds and kinds["duplicate_id"]["fix_in"] == "CRM" and "duplicate account id" in kinds["duplicate_id"]["text"], kinds)
check("future-dated snapshot recorded, fix in the telemetry export", "future_date" in kinds and kinds["future_date"]["fix_in"] == "telemetry export", kinds)
check("capabilities.md has a Data checks section with both lines", "## Data checks" in caps and "duplicate account id" in caps and "dated after the run date" in caps)
check("digest has a Data checks section after the status counts", "*Data checks*" in dg and "duplicate account id" in dg and "fix in the CRM" in dg
      and "fix in the telemetry export" in dg and dg.index("*Data checks*") > dg.index("*Account status*") and dg.index("*Data checks*") < dg.index("*Risk score changes*"), dg[:600])
check("board shows the Data checks heading and lines", "<h3>Data checks</h3>" in board and "duplicate account id" in board and "dated after the run date" in board)
check("board JSON export carries them", len(bjson.get("data_checks", [])) == len(j["checks"]), list(bjson))

# ---- more than 8 lines in the digest
f = r / "state/data_checks.json"
f.write_text(json.dumps({"date": "2026-11-14", "checks": [{"kind": "out_of_range", "text": f"out of range: x{i}", "fix_in": "export"} for i in range(11)]}), encoding="utf-8")
rc, dg2 = sh(r, "scripts/scribe.py", "--dry")
check("digest shows 8 lines then 'and 3 more'", dg2.count("out of range: x") == 8 and "and 3 more in `state/data_checks.json`" in dg2, dg2)

# ---- another day's file is ignored
f.write_text(json.dumps({"date": "2026-11-01", "checks": [{"kind": "conflict", "text": "stale line", "fix_in": "export"}]}), encoding="utf-8")
rc, dg3 = sh(r, "scripts/scribe.py", "--dry")
check("a file dated another day is ignored by the digest", "stale line" not in dg3 and "*Data checks*" not in dg3, dg3)
rc, o = sh(r, "scripts/build_board.py"); check("and by the board", "stale line" not in (r / "site/board.html").read_text(encoding="utf-8"), o)

# ---- clean data
c = make("clean")
# The demo's six open "Low Adoption" CTAs sit on accounts whose measured adoption is high: the contradiction check (WI-50) flags them, which is right. "Clean" means none.
_ct = c / "data/inbox/gainsight/ctas.csv"; _ct.write_text(_ct.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
ok, dgc = run_all(c); check("pipeline runs on clean data", ok, dgc)
j, caps, board, bjson = parts(c)
check("clean data writes an empty list for today", j == {"date": "2026-11-14", "checks": []}, j)
check("no Data checks heading anywhere on clean data", "Data checks" not in caps and "Data checks" not in dgc and "Data checks" not in board and "data_checks" not in bjson)

# ---- a CTA that contradicts the metrics (WI-50): the demo's open "Low Adoption" CTAs, left in place, are flagged (the control for the blanked "clean" copy above)
x = make("contra")
ok = all(sh(x, "scripts/ingest.py")[0] == 0 and sh(x, "scripts/compute_metrics.py")[0] == 0 for _ in (0,)); check("pipeline runs with the CTAs left in place", ok)
jx = json.loads((x / "state/data_checks.json").read_text(encoding="utf-8")); cx = [k for k in jx["checks"] if k["kind"] == "cta_contradicts_metrics"]
check("an open Low Adoption CTA on an account whose measured adoption is high is a data check", bool(cx) and "Check which is right" in cx[0]["text"] and cx[0]["fix_in"], str(jx["checks"][:2]))

shutil.rmtree(TMP, ignore_errors=True)
print("\nall passed" if not fails else f"\n{len(fails)} failed: {fails}")
sys.exit(1 if fails else 0)

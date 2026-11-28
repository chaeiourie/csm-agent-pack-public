#!/usr/bin/env python3
"""A header-only export means "no records", not "missing source"; a file with no header is a source not assessed.
Run: python3 tests/test_empty_exports.py   (the repository itself is not written; everything runs in a throwaway copy)

Cases: tickets with a header and no rows, opportunities with a header and no rows, a 0-byte file, a header-only file whose header
maps nothing. Downstream: capabilities, the account record, compute_metrics, join_report and change_watch must not crash and must
tell "present, zero rows" (an empty list) from "not given" (null).
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

TMP = Path(tempfile.mkdtemp())
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
def repo(name):
    r = TMP / name
    for d in ("scripts", "config", "data/inbox"): shutil.copytree(ROOT / d, r / d, ignore=shutil.ignore_patterns("__pycache__"))
    return r
def run(r, *cmd):
    p = subprocess.run([sys.executable, *cmd], cwd=r, capture_output=True, text=True, env=ENV)
    return p.returncode, p.stdout + p.stderr
def header_only(p): p.write_text(p.read_text(encoding="utf-8-sig").splitlines()[0] + "\n", encoding="utf-8")
def accounts(r): return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((r / "data/accounts").glob("*.json"))]
def caps(r): return json.loads((r / "state/capabilities.json").read_text(encoding="utf-8"))

TK, OP, FU = "data/inbox/tickets/cases.csv", "data/inbox/salesforce/opportunities.csv", "data/inbox/telemetry/feature_usage.csv"

# 1. tickets: header only
r = repo("tickets"); header_only(r / TK)
rc, o = run(r, "scripts/ingest.py")
check("header-only tickets: ingest succeeds", rc == 0 and "required columns missing" not in o, o)
c = caps(r)["sources"]["case"]
check("header-only tickets: source present with zero rows, fields mapped", c["present"] and c["rows"] == 0 and all(v["present"] for v in c["fields"].values() if v.get("need") == "required"), c)
accs = accounts(r)
check("header-only tickets: every account has an empty list, not null", accs and all(a["tickets"] == [] for a in accs), [a["tickets"] for a in accs][:3])
rc, o = run(r, "scripts/compute_metrics.py")
check("header-only tickets: compute_metrics runs", rc == 0, o)
rc, o = run(r, "scripts/join_report.py", "data/inbox")
check("header-only tickets: join_report runs", rc == 0, o)
rc, o = run(r, "scripts/change_watch.py", "plan")
check("header-only tickets: change_watch plan runs", rc == 0, o)
jr = json.loads((r / "state/join_report.json").read_text(encoding="utf-8"))
jr = jr.get("sources", jr)
check("header-only tickets: join_report says present with no records", jr["case"]["present"] and "no records" in jr["case"].get("note", ""), jr.get("case"))
m = json.loads((r / "data/metrics" / next((r / "data/metrics").iterdir()).name).read_text(encoding="utf-8"))
check("header-only tickets: metrics count zero tickets, not 'no ticket export'", m.get("tickets_90d") == 0 and m.get("tickets_open") == 0, m.get("tickets_90d"))
ts_cases = [u for u in caps(r)["use_cases"] if u["missing_required"] and any(m.startswith("case.") for m in u["missing_required"])]
check("header-only tickets: no use case is inactive for a missing case field", not ts_cases, ts_cases)

# the same repo with the tickets file removed gives null, so the two states stay apart
r2 = repo("tickets_absent"); (r2 / TK).unlink()
run(r2, "scripts/ingest.py")
check("absent tickets file still means null (not given)", all(a["tickets"] is None for a in accounts(r2)))

# 2. opportunities: header only
r = repo("opps"); header_only(r / OP)
rc, o = run(r, "scripts/ingest.py")
check("header-only opportunities: ingest succeeds", rc == 0 and "required columns missing" not in o, o)
c = caps(r)["sources"]["opportunity"]
check("header-only opportunities: present, zero rows", c["present"] and c["rows"] == 0, c)
check("header-only opportunities: empty list per account", all(a["opportunities"] == [] for a in accounts(r)))
rc, o = run(r, "scripts/compute_metrics.py")
check("header-only opportunities: compute_metrics runs", rc == 0, o)
rc, o = run(r, "scripts/change_watch.py", "plan")
check("header-only opportunities: change_watch plan runs", rc == 0, o)

# 3. 0-byte file: a source with no header, not assessed, never a crash
for label, rel, src in (("tickets", TK, "case"), ("feature usage", FU, "feature")):
    r = repo("zero_" + src); (r / rel).write_bytes(b"")
    rc, o = run(r, "scripts/ingest.py")
    check(f"0-byte {label} file: ingest does not crash", rc == 0 and "Traceback" not in o, o)
    check(f"0-byte {label} file: reported as a source with no header", "no header" in o and "not assessed" in o, o)
    c = caps(r)["sources"][src]
    check(f"0-byte {label} file: source not present", not c["present"], c)
    check(f"0-byte {label} file: not read as zero rows (null)", all(a["tickets" if src == "case" else "telemetry"] in (None, {}) or src != "case" for a in accounts(r)))
    rc, o = run(r, "scripts/compute_metrics.py")
    check(f"0-byte {label} file: compute_metrics runs", rc == 0, o)
    rc, o = run(r, "scripts/join_report.py", "data/inbox")
    check(f"0-byte {label} file: join_report runs", rc == 0 and "Traceback" not in o, o)
    rc, o = run(r, "scripts/change_watch.py", "plan")
    check(f"0-byte {label} file: change_watch plan runs", rc == 0, o)
r = repo("zero_tk2"); (r / TK).write_bytes(b"")
run(r, "scripts/ingest.py")
check("0-byte tickets file: tickets are null, not 'no tickets'", all(a["tickets"] is None for a in accounts(r)))

# 4. a header that maps nothing is still a blocker (a wrong file, not an empty export)
r = repo("wrong"); (r / TK).write_text("foo,bar\n", encoding="utf-8")
rc, o = run(r, "scripts/ingest.py")
check("header-only file with an unmapped header still stops with required columns", rc != 0 and "required columns missing" in o, o)

shutil.rmtree(TMP, ignore_errors=True)
print("\nall passed" if not fails else f"\n{len(fails)} failed: {fails}")
sys.exit(1 if fails else 0)

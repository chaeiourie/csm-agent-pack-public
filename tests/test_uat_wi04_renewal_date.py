#!/usr/bin/env python3
"""WI-04 (UAT 2 Dec 2026): one honest renewal date.
- the renewal kind is worked out from dates (contract start + term, anniversaries) and an open Renewal opportunity, never from the contract year alone;
- an open Renewal opportunity on the date on record wins over the term inference (Meridian Quay), and the conflict is named for the AE;
- a date on record that is contract start + term is the renewal, and the anniversary 14 days out is its own fact (Southern Cross);
- a date that is only an anniversary is labelled so, with both dates, and asks the AE to confirm (Lantern Hill, scenario S27);
- a date that fits neither is "renewal or anniversary: confirm with the AE" and keeps the renewal gates on;
- every surface (plain.renewal_text: /today, board, queue, register, weekly page) and the fact sheet agree.
Needs the demo exports ingested (run after tests/test_adoption.py). Run: python3 tests/test_uat_wi04_renewal_date.py"""
import json, subprocess, sys
from datetime import date
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

r = subprocess.run([sys.executable, "scripts/compute_metrics.py"], cwd=ROOT, capture_output=True, text=True)
check("compute_metrics lists the renewal dates to confirm with the AE", "renewal date check:" in r.stdout and "Meridian Quay" in r.stdout, r.stdout[-600:] + r.stderr[-300:])
import plain, draft_lib, compute_metrics as CM
from common import load_json
accs = {json.loads(p.read_text(encoding="utf-8"))["name"]: p.stem for p in (ROOT / "data/accounts").glob("*.json")}
def aid(prefix): return next(v for k, v in accs.items() if k.startswith(prefix))
def met(prefix): return load_json(f"data/metrics/{aid(prefix)}.json")
def facts(prefix): return {f["kind"]: f["text"] for f in draft_lib.fact_sheet(aid(prefix), "2026-11-14")["facts"] if f["kind"] in ("renewal", "renewal_term", "renewal_check", "anniversary")}

m = met("Meridian Quay"); t = plain.renewal_text(plain.renewal(aid("Meridian Quay"))); f = facts("Meridian Quay")
check("Meridian: the open Renewal opportunity makes 22 Mar 2027 the renewal", m["renewal_kind"] == "renewal" and m["is_final_term_year"] is True, str(m.get("renewal_kind")))
check("Meridian: every surface says it renews on 22 March 2027", t.startswith("Renews 22 March 2027, in 128 days") and f["renewal"] == t, t + " | " + f["renewal"])
check("Meridian: nothing calls it an anniversary or 'not a renewal'", "anniversary" not in t.lower() and "not a renewal" not in " ".join(f.values()) and "not the end of the term" not in " ".join(f.values()), str(f))
check("Meridian: the term conflict is named for the AE", "confirm the term with the AE" in t and "renewal_check" in f and "2028-10-26" in f["renewal_check"], str(f))

m = met("Southern Cross"); t = plain.renewal_text(plain.renewal(aid("Southern Cross"))); f = facts("Southern Cross")
check("Southern Cross: the end of the term is the renewal, not an anniversary", m["renewal_kind"] == "renewal" and t.startswith("Renews 12 November 2028"), t)
check("Southern Cross: the anniversary 14 days out is shown beside it", "contract anniversary 28 November 2026, in 14 days" in t and "28 November 2026" in f.get("anniversary", ""), t + " | " + str(f))

m = met("Lantern Hill"); t = plain.renewal_text(plain.renewal(aid("Lantern Hill"))); f = facts("Lantern Hill")
check("Lantern Hill (S27): a proven anniversary is labelled so, with the end of the term", m["renewal_kind"] == "anniversary" and m["term_end"] == "2029-02-02", str(m.get("renewal_kind")))
check("Lantern Hill: the surface and the fact sheet both say anniversary and ask the AE", t.startswith("Contract anniversary 2 February 2027") and "confirm with the AE" in t and f["renewal"] == t, t + " | " + f["renewal"])

cfg = __import__("common").company(); now = date(2026, 11, 14)
def kind(acc):
    base = {"account_id": "x", "name": "X", "renewal": {}, "telemetry": {"history": []}}
    base.update(acc); return CM.metrics_for(base, cfg, now)
k = kind({"contract_start": "2025-06-01", "renewal": {"date": "2027-01-15", "term_months": 36}})
check("a multi-year date that fits neither the term end nor an anniversary is 'unsure' and keeps the gates on", k["renewal_kind"] == "unsure" and k["is_final_term_year"] is None, str(k.get("renewal_kind")))
check("the unsure wording is 'Renewal or anniversary ... confirm with the AE'", plain.renewal_text({"date": "2027-01-15", "date_text": "15 January 2027", "days": 62, "kind": "unsure"}).startswith("Renewal or anniversary 15 January 2027"))
k = kind({"renewal": {"date": "2027-01-15", "term_months": 36, "contract_year": 1}})
check("a recorded contract year alone never relabels the date (no start date: unsure, gates on)", k["renewal_kind"] == "unsure" and k["is_final_term_year"] is None, str(k.get("renewal_kind")))
k = kind({"contract_start": "2025-01-15", "renewal": {"date": "2026-01-15", "term_months": 12}})
check("a 12-month term is a renewal", k["renewal_kind"] == "renewal")
check("add_months keeps the month's last day", CM.add_months(date(2024, 1, 31), 1) == date(2024, 2, 29))
sw = draft_lib.fact_sheet(aid("Mangrove Fibre"), "2026-11-14")["facts"]
r = subprocess.run([sys.executable, "scripts/compute_metrics.py", "--renewal-check"], cwd=ROOT, capture_output=True, text=True)
check("compute_metrics.py --renewal-check lists the dates to confirm from data/metrics, without recomputing", r.returncode == 0 and "Lantern Hill" in r.stdout and "Meridian Quay" in r.stdout and "metrics for" not in r.stdout, r.stdout + r.stderr)
check("a single-year contract prints '12-month term'", any(f["kind"] == "renewal_term" and "12-month term" in f["text"] for f in sw))

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

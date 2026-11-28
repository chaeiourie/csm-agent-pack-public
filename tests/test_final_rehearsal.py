#!/usr/bin/env python3
"""Fixes from the final rehearsal (a device-priced and a usage-priced company, every agent run): an export with no ticket subject
(Intercom-style, body only) is pre-labelled from the body, and an open-P1 quote never prints "None".
Run: python3 tests/test_final_rehearsal.py
"""
import json, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import cluster_tickets
cfg = cluster_tickets.company()
cat, words = next((c, w) for c, w in (cfg.get("ticket_category_keywords") or {}).items() if w and not w[0].startswith("re:"))
now = date(2026, 11, 20)
case = {"id": "t1", "account_id": "X-1", "subject": None, "description": f"Hello, a question about {words[0]} please", "_date": now}
tmp = Path(tempfile.mkdtemp())
cluster_tickets.recent_cases = lambda n: [case]
cluster_tickets.today = lambda: now
cluster_tickets.ROOT = tmp
cluster_tickets.labels_path = lambda n: tmp / "labels.json"
cluster_tickets.prelabel()
out = json.loads((tmp / "labels.json").read_text(encoding="utf-8"))
check("a ticket with no subject is guessed from its body", out["t1"]["suggested"] == cat, out)
case["subject"] = "something unrelated entirely"
cluster_tickets.prelabel()
out = json.loads((tmp / "labels.json").read_text(encoding="utf-8"))
check("a ticket with a subject is still guessed from the subject, not the body", out["t1"]["suggested"] != cat or out["t1"]["suggested"] == cluster_tickets.guess("something unrelated entirely"), out)

src = (ROOT / "scripts/compute_risk.py").read_text(encoding="utf-8")
check("the R-07 quote has a plain fallback when the export has no subject (never 'None')", "no subject in the export" in src)

import profile_data, common
P = {"inbox": "x", "summary": {"active": 0, "degraded": 0, "inactive": 1}, "sources": {}, "derived": {}, "unmapped_headers": {},
     "use_cases": [{"id": "A-01", "name": "No unit live", "agent": "adoption-monitor", "status": "inactive", "missing_required": ["telemetry.activated"],
                    "using_derived": [], "missing_optional": [], "fallback": ""},
                   {"id": "A-04", "name": "Fall", "agent": "adoption-monitor", "status": "inactive", "missing_required": ["telemetry.x"],
                    "using_derived": [], "missing_optional": [], "fallback": ""}]}
real = common.company
common.company = lambda: {**real(), "usage": {"value_basis": "volume"}}
md = profile_data.to_markdown(P)
common.company = lambda: {**real(), "usage": {"value_basis": "units"}}
md2 = profile_data.to_markdown(P)
common.company = real
a01 = next(l for l in md.splitlines() if "A-01" in l); a04 = next(l for l in md.splitlines() if "A-04" in l)
check("usage-priced: a unit-count check says it does not apply", "Not applicable to a company priced by usage volume" in a01, a01)
check("usage-priced: another check keeps the plain Missing line", "Not applicable" not in a04, a04)
check("unit-priced: no 'not applicable' wording", "Not applicable" not in md2)

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

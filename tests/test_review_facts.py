#!/usr/bin/env python3
"""Facts for a review deck (scripts/review_facts.py): success-plan objectives, monthly series, support summary by category.
Present on the demo; 'not available' for a missing source or column; 'not assessed: <n> snapshots'; unit-neutral on a usage-priced company;
customer-safe flags; no earlier fact id moves. Runs on the repository's demo data (the suite regenerates it first); calls no model."""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

r = subprocess.run([sys.executable, "scripts/compute_trends.py"], cwd=ROOT, capture_output=True, text=True)
check("compute_trends.py runs on the demo data", r.returncode == 0, r.stdout[-300:] + r.stderr[-300:])
import draft_lib, review_facts, cluster_tickets, compute_trends
from common import load_json, today
from datetime import date, timedelta

# ---- the demo, through the real fact sheet
AID = "001TR00010000DUMMY"
sheet = draft_lib.fact_sheet(AID); facts = sheet["facts"]
kinds = [f["kind"] for f in facts]
new = [f for f in facts if f["kind"] in ("success_plan", "success_objective", "success_status", "success_owner", "monthly", "support_summary", "review_error")]
check("fact ids are F1..Fn with no gap", [f["id"] for f in facts] == [f"F{i}" for i in range(1, len(facts) + 1)])
import decision_facts      # the decision facts (WI-32) follow the deck_names fact: they are appended last of all
body = [f for f in facts if f["kind"] not in decision_facts.KINDS]; tail = facts[len(body):]
check("the review facts come just before the one deck_names fact, after which only the decision facts follow, so no earlier id moved",
      new and body[-1]["kind"] == "deck_names" and body[-len(new) - 1:-1] == new and all(f["kind"] in decision_facts.KINDS for f in tail), kinds[-len(new) - 2:])
check("no review fact failed to build", not [f for f in new if f["kind"] == "review_error"], str([f["text"] for f in new if f["kind"] == "review_error"]))
obj = [f for f in facts if f["kind"] == "success_objective"]
plan = load_json(f"data/accounts/{AID}.json")["success_plan"]
check("one objective fact per success-plan row, with objective, measure, target and written-out due date",
      len(obj) == len(plan) >= 1 and plan[0]["objective"] in obj[0]["text"] and plan[0]["target"] in obj[0]["text"] and plan[0]["metric"] in obj[0]["text"] and "10 January 2027" in obj[0]["text"], obj[0]["text"] if obj else "")
check("the agreed objective is customer-safe", all(f["customer_safe"] for f in obj))
st = [f for f in facts if f["kind"] == "success_status"]
check("an 'On Track' status is customer-safe", st and st[0]["customer_safe"] and "On Track" in st[0]["text"], st[0]["text"] if st else "")
ow = [f for f in facts if f["kind"] == "success_owner"]
check("a missing owner column reads 'not available' and is not customer-safe", ow and "not available (the export has no owner column)" in ow[0]["text"] and not ow[0]["customer_safe"])
mo = {f["trend_key"]: f for f in facts if f["kind"] == "monthly"}
tr = load_json(f"data/trends/{AID}.json")
a = tr["series"]["activation_pct"]
check("monthly live-share fact lists each month's latest reading with its date and the snapshot count",
      "activation_pct" in mo and mo["activation_pct"]["assessed"] and f"{a['points']} snapshots" in mo["activation_pct"]["text"]
      and all(f"{r['value']:.1f}%" in mo["activation_pct"]["text"] for r in a["monthly"]), mo.get("activation_pct", {}).get("text"))
check("the monthly series has one reading per calendar month, the latest in it", len({r["month"] for r in a["monthly"]}) == len(a["monthly"]) and all(r["date"][:7] == r["month"] for r in a["monthly"]))
check("a not-assessed ticket series says so with its count and is internal", "tickets_opened" in mo and not mo["tickets_opened"]["assessed"] and "not assessed: 1 period" in mo["tickets_opened"]["text"] and not mo["tickets_opened"]["customer_safe"], mo.get("tickets_opened", {}).get("text"))
sup = [f for f in facts if f["kind"] == "support_summary"]
cl = cluster_tickets.clusters(today()).get(AID) or {}
check("the support summary carries the counts cluster_tickets computes", sup and sup[0]["total"] == sum(c["count"] for c in cl.values()) and sup[0]["categories"] == {k: c["count"] for k, c in cl.items()}, sup[0]["text"] if sup else "")

# ---- synthetic records for the edges
def run(fn, *args):
    out = []
    fn(*args, lambda text, src, safe=True, why="", from_call=False, kind="fact", **extra: out.append({"text": text, "source": src, "customer_safe": safe, "not_safe_because": why, "kind": kind, **extra}))
    return out
def sp_facts(sp, m=None):
    out = []
    review_facts.success_plan_facts("X", {"success_plan": sp}, m or {}, "2026-11-14", lambda text, src, safe=True, why="", kind="fact", **e: out.append({"text": text, "customer_safe": safe, "kind": kind, **e}))
    return out
f = sp_facts(None)
check("no success-plan export: 'not available', never 'none'", len(f) == 1 and f[0]["text"].startswith("Success plan: not available") and not f[0]["customer_safe"])
f = sp_facts([])
check("an empty plan is a different statement from a missing export", len(f) == 1 and "no objectives on record" in f[0]["text"] and "not available" not in f[0]["text"])
f = sp_facts([{"objective": "Reach full roll-out", "due_date": "", "status": "", "metric": "", "target": "", "owner": "Jo Example"},
              {"objective": "Cut manual work", "due_date": "2026-10-01", "status": "On Track", "owner": ""}], {"success_plan_overdue": ["Cut manual work"]})
t = {x["text"]: x for x in f}
check("blank due date, status, measure and target each read 'not available'", any("Measure: not available. Target: not available. Due: not available." in k for k in t) and any("status not available in the export" in k for k in t))
check("an owner the export gives is named but never customer-safe", any("owner Jo Example" in k and not v["customer_safe"] for k, v in t.items()))
check("a blank owner in a file that has the column reads 'not available' without blaming the column", any("owner not available" in k and "no owner column" not in k for k in t if "(Cut manual work)" in k))
late = [v for k, v in t.items() if "(Cut manual work)" in k and v["kind"] == "success_status"][0]
check("an overdue objective is flagged from the metrics and is not customer-safe even when its status says On Track", "past its due date (1 October 2026)" in late["text"] and not late["customer_safe"], late["text"])
f = sp_facts([{"objective": "A", "status": "At Risk"}, {"objective": "B", "status": "Achieved"}])
check("'At Risk' is internal wording; 'Achieved' is safe", [x["customer_safe"] for x in f if x["kind"] == "success_status"] == [False, True])

def series(points, status="assessed", monthly=None, **kw):
    return {"status": status, "points": points, "span_days": 56, "label": "derived", "monthly": monthly or [], **kw}
class Cfg(dict): pass
cfg = {"company": "Acme", "unit": {"singular": "seat", "plural": "seats", "live_word": "live", "live_noun": "go-live"}, "usage": {"value_basis": "seats"}}
def mo_facts(tr, cfg=cfg, m=None):
    out = []; add = lambda text, src, safe=True, why="", kind="fact", **e: out.append({"text": text, "customer_safe": safe, "not_safe_because": why, "kind": kind, **e})
    review_facts.monthly_facts("X", {}, m or {}, tr, cfg, add, []); return out
f = mo_facts({"series": {"activation_pct": series(2, status="not assessed: 2 points over 9 days in the last 91 days; needs at least 4 points"), "active_30d_pct": series(0, status="not assessed: 0 points"), "tickets_opened": series(1, status="not assessed: 1 point")}})
check("too few snapshots: 'not assessed: <n> snapshots', no figure, not customer-safe", any("not assessed: 2 snapshots" in x["text"] for x in f) and all(not x["customer_safe"] for x in f if "not assessed" in x["text"]), str([x["text"] for x in f]))
check("a series with no readings says 0 snapshots", any("not assessed: 0 snapshots" in x["text"] for x in f))
check("one reading is singular", any("not assessed: 1 period " in x["text"] for x in mo_facts({"series": {"tickets_opened": series(1, "not assessed: 1 point")}}, {**cfg, "usage": {"value_basis": "volume"}})))
f = mo_facts(None)
check("no trend file: 'not available', one fact", len(f) == 1 and "not available" in f[0]["text"])
f = mo_facts({"series": {"activation_pct": series(5, monthly=[{"month": "2026-10", "date": "2026-10-30", "value": 40.0, "quote": "q"}], customer_safe=False, not_safe_because="starts at its low")}})
check("a series the trend script marks not customer-safe keeps its reason", [x for x in f if x.get("trend_key") == "activation_pct"][0]["customer_safe"] is False and "starts at its low" in [x for x in f if x.get("trend_key") == "activation_pct"][0]["not_safe_because"])
vcfg = {**cfg, "usage": {"value_basis": "volume", "volume_unit": "API calls"}, "unit": {"singular": "api call", "plural": "api calls"}}
f = mo_facts({"series": {"activation_pct": series(0, "not assessed: 0 points"), "active_30d_pct": series(0, "not assessed: 0 points"),
                         "usage_volume": series(6, monthly=[{"month": "2026-10", "date": "2026-10-30", "value": 1200, "quote": "q"}]), "tickets_opened": series(1, "not assessed: 1 point")}}, vcfg)
check("a usage-priced company: the seat-share series read 'not applicable', not 'not assessed'", sum("not applicable" in x["text"] for x in f) == 2 and not any("not assessed: 0" in x["text"] for x in f), str([x["text"] for x in f]))
check("a usage-priced company: the usage volume has its own monthly fact in its own unit", any("API calls" in x["text"] and "1200" in x["text"] and x["trend_key"] == "usage_volume" for x in f), str([x["text"] for x in f]))

# ---- the trend script's monthly selection
d = lambda s: date.fromisoformat(s)
win = [{"date": d(x), "value": v, "quote": "q"} for x, v in (("2026-09-04", 1), ("2026-09-25", 2), ("2026-10-02", 3), ("2026-11-13", 4))]
mr = compute_trends.monthly_readings(win)
check("monthly_readings keeps the latest reading of each calendar month and invents none", [(r["month"], r["value"]) for r in mr] == [("2026-09", 2), ("2026-10", 3), ("2026-11", 4)])
check("every=True keeps every period", len(compute_trends.monthly_readings(win, every=True)) == 4)

# ---- the support summary edges
a_ = {"tickets": None}
out = []; review_facts.support_facts("X", a_, {}, "2026-11-14", today(), lambda text, src, safe=True, why="", kind="fact", **e: out.append({"text": text, "customer_safe": safe, "kind": kind}))
check("no ticket export: 'not available'", len(out) == 1 and out[0]["text"].startswith("Support summary: not available") and not out[0]["customer_safe"])
src = (ROOT / "scripts/review_facts.py").read_text(encoding="utf-8")
import ast
imported = {n.split(".")[0] for t in ast.walk(ast.parse(src)) for n in ([a.name for a in t.names] if isinstance(t, ast.Import) else [t.module or ""] if isinstance(t, ast.ImportFrom) else [])}
check("the module imports only the pack's own scripts and the date library: no model client, no network", imported <= {"datetime", "common", "cluster_tickets"} and "api_key" not in src.lower(), imported)
print("all passed" if not fails else f"{fails} failed"); sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""WI-02: never show Green for an account that was not assessed or whose source is stale or missing.

  - a missing risk band never yields Green (status_for and the replay rule decide, whatever else is true)
  - a churned account (lifecycle stage) and stale usage are never Green
  - a stale or missing source never moves an account towards Green: the last assessed state is held, and the board does not count a move
  - nothing ingested: compute_metrics, health_status, rank_actions, compute_risk score and risk_register stop, non-zero; /today never says "No account is Red"
  - the quick-start scenario (start.py on one CSV with health scores and a churned row): no Green before risk is scored, a derived flag
    from the file's own fields, the churned row stays Not assessed after scoring, coverage beside every Green
Runs the scripts in a throwaway copy; the repository itself is not written. Run: python3 tests/test_uat_wi02_not_assessed.py
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import health_status as H
from common import company
cfg = company()

# --- 1. the rule, in process: a missing risk band never yields Green
def sig(tid, sev="medium", status="confirmed"): return {"signal_id": f"x-{tid}", "account_id": "a", "trigger_id": tid, "severity": sev, "status": status}
def st(band, exp=(), m=None, adoption=(), gated=None):
    r = {"a": {"band": band, "score": 0, "pending_band": None}} if band else None
    return H.status_for("a", r, m or {}, list(adoption), list(exp), gated, cfg)
cases = [st(None), st(None, [sig("E-01")]), st(None, [sig("E-02"), sig("E-03")]), st(None, m={"health_score": "95", "days_to_renewal": 300}),
         st(None, gated={"would_have_fired": ["E-01"]})]
check("no risk band: never Green or Green + expansion, whatever the expansion evidence or file says", all(c["status"] == "not_assessed" for c in cases), [c["status"] for c in cases])
check("no risk band: the why says the risk band was not computed and the reason code is not-assessed",
      all("risk band not computed" in " ".join(c["why"]) and "not-assessed" in c["reasons"] for c in cases))
check("no risk band: findings still show (an open P1 is yellow, a red band is red)", st(None, m={"p1_open": 1})["status"] == "yellow" and st("red")["status"] == "red")
check("no risk band: expansion evidence is parked, never shown as an opportunity", (st(None, [sig("E-01")])["parked_expansion"] or {}).get("note") == "expansion evidence parked: risk not assessed yet")
F = lambda score=None, pts=0, **kw: {"risk_score": score, "pending": False, "p1_open": False, "high_adoption": False, "expansion_points": pts, "customer_evidence": True, **kw}
check("replay rule (decide): a missing risk score never gives Green", [H.decide(F(None), 20, 50, 30), H.decide(F(None, 40), 20, 50, 30), H.decide(F(0), 20, 50, 30)] == ["not_assessed", "not_assessed", "green"])
check("churned: a churned account is never Green, even with a green band", st("green", m={"lifecycle_stage": "Churned"})["status"] == "not_assessed"
      and "churned" in st("green", m={"lifecycle_stage": "Closed Lost"})["reasons"] and st("green", m={"lifecycle_stage": "Active"})["status"] == "green")
check("stale usage: never Green; said 'stale, direction unknown'", (lambda s: s["status"] == "not_assessed" and "stale" in s["reasons"] and H.STALE_WORDS in " ".join(s["why"]))(
      st("green", m={"telemetry_stale": True, "telemetry_as_of": "2026-09-01", "telemetry_age_days": 74})))
d = H.derived_flag({"health_score": "29", "days_to_renewal": 18, "lifecycle_stage": "Active"}, cfg)
check("derived flag: low health and a near renewal are flagged from the file, labelled derived", d and d["label"] == "derived" and len(d["flags"]) == 2 and "derived" in d["text"], d)
check("derived flag: nothing in the file gives no flag", H.derived_flag({}, cfg) is None)
check("labels: Not assessed has its own word", H.labels(cfg)["not_assessed"] == "Not assessed" and "not_assessed" in H.ORDER)

# --- 2. a stale source never moves an account towards Green (the hold), in process
runs = {}
H.history_runs = lambda aid: runs.get(aid, [])
ok_src = {"usage": "ok", "tickets": "ok"}
runs["a"] = [{"date": "2026-11-07", "status": "yellow", "reasons": ["adoption"], "sources": ok_src}]
hold = H.stale_hold("a", "green", {"usage": "absent", "tickets": "ok"}, "2026-11-14")
check("hold: yellow last time, usage missing today, green today -> held at yellow", hold and hold["status"] == "yellow" and hold["lost"] == ["usage"], hold)
check("hold: the same move with every source ok is not held", H.stale_hold("a", "green", ok_src, "2026-11-14") is None)
check("hold: a move away from Green is never held", H.stale_hold("a", "red", {"usage": "stale", "tickets": "ok"}, "2026-11-14") is None)
runs["b"] = [{"date": "2026-11-07", "status": "red", "reasons": ["risk"], "sources": ok_src}]
check("hold: red to yellow is towards Green too, so held", (H.stale_hold("b", "yellow", {"usage": "stale", "tickets": "ok"}, "2026-11-14") or {}).get("status") == "red")
runs["c"] = [{"date": "2026-11-07", "status": "yellow", "reasons": ["adoption"], "sources": {"usage": "absent", "tickets": "ok"}}]
check("hold: a source that was never there is not 'lost' (the account can still move on what it has)", H.stale_hold("c", "green", {"usage": "absent", "tickets": "ok"}, "2026-11-14") is None)
runs["a"].append({"date": "2026-11-10", "status": "yellow", "reasons": ["stale", "adoption"], "sources": {"usage": "absent", "tickets": "ok"},
                  "stale_hold": {"since": "2026-11-07", "lost": ["usage"]}})
check("hold: still missing on a later run -> still held, since the last assessed day", (H.stale_hold("a", "green", {"usage": "absent", "tickets": "ok"}, "2026-11-14") or {}).get("since") == "2026-11-07")
check("hold: released once the source is back", H.stale_hold("a", "green", ok_src, "2026-11-14") is None)
row = H.apply_hold(st("green"), hold, {"usage": "absent", "tickets": "ok"}, cfg)
check("hold: the held row says stale, direction unknown and keeps today's partial reading", row["status"] == "yellow" and "stale" in row["reasons"] and H.STALE_WORDS in row["why"][0]
      and row["why"][1].startswith("today's reading without it:") and row["stale_hold"]["today_without_it"] == "green")

# --- 3. in a throwaway copy: nothing ingested, then the quick-start scenario
tmp = Path(tempfile.mkdtemp()) / "repo"
shutil.copytree(ROOT, tmp, ignore=shutil.ignore_patterns(".git", "__pycache__", "worktrees"))
for d in ("data/accounts", "data/metrics", "state", "data/trends", "actions", "site/board.html"):
    p = tmp / d
    if p.is_dir(): shutil.rmtree(p)
    elif p.is_file(): p.unlink()
(tmp / "state").mkdir()
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
for args in (["scripts/compute_metrics.py"], ["scripts/health_status.py"], ["scripts/rank_actions.py"], ["scripts/compute_risk.py", "score"], ["scripts/risk_register.py"]):
    rc, out = run(*args)
    check(f"nothing ingested: {' '.join(args)} stops with 'nothing ingested', non-zero", rc != 0 and "STOP: nothing ingested" in out and "status counts" not in out, out[-300:])
rc, out = run("scripts/today.py", "--no-write")
sec2 = out.split("## 2.")[1].split("## 3.")[0] if "## 2." in out else out
check("nothing ingested: /today never says 'No account is Red'", rc == 0 and "No account is Red" not in out and "Nothing ingested yet" in sec2, sec2)

csv = tmp / "quick.csv"
csv.write_text("Customer,ARR,Renewal Date,Health Score,Stage,Segment\nAcme Robotics,120000,2026-12-02,29,Active,Scale\nBirch Dental,45000,2027-05-10,33,Active,Scale\n"
               "Delta Bakeries,30000,2027-08-20,82,Active,Scale\nEmber Clinics,60000,2027-03-15,74,Churned,Scale\n", encoding="utf-8")
rc, out = run("scripts/start.py", "quick.csv")
check("quick start: the Stage column is read as the lifecycle stage", rc == 0 and "Stage -> lifecycle_stage" in out, out[-400:])
run("scripts/rank_actions.py")
rc, out = run("scripts/health_status.py", "--md")
h = json.loads((tmp / "state/health").glob("2*.json").__next__().read_text(encoding="utf-8")) if rc == 0 else {"accounts": {}}
acc = {v["account_name"]: v for v in h["accounts"].values()}
check("quick start, before risk is scored: no account is Green; all Not assessed", rc == 0 and acc and all(v["status"] == "not_assessed" for v in acc.values()), out[-500:])
check("quick start: the lowest health score and the renewal in days are flagged, labelled derived", "look first" in acc.get("Acme Robotics", {}).get("derived_flag", {}).get("text", "")
      and acc["Acme Robotics"]["derived_flag"]["label"] == "derived" and not acc["Delta Bakeries"]["derived_flag"]["flags"])
check("quick start: the printed table says Not assessed and gives coverage with the three kinds of not-assessed reasons",
      "| Not assessed |" in out and "| Green |" not in out and "checks ran" in out and "not in your export" in out and "not enough history yet" in out and "feature not built" in out, out[-900:])
rc, out = run("scripts/build_board.py")
page = (tmp / "site/board.html").read_text(encoding="utf-8") if rc == 0 else ""
check("board: a grey Not assessed tile and badge, coverage beside Green", rc == 0 and 'class="tile na"' in page and 'badge na' in page and "--na-soft" in page and "Green · " in page and "checks ran" in page, out[-300:])
rc, out = run("scripts/today.py", "--no-write")
check("/today lists the Not assessed accounts, flagged first, and the coverage", rc == 0 and "Not assessed (4 account(s))" in out and out.index("Acme Robotics: Not assessed") < out.index("Delta Bakeries: Not assessed")
      and "Coverage:" in out and "No account is Red" not in out, out[:1500])

# after scoring (the shipped reviewed risk file for the day is in the copy): the churned row stays Not assessed, the others may be Green with coverage
rc, out = run("scripts/compute_risk.py", "score")
check("quick start: risk scores in the copy", rc == 0, out[-300:])
hist = tmp / "state/health/history.json"; hd = json.loads(hist.read_text(encoding="utf-8"))
aid_b = next(k for k, v in hd.items() if v["account_name"] == "Birch Dental")
# a week earlier Birch Dental was assessed yellow with usage data present; today the file has no usage data
hd[aid_b]["runs"] = [{"date": "2026-11-07", "status": "yellow", "reasons": ["adoption"], "score": 0, "points": 0, "sources": {"usage": "ok", "tickets": "ok"}}]
hist.write_text(json.dumps(hd), encoding="utf-8")
rc, out = run("scripts/health_status.py", "--all")
h = json.loads(next((tmp / "state/health").glob("2*.json")).read_text(encoding="utf-8")); acc = {v["account_name"]: v for v in h["accounts"].values()}
check("after scoring: the churned row is still not Green", acc["Ember Clinics"]["status"] == "not_assessed" and "churned" in acc["Ember Clinics"]["reasons"], acc["Ember Clinics"]["why"])
check("after scoring: an assessed account is Green with coverage beside it", acc["Delta Bakeries"]["status"] == "green" and "Green · " in out and (acc["Delta Bakeries"]["coverage"] or {}).get("total"), out[-600:])
check("stale source: Birch Dental is held at Yellow (stale, direction unknown), not moved to Green", acc["Birch Dental"]["status"] == "yellow" and acc["Birch Dental"]["stale_hold"]
      and "stale, direction unknown" in out, acc["Birch Dental"]["why"])
rc, out = run("scripts/build_board.py")
page = (tmp / "site/board.html").read_text(encoding="utf-8") if rc == 0 else ""
check("stale source: the board counts no move for the held account", rc == 0 and f'data-move="since" data-account="{aid_b}"' not in page and 'data-move="since"' in page, out)
aid_e = next(k for k, v in h["accounts"].items() if v["account_name"] == "Ember Clinics")
check("a move to Not assessed is not counted as a move", f'data-move="since" data-account="{aid_e}"' not in page)

shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

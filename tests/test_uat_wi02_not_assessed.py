#!/usr/bin/env python3
"""WI-02: never show Green for an account that was not assessed or whose source is stale or missing.

  - a missing risk band never yields Green (status_for and the replay rule decide, whatever else is true)
  - a churned account (lifecycle stage, whole phrase) and stale usage are never Green; "Churn risk" is not churned
  - a stale or missing source never moves an account towards Green: the last assessed Red or Yellow is held ("stale, direction unknown"),
    never turned grey, also when today's risk was not scored; an optional health.stale_hold_max_days ends the hold as Not assessed
  - the board counts a move against the last assessed run, never a hold
  - nothing ingested: compute_metrics, health_status, rank_actions, compute_risk score and risk_register stop, non-zero; /today never says "No account is Red"
  - the quick-start scenario (start.py on one CSV with health scores and a churned row): no Green before risk is scored, a derived flag from the
    file's own fields, the churned row stays Not assessed after scoring, coverage beside every Green
  - Not assessed is never a CSM's call (status_feedback.py)
Runs the scripts in a throwaway copy; the repository itself is not written. Run: python3 tests/test_uat_wi02_not_assessed.py
"""
import json, shutil, subprocess, sys, tempfile
from datetime import date, timedelta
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
def st(band, exp=(), m=None, adoption=(), gated=None, c=None):
    r = {"a": {"band": band, "score": 0, "pending_band": None}} if band else None
    return H.status_for("a", r, m or {}, list(adoption), list(exp), gated, c or cfg)
cases = [st(None), st(None, [sig("E-01")]), st(None, [sig("E-02"), sig("E-03")]), st(None, m={"health_score": "95", "days_to_renewal": 300}),
         st(None, gated={"would_have_fired": ["E-01"]})]
check("no risk band: never Green or Green + expansion, whatever the expansion evidence or file says", all(c["status"] == "not_assessed" for c in cases), [c["status"] for c in cases])
check("no risk band: the why says the risk band was not computed and the reason code is not-assessed",
      all("risk band not computed" in " ".join(c["why"]) and "not-assessed" in c["reasons"] for c in cases))
check("no risk band: the state before the downgrade is kept for the hold", st(None)["pre_status"] == "green")
check("no risk band: findings still show (an open P1 is yellow, a red band is red)", st(None, m={"p1_open": 1})["status"] == "yellow" and st("red")["status"] == "red")
check("no risk band: expansion evidence is parked, never shown as an opportunity", (st(None, [sig("E-01")])["parked_expansion"] or {}).get("note") == "expansion evidence parked: risk not assessed yet")
F = lambda score=None, pts=0, **kw: {"risk_score": score, "pending": False, "p1_open": False, "high_adoption": False, "expansion_points": pts, "customer_evidence": True, **kw}
check("replay rule (decide): a missing risk score never gives Green", [H.decide(F(None), 20, 50, 30), H.decide(F(None, 40), 20, 50, 30), H.decide(F(0), 20, 50, 30)] == ["not_assessed", "not_assessed", "green"])
check("churned: a churned account is never Green, even with a green band", st("green", m={"lifecycle_stage": "Churned"})["status"] == "not_assessed"
      and "churned" in st("green", m={"lifecycle_stage": "Closed Lost"})["reasons"] and st("green", m={"lifecycle_stage": "Active"})["status"] == "green")
check("churned: matched as a whole phrase ('Churn risk' and 'At risk of churn' are not churned)", st("green", m={"lifecycle_stage": "Churn risk"})["status"] == "green"
      and st("green", m={"lifecycle_stage": "At risk of churn"})["status"] == "green")
c2 = json.loads(json.dumps(cfg)); c2.setdefault("health", {})["churned_words"] = ["gone"]; c2["health"]["low_health_words"] = ["amber"]
check("churned and low-health words come from config (health.churned_words, health.low_health_words) when set", st("green", m={"lifecycle_stage": "Gone"}, c=c2)["status"] == "not_assessed"
      and st("green", m={"lifecycle_stage": "Churned"}, c=c2)["status"] == "green" and H.derived_flag({"health_score": "Amber"}, c2)["flags"])
check("stale usage: never Green; said 'stale, direction unknown'", (lambda s: s["status"] == "not_assessed" and "stale" in s["reasons"] and H.STALE_WORDS in " ".join(s["why"]))(
      st("green", m={"telemetry_stale": True, "telemetry_as_of": "2026-09-01", "telemetry_age_days": 74})))
d = H.derived_flag({"health_score": "29", "days_to_renewal": 18, "lifecycle_stage": "Active"}, cfg)
check("derived flag: low health and a near renewal are flagged from the file, labelled derived", d and d["label"] == "derived" and len(d["flags"]) == 2 and "derived" in d["text"], d)
check("derived flag: nothing in the file gives no flag", H.derived_flag({}, cfg) is None)
check("labels: Not assessed has its own word", H.labels(cfg)["not_assessed"] == "Not assessed" and "not_assessed" in H.ORDER)

# --- 2. a stale source never moves an account towards Green (the hold), in process
runs = {}
real_runs = H.history_runs
H.history_runs = lambda aid: runs.get(aid, [])
ok_src = {"usage": "ok", "tickets": "ok", "risk": "ok"}
def src(**kw): return {**ok_src, **kw}
runs["a"] = [{"date": "2026-11-07", "status": "yellow", "reasons": ["adoption"], "score": 0, "sources": ok_src}]
hold = H.stale_hold("a", "green", src(usage="absent"), "2026-11-14", cfg)
check("hold: yellow last time, usage missing today, green today -> held at yellow", hold and hold["status"] == "yellow" and hold["lost"] == ["usage"] and not hold["expired"], hold)
check("hold: the same move with every source ok is not held", H.stale_hold("a", "green", ok_src, "2026-11-14", cfg) is None)
check("hold: a move away from Green is never held", H.stale_hold("a", "red", src(usage="stale"), "2026-11-14", cfg) is None)
runs["b"] = [{"date": "2026-11-07", "status": "red", "reasons": ["risk"], "score": 60, "sources": ok_src}]
check("hold: red to yellow is towards Green too, so held", (H.stale_hold("b", "yellow", src(usage="stale"), "2026-11-14", cfg) or {}).get("status") == "red")
check("hold: red last time and risk not scored today -> held at red (never grey)", (H.stale_hold("b", "green", src(risk="absent"), "2026-11-14", cfg) or {}).get("lost") == ["risk"])
runs["r"] = [{"date": "2026-11-07", "status": "yellow", "reasons": ["risk"], "score": 25}]      # recorded before sources were kept
check("hold: a run recorded before sources were kept still holds when today's risk is not scored", (H.stale_hold("r", "green", src(risk="absent"), "2026-11-14", cfg) or {}).get("status") == "yellow")
runs["c"] = [{"date": "2026-11-07", "status": "yellow", "reasons": ["adoption"], "score": 0, "sources": src(usage="absent")}]
check("hold: a source that was never there is not 'lost' (the account can still move on what it has)", H.stale_hold("c", "green", src(usage="absent"), "2026-11-14", cfg) is None)
runs["a"].append({"date": "2026-11-10", "status": "yellow", "reasons": ["stale", "adoption"], "sources": src(usage="absent"), "stale_hold": {"since": "2026-11-07", "lost": ["usage"]}})
check("hold: still missing on a later run -> still held, since the last assessed day", (H.stale_hold("a", "green", src(usage="absent"), "2026-11-14", cfg) or {}).get("since") == "2026-11-07")
check("hold: released once the source is back", H.stale_hold("a", "green", ok_src, "2026-11-14", cfg) is None)
row = H.apply_hold(st("green"), hold, src(usage="absent"), cfg)
check("hold: the held row says stale, direction unknown and keeps today's partial reading", row["status"] == "yellow" and "stale" in row["reasons"] and H.STALE_WORDS in row["why"][0]
      and row["why"][1].startswith("today's reading without it:") and row["stale_hold"]["today_without_it"] == "green")
check("hold: never expires without health.stale_hold_max_days", not (H.stale_hold("a", "green", src(usage="absent"), "2027-11-14", cfg) or {}).get("expired", True) is True)
c3 = json.loads(json.dumps(cfg)); c3.setdefault("health", {})["stale_hold_max_days"] = 5
ex = H.stale_hold("a", "green", src(usage="absent"), "2026-11-14", c3)
row = H.apply_hold(st(None), ex, src(usage="absent"), c3) if ex else {}
check("hold: past health.stale_hold_max_days it drops to Not assessed and says 'held since <date>, expired'", ex and ex["expired"] and row.get("status") == "not_assessed"
      and "held at Yellow since 2026-11-07, expired" in row["why"][0], row.get("why"))
H.history_runs = real_runs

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
demo = (cfg or {}).get("profile") == "dummy"
for args in (["scripts/compute_metrics.py"], ["scripts/health_status.py"], ["scripts/rank_actions.py"], ["scripts/compute_risk.py", "score"], ["scripts/risk_register.py"]):
    rc, out = run(*args)
    check(f"nothing ingested: {' '.join(args)} stops with 'nothing ingested', non-zero", rc != 0 and "STOP: nothing ingested" in out and "status counts" not in out, out[-300:])
    if demo: check(f"nothing ingested (demo): {args[0]} points to bootstrap_state.py, not /start <your file>", "bootstrap_state.py" in out and "/start <your" not in out, out[-300:])
rc, out = run("scripts/today.py", "--no-write")
import re as _re   # the "Accounts that need you" section, found by its heading (its number moves as sections are added)
_m = _re.search(r"## \d+\. Accounts that need you\n(.*?)(?=\n## \d+\. |\Z)", out, _re.S)
sec2 = _m.group(1) if _m else out
check("nothing ingested: /today never says 'No account is Red'", rc == 0 and "No account is Red" not in out and "Nothing ingested yet" in sec2, sec2)

csv = tmp / "quick.csv"
csv.write_text("Customer,ARR,Renewal Date,Health Score,Stage,Segment,Licensed Seats,Active Seats\nAcme Robotics,120000,2026-12-02,29,Active,Scale,50,40\n"
               "Birch Dental,45000,2027-05-10,33,Active,Scale,50,40\nDelta Bakeries,30000,2027-08-20,82,Active,Scale,50,40\nEmber Clinics,60000,2027-03-15,74,Churned,Scale,50,40\n", encoding="utf-8")
rc, out = run("scripts/start.py", "quick.csv")
check("quick start: the Stage column is read as the lifecycle stage", rc == 0 and "Stage -> lifecycle_stage" in out, out[-400:])
DAY = run("scripts/run_date.py", "--date")[1].strip()
D = lambda n: (date.fromisoformat(DAY) - timedelta(days=n)).isoformat()      # test fixtures only: earlier run days
run("scripts/rank_actions.py")
rc, out = run("scripts/health_status.py", "--md")
def health():
    h = json.loads((tmp / f"state/health/{DAY}.json").read_text(encoding="utf-8")); return h, {v["account_name"]: v for v in h["accounts"].values()}
h, acc = health() if rc == 0 else ({"accounts": {}}, {})
check("quick start, before risk is scored: no account is Green; all Not assessed", rc == 0 and acc and all(v["status"] == "not_assessed" for v in acc.values()), out[-500:])
check("quick start: the lowest health score and the renewal in days are flagged, labelled derived", "look first" in acc.get("Acme Robotics", {}).get("derived_flag", {}).get("text", "")
      and acc["Acme Robotics"]["derived_flag"]["label"] == "derived" and not acc["Delta Bakeries"]["derived_flag"]["flags"])
check("quick start: the printed table says Not assessed and gives coverage with the three kinds of not-assessed reasons",
      "| Not assessed |" in out and "| Green |" not in out and "checks available with this data" in out and "not in your export" in out and "not enough history yet" in out and "feature not built" in out, out[-900:])
rc, out = run("scripts/build_board.py")
page = (tmp / "site/board.html").read_text(encoding="utf-8") if rc == 0 else ""
check("board: a grey Not assessed tile and badge, coverage beside Green", rc == 0 and 'class="tile na"' in page and 'badge na' in page and "--na-soft" in page and "Green · " in page and "checks available with this data" in page, out[-300:])
rc, out = run("scripts/today.py", "--no-write")
check("/today lists the Not assessed accounts, flagged first, and the coverage", rc == 0 and "Not assessed (4 account(s))" in out and out.index("Acme Robotics: Not assessed") < out.index("Delta Bakeries: Not assessed")
      and "Coverage:" in out and "No account is Red" not in out, out[:1500])
rc, out = run("scripts/status_feedback.py", "Delta Bakeries", "not_assessed")
check("Not assessed is never recorded as the CSM's call", rc != 0 and not (tmp / "state/status_feedback.jsonl").is_file(), out[-200:])

# the analysts' review, as a run writes it (tests/analyst_stub.py does the same for the configured day): the reviewed risk file, then the score
cand = tmp / f"signals/risk/{DAY}.candidates.jsonl"
rows = [json.loads(l) for l in cand.read_text(encoding="utf-8").splitlines() if l.strip()] if cand.is_file() else []
(tmp / f"signals/risk/{DAY}.jsonl").write_text("".join(json.dumps({**{k: v for k, v in c.items() if k not in ("tier", "decision")}, "status": "confirmed" if c["trigger_id"] != "X-NOTE" else "dismissed",
                                                         **({"judgement_reason": "test stand-in"} if c["trigger_id"] == "X-NOTE" else {})}) + "\n" for c in rows if c.get("tier") == "standard" or c["trigger_id"] == "X-NOTE"), encoding="utf-8")
run("scripts/presettle.py", "merge", "risk")
rc, out = run("scripts/compute_risk.py", "score")
check("quick start: risk scores in the copy", rc == 0, out[-300:])
ids = {v["name"]: k for k, v in ((lambda p: {p_.stem: json.loads(p_.read_text(encoding="utf-8")) for p_ in p.glob("*.json")})(tmp / "data/accounts")).items()}
# Birch Dental: a week earlier assessed Yellow with usage data present; today its usage data is 60 days old (stale, not absent)
ap = tmp / f"data/accounts/{ids['Birch Dental']}.json"; a = json.loads(ap.read_text(encoding="utf-8"))
a["telemetry"] = {"history": [{"date": D(60), "licensed": 50, "activated": 40, "active_30d": 40}]}
ap.write_text(json.dumps(a), encoding="utf-8")
rc, out = run("scripts/compute_metrics.py")
mb = json.loads((tmp / f"data/metrics/{ids['Birch Dental']}.json").read_text(encoding="utf-8"))
check("stale usage set up through the pipeline: compute_metrics marks Birch Dental's usage stale", rc == 0 and mb.get("telemetry_stale") is True, out[-300:])
hist = tmp / "state/health/history.json"; hd = json.loads(hist.read_text(encoding="utf-8"))
okb = {"usage": "ok", "tickets": "absent", "risk": "ok"}
hd[ids["Birch Dental"]]["runs"] = [{"date": D(7), "status": "yellow", "reasons": ["adoption"], "score": 0, "points": 0, "sources": okb}]
hd[ids["Acme Robotics"]]["runs"] = [{"date": D(7), "status": "red", "reasons": ["risk"], "score": 60, "points": 0, "sources": okb}]
# Delta Bakeries: Yellow, then a day Not assessed, then Green today: a move against the last assessed run
hd[ids["Delta Bakeries"]]["runs"] = [{"date": D(2), "status": "yellow", "reasons": ["risk"], "score": 25, "points": 0, "sources": okb},
                                     {"date": D(1), "status": "not_assessed", "reasons": ["not-assessed"], "score": None, "points": 0, "sources": {**okb, "risk": "absent"}}]
hist.write_text(json.dumps(hd), encoding="utf-8")
rc, out = run("scripts/health_status.py", "--all")
h, acc = health()
check("after scoring: the churned row is still not Green", acc["Ember Clinics"]["status"] == "not_assessed" and "churned" in acc["Ember Clinics"]["reasons"], acc["Ember Clinics"]["why"])
check("after scoring: an assessed account is Green with coverage beside it", acc["Delta Bakeries"]["status"] == "green" and "Green · " in out and (acc["Delta Bakeries"]["coverage"] or {}).get("total"), out[-600:])
check("stale usage (pipeline): Birch Dental is held at Yellow (stale, direction unknown), never grey or Green", acc["Birch Dental"]["status"] == "yellow" and acc["Birch Dental"]["stale_hold"]
      and acc["Birch Dental"]["stale_hold"]["lost"] == ["usage"] and "stale, direction unknown" in out, acc["Birch Dental"]["why"])
rc, out = run("scripts/build_board.py")
page = (tmp / "site/board.html").read_text(encoding="utf-8") if rc == 0 else ""
check("stale source: the board counts no move for the held account", rc == 0 and f'data-move="since" data-account="{ids["Birch Dental"]}"' not in page, out)
check("a move to Not assessed is not counted as a move", f'data-move="since" data-account="{ids["Ember Clinics"]}"' not in page)
check("Yellow, then Not assessed, then Green counts as a move (against the last assessed run)",
      f'data-move="since" data-account="{ids["Delta Bakeries"]}" data-from="yellow" data-to="green"' in page, page.count('data-move="since"'))

# risk not scored today: the last assessed Red is held, never grey
shutil.move(str(tmp / f"state/risk/{DAY}.json"), str(tmp / "risk-aside.json"))
rc, out = run("scripts/health_status.py", "--all")
h, acc = health()
check("risk not scored today (pipeline): Acme Robotics is held at Red (stale, direction unknown), not grey", acc["Acme Robotics"]["status"] == "red" and "risk" in acc["Acme Robotics"]["stale_hold"]["lost"]
      and H.STALE_WORDS in acc["Acme Robotics"]["why"][0], acc["Acme Robotics"]["why"])
cj = tmp / "config/company.json"; cc = json.loads(cj.read_text(encoding="utf-8")); cc.setdefault("health", {})["stale_hold_max_days"] = 3; cj.write_text(json.dumps(cc), encoding="utf-8")
rc, out = run("scripts/health_status.py", "--all")
h, acc = health()
check("health.stale_hold_max_days (pipeline): an older hold drops to Not assessed and says it expired", acc["Acme Robotics"]["status"] == "not_assessed" and "expired" in acc["Acme Robotics"]["why"][0]
      and acc["Birch Dental"]["status"] == "not_assessed", [acc["Acme Robotics"]["why"][:1], acc["Birch Dental"]["status"]])

shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

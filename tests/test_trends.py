#!/usr/bin/env python3
"""Trends and shadow trend candidates (docs/HISTORY.md section 5), on synthetic store files in a throwaway copy.
Run: python3 tests/test_trends.py   (the repository itself is not written)

The throwaway copy holds scripts/ and config/ plus synthetic account records; the store sits in its own temp directory and is
found through CSM_HISTORY_DIR. Weekly points run from 2026-08-21 to 2026-11-13; the run date is pinned to 2026-11-14.
"""
import json, os, shutil, subprocess, sys, tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

TMP = Path(tempfile.mkdtemp())
REPO, HIST = TMP / "repo", TMP / "hist"
for d in ("scripts", "config"): shutil.copytree(ROOT / d, REPO / d, ignore=shutil.ignore_patterns("__pycache__"))
(REPO / "data/accounts").mkdir(parents=True); (HIST / "accounts").mkdir(parents=True)
ENV = {**os.environ, "CSM_TODAY": "2026-11-14", "CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(HIST)}
def run(script, *args, env=None):
    r = subprocess.run([sys.executable, f"scripts/{script}", *args], cwd=REPO, capture_output=True, text=True, env={**ENV, **(env or {})})
    return r.returncode, r.stdout + r.stderr

END = date(2026, 11, 13)
WEEKS = [END - timedelta(days=7 * (12 - i)) for i in range(13)]
def iso(d): return d.isoformat()

def tel_rows(pcts, licensed=1300, dates=None, lic=None):
    """Store telemetry rows from activation percentages (licensed may vary per row through lic)."""
    out = []
    for i, (p, d) in enumerate(zip(pcts, dates or WEEKS)):
        L = lic[i] if lic else licensed
        e = round(p * L / 100)
        out.append({"date": iso(d), "licensed": L, "activated": e, "active_30d": round(e * 0.8), "origin": "source", "date_source": "export"})
    return out

def make(aid, tel=None, scores=None, tickets=None, notes=None, commercial=None, record=None, store=True, contract_start="2025-01-01"):
    """One synthetic account: its record under data/accounts and, optionally, its store file."""
    rec = {"account_id": aid, "name": f"Fictional {aid}", "segment": "scale", "segment_source": "export", "contract_start": contract_start,
           "telemetry": {"history": []}, "tickets": [], "timeline": [], "gainsight": None, "features": None, "opportunities": None, **(record or {})}
    (REPO / "data/accounts" / f"{aid}.json").write_text(json.dumps(rec), encoding="utf-8")
    if store:
        sf = {"account_id": aid, "series": {"telemetry": tel or [], "scores": scores or [], "features": [], "commercial": commercial or []},
              "events": {"tickets": tickets or [], "tasks": [], "notes": notes or []}, "excluded": {"ai_tagged": 0}}
        (HIST / "accounts" / f"{aid}.json").write_text(json.dumps(sf), encoding="utf-8")

def steps(a, b, n=13): return [round(a + (b - a) * i / (n - 1), 1) for i in range(n)]

# ---- the cases
make("DECLINE", tel_rows(steps(90, 78)))                                    # 1 point a week, about 4 in 30 days, 12 over the window
make("RECOVERY", tel_rows([75, 74, 72, 70, 70, 71, 73, 75, 76, 77, 78, 78, 78]))
make("PLATEAU", tel_rows([70, 70.5, 70, 69.8, 70.2, 70, 70.4, 70, 69.9, 70.3, 70, 70.2, 70]))
make("PLATEAU_NEW", tel_rows([70, 70.5, 70, 69.8, 70.2, 70, 70.4, 70, 69.9, 70.3, 70, 70.2, 70]), contract_start="2026-09-01")   # contract under 90 days old
make("DIVERGE", tel_rows(steps(90, 82)), scores=[{"date": iso(d), "health_score": 60 + i, "nps": 10, "origin": "snapshot"} for i, d in enumerate(WEEKS)])
tk = lambda i, d, st="Closed": {"id": f"T{i}", "created": d, "status": st, "closed": d if st == "Closed" else None, "first_seen": "2026-11-14"}
make("TICKETS", tel_rows(steps(85, 85.4)), tickets=[tk(1, "2026-08-17")] + [tk(2, "2026-09-20"), tk(3, "2026-09-25")] + [tk(4 + i, d, "Open") for i, d in enumerate(["2026-10-20", "2026-10-25", "2026-10-30", "2026-11-05"])])
make("TICKETS_SHORT", tel_rows(steps(85, 85.4)), tickets=[tk(1, "2026-08-20"), tk(2, "2026-09-20"), tk(3, "2026-10-20"), tk(4, "2026-10-21")])   # oldest bucket not fully inside the coverage
nt = lambda i, d, ty="Meeting": {"id": f"ACT-{i}", "type": ty, "date": d, "subject": "s", "quote": "q", "author_role": "CSM"}
make("TOUCHES", tel_rows(steps(85, 85.4)), notes=[nt(1, "2026-08-01"), nt(2, "2026-08-08", "Call"), nt(3, "2026-08-22"), nt(4, "2026-09-19", "Email"), nt(5, "2026-09-25", "Task"), nt(6, "2026-10-31", "Update")])
lic = [1300] * 6 + [1100] * 7
make("LIC_DOWN", tel_rows([88] * 13, lic=lic))
make("LIC_UP", tel_rows([88] * 13, lic=[1300] * 6 + [1500] * 7))
make("HEADROOM", tel_rows(steps(90, 93.6)))
DAYS30 = [END - timedelta(days=29 - i) for i in range(30)]
make("CLIMB_LOW", tel_rows(steps(64, 80, 30), dates=DAYS30))     # first reading already the low point, below the day-90 threshold, no fall
make("CLIMB_HEALTHY", tel_rows(steps(86, 96, 30), dates=DAYS30))  # growth from a healthy level, no fall
opp = lambda oid, stage, close, ty="Renewal": {"id": oid, "type": ty, "stage": stage, "amount": 1, "close_date": close}
snapd = [date(2026, 10, 9) + timedelta(days=7 * i) for i in range(6)]
closes = ["2026-12-01", "2026-12-01", "2026-12-31", "2026-12-31", "2027-01-31", "2027-01-31"]
make("DEAL_PUSH", tel_rows(steps(85, 85.4)), commercial=[{"date": iso(d), "arr": 1, "renewal_date": "2027-08-15", "origin": "snapshot", "opportunities": [
    opp("006A", "Proposal", closes[i]), opp("006C", "Weird" if i < 3 else "Discovery", "2026-12-15")]} for i, d in enumerate(snapd)])
make("DEAL_BACK", tel_rows(steps(85, 85.4)), commercial=[{"date": iso(d), "arr": 1, "renewal_date": "2027-08-15", "origin": "snapshot", "opportunities": [
    opp("006B", "Negotiation" if i < 3 else "Proposal", "2026-12-15")]} for i, d in enumerate(snapd)])
make("CONTROL", tel_rows([85, 85.5, 85, 84.8, 85.2, 85, 85.4, 85, 84.9, 85.3, 85, 85.2, 85]))
make("THREE", tel_rows([85, 84, 83], dates=WEEKS[-3:]))
make("HOLE", tel_rows(steps(85, 85.4)[:5] + steps(85, 85.4)[8:], dates=WEEKS[:5] + WEEKS[8:]))
# History off: the record itself carries the series
rec_hist = [{"date": iso(d), "licensed": 1300.0, "activated": float(round(p * 13)), "active_30d": float(round(p * 10.4))} for p, d in zip(steps(90, 78), WEEKS)]
make("OFFREC", record={"telemetry": {"history": rec_hist}, "gainsight": {"health_score": "72", "nps": "10"},
                       "tickets": [{"id": "1", "created": "2026-09-23", "closed": "2026-09-26", "status": "Closed"}],
                       "timeline": [{"type": "Update", "date": "2026-10-28", "subject": "x"}]}, store=False)
make("NOSTORE", record={"telemetry": {"history": rec_hist[-6:]}}, store=False)   # history on, but this account has no store file

# ---- compute and read back
rc, out = run("compute_trends.py"); check("compute_trends runs with history on", rc == 0 and "trends for" in out, out)
print("      " + out.strip().splitlines()[-1])
T = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (REPO / "data/trends").glob("*.json")}
check("one trends file per account", set(T) == {p.stem for p in (REPO / "data/accounts").glob("*.json")}, sorted(T))
rc, out = run("trend_triggers.py"); check("trend_triggers runs", rc == 0 and "shadow trend candidates" in out, out)
sig_file = REPO / "signals/trend/2026-11-14.candidates.jsonl"
S = [json.loads(l) for l in sig_file.read_text(encoding="utf-8").splitlines() if l.strip()]
ids = lambda aid: sorted(s["trigger_id"] for s in S if s["account_id"] == aid)
one = lambda aid, tid: next((s for s in S if s["account_id"] == aid and s["trigger_id"] == tid), None)

# 1. slow decline
d = T["DECLINE"]; e = d["series"]["activation_pct"]
check("decline: assessed, 13 points over 84 days, falling, change -12.0", e["status"] == "assessed" and e["points"] == 13 and e["span_days"] == 84 and e["direction"] == "falling" and e["change"] == -12.0, e)
check("decline: never 10 points in 30 days", e["largest_fall_30d"]["points"] > -10, e["largest_fall_30d"])
check("decline: direction worsening, both dates written out in the reason", d["direction"] == "worsening" and "21 August 2026" in d["direction_why"] and "13 November 2026" in d["direction_why"], d["direction_why"])
t1 = one("DECLINE", "T-01")
check("decline: T-01 fires, adoption, medium, says no single 30-day drop reached the alert", bool(t1) and t1["for"] == "adoption" and t1["severity"] == "medium" and "No single 30-day drop reached the 10-point alert" in t1["summary"], t1)
check("decline: not also T-02 or T-03", ids("DECLINE") == ["T-01"], ids("DECLINE"))
# series fields
need = {"status", "label", "unit", "points", "span_days", "first", "last", "change", "direction", "consecutive_falls", "consecutive_rises", "peak", "trough", "gaps", "origin", "spark", "window_days", "evidence"}
check("series carry every field of the spec", need <= set(e) and e["label"] == "derived" and e["consecutive_falls"] == 12 and e["consecutive_rises"] == 0 and e["origin"] == {"source": 13, "snapshot": 0} and e["window_days"] == 91, e)
check("spark: at most 13 values, first and last kept", len(e["spark"]) <= 13 and e["spark"][0] == 90.0 and e["spark"][-1] == 78.0, e["spark"])
check("evidence: first and last point with a raw quote", [x["date"] for x in e["evidence"]] == ["2026-08-21", "2026-11-13"] and e["evidence"][0]["quote"] == "activated 1170 of 1300 licensed" and e["evidence"][0]["record_id"] == "DECLINE", e["evidence"])
# 2. recovery
r = one("RECOVERY", "T-02")
check("recovery: T-02 fires, info, adoption; direction improving", bool(r) and r["severity"] == "info" and r["for"] == "adoption" and T["RECOVERY"]["direction"] == "improving", (ids("RECOVERY"), T["RECOVERY"]["direction"]))
check("recovery: T-02 keeps its 'recovered' wording", "recovered" in r["summary"] and "from its low of" in r["summary"], r["summary"])
cl = one("CLIMB_LOW", "T-02")
check("climb from below target: T-02 fires (info, adoption, shadow) with 'climbed' wording, not 'recovered'", bool(cl) and cl["severity"] == "info" and cl["for"] == "adoption" and cl["shadow"] is True
      and "climbed" in cl["summary"] and "recovered" not in cl["summary"] and "below the 80% expected by day 90" in cl["summary"], cl)
check("climb from below target: two dated evidence entries", bool(cl) and len(cl["evidence"]) == 2 and cl["evidence"][0]["date"] < cl["evidence"][1]["date"], cl and cl["evidence"])
check("healthy-level climb 86 to 96: no T-02", "T-02" not in ids("CLIMB_HEALTHY"), ids("CLIMB_HEALTHY"))
check("growth headroom: T-08 fires and T-02 does not", "T-08" in ids("HEADROOM") and "T-02" not in ids("HEADROOM"), ids("HEADROOM"))
check("recovery: T-01 does not fire", "T-01" not in ids("RECOVERY"), ids("RECOVERY"))
# 3. plateau
p = one("PLATEAU", "T-03")
check("plateau: T-03 fires, low, adoption, direction steady", bool(p) and p["severity"] == "low" and p["for"] == "adoption" and T["PLATEAU"]["direction"] == "steady", (ids("PLATEAU"), T["PLATEAU"]["direction"]))
check("plateau: no T-03 when the contract is under 90 days old", "T-03" not in ids("PLATEAU_NEW"), ids("PLATEAU_NEW"))
# 4. divergence
dv = one("DIVERGE", "T-04")
check("divergence: T-04 fires (risk, medium) with evidence from both series", bool(dv) and dv["for"] == "risk" and dv["severity"] == "medium" and {x["source"] for x in dv["evidence"]} == {"gainsight", "telemetry"}, dv)
# 5. tickets
tt = T["TICKETS"]["series"]["tickets_opened"]
check("tickets: three buckets 1, 2, 4 inside the coverage", tt["status"] == "assessed" and tt["spark"] == [1, 2, 4] and tt["coverage_starts"] == "2026-08-17", tt)
check("tickets: T-05 fires (risk, medium); direction worsening", bool(one("TICKETS", "T-05")) and one("TICKETS", "T-05")["severity"] == "medium" and T["TICKETS"]["direction"] == "worsening", (ids("TICKETS"), T["TICKETS"]["direction"]))
ts = T["TICKETS_SHORT"]["series"]["tickets_opened"]
check("tickets: a bucket reaching before the coverage is not counted", ts["status"].startswith("not assessed") and "2 points" in ts["status"] and "2026-08-20" in ts["status"] and "T-05" not in ids("TICKETS_SHORT"), ts)
# 6. touch gaps
tg = T["TOUCHES"]["series"]["touch_gap_days"]
check("touches: gaps 14, 28, 42 in the window; Task entries ignored", tg["status"] == "assessed" and tg["spark"] == [14, 28, 42], tg)
check("touches: T-06 fires (risk, low)", bool(one("TOUCHES", "T-06")) and one("TOUCHES", "T-06")["severity"] == "low" and one("TOUCHES", "T-06")["for"] == "risk", ids("TOUCHES"))
# 7. licence steps
dn, up = one("LIC_DOWN", "T-07"), one("LIC_UP", "T-07")
check("licence step down: T-07 for risk, medium, says 1300 to 1100", bool(dn) and dn["for"] == "risk" and dn["severity"] == "medium" and "1300" in dn["summary"] and "1100" in dn["summary"] and "fell by 200" in dn["summary"], dn)
check("licence step up: T-07 for expansion, low", bool(up) and up["for"] == "expansion" and up["severity"] == "low" and "rose by 200" in up["summary"], up)
check("licence: one candidate per step", ids("LIC_DOWN").count("T-07") == 1 and ids("LIC_UP").count("T-07") == 1, (ids("LIC_DOWN"), ids("LIC_UP")))
# 8. headroom
h = one("HEADROOM", "T-08")
check("headroom: T-08 fires (expansion, info), activation rising", bool(h) and h["for"] == "expansion" and h["severity"] == "info" and T["HEADROOM"]["series"]["activation_pct"]["direction"] == "rising", (ids("HEADROOM"), T["HEADROOM"]["series"]["activation_pct"]["direction"]))
# 9. deals
dl = T["DEAL_PUSH"]["series"]["deal"]
check("deal: close date moved later twice on 006A, the unknown stage ignored on 006C", dl["status"] == "assessed" and {o["id"]: o["pushes"] for o in dl["opportunities"]} == {"006A": 2, "006C": 0} and dl["stage_moves_backward_total"] == 0, dl)
check("deal: T-09 fires once, for the pushed opportunity only (risk, medium)", ids("DEAL_PUSH") == ["T-09"] and "006A" in one("DEAL_PUSH", "T-09")["summary"] and one("DEAL_PUSH", "T-09")["severity"] == "medium", ids("DEAL_PUSH"))
check("deal: a stage moved backward fires T-09", ids("DEAL_BACK") == ["T-09"] and "backward" in one("DEAL_BACK", "T-09")["summary"], ids("DEAL_BACK"))
# 10. control
c = T["CONTROL"]
check("control: nothing fires and the direction is steady", ids("CONTROL") == [] and c["direction"] == "steady", (ids("CONTROL"), c["direction"]))
# 11. three points only
th = T["THREE"]
check("three points: every series not assessed, none has a direction", all(s["status"].startswith("not assessed") and "direction" not in s for s in th["series"].values()), {k: v["status"] for k, v in th["series"].items()})
check("three points: the reason carries the numbers", "3 points over 14 days" in th["series"]["activation_pct"]["status"] and "at least 4 points spanning 28 days" in th["series"]["activation_pct"]["status"], th["series"]["activation_pct"]["status"])
check("three points: direction not assessed, no candidate", th["direction"] == "not assessed" and ids("THREE") == [], (th["direction"], ids("THREE")))
# 12. a hole
ho = T["HOLE"]["series"]["activation_pct"]
check("hole: the three-week hole is reported as a 28-day gap", ho["points"] == 10 and ho["gaps"] == [{"from": iso(WEEKS[4]), "to": iso(WEEKS[8]), "days": 28}], (ho["points"], ho["gaps"]))
check("hole: nothing is interpolated", len(ho["spark"]) == 10 and ho["span_days"] == 84, ho["spark"])
# 13. history off
rc, out = run("compute_trends.py", "--account", "OFFREC", env={"CSM_HISTORY": "0"})
o = json.loads((REPO / "data/trends/OFFREC.json").read_text(encoding="utf-8"))
check("history off: falls back to the account record and says so", rc == 0 and o["history"] == "off" and o["series"]["activation_pct"]["points"] == 13 and o["series"]["activation_pct"]["direction"] == "falling" and o["direction"] == "worsening", out)
check("history off: Gainsight scores and tickets are single points, not assessed", o["series"]["health_score"]["status"].startswith("not assessed: 1 point") and o["series"]["nps"]["status"].startswith("not assessed: 1 point") and o["series"]["tickets_opened"]["status"].startswith("not assessed"), o["series"]["health_score"])
check("history on, no store file for the account: record used, history off, noted", T["NOSTORE"]["history"] == "off" and "no store file" in T["NOSTORE"].get("history_note", "") and T["NOSTORE"]["series"]["activation_pct"]["points"] == 6, T["NOSTORE"]["history"])
check("--account writes that one file only", len(list((REPO / "data/trends").glob("*.json"))) == len(T), len(list((REPO / "data/trends").glob("*.json"))))
rc, out = run("compute_trends.py", env={"CSM_HISTORY": "0"})
check("history off for all: the store is not read (DECLINE has the record's empty history)", json.loads((REPO / "data/trends/DECLINE.json").read_text(encoding="utf-8"))["history"] == "off" and json.loads((REPO / "data/trends/DECLINE.json").read_text(encoding="utf-8"))["direction"] == "not assessed", out)
# the empty file when nothing fires
(REPO / "empty_trends").mkdir(); shutil.copy(REPO / "data/trends/CONTROL.json", REPO / "empty_trends/CONTROL.json")   # an account with nothing to report
rc, out = run("trend_triggers.py", "--trends", "empty_trends", "--out", "signals/trend/empty.jsonl")
check("nothing fires: an empty candidates file is written and counts say 0", rc == 0 and (REPO / "signals/trend/empty.jsonl").read_text(encoding="utf-8") == "" and out.startswith("0 shadow"), out)

# ---- every candidate: valid, two dated evidence entries, the shadow fields
rc, out = run("validate.py", "signals/trend/2026-11-14.candidates.jsonl")
check("every candidate file passes scripts/validate.py", rc == 0 and out.strip().endswith("valid"), out)
check("every candidate has two or more dated evidence entries", all(sum(1 for x in s["evidence"] if x.get("date")) >= 2 for s in S), [s["signal_id"] for s in S if len(s["evidence"]) < 2])
check("every candidate is shadow, agent trend-script, status candidate, confidence 1.0, with a 'for'",
      all(s["shadow"] is True and s["agent"] == "trend-script" and s["status"] == "candidate" and s["confidence"] == 1.0 and s["for"] in ("adoption", "risk", "expansion") for s in S))
check("signal ids are unique", len({s["signal_id"] for s in S}) == len(S))
check("every summary names a date or a number", all(any(ch.isdigit() for ch in s["summary"]) for s in S))
check("a candidate's id carries its own account only", all(s["account_id"] in s["signal_id"] for s in S))
# validate still refuses what it should
bad = dict(S[0], evidence=S[0]["evidence"][:1]); (REPO / "bad.jsonl").write_text(json.dumps(bad) + "\n" + json.dumps(dict(S[0], **{"for": "everyone"})) + "\n" + json.dumps(dict(S[0], shadow="yes")) + "\n", encoding="utf-8")
rc, out = run("validate.py", "bad.jsonl")
check("validate rejects a T- signal with one evidence entry, a bad 'for' and a non-boolean shadow", rc == 1 and "two dated evidence" in out and "'for' must be" in out and "'shadow' must be" in out, out)
(REPO / "bad.jsonl").write_text(json.dumps(dict(S[0], trigger_id="T-10")) + "\n" + json.dumps(dict(S[0], trigger_id="Z-01")) + "\n", encoding="utf-8")
rc, out = run("validate.py", "bad.jsonl"); check("validate still rejects unknown trigger ids (T-10, Z-01)", rc == 1 and out.count("unknown trigger_id") == 2, out)

# ---- the signals already in the repository still validate (read-only, against the repository's own account records)
existing = sorted(str(p) for p in (ROOT / "signals").glob("*/*.jsonl") if "/trend/" not in str(p))
if existing and (ROOT / "data/accounts").is_dir() and any((ROOT / "data/accounts").glob("*.json")):
    r = subprocess.run([sys.executable, "scripts/validate.py", *existing], cwd=ROOT, capture_output=True, text=True)
    check(f"the {len(existing)} existing signal files in signals/ still validate", r.returncode == 0, r.stdout[-400:])
else:
    check("existing signals: skipped, the repository has no data/accounts here (run python3 tests/test_adoption.py first)", True)

shutil.rmtree(TMP, ignore_errors=True)
print("\n" + ("all passed" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
sys.exit(1 if fails else 0)

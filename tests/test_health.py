#!/usr/bin/env python3
"""The four-state account status and the brief pack: rules only, no run needed."""
import json, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import health_status as H, brief_match, keyword_hits
from common import company
cfg = company(); fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))
def sig(tid, sev="medium", status="confirmed", **kw): return {"signal_id": f"x-{tid}", "account_id": "a", "trigger_id": tid, "severity": sev, "status": status, **kw}
def st(band, exp=(), m=None, adoption=(), pending=None, gated=None):
    r = {"a": {"band": band, "score": 0, "pending_band": pending}} if band else None
    return H.status_for("a", r, m or {}, list(adoption), list(exp), gated, cfg)

check("red: band orange or red, whatever else is true", st("orange", [sig("E-01")])["status"] == "red" and st("red")["status"] == "red")
check("yellow: band yellow outranks expansion evidence, which is parked", (lambda s: s["status"] == "yellow" and s["parked_expansion"]["triggers"] == ["E-03"])(st("yellow", [sig("E-03")])))
check("yellow: green band with an open P1, a pending higher band or a high adoption signal",
      st("green", m={"p1_open": 1})["status"] == "yellow" and st("green", pending="yellow")["status"] == "yellow"
      and st("green", adoption=[{"account_id": "a", "trigger_id": "A-01", "severity": "high", "status": "confirmed"}])["status"] == "yellow")
check("reason codes say why: risk, support, adoption, expansion", st("yellow")["reasons"] == ["risk"] and st("green", m={"p1_open": 1})["reasons"] == ["support"] and st("green", [sig("E-02")])["reasons"] == ["expansion"])
check("green + expansion: one confirmed medium signal from customer evidence reaches the threshold", st("green", [sig("E-02")])["status"] == "green_expansion")
check("green: a downgraded or info signal alone does not reach it", st("green", [sig("E-02", status="downgraded")])["status"] == "green" and st("green", [sig("E-02", sev="info")])["status"] == "green")
check("green: a dismissed signal counts for nothing", st("green", [sig("E-01", status="dismissed")])["status"] == "green")
check("green: a growth remark alone (20) is below the threshold; with a plan-consolidation signal (10) it reaches it",
      st("green", [sig("E-05")])["status"] == "green" and st("green", [sig("E-05"), sig("E-07")])["status"] == "green_expansion")
check("green: brief-only or commercial-only signals never make an opportunity (no customer evidence)",
      st("green", [sig("E-06"), sig("E-07"), sig("E-06", n=1)])["status"] == "green")
check("a brief opener adds its bonus only beside customer evidence", st("green", [sig("E-05"), sig("E-07", sev="low", brief_openers=[{"id": "b"}])])["expansion_points"] == 30.0
      and st("green", [sig("E-07", brief_openers=[{"id": "b"}])])["expansion_points"] == 10.0)
check("no risk band computed: never shown as an opportunity silently", "risk band not computed" in " ".join(st(None, [sig("E-01")])["why"]))

# --- learning from the CSM's calls: the profile overlay, the replay rule, the proposal
import common, tune_status
c2 = json.loads(json.dumps(cfg))
ign = common.apply_profile(c2, {"settings": {"health": {"labels": {"yellow": "Watch"}, "expansion": {"min_points": 20}}, "writes": {"mode": "live"}, "risk": {"bands": [{"band": "green", "min": 0}], "triggers": {}}}})
check("profile: status words and lines are overridden; anything else is ignored and reported", H.labels(c2)["yellow"] == "Watch" and H.labels(c2)["red"] == "Red" and c2["health"]["expansion"]["min_points"] == 20
      and c2["writes"]["mode"] == cfg["writes"]["mode"] and "writes" in ign and "risk.triggers" in ign and c2["risk"]["triggers"] == cfg["risk"]["triggers"], str(ign))
F = lambda score=0, pts=0, cust=True, p1=False, ad=False: {"risk_score": score, "pending": False, "p1_open": p1, "high_adoption": ad, "expansion_points": pts, "customer_evidence": cust}
check("replay: the same rule as the status script", [H.decide(F(55), 20, 50, 30), H.decide(F(22), 20, 50, 30), H.decide(F(0, 30), 20, 50, 30), H.decide(F(0, 30, cust=False), 20, 50, 30), H.decide(F(0, 0, ad=True), 20, 50, 30),
      H.decide(F(0, 0, ad=True), 20, 50, 30, count_adoption=False)] == ["red", "yellow", "green_expansion", "green", "yellow", "green"])
cur = tune_status.current(cfg)
call = lambda n, f, says: {"account_id": f"a{n}", "account_name": f"A{n}", "csm_status": says, "features": f}
calls = [call(i, F(0, 0, ad=True), "green") for i in range(6)] + [call(10 + i, F(22), "yellow") for i in range(4)] + [call(20, F(0, 20), "green_expansion"), call(21, F(0, 20), "green_expansion"), call(22, F(5), "red")]
best, hit, base = tune_status.propose(calls, cur)
check("tuning: proposes the lines that agree with the most calls, changing nothing it need not", best["count_adoption"] is False and best["exp_min"] == 20 and best["yellow_min"] == cur["yellow_min"] and best["red_min"] == cur["red_min"]
      and len(base) == 4 and len(hit) == 12, f"{best} {len(base)} {len(hit)}")
check("tuning: a call no line can explain is left unexplained, not fitted", calls[-1] not in hit)
check("tuning: when today's lines already agree, the proposal is today's lines", tune_status.propose([call(i, F(22), "yellow") for i in range(12)], cur)[0] == cur)
st2 = tune_status.settings_from(best, cfg); c3 = json.loads(json.dumps(cfg)); common.apply_profile(c3, {"settings": st2})
check("tuning: an applied proposal is a valid profile and changes only status lines", tune_status.current(c3) == best and c3["risk"]["triggers"] == cfg["risk"]["triggers"])
for cmd in (["--apply"], ["--rename", "yellow", "Watch"]):
    r = subprocess.run([sys.executable, str(ROOT / "scripts/tune_status.py")] + cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    check(f"tuning: {cmd[0]} is refused or does nothing outside a person's terminal", not (ROOT / "config/status_profile.json").is_file() or "REFUSED" in r.stderr + r.stdout)

# --- the vendor whose name is an ordinary word
pats = keyword_hits.patterns(cfg)
def comp_hits(text): return sorted({m.group(1) for p in pats["competitor"] for m in p.finditer(text)}) if isinstance(pats["competitor"], tuple) else []
check("'Zorvik' the vendor is found; 'zorvik the crew' is not", comp_hits("We are evaluating Zorvik for one system") == ["Zorvik"] and comp_hits("we zorvik the whole crew at the depot") == [])

# --- brief openers and the decision list, on the stored brief snapshot
from common import normalise_brief
week = normalise_brief(json.loads((ROOT / "data/brief_pack/week-of-2026-11-09.week.json").read_text(encoding="utf-8")))
acc = lambda tools, owned: {"account_id": "a", "name": "A", "segment": "scale", "competitors_present": tools, "products_owned": [{"product": p} for p in owned]}
ops = brief_match.openers(acc(["Keypost ID"], ["Tallyroot Dispatch"]), "Tallyroot Access", cfg, week)
check("opener: a Keypost ID account with an Access signal gets the Keypost ID items that name Access", len(ops) == 1 and all("Tallyroot Access" in o["modules"] for o in ops))
check("opener: none for a vendor the account does not list", brief_match.openers(acc(["Crewvane"], ["Tallyroot Dispatch"]), "Tallyroot Access", cfg, week) == [])
notests = {**week, "cards": [dict(c, tests=[]) if c.get("vendor") == "Wrenchly" else c for c in week["cards"]]}
check("about: a card with no tests still reaches an account that lists its vendor", any(not c.get("tests") and c["kind"] == "card" for c in brief_match.about(acc(["Wrenchly"], ["Tallyroot Dispatch"]), cfg, notests)))
dl = brief_match.decision_list(cfg, week, {"a": acc(["Wardloop"], ["Tallyroot Dispatch", "Tallyroot Assure"]), "b": acc(["Wardloop"], ["Tallyroot Dispatch"])})
check("decision list: only accounts that own what the vendor competes with", [x["account_id"] for x in dl] == ["a"] and dl[0]["owns"] == ["Tallyroot Assure"])

# --- the pack generator
with tempfile.TemporaryDirectory() as t:
    r = subprocess.run([sys.executable, str(ROOT / "scripts/generate_brief_pack.py"), t + "/inbox"], capture_output=True, text=True)
    check("brief pack: builds a full inbox copy elsewhere", r.returncode == 0 and (Path(t) / "inbox/brief/week.json").is_file(), r.stderr[-200:])
    n = sum(1 for _ in open(Path(t) / "inbox/salesforce/accounts.csv", encoding="utf-8")) - 1
    check("brief pack: 36 base accounts plus 24 pack accounts", n == 60, str(n))
r = subprocess.run([sys.executable, str(ROOT / "scripts/generate_brief_pack.py"), "data/inbox"], capture_output=True, text=True)
check("brief pack: refuses to write into data/inbox", r.returncode != 0 and "refusing" in (r.stderr + r.stdout))
key = json.loads((ROOT / "data/dummy/BRIEF_PACK.json").read_text(encoding="utf-8"))["accounts"]
check("brief pack: the answer key covers all four states, with at least eight expansion accounts",
      {a["built_to_show"] for a in key} >= {"red", "yellow", "green", "green_expansion"} and sum(a["built_to_show"] == "green_expansion" for a in key) >= 8)
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

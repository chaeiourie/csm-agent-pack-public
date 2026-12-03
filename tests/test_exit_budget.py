#!/usr/bin/env python3
"""WI-11: exit, budget and competitor language scored the way a CSM would.

An explicit exit request floors the band at Orange by script; an open budget or exit signal gates expansion whatever the band; customer-facing adoption
plays are held while an exit signal is open; an adoption drop near the renewal reaches the AE first; exit and budget phrasing is in the keyword lists;
the transcript-reader may propose a severity; the account-review plan is built from today's scores; the lite profile says what it stops catching.
Run: python3 tests/test_exit_budget.py     (needs data/accounts and data/metrics; run_tests.sh builds them first)
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import compute_risk as CR, health_status as H, rank_actions as RA, keyword_hits, expansion_triggers as ET
from common import company, accounts, load_json
cfg = company(); rk = cfg["risk"]; NOW = __import__("datetime").date(2026, 11, 14)

def sig(tid, status="confirmed", quote="", sev="high", cls="evaluating", **kw):
    return {"signal_id": f"risk-{tid}-X1-{status}", "account_id": "X1", "account_name": "X", "segment": "scale", "agent": "risk-sentinel", "trigger_id": tid, "severity": sev,
            "status": status, "summary": quote, "evidence": [{"source": "tickets", "record_id": "1", "date": "2026-11-09", "quote": quote}], "confidence": 1.0,
            "context_class": cls, "speakers": ["customer"], **kw}

# --- the floor, in the scoring script -------------------------------------------------------------------------------------------------------------------
EXIT = "Please send our current contract including the termination notice period, and explain how we export our job data if we leave."
check("an explicit exit request (notice period, data export) is found as the floor signal", CR.exit_floor_signal([sig("R-10", quote=EXIT)], rk) is not None)
check("the points alone leave it Yellow (the old result)", CR.band_of(CR.score_account([sig("R-10", quote=EXIT)], rk, NOW, None)[0], rk) == "yellow")
check("a downgrade does not lift the floor", CR.exit_floor_signal([sig("R-10", status="downgraded", quote=EXIT, sev="medium", cls="unclear")], rk) is not None)
check("a dismissal does", CR.exit_floor_signal([sig("R-10", status="dismissed", quote=EXIT, cls="negated")], rk) is None)
check("exit wording said only by our own staff is no floor", CR.exit_floor_signal([sig("R-10", quote=EXIT, speakers=["us"])], rk) is None)
check("vague exit-sounding wording without a notice period, export or contract copy is no floor", CR.exit_floor_signal([sig("R-10", quote="We are a bit unhappy with the mobile app lately.")], rk) is None)
check("benign: a copy of the contract for renewal paperwork is no floor", CR.exit_floor_signal([sig("R-10", quote="Please send a copy of the contract for renewal paperwork.")], rk) is None)
check("benign: cancel the training session and export the reports is no floor", CR.exit_floor_signal([sig("R-10", quote="Please cancel our Tuesday training session and export our reports.")], rk) is None)
check("a contract copy beside a word of leaving is a floor", CR.exit_floor_signal([sig("R-10", quote="Please send a copy of our contract, we are thinking of leaving.")], rk) is not None)
note = sig("R-10", quote=EXIT); note["evidence"][0]["source"] = "csm_note"
check("an exit phrase that rests only on a note of ours is no floor", CR.exit_floor_signal([note], rk) is None)
check("a downgraded or reader-proposed R-10 keeps the floor but the contribution says awaiting confirmation",
      "awaiting confirmation" in (ROOT / "scripts/compute_risk.py").read_text(encoding="utf-8").split("explicit exit request (R-10")[1][:600])
check("a budget statement is not an exit floor", CR.exit_floor_signal([sig("R-03", quote="cash is tight and we may cut our user count by half")], rk) is None)

def scored_copy(mutate=None):
    """Score the stored demo signals in a throwaway copy (never the real state) and return state/risk/<day>.json accounts."""
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t) / "repo"
        for d in ("scripts", "config", "data/accounts", "data/metrics", "signals"):
            shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
        if mutate: mutate(tmp)
        r = subprocess.run([sys.executable, "scripts/compute_risk.py", "score"], cwd=tmp, capture_output=True, text=True)
        if r.returncode: return None, r.stdout + r.stderr
        f = sorted((tmp / "state/risk").glob("2*.json"))[-1]
        return json.loads(f.read_text(encoding="utf-8"))["accounts"], ""
res, err = scored_copy()
sand = next((v for v in (res or {}).values() if v["account_name"].startswith("Sandalwood")), None)
check("demo: Sandalwood (asks for the termination notice period and a data export) comes out at least Orange", bool(sand) and sand["band"] in ("orange", "red"), err or str(sand and sand["band"]))
check("demo: the floor is shown in its contributions, not hidden", bool(sand) and any(p.get("floor") for p in sand["contributions"]) and sand["score"] >= 50)
check("demo: it needs no second run", bool(sand) and sand["pending_band"] is None and sand["band_changed"])
def no_terms(tmp):
    c = json.loads((tmp / "config/company.json").read_text(encoding="utf-8")); c["risk"]["exit_floor"] = {"band": "orange", "terms": ["zzzz-never"], "with_context": ["zzzz-never"]}
    (tmp / "config/company.json").write_text(json.dumps(c), encoding="utf-8")
res0, _ = scored_copy(no_terms)
sand0 = next((v for v in (res0 or {}).values() if v["account_name"].startswith("Sandalwood")), None)
check("control: with no floor terms the same signals leave Sandalwood Yellow (the test can fail)", bool(sand0) and sand0["band"] == "yellow", str(sand0 and sand0["band"]))

# --- expansion gate and status --------------------------------------------------------------------------------------------------------------------
expo = [{"signal_id": "e1", "trigger_id": "E-01", "severity": "high", "status": "confirmed", "account_id": "X1", "summary": "over licence", "recommended_play": "licence-true-up"}]
risk = {"X1": {"band": "green", "score": 14.8, "contributions": [{"triggers": ["R-03"], "points": 14.8, "signals": ["risk-R-03-X1-confirmed"]}], "pending_band": None}}
m = {"days_to_renewal": 200}
r03 = [sig("R-03", quote="cash is tight and we may cut our user count by half", sev="low")]
free = H.status_for("X1", risk, m, [], expo, None, cfg, [])
held = H.status_for("X1", risk, m, [], expo, None, cfg, r03)
check("control: green with expansion evidence and no open budget signal is Green + expansion", free["status"] == "green_expansion", free["status"])
check("an open R-03 on a Green account keeps it from Green + expansion", held["status"] == "green" and held["parked_expansion"] and "budget" in held["parked_expansion"]["note"], str(held["status"]))
check("an open R-10 does the same", H.status_for("X1", risk, m, [], expo, None, cfg, [sig("R-10", quote=EXIT)])["status"] == "green")
check("a dismissed R-03 does not", H.status_for("X1", risk, m, [], expo, None, cfg, [sig("R-03", status="dismissed", cls="negated", quote="no")])["status"] == "green_expansion")
check("health decide() honours the same flag (so /why agrees)", H.decide({**held["features"]}, 20, 50, 30) == "green" and H.decide({**free["features"]}, 20, 50, 30) == "green_expansion")
why = ET.gate_reasons("X1", m, risk, [], cfg["expansion"], None, None, r03)
check("the expansion candidates step gates an account with an open R-03 whatever its band", any("R-03" in w for w in why), str(why))
check("and does not gate without it", ET.gate_reasons("X1", m, risk, [], cfg["expansion"], None, None, []) == [])

# --- ranking: expansion held, defence queued, adoption held or routed ----------------------------------------------------------------------------
accs = accounts(); met = {aid: load_json(f"data/metrics/{aid}.json", {}) for aid in accs}
def pick(pred):
    return next((aid for aid, a in accs.items() if pred(aid, a, met[aid])), None)
near = pick(lambda i, a, m: isinstance(m.get("days_to_renewal"), (int, float)) and 10 <= m["days_to_renewal"] <= 80 and m.get("is_final_term_year") is not False)
far = pick(lambda i, a, m: isinstance(m.get("days_to_renewal"), (int, float)) and m["days_to_renewal"] > 150 and m.get("is_final_term_year") is not False and i != near)
def row(aid, agent, tid, status="confirmed", sev="medium", play=None, summary="s", **kw):
    a = accs[aid]
    return {"signal_id": f"{agent}-{tid}-{aid}", "account_id": aid, "account_name": a["name"], "segment": a["segment"], "agent": agent, "trigger_id": tid, "severity": sev, "status": status,
            "summary": summary, "evidence": [{"source": "tickets", "record_id": "1", "date": "2026-11-09", "quote": "q"}], "confidence": 1.0, "recommended_play": play, **kw}
def build(rows, released=None, risk=None):
    return RA.build(rows, accs, cfg, NOW, risk if risk is not None else {}, {}, None, released=released if released is not None else {})
by = lambda acts, aid, tid: next((a for a in acts if a["account_id"] == aid and a["trigger_id"] == tid), None)
check("the scenario accounts exist in the demo data", bool(near and far))
acts = build([row(far, "expansion-scout", "E-01", "confirmed", "high", "licence-true-up"), row(far, "risk-sentinel", "R-03", "confirmed", "low", "budget-defence", context_class="evaluating")])
e, d = by(acts, far, "E-01"), by(acts, far, "R-03")
check("cash is tight / halve the seats on a Green account: the upsell is held, never the #1 action", e and e["state"] == "held" and "risk" in e["state_reason"], str(e and e["state"]))
check("its defence play is queued and leads the account", d and d["state"] == "open" and d["play"] == "budget-defence" and acts.index(d) < acts.index(e))
acts = build([row(far, "expansion-scout", "E-01", "confirmed", "high", "licence-true-up")])
check("control: with no open budget signal the same upsell is open", by(acts, far, "E-01")["state"] == "open", str(by(acts, far, "E-01")["state"]))
adopt = lambda aid, tid="A-11", play="feature-adoption": row(aid, "adoption-monitor", tid, "confirmed", "medium", play)
acts = build([adopt(far), row(far, "risk-sentinel", "R-10", "confirmed", "high", "exit-risk-response", context_class="evaluating")])
a11 = by(acts, far, "A-11")
check("a customer-facing adoption nudge is held while an R-10 is open", a11["state"] == "held" and "releases" in a11["state_reason"], str(a11["state"]))
acts = build([adopt(far), row(far, "risk-sentinel", "R-10", "confirmed", "high", "exit-risk-response", context_class="evaluating")], released={far: "2026-11-14"})
check("unless the CSM releases it", by(acts, far, "A-11")["state"] != "held")
acts = build([adopt(far), row(far, "risk-sentinel", "R-01", "confirmed", "high", "competitive-defence", context_class="evaluating")])
check("a high R-01 holds it too", by(acts, far, "A-11")["state"] == "held")
acts = build([adopt(far), row(far, "risk-sentinel", "R-01", "confirmed", "medium", "competitive-defence", context_class="evaluating")])
check("a medium R-01 does not", by(acts, far, "A-11")["state"] != "held")
acts = build([adopt(near, "A-04", "usage-drop-check")])
x = by(acts, near, "A-04")
check("an adoption drop inside 90 days of the renewal goes to the AE first (internal note, customer email not drafted)", x["play"] == "adoption-ae-note" and x["message_type"] == "internal" and x.get("script_play") == "usage-drop-check", str(x["play"]))
acts = build([adopt(far, "A-04", "usage-drop-check")])
check("control: a drop far from the renewal keeps its own play", by(acts, far, "A-04")["play"] == "usage-drop-check")

# --- the words -----------------------------------------------------------------------------------------------------------------------------------
pats = keyword_hits.patterns(cfg)
def groups(text):
    out = set()
    for g, p in pats.items():
        if any(x.search(text) for x in (p if isinstance(p, tuple) else (p,))): out.add(g)
    return out
check("'evaluating whether to export everything and move' is an exit hit", "exit" in groups("We are evaluating whether to export everything and move to another tool."))
check("'budget cut by 40%' is a budget hit", "budget" in groups("Our budget cut by 40% this quarter, so we need to look at the plan."))
check("'cash is tight and we may cut our seat count by half' is a budget hit", "budget" in groups("Cash is tight and we may cut our seat count by half."))
check("ordinary talk is not", not groups("Please reset the password for our new dispatcher."))
acct = {"account_id": "T1", "name": "T", "segment": "scale", "calls": [], "csm_notes": "", "contacts": [], "competitors_present": [],
        "timeline": [], "crm_notes": []}
hs = keyword_hits.hits_for(acct, cfg, {"T1": [{"id": "9", "created": "2026-11-09", "subject": "Budget cut", "description": "Our budget cut by 40% and a rival is cheaper: we are evaluating Wrenchly instead."}]})
check("ticket text raises R-03 and R-01 hits with context (not only transcripts)", {"R-03", "R-01"} <= {h["trigger_hint"] for h in hs} and all(h["source"] == "tickets" for h in hs), str([(h["trigger_hint"], h["source"]) for h in hs]))

# --- earlier signals inside their decay window still gate and hold
three_days = sig("R-10", quote=EXIT, dedupe_key="win-3d"); three_days["evidence"][0]["date"] = "2026-11-11"
old = sig("R-10", quote=EXIT, dedupe_key="win-old"); old["evidence"][0]["date"] = "2026-06-01"
check("an R-10 from 3 days ago (not in today's rows) still parks expansion", H.status_for("X1", risk, m, [], expo, None, cfg, [], gate_rows=[three_days])["status"] == "green")
check("control: with no earlier row it does not", H.status_for("X1", risk, m, [], expo, None, cfg, [], gate_rows=[])["status"] == "green_expansion")
check("the expansion candidates step gates on it too", any("R-10" in w for w in ET.gate_reasons("X1", m, risk, [], cfg["expansion"], None, None, [three_days])))
acts = RA.build([adopt(far)], accs, cfg, NOW, {}, {}, None, released={}, gate_signals=[{**three_days, "account_id": far, "agent": "risk-sentinel"}])
check("an adoption email is held by an R-10 from 3 days ago", by(acts, far, "A-11")["state"] == "held", str(by(acts, far, "A-11")["state"]))
acts = RA.build([adopt(far)], accs, cfg, NOW, {}, {}, None, released={}, gate_signals=[])
check("control: with no earlier R-10 the same adoption email is not held", by(acts, far, "A-11")["state"] != "held")
tmp_sig = Path(tempfile.mkdtemp()); (tmp_sig / "signals/risk").mkdir(parents=True)
(tmp_sig / "signals/risk/2026-11-11.jsonl").write_text(json.dumps(three_days) + "\n" + json.dumps(old) + "\n", encoding="utf-8")
(tmp_sig / "signals/risk/2026-11-14.jsonl").write_text("", encoding="utf-8")
_root = H.ROOT; H.ROOT = tmp_sig
try: win = H.risk_rows_window("2026-11-14", rk)
finally: H.ROOT = _root
check("the window helper keeps the recent R-10 and drops one past its decay", [s["dedupe_key"] for s in win if str(s.get("dedupe_key")).startswith("win-")] == ["win-3d"], str([s.get("dedupe_key") for s in win][:5]))
shutil.rmtree(tmp_sig, ignore_errors=True)

# --- transcript-reader proposes a severity ------------------------------------------------------------------------------------------------------
import llm_read
try: llm_read.cmd_record(["--account", "x", "--record", "1", "--trigger", "R-03", "--quote", "q", "--why", "w", "--severity", "urgent"]); bad = False
except SystemExit as ex: bad = "--severity must be" in str(ex)
check("llm_read record takes --severity low, medium or high and refuses anything else", bad)
_src = (ROOT / "scripts/llm_read.py").read_text(encoding="utf-8")
check("llm_read keeps the script's severity and stores the proposal beside it (never sev = proposed)", "sev = proposed or sev" not in _src and '"proposed_severity": proposed' in _src)
check("the reader's proposal is recorded as a proposal at half weight (source says status downgraded + proposed_severity)", 'status": "downgraded"' in (ROOT / "scripts/llm_read.py").read_text(encoding="utf-8") and "proposed_severity" in (ROOT / "scripts/llm_read.py").read_text(encoding="utf-8"))

# --- the account review plan, after scoring ------------------------------------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as t:
    tmp = Path(t) / "repo"
    for d in ("scripts", "config", "data/accounts", "data/metrics", "signals", "playbooks", "schemas"):
        shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    subprocess.run([sys.executable, "scripts/compute_risk.py", "score"], cwd=tmp, capture_output=True, text=True)
    (tmp / "state/health").mkdir(parents=True, exist_ok=True)
    day = sorted((tmp / "state/risk").glob("2*.json"))[-1].stem
    (tmp / f"state/health/{day}.json").write_text(json.dumps({"date": day, "counts": {}, "notes": [], "accounts": {aid: {"account_name": a["name"], "segment": a["segment"], "status": "green"} for aid, a in accs.items()}}), encoding="utf-8")
    r = subprocess.run([sys.executable, "scripts/account_review.py", "plan"], cwd=tmp, capture_output=True, text=True)
    plan = json.loads((tmp / f"state/account_review/{day}/plan.json").read_text(encoding="utf-8")) if (tmp / f"state/account_review/{day}/plan.json").is_file() else {"accounts": []}
    sid = next((aid for aid, v in (res or {}).items() if v["account_name"].startswith("Sandalwood")), None)
    check("the review plan is built from today's scores: a scale account that just turned Red is planned even when a stale health file says green", sid in plan["accounts"], r.stdout + r.stderr)
    shutil.rmtree(tmp / "state/risk")
    r = subprocess.run([sys.executable, "scripts/account_review.py", "plan"], cwd=tmp, capture_output=True, text=True)
    check("and with no risk scores the plan stops and says to score first", r.returncode != 0 and "Score the risk review first" in (r.stdout + r.stderr))

# --- the lite profile says what it stops catching -----------------------------------------------------------------------------------------------
r = subprocess.run([sys.executable, "scripts/scan_plan.py", "--profile", "lite"], cwd=ROOT, capture_output=True, text=True)
check("the lite scan plan says plainly what lite stops catching", "stops catching" in " ".join(r.stdout.split()) and "no keyword list holds" in " ".join(r.stdout.split()), r.stdout[-300:])

# --- the prompts and CLAUDE.md carry the rule ---------------------------------------------------------------------------------------------------
read = lambda p: (ROOT / p).read_text(encoding="utf-8")
claude = read("CLAUDE.md")
check("CLAUDE.md Always 6 is scoped: ambiguous wording only, never explicit exit/notice/export/budget, never X-INJECTION doubt, a generic example (no demo customer)",
      "genuinely ambiguous" in claude and "Never for an explicit" in claude and "X-INJECTION" in claude.split("6. When")[1].split("7.")[0] and "Sandalwood" not in claude and "notice-period" in claude.split("6. When")[1].split("7.")[0])
for p in (".claude/agents/risk-sentinel.md", ".claude/agents/account-reviewer.md", ".claude/agents/transcript-reader.md", ".claude/skills/risk-triggers/SKILL.md"):
    t = read(p); check(f"{p} mirrors the rule", "notice-period" in t and "X-INJECTION" in t, p)

print("\n" + ("all passed" if not fails else f"{len(fails)} failed"))
sys.exit(1 if fails else 0)

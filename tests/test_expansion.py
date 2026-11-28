#!/usr/bin/env python3
"""The expansion script layer against the answer key: labels, clusters, ROI, the gate, the triggers.
Run: python3 tests/test_expansion.py     (needs data/accounts and data/metrics; run_tests.sh builds them first)

Runs on keyword labels in a scratch date folder so a stored agent run is never overwritten.
"""
import json, shutil, subprocess, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import cluster_tickets, roi, expansion_triggers, keyword_hits
from common import company, caps, accounts, load_json, final_signals, brief
cfg = company(); now = date.fromisoformat(cfg["today_override"]); ex = cfg["expansion"]
key = {s["scenario"]: s for s in json.loads((ROOT / "data/dummy/SCENARIOS.json").read_text(encoding="utf-8"))["scenarios"]}
aid = lambda s: key[s]["account_id"]

# keyword labels only, held in memory: point the labels path at a file that does not exist
real_path = cluster_tickets.labels_path
cluster_tickets.labels_path = lambda n: Path(tempfile.gettempdir()) / "no-such-labels.json"
cl = cluster_tickets.clusters(now, cfg)
answers = json.loads((ROOT / "data/dummy/ticket_labels_answer_key.json").read_text(encoding="utf-8"))
guesses = {c["id"]: cluster_tickets.guess(c.get("subject")) for c in cluster_tickets.recent_cases(now)}
agree = sum(1 for i, g in guesses.items() if answers[i] == g) / len(guesses)
check("keyword guesses agree with the label answer key on at least 85% of tickets (the agent then reads every one)", agree >= 0.85, f"{agree:.2f}")
check("every guess is a category from config", set(guesses.values()) <= set(cfg["ticket_categories"]))
c15, c17 = cl[aid("S15")]["customer_bookings"], cl[aid("S17")]["customer_bookings"]
check("S15: eight password tickets spread over weeks, not one incident", c15["count"] == 8 and not c15["one_incident"] and c15["span_days"] > 30, json.dumps({k: c15[k] for k in ("count", "span_days", "one_incident")}))
check("S17: seven password tickets inside one week are marked as one incident", c17["count"] == 7 and c17["one_incident"])

r = roi.case(aid("S15"), "access-pitch", cfg, cl)
check("ROI: S15 is 8 tickets -> 32.4 a year -> 13.5 hours -> 608", (r["tickets_90d"], r["tickets_per_year"], r["annual_hours"], r["annual_cost"]) == (8, 32.4, 13.5, 608), json.dumps(r)[:200])
check("ROI: both assumed inputs are labelled 'assumption, please confirm'", {a["input"] for a in r["assumptions"]} == {"minutes_per_ticket", "loaded_hourly_cost"} and all(a["label"] == "assumption, please confirm" for a in r["assumptions"]))
check("ROI minimum-value rule: 13.5 hours a year is for the CSM only, not customer copy", r["use_in_customer_copy"] is False and "CSM only" in r["note"])
big = {aid("S15"): {"customer_bookings": {**c15, "count": 60}}}
check("ROI: a large enough case may be used in customer copy", roi.case(aid("S15"), "access-pitch", cfg, big)["use_in_customer_copy"] is True)
check("ROI: an unknown play returns an error, not a number", "error" in roi.case(aid("S15"), "no-such-play", cfg, cl))

status = {u["id"]: u for u in caps()["use_cases"]}; accs = accounts(); cases = keyword_hits.cases_by_account(); week = brief()
adoption, _ = final_signals("adoption", now.isoformat(), or_candidates=True)
def run(account, m_edit=None, risk=None):
    a = accs[account]; m = load_json(f"data/metrics/{account}.json", {})
    if m_edit: m = {**m, **m_edit}
    found = expansion_triggers.evaluate(a, m, status, cfg, now, cl, keyword_hits.hits_for(a, cfg, cases), week)
    return {s["trigger_id"]: s for s in found}, expansion_triggers.gate_reasons(account, m, risk, adoption, ex)
for sid, tid in (("S14", "E-01"), ("S15", "E-02"), ("S16", "E-03"), ("S19", "E-05"), ("S26", "E-01")):
    found, why = run(aid(sid))
    check(f"{sid} {key[sid]['account']}: {tid} fires and the account is not gated", tid in found and not why, f"{sorted(found)} gate={why}")
found, why = run(aid("S17"))
check("S17: the one-week cluster is raised only as information flagged for a one-incident judgement", found["E-02"]["severity"] == "info" and "one_incident_check" in found["E-02"]["needs_judgement"])
found, why = run(aid("S18"))
check("S18 Mangrove: qualifies for E-02 but the open P1 gates it", "E-02" in found and any("P1" in w for w in why), str(why))
found, why = run(aid("S11"))
check("S11 Orchid Bay: gated by its open P1", bool(why))
check("S05 Jacaranda: owns Tallyroot Access, so no E-02 can be raised", "E-02" not in run(aid("S05"))[0])
check("S20 Hilltop: how-to tickets raise no pitch", not {"E-02", "E-03"} & set(run(aid("S20"))[0]))
found, why = run(aid("S15"), risk={aid("S15"): {"band": "orange"}})
check("gate: an orange risk band gates an otherwise clean account", any("orange" in w for w in why))
check("gate: a yellow band does not", not run(aid("S15"), risk={aid("S15"): {"band": "yellow"}})[1])
found, why = run(aid("S31"))
check("gate: an open high-severity adoption signal (S31, expiring certificate) gates expansion", any("adoption" in w for w in why), str(why))
s26 = run(aid("S26"))[0]["E-01"]
check("S26: the over-licence signal names the partner and says the AE owns it", "Aoba" in s26["uncertainty"] and "AE" in s26["uncertainty"] and s26["channel_model"] == "partner_led")
s15 = run(aid("S15"))[0]["E-02"]
check("S15: evidence is ticket ids with dates; a matching contact is named; the ROI block travels with the signal", all(e["source"] == "tickets" and e["record_id"] and e["date"] for e in s15["evidence"]) and isinstance(s15["raise_with"], dict) and s15["roi"]["annual_cost"] == 608)
check("keyword labels cap confidence at 0.75 and say the labels were not reviewed", s15["confidence"] == 0.75 and "not reviewed" in s15["uncertainty"])
four = expansion_triggers.evaluate(accs[aid("S15")], load_json(f"data/metrics/{aid('S15')}.json"), status, cfg, now,
                                   {aid("S15"): {"customer_bookings": {**c15, "count": 4}}}, [], None)
check("four tickets is not five: one fewer than the threshold and E-02 does not fire", "E-02" not in [x["trigger_id"] for x in four])
cluster_tickets.labels_path = real_path

# the order: labels before candidates, on the brief pack (60 accounts), in a throwaway copy
tmp = Path(tempfile.mkdtemp()) / "repo"
shutil.copytree(ROOT, tmp, ignore=shutil.ignore_patterns(".git", "__pycache__", "deck", "site", "docs", "outbox", "drafts"))
def sh(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
day = cfg["today_override"]; pack = tmp.parent / "pack"
for a in (("scripts/generate_brief_pack.py", str(pack)), ("scripts/ingest.py", str(pack)), ("scripts/compute_metrics.py",)): rc, out = sh(*a); check(f"brief pack: {a[0]} runs", rc == 0, out[-200:])
for f in (tmp / "signals/expansion").glob(f"{day}.*"): f.unlink()
sh("scripts/cluster_tickets.py", "prelabel"); sh("scripts/presettle.py", "tickets")
want = {("Banyan Tree Plumbing", "E-02"), ("Kumquat Home Services", "E-02"), ("Heron Lake Water Services", "E-03")}
got = lambda: {(r["account_name"], r["trigger_id"]) for r in map(json.loads, (tmp / f"signals/expansion/{day}.candidates.jsonl").read_text(encoding="utf-8").splitlines())}
rc, out = sh("scripts/expansion_triggers.py", "--force")
warn = [l for l in out.splitlines() if l.startswith("WARNING:")]
check("candidates built with unlabelled tickets print a WARNING with the count and what to do", len(warn) == 1 and "ticket(s) not yet labelled" in warn[0] and "rerun with --force" in warn[0] and warn[0].split()[1].isdigit() and int(warn[0].split()[1]) > 0, out[:300])
check("pack: with the uncertain tickets unlabelled, the three expected signals do not exist (the reason for the warning)", not want & got(), str(want & got()))
lp = tmp / f"signals/expansion/{day}.ticket_labels.json"; L = json.loads(lp.read_text(encoding="utf-8"))
import generate_brief_pack as gbp
for v in L.values():       # what a reader of the subject and first words would set
    if v.get("label_source") != "script": v.update(label="customer_bookings" if v["subject"] in gbp.PW else "safety_compliance" if v["subject"] in gbp.SEC else v["suggested"], label_source="agent")
lp.write_text(json.dumps(L), encoding="utf-8")
rc, out = sh("scripts/expansion_triggers.py", "--force")
check("after every ticket has a final label there is no warning", "WARNING" not in out, out[:300])
check("pack: labelling first, then building, produces E-02 Banyan Tree, E-02 Kumquat Home Services and E-03 Heron Lake", want <= got(), str(want - got()))
shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""WI-50: fewer rubber stamps. Near-universal quiet-risk indicators dropped or tightened, wins held and capped, confirm rates reported, the ticket
labeller fixed, a detractor-follow-up play, and source-system CTAs that contradict the metrics flagged.
Run: python3 tests/test_signal_quality.py     (needs data/accounts and data/metrics; run_tests.sh builds them first)
"""
import sys, tempfile, json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import quiet_risk as Q, rank_actions as RA, cluster_tickets, compute_metrics, confirm_rates, check_playbooks
from common import company, accounts, load_json
cfg = company(); NOW = date(2026, 11, 14)

# --- Q-11 and Q-12 -------------------------------------------------------------------------------------------------------------------------------
c, pts = Q.quiet_config()
check("Q-11 'no success plan' no longer fires on an account that merely has no objectives", Q.q11({}, {"success_plan_objectives": 0}, {}, NOW, c)[0] == "no")
check("control: it fires again when the CSM switches quiet.count_no_success_plan on", Q.q11({"account_id": "A"}, {"success_plan_objectives": 0}, {}, NOW, {**c, "count_no_success_plan": True})[0] == "fire")
check("an overdue success-plan objective still fires Q-11", Q.q11({"account_id": "A"}, {"success_plan_objectives": 2, "success_plan_overdue": [{"objective": "Go live", "due_date": "2026-10-01"}]}, {}, NOW, c)[0] == "fire")
comp = cfg["competitors"][0]; alias = comp["aliases"][0]
base = {"account_id": "T1", "name": "T", "segment": "scale", "calls": [], "csm_notes": "", "contacts": [], "competitors_present": [comp["name"]], "crm_notes": [], "timeline": []}
check("Q-12: a competitor listed in the CRM and named nowhere does not fire", Q.q12(base, {}, {}, NOW, c)[0] == "no")
noted = {**base, "timeline": [{"type": "CSM note", "date": "2026-11-01", "subject": "Call", "notes": f"The admin said they are looking at {alias} for dispatch."}]}
r = Q.q12(noted, {}, {}, NOW, c)
check("Q-12: a CSM note that names the competitor fires, with that note as the evidence", r[0] == "fire" and alias in r[2][0]["quote"] and r[2][0]["source"] == "csm_note", str(r))
check("control: with q12_needs_text off the CRM field alone fires (the old behaviour is a setting, not lost)", Q.q12(base, {}, {}, NOW, {**c, "q12_needs_text": False})[0] == "fire")
import keyword_hits
_orig = keyword_hits.hits_for
def _boom(*x, **k): raise ValueError("unreadable export")
keyword_hits.hits_for = _boom
try: rr = Q.q12(base, {}, {}, NOW, c)
finally: keyword_hits.hits_for = _orig
check("Q-12: when the calls, tickets and notes cannot be read it is 'not assessed', never a silent no", rr[0] == "na" and "not assessed" in rr[1], str(rr))
demo_q = [aid for aid, a in accounts().items() if Q.q12(a, load_json(f"data/metrics/{aid}.json", {}), {}, NOW, c)[0] == "fire"]
demo_crm = [aid for aid, a in accounts().items() if a.get("competitors_present")]
check("demo: Q-12 fires on fewer accounts than the CRM field is filled on", len(demo_q) < len(demo_crm), f"{len(demo_q)} of {len(demo_crm)}")

# --- wins held and capped ------------------------------------------------------------------------------------------------------------------------
accs = accounts()
def win_row(aid, tid="W-01"):
    return {"signal_id": f"win-{tid}-{aid}", "account_id": aid, "account_name": accs[aid]["name"], "segment": accs[aid]["segment"], "agent": "adoption-monitor", "trigger_id": tid,
            "severity": "info", "status": "confirmed", "summary": "Seat activation climbed.", "evidence": [{"source": "telemetry", "record_id": aid, "date": "2026-11-14", "quote": "q"}],
            "confidence": 1.0, "recommended_play": "momentum-recognise"}
free = [aid for aid, a in accs.items() if not RA.open_p1(a, load_json(f"data/metrics/{aid}.json", {}))][:6]
wins = RA.build_wins([win_row(a) for a in free], accs, cfg, NOW, {}, {}, [])
check("the digest shows at most 3 wins (wins.per_day), open before held; the rest stay in the queue", len(wins) >= 4 and sum(w["in_digest"] for w in wins) == 3, f"{len(wins)} wins, {sum(w['in_digest'] for w in wins)} in the digest")
low_risk = {"account_id": free[0], "agent": "risk-sentinel", "trigger_id": "R-08", "severity": "low", "state": "open", "education_only": False, "context_only": False, "downgraded": True}
held = RA.build_wins([win_row(free[0])], accs, cfg, NOW, {}, {}, [low_risk])
check("a win is held while a downgraded (low-severity) risk question is open on the account", held[0]["state"] == "held" and "risk" in held[0]["state_reason"], str(held[0]["state"]))
check("a confirmed low risk (no downgrade question) does not hold it, as before", RA.build_wins([win_row(free[0])], accs, cfg, NOW, {}, {}, [{**low_risk, "downgraded": False}])[0]["state"] == "open")
check("control: the same win with no open risk is open and listed", RA.build_wins([win_row(free[0])], accs, cfg, NOW, {}, {}, [])[0]["state"] == "open")

# --- confirm rates ------------------------------------------------------------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as t:
    root = Path(t); (root / "signals/quiet").mkdir(parents=True)
    rows = [{"trigger_id": "Q-99", "status": "confirmed", "account_id": f"A{i}"} for i in range(12)] + [{"trigger_id": "Q-98", "status": "confirmed" if i < 6 else "dismissed", "account_id": f"A{i}"} for i in range(12)]
    (root / "signals/quiet/2026-11-14.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    r = confirm_rates.rates(root)
    check("confirm rates count confirmed, downgraded and dismissed per indicator", r["Q-99"]["confirmed"] == 12 and r["Q-98"]["dismissed"] == 6 and r["Q-98"]["rows"] == 12, str(r))
    check("an indicator confirmed every time over enough rows is named as a rubber stamp; a mixed one is not", confirm_rates.rubber_stamps(r) == ["Q-99"])
    check("too few rows is never named", confirm_rates.rubber_stamps({"Q-1": {"rows": 3, "confirmed": 3}}) == [])
check("the maintainer is told to run it", "confirm_rates.py" in (ROOT / ".claude/agents/system-maintainer.md").read_text(encoding="utf-8"))

# --- the ticket labeller ------------------------------------------------------------------------------------------------------------------------
check("'job list broken' is labelled job_sync, not integration_setup", cluster_tickets.guess("Mobile job list broken for the crew", cfg) == "job_sync", cluster_tickets.guess("Mobile job list broken for the crew", cfg))
check("the labeller still sends an accounting connection ticket to integration_setup", cluster_tickets.guess("Accounting integration will not connect", cfg) == "integration_setup")

# --- detractor follow-up play -------------------------------------------------------------------------------------------------------------------
check("R-08 now has its own play and the playbook passes the format check", cfg["risk"]["triggers"]["R-08"]["play"] == "detractor-follow-up" and check_playbooks.load("detractor-follow-up") is not None and not check_playbooks.problems()[0])
check("the play does not tell the customer they have been quiet", "quiet" in check_playbooks.load("detractor-follow-up")["sections"]["Do not"])

# --- source-system CTAs that contradict the metrics --------------------------------------------------------------------------------------------
a = {"account_id": "C1", "name": "Cee", "open_ctas": [{"name": "Health score dropped below 60", "reason": "Low Adoption", "status": "Open"}]}
bad = compute_metrics.cta_contradictions(a, {"active_30d_pct": 91.0, "activation_pct": 90.0}, cfg)
check("an open 'Low Adoption' CTA on an account whose active share is 91% is flagged with the observed value", len(bad) == 1 and "91.0%" in bad[0]["text"] and bad[0]["observed"] == "active share 91.0%", str(bad))
check("control: the same CTA on an account whose use really is low is not flagged", compute_metrics.cta_contradictions(a, {"active_30d_pct": 40.0, "activation_pct": 50.0}, cfg) == [])
check("a CTA with another reason is not flagged", compute_metrics.cta_contradictions({**a, "open_ctas": [{"name": "x", "reason": "Renewal"}]}, {"active_30d_pct": 91.0}, cfg) == [])

# --- labels show the observed value ----------------------------------------------------------------------------------------------------------
src = (ROOT / "scripts/adoption_triggers.py").read_text(encoding="utf-8")
check("the active-share A-04 row names the observed fall beside the fall line, not the line alone", '"observed"' in src and "(observed)" in src)

print("\n" + ("all passed" if not fails else f"{len(fails)} failed"))
sys.exit(1 if fails else 0)

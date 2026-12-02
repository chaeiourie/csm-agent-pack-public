#!/usr/bin/env python3
"""Quiet-risk indicators Q-01..Q-12 and the five shadow signs Q-13..Q-17 (docs/GREEN_CHURN.md sections 2 and 7), on synthetic accounts in a throwaway copy.
Run: python3 tests/test_quiet_risk.py   (the repository itself is not written)

scripts/ and config/ are copied; accounts, metrics and a store are written directly; the run date is pinned to 2026-11-14 and the history
store is used for Q-07 and Q-10 (CSM_HISTORY_DIR). Every indicator has a firing case and a control; the outliers must be "not assessed".
"""
import json, os, re, shutil, subprocess, sys, tempfile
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
for d in ("data/accounts", "data/metrics", "signals/quiet"): (REPO / d).mkdir(parents=True)
# WI-50 made Q-11 (no success plan) and Q-12 (competitor in the CRM) stricter by default (tests/test_signal_quality.py covers that). These fixtures test the
# indicator mechanics (points, families, cap, watch), so they switch the two original behaviours back on in the copy's config.
_hc = json.loads((REPO / "config/history.json").read_text(encoding="utf-8")); _hc.setdefault("quiet", {}).update({"count_no_success_plan": True, "q12_needs_text": False})
(REPO / "config/history.json").write_text(json.dumps(_hc), encoding="utf-8")
(HIST / "accounts").mkdir(parents=True)
NOW = date(2026, 11, 14)
ENV = {**os.environ, "CSM_TODAY": NOW.isoformat(), "CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(HIST)}
iso = lambda n: (NOW - timedelta(days=n)).isoformat()
CAND = REPO / "signals/quiet" / f"{NOW.isoformat()}.candidates.jsonl"

def run(script, *args):
    r = subprocess.run([sys.executable, f"scripts/{script}", *args], cwd=REPO, capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout + r.stderr

COUNT = [0]
def contact(role, ago, status="Active"):
    COUNT[0] += 1
    n = COUNT[0]
    return {"first_name": f"F{n}", "last_name": "L", "email": f"c{n}@x.example", "role": role, "status": status, "last_activity": iso(ago) if isinstance(ago, int) else ago}

def healthy(aid):
    """An account that fires nothing."""
    a = {"account_id": aid, "name": aid, "segment": "scale", "segment_source": "export", "competitors_present": [], "opportunities": [{"type": "Renewal", "stage": "proposal"}],
         "contacts": [contact("Champion", 5), contact("Economic Buyer", 10), contact("Admin", 20), contact("Executive Sponsor", 30)],
         "gainsight": {"health_score": "80", "nps": "9", "nps_date": iso(100), "trained_admins": "2"}, "success_plan": [{"objective": "x"}],
         "tickets": [{"id": f"t{i}", "created": iso(10 + 40 * i)} for i in range(6)], "telemetry": {"history": []}, "renewal": {"date": "2027-03-01"}}
    m = {"account_id": aid, "as_of": NOW.isoformat(), "days_since_contract_start": 700, "days_to_renewal": 300, "trained_admins": 2, "products_owned_not_used": [],
         "core_features_not_in_use": [], "success_plan_objectives": 1, "success_plan_overdue": [], "telemetry_stale": False}
    return a, m

CASES = {}
def case(aid, edit=None, store=None):
    a, m = healthy(aid)
    if edit: edit(a, m)
    (REPO / "data/accounts" / f"{aid}.json").write_text(json.dumps(a), encoding="utf-8")
    (REPO / "data/metrics" / f"{aid}.json").write_text(json.dumps(m), encoding="utf-8")
    if store: (HIST / "accounts" / f"{aid}.json").write_text(json.dumps({"series": store}), encoding="utf-8")
    CASES[aid] = a

def tel(first_active, last_active, enr_first=1000, enr_last=1000, lic=1200, start=84, end=7):
    return {"telemetry": [{"date": iso(start), "licensed": lic, "activated": enr_first, "active_30d": first_active},
                          {"date": iso(end), "licensed": lic, "activated": enr_last, "active_30d": last_active}]}
def scores(vals): return {"scores": [{"date": iso(d), "health_score": v} for d, v in vals]}

def set_(**kw):
    """m_x sets metrics x, g_x sets gainsight x, anything else sets the account field; the value DEL removes it."""
    def f(a, m):
        for k, v in kw.items():
            tgt, key = (m, k[2:]) if k.startswith("m_") else ((a["gainsight"], k[2:]) if k.startswith("g_") else (a, k))
            if v == "DEL": tgt.pop(key, None)
            else: tgt[key] = v
    return f

SENIOR_OK = [contact("Champion", 5), contact("Economic Buyer", 6), contact("Executive Sponsor", 7)]
case("base")
case("q01", set_(contacts=[contact("Champion", 5), contact("Economic Buyer", 200), contact("Admin", 200)]))
case("q01c", set_(contacts=[contact("Champion", 5), contact("Admin", 80)]))
case("q02", set_(contacts=[contact("Champion", 5), contact("Admin", 6), contact("Economic Buyer", 300)]))
case("q02none", set_(contacts=[contact("Champion", 5), contact("Admin", 6)]))
case("q03", set_(g_trained_admins="0", m_trained_admins=0, contacts=SENIOR_OK))
case("q03c", set_(g_trained_admins="0", m_trained_admins=0))          # an Active Admin contact keeps it quiet
case("q04", set_(tickets=[{"id": f"t{i}", "created": iso(120 + 30 * i)} for i in range(4)]))
case("q04c", set_(tickets=[{"id": "n", "created": iso(20)}] + [{"id": f"t{i}", "created": iso(120 + 30 * i)} for i in range(4)]))
case("q05blank", set_(g_nps=""))
case("q05stale", set_(g_nps="9", g_nps_date=iso(400)))
case("q05undated", set_(g_nps="9", g_nps_date="DEL"))
case("q06", set_(contacts=[contact("Champion", 70), contact("Economic Buyer", 90), contact("Admin", 100)]))
case("q06c", set_(contacts=[contact("Champion", 50), contact("Economic Buyer", 90), contact("Admin", 100)]))
case("q07", store=tel(800, 650))
case("q07c_flatshare", store=tel(800, 750))
case("q07c_activationmoved", store=tel(800, 650, enr_first=1000, enr_last=1060))
case("q07tiny", store=tel(2, 1, enr_first=3, enr_last=3, lic=3))
case("q07big", store=tel(150000, 120000, enr_first=190000, enr_last=190000, lic=200000))
case("q08prod", set_(m_products_owned_not_used=["Tallyroot Assure"]))
case("q08core", set_(m_core_features_not_in_use=["timesheets", "crew_groups"]))
case("q08c", set_(m_core_features_not_in_use=["timesheets"]))
SILENT = [contact("Champion", 5), contact("Admin", 6)]
case("q09", set_(m_days_to_renewal=200, opportunities=[], contacts=SILENT))
case("q09c_opp", set_(m_days_to_renewal=200, contacts=SILENT))
case("q09c_far", set_(m_days_to_renewal=300, opportunities=[], contacts=SILENT))
case("q09c_near", set_(m_days_to_renewal=100, opportunities=[], contacts=SILENT))
case("q09c_nosilence", set_(m_days_to_renewal=200, opportunities=[]))
case("q10", store=scores([(100, 85), (60, 80), (5, 70)]))
case("q10c", store=scores([(100, 85), (60, 80), (5, 76)]))
case("q10old", store=scores([(200, 95), (60, 80), (5, 76)]))          # the high reading is outside the window
case("q11none", set_(m_success_plan_objectives=0))
case("q11late", set_(m_success_plan_overdue=[{"objective": "Hands-off setup", "due_date": iso(30)}]))
case("q12", set_(competitors_present=["Crewvane"]))
# outliers: never a crash, never a fire from a missing field
case("o_nocontacts", set_(contacts=[]))
case("o_nocontactskey", set_(contacts="DEL"))
case("o_blankroles", set_(contacts=[contact("", 5), contact("", 6), contact(None, 7)]))
case("o_future", set_(contacts=[contact("Champion", (NOW + timedelta(days=30)).isoformat()), contact("Economic Buyer", (NOW + timedelta(days=5)).isoformat())]))
case("o_junkdates", set_(contacts=[contact("Champion", "not a date"), contact("Economic Buyer", "")]))
case("o_renewalpassed", set_(m_days_to_renewal=-40, opportunities=[]))
case("o_notickets", set_(tickets=[]))
case("o_noticketskey", set_(tickets="DEL"))
case("o_nonps", set_(gainsight="DEL", competitors_present="DEL", opportunities="DEL"))
case("o_young", set_(m_days_since_contract_start=30, g_nps="", competitors_present=["Crewvane"], m_success_plan_objectives=0,
                     m_products_owned_not_used=["x"], contacts=[contact("Champion", 100)]))
case("o_noage", set_(m_days_since_contract_start="DEL", g_nps="", competitors_present=["Crewvane"], m_success_plan_objectives=0, m_products_owned_not_used=["x"]))
# watched: relationship + commercial; a noisy control: one family only (a one-admin company: Q-01 and Q-03, both relationship)
case("w_two", set_(contacts=[contact("Champion", 5)], competitors_present=["Crewvane"], m_success_plan_objectives=0, g_nps=""))
case("w_noisy", set_(contacts=[contact("Champion", 5), contact("Admin", 200)], g_trained_admins="0", m_trained_admins=0))

case("one_contact", set_(contacts=[contact("Champion", 5)], m_days_to_renewal=200, opportunities=[]))
case("two_contacts_nobuyer", set_(contacts=[contact("Champion", 5), contact("Admin", 6)]))
case("small_fleet", set_(contacts=[contact("Champion", 5)], m_activated=3, m_licensed=3, m_products_owned_not_used=["x"], g_trained_admins="0", m_trained_admins=0))
case("cap_one_family", set_(contacts=[contact("Champion", 5)], g_trained_admins="0", m_trained_admins=0, competitors_present=["Crewvane"]))
case("gs_key_only", set_(gainsight={"gsid": "g1"}))
# dated summaries, dedupe, future dates, Q-04 set aside, Q-08 also_open
DUP = contact("Champion", 5); DUP2 = {**contact("Champion", 6), "email": DUP["email"].upper()}
case("dup_email", set_(contacts=[DUP, DUP2, contact("Admin", 200)]))
# a future-dated contact that could be the active one: counting it as recent would stop the fire, so not assessed
case("fut_stop", set_(contacts=[contact("Champion", 5), contact("Admin", 200), contact("Economic Buyer", (NOW + timedelta(days=9)).isoformat())]))
case("fut_q06", set_(contacts=[contact("Champion", 300), contact("Admin", 250), contact("Economic Buyer", (NOW + timedelta(days=9)).isoformat())]))
case("fut_q02", set_(contacts=[contact("Champion", 5), contact("Economic Buyer", 300), contact("Executive Sponsor", (NOW + timedelta(days=9)).isoformat())]))
case("fut_one", set_(contacts=[contact("Champion", 100), contact("Admin", 200), contact("Economic Buyer", (NOW + timedelta(days=9)).isoformat())]))
case("q02norm", set_(contacts=[contact("Champion", 5), contact("Admin", 6), contact("economic  BUYER", 300)]))
Q4T = {"tickets": [{"id": f"t{i}", "created": iso(120 + 30 * i)} for i in range(4)]}
for n in ("q04_climb", "q04_trend", "q04_w03", "q04_dismissed"): case(n, set_(**Q4T))
case("q08open", set_(m_core_features_not_in_use=["timesheets", "crew_groups"]))
case("q08noopen", set_(m_core_features_not_in_use=["timesheets", "crew_groups"]))
def sig_file(folder, name, rows):
    p = REPO / "signals" / folder / name; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
sig_file("wins", f"{NOW.isoformat()}.candidates.jsonl", [{"account_id": "q04_climb", "trigger_id": "W-01", "status": "candidate"}, {"account_id": "q04_w03", "trigger_id": "W-03", "status": "candidate"},
                                                       {"account_id": "q04_dismissed", "trigger_id": "W-01", "status": "dismissed"}])
sig_file("wins", f"{NOW.isoformat()}.jsonl", [{"account_id": "q04_climb", "trigger_id": "W-01", "status": "confirmed"}, {"account_id": "q04_w03", "trigger_id": "W-03", "status": "confirmed"},
                                              {"account_id": "q04_dismissed", "trigger_id": "W-01", "status": "dismissed"}])
sig_file("trend", f"{NOW.isoformat()}.candidates.jsonl", [{"account_id": "q04_trend", "trigger_id": "T-08", "status": "candidate"}])
sig_file("adoption", f"{NOW.isoformat()}.jsonl", [{"account_id": "q08open", "trigger_id": "A-11", "status": "confirmed"}, {"account_id": "q08noopen", "trigger_id": "A-11", "status": "dismissed"}])
# ---- the five shadow signs (section 7). Fields are carried the way ingest.py writes them: contacts with email_bounced, telemetry rows with
# active_7d / current_version_pct / admin_changes_30d (in the history store or the record), invoices as a list, the contract in "renewal".
def cx(role, ago, status="Active", bounced=False, bdate=None):
    return {**contact(role, ago, status), "email_bounced": bounced, "email_bounced_date": bdate}
def telx(*rows):
    """(days ago, activated, active_7d, current_version_pct, admin_changes_30d); None leaves a field out."""
    out = []
    for d, enr, chk, osp, adm in rows:
        r = {"date": iso(d), "licensed": 1200, "activated": enr}
        for k, v in (("active_7d", chk), ("current_version_pct", osp), ("admin_changes_30d", adm)):
            if v is not None: r[k] = v
        out.append(r)
    return out
def inv(i, due_ago, paid_ago=None, status=None, amount=12000):
    return {"invoice_id": f"INV-{i}", "due_date": iso(due_ago), "paid_date": iso(paid_ago) if paid_ago is not None else None, "amount": amount, "status": status or ("paid" if paid_ago is not None else "open")}
case("s13_left", set_(contacts=[cx("Champion", 5), cx("Economic Buyer", 60, "Left"), cx("Admin", 6)]))
case("s13_bounce", set_(contacts=[cx("Champion", 5), cx("Executive Sponsor", 20, bounced=True, bdate=iso(30)), cx("Admin", 6)]))
case("s13_bounce_nodate", set_(contacts=[cx("Champion", 5), cx("Executive Sponsor", 20, bounced=True), cx("Admin", 6)]))
case("s13_replaced", set_(contacts=[cx("Champion", 5), cx("Economic Buyer", 60, "Left"), cx("Economic Buyer", 8), cx("Admin", 6)]))
case("s13_old", set_(contacts=[cx("Champion", 5), cx("Economic Buyer", 400, "Left"), cx("Admin", 6)]))
case("s13_champion_left", set_(contacts=[cx("Champion", 60, "Left"), cx("Economic Buyer", 8), cx("Admin", 6)]))        # not a buyer or sponsor
case("s13_flag_ok", set_(contacts=[cx("Champion", 5), cx("Economic Buyer", 8), cx("Admin", 6)]))                       # the field is there, nobody left
R04C = cx("Economic Buyer", 60, "Left")
case("s13_r04", set_(contacts=[cx("Champion", 5), R04C, cx("Admin", 6)]))
case("s14_checkin", store={"telemetry": telx((84, 1000, 900, None, None), (7, 1000, 700, None, None))})
case("s14_checkin_ok", store={"telemetry": telx((84, 1000, 900, None, None), (7, 1000, 850, None, None))})
case("s14_os", store={"telemetry": telx((84, 1000, None, 66, None), (7, 1000, None, 55, None))})
case("s14_os_high", store={"telemetry": telx((84, 1000, None, 90, None), (7, 1000, None, 75, None))})           # fell 15 but stays above 60
case("s14_os_slow", store={"telemetry": telx((84, 1000, None, 62, None), (7, 1000, None, 58, None))})           # under 60 but fell under 10
case("s14_one", store={"telemetry": telx((7, 1000, 700, 55, None))})
case("s15_admin", set_(telemetry={"history": telx((97, 1000, None, None, 10), (7, 1000, None, None, 2))}))
case("s15_admin_ok", set_(telemetry={"history": telx((97, 1000, None, None, 10), (7, 1000, None, None, 4))}))
case("s15_small_prior", set_(telemetry={"history": telx((97, 1000, None, None, 4), (7, 1000, None, None, 0))}))
case("s15_no_prior", set_(telemetry={"history": telx((40, 1000, None, None, 10), (7, 1000, None, None, 2))}))
case("s16_overdue", set_(invoices=[inv(1, 45), inv(2, 200, 190)]))
case("s16_recent", set_(invoices=[inv(1, 20), inv(2, 200, 190)]))
case("s16_latepaid", set_(invoices=[inv(1, 300, 270), inv(2, 200, 175), inv(3, 100, 99), inv(4, 400, 399)]))
case("s16_latepaid_ok", set_(invoices=[inv(1, 300, 270), inv(2, 200, 199), inv(3, 100, 99)]))
case("s16_void", set_(invoices=[inv(1, 90, None, "void")]))
case("s16_none", set_(invoices=[]))
CONTRACT = {"date": "2027-03-01", "auto_renew": "false", "term_months": 12, "contract_year": 1}
case("s17_alone", set_(renewal=CONTRACT))
case("s17_with", set_(renewal=CONTRACT, contacts=[contact("Champion", 5)]))                       # Q-01 (relationship) is another area
case("s17_commercial_only", set_(renewal=CONTRACT, competitors_present=["Crewvane"]))              # Q-12 is the same area: not enough
case("s17_autorenew", set_(renewal={**CONTRACT, "auto_renew": "true"}, contacts=[contact("Champion", 5)]))
case("s17_longterm", set_(renewal={**CONTRACT, "term_months": 36, "contract_year": 3}, contacts=[contact("Champion", 5)]))
case("s17_noterm", set_(renewal={"date": "2027-03-01", "auto_renew": "false"}, contacts=[contact("Champion", 5)]))
case("s17_shadow_only", set_(renewal=CONTRACT, contacts=[cx("Champion", 5), cx("Economic Buyer", 60, "Left"), cx("Admin", 6)]))       # the other sign is itself a shadow sign
# shadow signs stay out of the weight: Q-01 (3) + Q-12 (2) = 5 is under the line; Q-16 (3, commercial, capped with Q-12 at 4) would make it 7
case("sh_watch", set_(contacts=[contact("Champion", 5)], competitors_present=["Crewvane"], invoices=[inv(1, 60)]))
case("sh_plain", set_(contacts=[contact("Champion", 5)], competitors_present=["Crewvane"]))
sig_file("risk", f"{NOW.isoformat()}.candidates.jsonl", [{"account_id": "s13_r04", "trigger_id": "R-04", "status": "candidate", "evidence": [{"record_id": R04C["email"]}]}])
code, out = run("quiet_risk.py")
check("script runs", code == 0, out)
rows = [json.loads(l) for l in CAND.read_text(encoding="utf-8").splitlines() if l.strip()]
fired = lambda aid: sorted(r["trigger_id"] for r in rows if r["account_id"] == aid)
S = lambda aid: json.loads((REPO / "data/metrics/quiet" / f"{aid}.json").read_text(encoding="utf-8"))

check("base fires nothing", fired("base") == [], fired("base"))
for aid, want in [("q01", "Q-01"), ("q02", "Q-02"), ("q02none", "Q-02"), ("q03", "Q-03"), ("q04", "Q-04"), ("q05blank", "Q-05"), ("q05stale", "Q-05"), ("q06", "Q-06"),
                  ("q07", "Q-07"), ("q07big", "Q-07"), ("q08prod", "Q-08"), ("q08core", "Q-08"), ("q09", "Q-09"), ("q10", "Q-10"),
                  ("q11none", "Q-11"), ("q11late", "Q-11"), ("q12", "Q-12")]:
    check(f"{want} fires: {aid}", want in fired(aid), fired(aid))
for aid, no in [("q01c", "Q-01"), ("q03c", "Q-03"), ("q04c", "Q-04"), ("q06c", "Q-06"), ("q07c_flatshare", "Q-07"), ("q07c_activationmoved", "Q-07"), ("q08c", "Q-08"),
                ("q09c_opp", "Q-09"), ("q09c_far", "Q-09"), ("q09c_near", "Q-09"), ("q09c_nosilence", "Q-09"), ("q10c", "Q-10"), ("q10old", "Q-10"), ("q05undated", "Q-05")]:
    check(f"{no} control stays quiet: {aid}", no not in fired(aid), fired(aid))
check("Q-02 control: a buyer inside 120 days", "Q-02" not in fired("q06c") and "Q-02" not in fired("base"))

# points, families, plays, evidence
check("Q-02 carries 3 points", any(r["points"] == 3 for r in rows if r["account_id"] == "q02" and r["trigger_id"] == "Q-02"))
check("families named", "commercial" in S("q09")["families"] and "relationship" in S("q09")["families"], S("q09"))
check("Q-09 needs Q-02", {"Q-02", "Q-09"} <= set(S("q09")["fired"]), S("q09"))
check("Q-09 lead play is multi-thread", all(r["recommended_play"] == "multi-thread" for r in rows if r["account_id"] == "q09"))
check("Q-02 lead play is multi-thread", all(r["recommended_play"] == "multi-thread" for r in rows if r["account_id"] == "q02"))
check("Q-06 lead play is green-check-in", all(r["recommended_play"] == "green-check-in" for r in rows if r["account_id"] == "q06") and S("q06")["play"] == "green-check-in")
check("Q-07 evidence has two dated readings", sum(1 for r in rows if r["account_id"] == "q07" and r["trigger_id"] == "Q-07" for e in r["evidence"] if e["date"]) == 2)
check("every candidate has the watch shape", all(r["kind"] == "watch" and r["agent"] == "quiet-script" and r["severity"] == "info" and r["status"] == "candidate"
      and r["confidence"] == 1.0 and r["family"] and r["points"] and r["evidence"] and all(e["source"] and e["record_id"] and e["date"] and e["quote"] for e in r["evidence"]) for r in rows))
# validate.py needs the account ids in data/accounts of the copy it runs in
vcode, vout = run("validate.py", str(CAND.relative_to(REPO)))
check("candidates validate", vcode == 0, vout)

# not assessed, never a fire
check("Q-07 tiny fleet not assessed", "Q-07" in S("q07tiny")["not_assessed"] and "Q-07" not in fired("q07tiny"), S("q07tiny"))
check("Q-10 not assessed without a history", "Q-10" in S("base")["not_assessed"], S("base")["not_assessed"])
check("Q-05 undated NPS is not assessed, with the field", "nps_date" in S("q05undated")["not_assessed"].get("Q-05", ""), S("q05undated"))
check("no contacts: Q-01/02/06 not assessed", all(q in S("o_nocontacts")["not_assessed"] for q in ("Q-01", "Q-02", "Q-06")) and not set(fired("o_nocontacts")) & {"Q-01", "Q-02", "Q-03", "Q-06"}, S("o_nocontacts"))
check("no contacts key does not crash", S("o_nocontactskey")["not_assessed"].get("Q-01") == "contacts")
check("blank roles: Q-02 not assessed", "Q-02" in S("o_blankroles")["not_assessed"] and "Q-02" not in fired("o_blankroles"), S("o_blankroles"))
check("future last_activity is not assessed", {"Q-01", "Q-06"} <= set(S("o_future")["not_assessed"]) and not set(fired("o_future")) & {"Q-01", "Q-06"}, S("o_future"))
check("junk dates are not assessed", {"Q-01", "Q-06"} <= set(S("o_junkdates")["not_assessed"]), S("o_junkdates"))
check("renewal passed: Q-09 does not fire", "Q-09" not in fired("o_renewalpassed"))
check("no tickets ever: Q-04 quiet", "Q-04" not in fired("o_notickets") and "Q-04" not in S("o_notickets")["not_assessed"])
check("tickets missing: Q-04 not assessed", "Q-04" in S("o_noticketskey")["not_assessed"])
check("no gainsight, competitor, opportunity data: not assessed", {"Q-05", "Q-12"} <= set(S("o_nonps")["not_assessed"]), S("o_nonps"))
check("young account never watched", S("o_young")["would_watch"] is False and not S("o_young")["eligible_by_age"] and S("o_young")["points"] >= 5
      and any("younger" in w for w in S("o_young")["why_not"]), S("o_young"))
check("unknown age never watched", S("o_noage")["would_watch"] is False and any("not available" in w for w in S("o_noage")["why_not"]), S("o_noage"))
check("two families, enough points: watched", S("w_two")["would_watch"] and len(S("w_two")["families"]) >= 2 and S("w_two")["points"] >= 6, S("w_two"))
check("noisy control: one family only, not watched", S("w_noisy")["families"] == ["relationship"] and S("w_noisy")["points_uncapped"] >= 6 and S("w_noisy")["points"] == 4 and not S("w_noisy")["would_watch"]
      and any("families" in w for w in S("w_noisy")["why_not"]), S("w_noisy"))
check("one contact: Q-01 fires, Q-02 is not counted twice", fired("one_contact") == ["Q-01"] and "one contact" in S("one_contact")["suppressed"]["Q-02"]
      and "One contact on record" in next(r["summary"] for r in rows if r["account_id"] == "one_contact"), (fired("one_contact"), S("one_contact")))
check("one contact: Q-09 does not repeat the same fact", "Q-09" not in fired("one_contact"), fired("one_contact"))
check("several contacts, no buyer or sponsor: Q-02 still fires", "Q-02" in fired("two_contacts_nobuyer"), fired("two_contacts_nobuyer"))
check("tiny fleet: relationship and shelfware not assessed", all(re.search(r"\bunder \d+ ", S("small_fleet")["not_assessed"].get(q, "")) for q in ("Q-01", "Q-02", "Q-03", "Q-08"))
      and not set(fired("small_fleet")) & {"Q-01", "Q-02", "Q-03", "Q-08"}, S("small_fleet"))
check("family cap: relationship counts at most 4", S("cap_one_family")["points_uncapped"] == 7 and S("cap_one_family")["points"] == 6, S("cap_one_family"))
check("a Gainsight record with only a key is no NPS source", "Q-05" in S("gs_key_only")["not_assessed"] and "Q-05" not in fired("gs_key_only"), S("gs_key_only"))
check("Q-11 is one point", S("q11none")["points"] == 1, S("q11none"))
check("under the points: not watched", not S("q12")["would_watch"] and any("under" in w for w in S("q12")["why_not"]), S("q12"))
check("summary keys", all(k in S("q01") for k in ("points", "families", "fired", "not_assessed", "account_age_days", "eligible_by_age", "would_watch", "why_not")))


# ---- the five shadow signs
SH = lambda aid: S(aid)["shadow_fired"]
SHNA = lambda aid, q: S(aid)["shadow_not_assessed"].get(q, "")
for aid, q in [("s13_left", "Q-13"), ("s13_bounce", "Q-13"), ("s13_bounce_nodate", "Q-13"), ("s14_checkin", "Q-14"), ("s14_os", "Q-14"), ("s15_admin", "Q-15"),
               ("s16_overdue", "Q-16"), ("s16_latepaid", "Q-16"), ("s17_with", "Q-17"), ("s17_shadow_only", "Q-17")]:
    check(f"{q} fires in shadow: {aid}", q in SH(aid), S(aid))
for aid, q in [("s13_replaced", "Q-13"), ("s13_old", "Q-13"), ("s13_champion_left", "Q-13"), ("s13_flag_ok", "Q-13"), ("s13_r04", "Q-13"), ("base", "Q-13"),
               ("s14_checkin_ok", "Q-14"), ("s14_os_high", "Q-14"), ("s14_os_slow", "Q-14"), ("s15_admin_ok", "Q-15"), ("s15_small_prior", "Q-15"), ("base", "Q-15"),
               ("s16_recent", "Q-16"), ("s16_latepaid_ok", "Q-16"), ("s16_void", "Q-16"), ("s16_none", "Q-16"), ("s17_alone", "Q-17"), ("s17_commercial_only", "Q-17"),
               ("s17_autorenew", "Q-17"), ("s17_longterm", "Q-17"), ("base", "Q-17")]:
    check(f"{q} control stays quiet: {aid}", q not in SH(aid), S(aid))
check("Q-13 control with a replacement is not a not-assessed either", "Q-13" not in S("s13_replaced")["shadow_not_assessed"])
sig13 = lambda aid: next(r for r in S(aid)["shadow_signals"] if r["trigger_id"] == "Q-13")
check("Q-13 bounce date is the evidence date and the summary says so", sig13("s13_bounce")["evidence"][0]["date"] == iso(30) and "the bounce date" in sig13("s13_bounce")["summary"], sig13("s13_bounce"))
check("Q-13 without a bounce date uses last activity and says there is no departure date", "no departure date" in sig13("s13_left")["summary"] and sig13("s13_left")["evidence"][0]["date"] == iso(60), sig13("s13_left"))
check("Q-13 set aside while R-04 is open for that contact", "R-04 open" in S("s13_r04")["shadow_notes"].get("Q-13", ""), S("s13_r04"))
check("Q-14 either branch: check-in share fell, or OS under 60 and fell", S("s14_checkin")["shadow_facts"]["Q-14"]["checkin"]["fall_points"] == 20.0 and S("s14_os")["shadow_facts"]["Q-14"]["os"]["last_pct"] == 55, S("s14_os"))
check("Q-15 carries the two readings, 90 days apart", S("s15_admin")["shadow_facts"]["Q-15"]["days_between"] == 90 and S("s15_admin")["shadow_facts"]["Q-15"]["prior"] == 10, S("s15_admin"))
q16s = lambda aid: next(r for r in S(aid)["shadow_signals"] if r["trigger_id"] == "Q-16")
check("Q-16 names the overdue invoice and the days", "INV-1" in q16s("s16_overdue")["summary"] and "(45 days ago)" in q16s("s16_overdue")["summary"], q16s("s16_overdue"))
check("Q-16 late-paid: two of the last three", len(S("s16_latepaid")["shadow_facts"]["Q-16"]["late_paid"]) == 2, S("s16_latepaid"))
check("Q-17 alone never fires, and says why", "Q-17" not in SH("s17_alone") and "never counts alone" in S("s17_alone")["shadow_notes"].get("Q-17", ""), S("s17_alone"))
check("Q-17 needs another area: a commercial sign is the same area", "Q-17" not in SH("s17_commercial_only"), S("s17_commercial_only"))
# not assessed without the field, with the field named, in the shadow list (never in the counted not_assessed)
check("Q-13 not assessed without email_bounced", SHNA("base", "Q-13") == "contacts[].email_bounced" and "Q-13" not in S("base")["not_assessed"], S("base")["shadow_not_assessed"])
check("Q-14 not assessed without active_7d / current_version_pct", SHNA("base", "Q-14") == "telemetry.active_7d, telemetry.current_version_pct", S("base")["shadow_not_assessed"])
check("Q-14 with one reading is not assessed", SHNA("s14_one", "Q-14").startswith("telemetry history (two readings"), S("s14_one"))
check("Q-15 not assessed without admin_changes_30d", SHNA("base", "Q-15") == "telemetry.admin_changes_30d", S("base")["shadow_not_assessed"])
check("Q-15 without a reading 90 days earlier is not assessed", SHNA("s15_no_prior", "Q-15").startswith("telemetry history (an admin_changes_30d reading"), S("s15_no_prior"))
check("Q-16 not assessed without the invoice source", SHNA("base", "Q-16") == "invoice (finance/invoices.csv)", S("base")["shadow_not_assessed"])
check("Q-17 not assessed without auto_renew", SHNA("base", "Q-17") == "renewal.auto_renew", S("base")["shadow_not_assessed"])
check("Q-17 not assessed without term_months", SHNA("s17_noterm", "Q-17") == "renewal.term_months", S("s17_noterm")["shadow_not_assessed"])
# shadow signs never reach the candidates file, the points, the families or would_watch
check("no shadow sign is in the candidates file", not {r["trigger_id"] for r in rows} & {"Q-13", "Q-14", "Q-15", "Q-16", "Q-17"}, sorted({r["trigger_id"] for r in rows}))
check("shadow rows are candidate-shaped, marked shadow, dated on or before the run date", all(r["shadow"] is True and r["kind"] == "watch" and r["agent"] == "quiet-script" and r["points"] and r["family"] and r["evidence"]
      and all(e["source"] and e["record_id"] and e["date"] and e["quote"] and e["date"] <= NOW.isoformat() for e in r["evidence"]) for aid in CASES for r in S(aid)["shadow_signals"]))
check("shadow points do not count: Q-16 on sh_watch leaves 5 points, not watched", "Q-16" in SH("sh_watch") and S("sh_watch")["points"] == 5 == S("sh_plain")["points"]
      and S("sh_watch")["fired"] == S("sh_plain")["fired"] and S("sh_watch")["families"] == S("sh_plain")["families"] and not S("sh_watch")["would_watch"], S("sh_watch"))
sig_file("quiet", "shadow_rows.jsonl", [r for aid in CASES for r in S(aid)["shadow_signals"]])
vc, vo = run("validate.py", "signals/quiet/shadow_rows.jsonl")
check("shadow rows validate (Q-13..Q-17 accepted)", vc == 0, vo)
(REPO / "signals/quiet/shadow_rows.jsonl").unlink()
# --count-shadow counts the named signs as if promoted: candidates are written, points and would_watch move
CS = REPO / "signals/quiet/cs.candidates.jsonl"
load_cs = lambda: [json.loads(l) for l in CS.read_text(encoding="utf-8").splitlines() if l.strip()]
code, out = run("quiet_risk.py", "--count-shadow", "Q-16", "--out", "signals/quiet/cs.candidates.jsonl")
crow = load_cs()
check("--count-shadow Q-16 runs", code == 0 and "as if promoted: Q-16" in out, out)
check("--count-shadow writes the promoted sign as a candidate, without the shadow mark", any(r["account_id"] == "sh_watch" and r["trigger_id"] == "Q-16" and "shadow" not in r for r in crow)
      and not any(r["trigger_id"] in ("Q-13", "Q-14", "Q-15", "Q-17") for r in crow), sorted({r["trigger_id"] for r in crow}))
check("--count-shadow counts its points and families (capped), and would_watch follows", S("sh_watch")["points"] == 7 and S("sh_watch")["would_watch"] and "Q-16" in S("sh_watch")["fired"]
      and "Q-16" not in S("sh_watch")["shadow_fired"] and S("sh_watch")["counted_shadow"] == ["Q-16"] and S("sh_plain")["points"] == 5, S("sh_watch"))
check("--count-shadow leaves an unnamed shadow sign in shadow", "Q-13" in S("s13_left")["shadow_fired"] and "Q-13" not in S("s13_left")["fired"])
code, out = run("quiet_risk.py", "--count-shadow", "Q-17", "--out", "signals/quiet/cs.candidates.jsonl")
check("Q-17 promoted counts only beside a counted sign: a shadow Q-13 does not unlock it", code == 0 and S("s17_shadow_only")["fired"] == [] and "Q-17" not in S("s17_shadow_only")["shadow_fired"]
      and not any(r["account_id"] == "s17_shadow_only" for r in load_cs()), S("s17_shadow_only"))
code, out = run("quiet_risk.py", "--count-shadow", "all", "--out", "signals/quiet/cs.candidates.jsonl")
crow = load_cs()
check("--count-shadow all counts every sign", {"Q-13", "Q-14", "Q-15", "Q-16", "Q-17"} <= {r["trigger_id"] for r in crow}, sorted({r["trigger_id"] for r in crow}))
check("Q-17 alone never counts, even with all promoted", "Q-17" not in S("s17_alone")["fired"] and not any(r["account_id"] == "s17_alone" for r in crow), S("s17_alone"))
check("Q-17 counts beside a sign from another area once promoted", "Q-17" in S("s17_with")["fired"] and S("s17_with")["points"] == 4, S("s17_with"))
check("promoted Q-13 counts 3 points in the relationship family", "Q-13" in S("s13_left")["fired"] and S("s13_left")["points"] == 3 and S("s13_left")["families"] == ["relationship"], S("s13_left"))
rc, ro = run("quiet_risk.py", "--count-shadow", "Q-99", "--out", "signals/quiet/cs.candidates.jsonl")
check("--count-shadow with an unknown id stops", rc != 0 and "STOP" in ro, ro)
CS.unlink()
run("quiet_risk.py")                                   # back to the plain run: the checks after this read its files

# ----
sm = lambda aid, q: next(r["summary"] for r in rows if r["account_id"] == aid and r["trigger_id"] == q)
check("Q-07 summary carries first and last share with dates", "92.8%" not in sm("q07", "Q-07") and "(80.0% on " in sm("q07", "Q-07") and "% on " in sm("q07", "Q-07") and " to 65.0% on " in sm("q07", "Q-07"), sm("q07", "Q-07"))
check("Q-07 detail for the fact sheet (dates, shares)", S("q07")["watch_facts"]["Q-07"]["first"]["share"] == 80.0 and S("q07")["watch_facts"]["Q-07"]["last"]["date"] == iso(7), S("q07")["watch_facts"])
check("Q-02 says when the sponsor was last in touch, with days", "was last in touch on" in sm("q02", "Q-02") and "(300 days ago)" in sm("q02", "Q-02"), sm("q02", "Q-02"))
check("Q-02 evidence date stays the contact's last activity", next(r for r in rows if r["account_id"] == "q02" and r["trigger_id"] == "Q-02")["evidence"][0]["date"] == iso(300))
q9 = next(r for r in rows if r["account_id"] == "q09" and r["trigger_id"] == "Q-09")
check("Q-09 evidence is dated by the export, never in the future; the renewal date is in the summary", all(e["date"] <= NOW.isoformat() for e in q9["evidence"]) and q9["evidence"][0]["date"] == NOW.isoformat() and "1 March 2027" in q9["summary"], q9)
check("every evidence date is on or before the run date", all(e["date"] <= NOW.isoformat() for r in rows for e in r["evidence"]))
check("duplicate email (case-insensitive) is one contact: Q-01 fires on one active contact", "Q-01" in fired("dup_email") and S("dup_email")["contacts_merged_by_email"] == 1 and len(S("dup_email")["contacts"]) == 2, S("dup_email"))
check("a contact dated after the run date is named in the Q-01 summary", "1 contact's date is after the run date and was not counted" in sm("fut_one", "Q-01")
      and any(c["after_run_date"] for c in S("fut_one")["contacts"]), sm("fut_one", "Q-01"))
NA_FUT = lambda aid, q: S(aid)["not_assessed"].get(q, "")
check("future-dated contact that would stop Q-01 or Q-06 from firing: not assessed, named, not fired",
      all(NA_FUT("fut_stop", q).startswith("contact date after the run date (") for q in ("Q-01",)) and "Q-01" not in fired("fut_stop")
      and NA_FUT("fut_q06", "Q-06").startswith("contact date after the run date (") and "Q-06" not in fired("fut_q06"), S("fut_stop"))
check("the not-assessed line names the contact", CASES["fut_stop"]["contacts"][2]["first_name"] in NA_FUT("fut_stop", "Q-01"), NA_FUT("fut_stop", "Q-01"))
check("a future-dated senior contact that would stop Q-02 is not assessed (named)", NA_FUT("fut_q02", "Q-02").startswith("contact date after the run date (") and "Q-02" not in fired("fut_q02"), S("fut_q02"))
check("a future-dated contact that changes nothing: Q-01 still fires and the summary keeps the note", "Q-01" in fired("fut_one") and "Q-01" not in S("fut_one")["not_assessed"], S("fut_one"))
check("role case and spacing are normalised (Q-02 sees it, the summary file shows it)", "Q-02" in fired("q02norm") and "(Economic Buyer)" in sm("q02norm", "Q-02")
      and "Economic Buyer" in [c["role"] for c in S("q02norm")["contacts"]], sm("q02norm", "Q-02"))
check("Q-04 fires without a climb or W-03", "Q-04" in fired("q04") and not S("q04")["set_aside"])
check("Q-04 set aside while a seat win climbs (reviewed file wins over candidates)", "Q-04" not in fired("q04_climb") and S("q04_climb")["set_aside"]["Q-04"] == "Q-04 set aside: usage climbing (W-01)", S("q04_climb"))
check("Q-04 set aside on a T-08 trend candidate", S("q04_trend")["set_aside"]["Q-04"] == "Q-04 set aside: usage climbing (T-08)", S("q04_trend"))
check("Q-04 set aside when W-03 fired", S("q04_w03")["set_aside"]["Q-04"] == "Q-04 set aside: support calmer (W-03)", S("q04_w03"))
check("a dismissed win does not set Q-04 aside", "Q-04" in fired("q04_dismissed"), S("q04_dismissed"))
check("Q-08 carries also_open when A-11 is open", next(r for r in rows if r["account_id"] == "q08open" and r["trigger_id"] == "Q-08").get("also_open") == ["A-11"] and S("q08open")["also_open"] == {"Q-08": ["A-11"]})
check("Q-08 has no also_open when A-11 was dismissed or absent", all("also_open" not in r for r in rows if r["account_id"] in ("q08noopen", "q08core") and r["trigger_id"] == "Q-08"))
# validate.py accepts doubt on a Q row and refuses a non-string
vrow = {**next(r for r in rows if r["account_id"] == "q12"), "status": "confirmed", "judgement_reason": "competitor named in the CSM note", "doubt": "the note is six months old"}
sig_file("quiet", "vt.jsonl", [vrow]); vc, vo = run("validate.py", "signals/quiet/vt.jsonl")
check("validate accepts doubt and judgement_reason on a confirmed Q row", vc == 0, vo)
sig_file("quiet", "vt.jsonl", [{**vrow, "doubt": 3}]); vc, vo = run("validate.py", "signals/quiet/vt.jsonl")
check("validate rejects a non-string doubt", vc != 0 and "doubt" in vo, vo)
(REPO / "signals/quiet/vt.jsonl").unlink()

# --account filter: one summary, the daily file is left alone
before = CAND.read_text(encoding="utf-8")
code, out = run("quiet_risk.py", "--account", "q12")
check("--account leaves the candidates file alone", code == 0 and CAND.read_text(encoding="utf-8") == before and "not written" in out, out)
check("--account unknown id stops", run("quiet_risk.py", "--account", "nope")[0] != 0)
run("quiet_risk.py")
check("deterministic: a second run is identical", CAND.read_text(encoding="utf-8") == before)
changed = [p.name for p in (REPO / "data/accounts").glob("*.json") if json.loads(p.read_text(encoding="utf-8")) != CASES[p.stem]]
check("account records untouched", not changed, changed)
# history off: Q-07 and Q-10 fall back to the record and do not crash
ENV["CSM_HISTORY"] = "0"
code, out = run("quiet_risk.py")
check("history off runs; Q-07 not assessed from an empty record", code == 0 and "Q-07" in S("q07")["not_assessed"], out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall quiet-risk checks passed")
sys.exit(1 if fails else 0)

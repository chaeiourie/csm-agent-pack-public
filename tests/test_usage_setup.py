#!/usr/bin/env python3
"""Usage-priced and monthly-export companies through the set-up interview, end to end: one set of config keys from the interview to the triggers.

  1  Veritrail (invented) is priced on API calls. In a throwaway copy of the repository the interview is answered (value shown by volume,
     the volume called "API calls", a daily export, a committed allowance, its own usage lines typed in the thresholds question). At stage d,
     BEFORE apply, setup_stack and profile_data read the CSM's own words (the in-progress answers), not the demo's. Then apply, and the daily
     usage rows per workspace (tests/fixtures/exports/sf_intercom_daily) go through ingest, metrics and the adoption triggers: the usage fall
     is flagged in the company's volume word, at the fall line the CSM typed.
  2  Quillmere (invented) counts seats and exports usage monthly. The interview's cadence answer reaches config adoption.telemetry_cadence,
     and a monthly export (tests/fixtures/exports/hubspot_zendesk_monthly) whose newest month is older than the shipped max age is not stale.

Run: python3 tests/test_usage_setup.py   (the repository itself is never written)
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures/exports"
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:900]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox", "site", "evals"}
SKIP_REL = {"data/accounts", "data/metrics", "data/history", "data/trends", "data/memory", "data/inbox_brief_pack", "signals", "apps/sentinel/state"}
tmpd = Path(tempfile.mkdtemp(prefix="usage_setup_"))
(tmpd / "feeds.json").write_text("{}", encoding="utf-8")
env = {**os.environ, "SETUP_DISCOVER_FIXTURE": str(tmpd / "feeds.json"), "CSM_TODAY": "2026-11-23", "CSM_HISTORY": "0"}

def copy(name):
    dst = tmpd / name
    def ignore(d, names):
        rel = Path(d).relative_to(ROOT)
        return {n for n in names if n in SKIP or (rel / n).as_posix() in SKIP_REL}
    shutil.copytree(ROOT, dst, ignore=ignore)
    for d in ("signals", "data/accounts", "data/metrics", "apps/sentinel"): (dst / d).mkdir(parents=True, exist_ok=True)
    h = json.loads((dst / "config/history.json").read_text(encoding="utf-8")); h["enabled"] = False; (dst / "config/history.json").write_text(json.dumps(h), encoding="utf-8")
    return dst

def run(root, *a, script="scripts/setup_interview.py"):
    r = subprocess.run([sys.executable, script, *map(str, a)], cwd=root, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr

def answer_all(root, answers, label):
    ok = True
    for qid, raw in answers:
        rc, out = run(root, "answer", qid, raw)
        if rc: check(f"{label}: answer {qid} is stored", False, out); ok = False; break
    return ok

COMMON_C = [("pillars", json.dumps([{"name": "Payments APIs", "scope": "Gateway and payment APIs", "keywords": ["api gateway", "payments api"]}])),
            ("competitors", "Gatewright"), ("competitor_details", "yes"), ("platforms", "none"), ("publications", "none"), ("own_site", "none"),
            ("feeds", "none"), ("positioning", "none"), ("brief_delivery", "monday 07:30"), ("brief_tone", "yes"), ("brief_spend", "0"), ("brief_regulated", "no")]
TAIL = [("voice", "skip"), ("edit_capture", "no"), ("spend_cap", "none"), ("brand", "default"), ("confirm", "yes")]

# ---------------------------------------------------------------- 1 a usage-priced company
r1 = copy("veritrail")
run(r1, "choose", "setup")
A1 = [("company", "Veritrail"), ("csm_name", "Ari Lund"), ("csm_email", "skip"), ("timezone", "Europe/Oslo"), ("date_order", "skip"), ("customer_countries", "skip"), ("customer_languages", "skip"),
      ("core_product", json.dumps({"name": "Veritrail Gateway", "what": "An API gateway that meters and routes payment API calls"})),
      ("addons", "none"), ("plan_tiers", "Developer, Business, Enterprise"), ("unit", "workspace"), ("live", "live/go-live"),
      ("value_basis", "volume"), ("volume_name", "API calls"), ("telemetry_cadence", "daily"), ("volume_allowance", "yes"),
      ("channel", "direct"), ("segment", "column Tier = Strategic"), ("speaker_marker", "none"), ("core_features", "routing rules, rate limits, webhooks"),
      ("ticket_categories", "yes"), ("quiet_periods", "none"), ("expiring", "none"), ("bundling_suites", "none"), ("platform_phrases", "yes"),
      ("thresholds", json.dumps({"usage.drop_pct_30d": 30}))] + COMMON_C
ok1 = answer_all(r1, A1, "usage company")
check("usage company: stages a to c answered; the next question is the approval question, before any data step", ok1 and json.loads(run(r1, "next")[1]).get("id") == "ai_approval")

# stage d, before apply: the CSM's own words are used to read their exports
inbox = r1 / "data/inbox_veritrail"; shutil.copytree(FIX / "sf_intercom_daily", inbox)
rc, out = run(r1, "data/inbox_veritrail", "--name", "veritrail", script="scripts/setup_stack.py")
st = json.loads((r1 / "config/stacks/veritrail.json").read_text(encoding="utf-8")) if (r1 / "config/stacks/veritrail.json").is_file() else {}
tel = (st.get("sources") or {}).get("telemetry") or {}
check("stage d (before apply): setup_stack says it reads with the words given so far (workspaces, live, API calls)",
      rc == 0 and "Set-up in progress for Veritrail" in out and "workspaces" in out and "API calls" in out, out[-1200:])
check("stage d: the api_calls column maps to the usage volume by the CSM's volume word", "api_calls" in json.dumps(tel), tel)
rc, out = run(r1, "data/inbox_veritrail", script="scripts/profile_data.py")
check("stage d: profile_data reads the in-progress answers, and no demo word is printed (company, unit, expiring items, add-on triggers; canonical field names such as telemetry.activated stay)",
      rc == 0 and "Set-up in progress for Veritrail" in out and not any(w in out for w in ("Tallyroot", "seats", "SSO", "SCIM", "mapping-service API key", "Customer booking")), out[-1500:])
caps = json.loads((r1 / "state/capabilities.inbox_veritrail.json").read_text(encoding="utf-8"))
check("stage d: the capability profile has no demo expiring item (none were named)", not any(u["id"] in ("A-14", "A-15", "A-16") for u in caps["use_cases"]),
      [(u["id"], u["name"]) for u in caps["use_cases"] if u["id"].startswith("A-1")])
check("stage d: config/company.json is still the demo's (nothing written before apply)", json.loads((r1 / "config/company.json").read_text(encoding="utf-8"))["profile"] == "dummy")

ok1 = answer_all(r1, [("ai_approval", "yes, approved, stored in our EU tenant"), ("connect", json.dumps({"status": "done", "inbox": "data/inbox_veritrail", "stack": "veritrail", "history": "off", "ai_approved": "yes", "use_cases": "9 in full, 4 with limits, 27 not assessed"}))] + TAIL, "usage company")
rc, out = run(r1, "apply"); check("usage company: apply writes the set-up", ok1 and rc == 0, out[-1500:])
check("apply's report of what still names the demo is empty: 'nothing found'", "(the guarded files are listed separately below): nothing found" in out, out[out.find("What still names"):][:900])
res1 = json.loads((r1 / "config/resources.json").read_text(encoding="utf-8"))["resources"]; dc1 = (r1 / "config/data_contract.json").read_text(encoding="utf-8")
check("config/resources.json holds entries for this company's own features (no link yet), none of the demo's", res1 and all(r["url"] == "" and r.get("link_needed") for r in res1)
      and any("routing rules" in r["title"] for r in res1) and not any(w in json.dumps(res1) for w in ("crew", "SSO", "Route planning", "tallyroot")), [r["title"] for r in res1])
check("config/data_contract.json no longer carries the demo's expiring items or product-named aliases", not any(w in dc1 for w in ("accounting_sync_expiry", "SCIM", "Dispatch_Version", "accounting-sync connection")))
c = json.loads((r1 / "config/company.json").read_text(encoding="utf-8"))
check("apply writes ONE set of keys: usage.volume_unit, usage.value_basis, usage.has_allowance, usage.drop_pct_30d, adoption.telemetry_cadence, plan_tiers",
      c.get("usage") == {"volume_unit": "API calls", "value_basis": "volume", "has_allowance": True, "drop_pct_30d": 30} and c["adoption"].get("telemetry_cadence") == "daily"
      and c.get("plan_tiers") == ["Developer", "Business", "Enterprise"] and not {"volume_name", "volume_has_allowance", "value_basis"} & set(c["unit"]) and "usage_cadence" not in c["adoption"],
      {"usage": c.get("usage"), "unit": c.get("unit"), "cad": c["adoption"].get("telemetry_cadence")})
check("no other number moved: the shipped 30-day fall line is unchanged", c["adoption"]["drop_points_30d"] == json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))["adoption"]["drop_points_30d"])

adp = json.loads((r1 / "config/adapters.json").read_text(encoding="utf-8"))
check("apply records where the exports are (config/adapters.json inbox, and the confirmed stack), and says so", (r1 / adp["inbox"]).is_dir() and adp.get("stack") == "veritrail"
      and "your exports folder is recorded as" in out, (adp.get("inbox"), adp.get("stack")))
rc_i, out_i = run(r1, script="scripts/ingest.py")
check("after apply a plain ingest.py (what the agents run) reads the recorded folder, never 'no account export found'", rc_i == 0 and f"from {adp['inbox']}" in out_i, out_i[-500:])
src = "data/inbox" if (r1 / "data/inbox/_stack").is_file() or (r1 / "data/inbox/product_usage_daily.csv").is_file() else "data/inbox_veritrail"
for label, script, args in (("stack", "setup_stack.py", [src, "--name", "veritrail", "--force"]), ("ingest", "ingest.py", [src]), ("metrics", "compute_metrics.py", []),
                            ("adoption", "adoption_triggers.py", ["--force"])):
    rc, out = run(r1, *args, script=f"scripts/{script}")
    check(f"usage company after apply: {label} runs", rc == 0, out[-800:])
    if label == "adoption": ad_out = out
day = "2026-11-23"
ad = [json.loads(l) for f in sorted((r1 / "signals/adoption").glob("*.candidates.jsonl")) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
fall = [s for s in ad if s["trigger_id"] == "A-04" and s["account_id"] == "001X00000VRT001"]
check("the usage fall is flagged in the company's volume word (API calls), at the line the CSM typed (usage.drop_pct_30d)",
      fall and "API calls fell" in fall[0]["summary"] and "usage.drop_pct_30d" in json.dumps(fall[0]), [(s["trigger_id"], s["account_id"], s["summary"]) for s in ad])
met = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (r1 / "data/metrics").glob("*.json")}
check("the daily usage export is not stale", met and not any(m.get("telemetry_stale") or m.get("usage_stale") for m in met.values()))
check("the usage-growth win stays off without a rise line (none was typed; none is proposed)", "no threshold confirmed" in ad_out, ad_out[-400:])

# ---------------------------------------------------------------- 2 a seat company with a monthly usage export
r2 = copy("quillmere")
run(r2, "choose", "setup")
A2 = [("company", "Quillmere"), ("csm_name", "Bo Ferris"), ("csm_email", "skip"), ("timezone", "Europe/Lisbon"), ("date_order", "skip"), ("customer_countries", "skip"), ("customer_languages", "skip"),
      ("core_product", json.dumps({"name": "Quillmere Payroll", "what": "Payroll and payslips for small firms"})),
      ("addons", "none"), ("plan_tiers", "none"), ("unit", "seat"), ("live", "active/activation"), ("value_basis", "units"), ("telemetry_cadence", "monthly"),
      ("channel", "direct"), ("segment", "column Account tier = Strategic"), ("speaker_marker", "none"), ("core_features", "payslips, tax filing"),
      ("ticket_categories", "yes"), ("quiet_periods", "none"), ("expiring", json.dumps([{"name": "Bank connection certificate", "column": "Bank Cert Expiry"}])), ("bundling_suites", "none"),
      ("platform_phrases", "yes"), ("thresholds", "yes")] + COMMON_C
ok2 = answer_all(r2, A2, "monthly company")
shutil.copytree(FIX / "hubspot_zendesk_monthly", r2 / "data/inbox_quillmere")
rc, out = run(r2, "data/inbox_quillmere", "--name", "quillmere", script="scripts/setup_stack.py")
rc_p, out_p = run(r2, "data/inbox_quillmere", script="scripts/profile_data.py")
uc2 = {u["id"]: u for u in json.loads((r2 / "state/capabilities.inbox_quillmere.json").read_text(encoding="utf-8"))["use_cases"]}
check("stage d: the expiring item the CSM named is the A-14 use case, reading their column; the demo's three are not listed",
      uc2.get("A-14", {}).get("name", "").startswith("Bank connection certificate") and "bank_connection_certificate_expiry" in json.dumps(uc2["A-14"]) and not {"A-15", "A-16"} & set(uc2)
      and "SSO" not in out_p, (uc2.get("A-14"), out_p[-600:]))
check("stage d: the cadence answer is already used (no 'to confirm: the usage export looks monthly' once the CSM said monthly)", rc == 0 and "looks monthly" not in out, out[-800:])
ok2 = ok2 and answer_all(r2, [("ai_approval", "yes, approved, stored in our EU tenant"), ("connect", json.dumps({"status": "done", "inbox": "data/inbox_quillmere", "stack": "quillmere", "history": "off", "ai_approved": "yes", "use_cases": "9 in full, 4 with limits, 27 not assessed"}))] + TAIL, "monthly company")
rc, out = run(r2, "apply"); check("monthly company: apply writes the set-up", ok2 and rc == 0, out[-1500:])
c2 = json.loads((r2 / "config/company.json").read_text(encoding="utf-8"))
dc2 = json.loads((r2 / "config/data_contract.json").read_text(encoding="utf-8")); res2 = json.loads((r2 / "config/resources.json").read_text(encoding="utf-8"))["resources"]
check("the company's own expiring item is written into the data contract (its field, its column) and gets a resource entry for its renewal play",
      dc2["sources"]["gs_company"]["fields"].get("bank_connection_certificate_expiry", {}).get("aliases") == ["Bank Cert Expiry"]
      and [u["name"] for u in dc2["use_cases"] if u["id"] in ("A-14", "A-15", "A-16")] == ["Bank connection certificate expired or expiring"]
      and any(r["topics"] == ["bank-connection-certificate-renewal"] for r in res2), [r["id"] for r in res2])
check("the cadence answer reaches adoption.telemetry_cadence; a seat company has no usage block", c2["adoption"].get("telemetry_cadence") == "monthly" and "usage" not in c2, c2["adoption"])
src = "data/inbox" if (r2 / "data/inbox/usage_active_users.csv").is_file() else "data/inbox_quillmere"
for label, script, args in (("stack", "setup_stack.py", [src, "--name", "quillmere", "--force"]), ("ingest", "ingest.py", [src]), ("metrics", "compute_metrics.py", [])):
    rc, out = run(r2, *args, script=f"scripts/{script}"); check(f"monthly company after apply: {label} runs", rc == 0, out[-800:])
met = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (r2 / "data/metrics").glob("*.json")}
shipped = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))["adoption"]["telemetry_max_age_days"]
check("the monthly export (its newest month '2026-11' still under way, so read as at the run date) is not called stale, and its max age follows the monthly cadence the CSM gave",
      met and all(m.get("telemetry_age_days") == 0 and (m.get("telemetry_max_age_days") or 0) > shipped for m in met.values()) and not any(m.get("telemetry_stale") for m in met.values()),
      {k: (m.get("telemetry_age_days"), m.get("telemetry_stale")) for k, m in met.items()})

shutil.rmtree(tmpd, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

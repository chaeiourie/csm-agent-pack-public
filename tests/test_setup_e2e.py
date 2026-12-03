#!/usr/bin/env python3
"""The set-up interview, end to end, for an invented company that is NOT the demo, and the seams it must close.

Marrowlake sells vehicle trackers (devices) that are enrolled. In a throwaway copy of the repository the scripted interview is answered
(one add-on, one expiring credential of its own with its own export column, a white-glove list, two competitors: one with a feed, one
without), `apply` is run, a small invented export set is dropped into the inbox, and the script pipeline runs on it: ingest, metrics,
the trigger families, ranking, status, board, digest, why, fact sheet, every playbook rendered, draft checks, the brief's own check and
sync_competitors. No word of the demo company (Tallyroot, Dispatch, Access, Assure, Wrenchly and the other demo vendors, seat(s),
activated, activation) may appear in anything produced, in the copy's config (the alias lists of the data contract and the stacks, which keep
many header spellings on purpose, and the three guarded files excepted) or in its playbooks; the company's own words must.
Before that: the segment rules of ingest (column and list), the expiring-dependency and segment-column aliases of the data contract, the
generators refusing to run in a copy that is not the demo, and one, two, four and no add-ons through setup_company.

Run: python3 tests/test_setup_e2e.py   (the repository itself is never written)
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:700]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import common, ingest, setup_company as sc
real = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in ("config/company.json", "config/market.json", "config/resources.json", ".gitignore")}
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "scripts"))
base_cfg = __import__("common").load_company_raw(ROOT)

# ---------------------------------------------------------------- the segment rules of ingest (pure function)
rows = [{"id": "A1", "name": "Alder Freight", "segment": "Strategic", "arr": "10"}, {"id": "A2", "name": "Birch & Sons, Ltd", "segment": "Mid-market", "arr": "9"},
        {"id": "A3", "name": "Cedar Co", "segment": "", "arr": "8"}, {"id": "A4", "name": "Dogwood", "segment": "enterprise", "arr": "7"}]
class N(list):
    def add(self, text, kind, fix_in): self.append(text)
n = N(); out = ingest.assign_segments(rows, {"rule": "column", "column": "Tier", "white_glove_values": ["Strategic", "Enterprise"]}, n)
check("segment rule column: a value in white_glove_values is white glove (case ignored), another value is scale, a blank is scale and flagged",
      {k: v[0] for k, v in out.items()} == {"A1": "white_glove", "A2": "scale", "A3": "scale", "A4": "white_glove"} and "assumed" in out["A3"][1] and any("blank" in x for x in n), (out, n))
n = N(); out = ingest.assign_segments(rows, {"rule": "column", "column": "Tier", "white_glove_values": ["Platinum"]}, n)
check("segment rule column: values that match nothing say so (every account scale, spelling to check)", all(v[0] == "scale" for v in out.values()) and any("no account has a white-glove value" in x for x in n), n)
n = N(); out = ingest.assign_segments([{**r, "segment": ""} for r in rows], {"rule": "column", "column": "Tier", "white_glove_values": ["Strategic"]}, n)
check("segment rule column: a column with no value anywhere falls back to the top-N rule (nothing assigned here)", out == {}, out)
n = N(); out = ingest.assign_segments(rows, {"rule": "list", "white_glove_accounts": ["BIRCH & SONS LTD", "A4", "Elm Holdings"]}, n)
check("segment rule list: an account id or a name (case and punctuation ignored) is white glove, every other account scale",
      {k: v[0] for k, v in out.items()} == {"A1": "scale", "A2": "white_glove", "A3": "scale", "A4": "white_glove"} and "white-glove list" in out["A2"][1], out)
check("segment rule list: a listed name that is in no account is reported", any("Elm Holdings" in x and "no account" in x for x in n), n)
check("segment rule top_n, no rule, or an empty list: the export decides (demo behaviour, top-N fallback unchanged)",
      ingest.assign_segments(rows, {"rule": "top_n", "n": 10}) == {} and ingest.assign_segments(rows, {}) == {} and ingest.assign_segments(rows, {"rule": "list", "white_glove_accounts": []}) == {})

# ---------------------------------------------------------------- the data contract follows the config (pure function)
cx = json.loads(json.dumps(base_cfg))
cx["adoption"]["expiring_dependencies"] = [{"id": "A-14", "name": "Gateway certificate", "field": "gateway_certificate_expiry", "playbook": "gateway-certificate-renewal",
                                            "column": "Gateway Cert Expiry", "aliases": ["Gateway Cert Expiry"]},
                                           {"id": "A-15", "name": "mapping-service API key", "field": "maps_key_expiry", "playbook": "maps-key-renewal", "column": "Token Valid Until"}]
cx["segment"] = {"rule": "column", "column": "Coverage Band", "white_glove_values": ["Gold"]}
ct = common.contract(cx); gsf = ct["sources"]["gs_company"]["fields"]
check("expiring dependencies: the CSM's own export column is an alias of its field (a new field, and a field the contract already knew)",
      gsf["gateway_certificate_expiry"]["aliases"][:2] == ["gateway_certificate_expiry", "Gateway Cert Expiry"] and gsf["maps_key_expiry"]["aliases"][0] == "maps_key_expiry" and "Token Valid Until" in gsf["maps_key_expiry"]["aliases"]
      and "Maps_API_Key_Expiry__gc" in gsf["maps_key_expiry"]["aliases"], {k: gsf[k]["aliases"] for k in ("gateway_certificate_expiry", "maps_key_expiry")})
check("segment rule column: the CSM's column is the first alias of account.segment", ct["sources"]["account"]["fields"]["segment"]["aliases"][0] == "Coverage Band"
      and "Segment__c" in ct["sources"]["account"]["fields"]["segment"]["aliases"])
check("the shipped demo contract is unchanged by all this (same use case ids, no extra alias)", [u["id"] for u in common.contract(base_cfg)["use_cases"]] == [u["id"] for u in common.contract({**base_cfg, "segment": {}})["use_cases"]]
      and ct["sources"]["account"]["fields"]["segment"]["aliases"][1:] == common.contract(base_cfg)["sources"]["account"]["fields"]["segment"]["aliases"])

# ---------------------------------------------------------------- one, two, four and no add-ons through setup_company
NAMES = ["Alpha", "Bravo", "Charlie", "Delta"]
CATS = ["password_login", "security_compliance", "integration_setup", "release_updates"]
example = json.loads((ROOT / "config/company_answers.example.json").read_text(encoding="utf-8"))
def answers_with(n_addons):
    a = json.loads(json.dumps(example)); core = a["core_product"]
    a["addons"] = [{"name": f"Brindlemark {NAMES[i]}", "ticket_category": CATS[i], "about": f"The {NAMES[i].lower()} extra"} for i in range(n_addons)]
    for c in a["competitors"]: c["competes_with"] = [core]
    return a
kit = Path(tempfile.mkdtemp())
for n_add in (0, 1, 2, 4):
    a = answers_with(n_add); errs = sc.validate(a, base_cfg)
    new, _ = sc.build(a, base_cfg); trig = sc.ticket_triggers(new["expansion"]); ids = [t for t, _ in trig]; plays = [r["play"] for _, r in trig]
    check(f"{n_add} add-on(s): validates, one expansion trigger per add-on ({', '.join(ids) or 'none'}), thresholds unchanged",
          not errs and ids == sc.TICKET_TRIGGER_IDS[:n_add] and not sc.moved_numbers(base_cfg, new, {}), (errs, ids, sc.moved_numbers(base_cfg, new, {})))
    check(f"{n_add} add-on(s): buyer_titles and promotional_plays hold exactly the new pitch plays, no demo one, every other play kept",
          all(p in new["expansion"]["buyer_titles"] and p in new["expansion"]["promotional_plays"] for p in plays)
          and "access-pitch" not in new["expansion"]["buyer_titles"] and "assure-pitch" not in new["expansion"]["promotional_plays"]
          and {"licence-true-up", "new-entity", "plan-consolidation"} <= set(new["expansion"]["buyer_titles"]), json.dumps(new["expansion"]["buyer_titles"])[:300])
    hp = new["health"]["expansion"]
    check(f"{n_add} add-on(s): every ticket trigger counts in the account status (points and customer evidence), at the first trigger's value; no shipped number moved",
          all(hp["points"].get(t) == base_cfg["health"]["expansion"]["points"]["E-02"] and t in hp["customer_evidence_triggers"] for t in ids)
          and all(hp["points"][k] == v for k, v in base_cfg["health"]["expansion"]["points"].items()), json.dumps(hp)[:300])
    root = kit / f"copy{n_add}"; shutil.copytree(ROOT / "playbooks", root / "playbooks"); shutil.copytree(ROOT / "config", root / "config", ignore=shutil.ignore_patterns("__pycache__"))
    created, removed, unused = sc.write_playbooks(new, base_cfg, archive=root / "demo/playbooks", root=root)
    check(f"{n_add} add-on(s): one pitch playbook per add-on is created from the template and named like the play, the demo's two are archived",
          sorted(created) == sorted(plays) and all((root / "playbooks" / f"{p}.md").is_file() and (root / "playbooks" / f"{p}.md").read_text(encoding="utf-8").startswith(f"# {p}: ") for p in plays)
          and {"access-pitch", "assure-pitch"} <= set(removed) and (root / "demo/playbooks/access-pitch.md").is_file() and not (root / "playbooks/access-pitch.md").exists(), (created, removed))
    check(f"{n_add} add-on(s): the template's [[tokens]] are all replaced", not any("[[" in (root / "playbooks" / f"{p}.md").read_text(encoding="utf-8") for p in plays))
    # the pipeline on the demo's exports under this config: the contract, the use cases and the triggers follow it
    run_root = kit / f"run{n_add}"
    for d in ("scripts", "config", "playbooks", "schemas", "data/inbox"): shutil.copytree(ROOT / d, run_root / d, ignore=shutil.ignore_patterns("__pycache__"))
    (run_root / "config/company.json").write_text(json.dumps(new, indent=2), encoding="utf-8"); sc.write_playbooks(new, base_cfg, root=run_root)
    def rr(*args): r = subprocess.run([sys.executable, *args], cwd=run_root, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
    rc1, o1 = rr("scripts/ingest.py"); rc2, _ = rr("scripts/compute_metrics.py"); rc3, o3 = rr("scripts/cluster_tickets.py", "prelabel"); rc4, o4 = rr("scripts/expansion_triggers.py", "--force")
    caps = {u["id"]: u for u in json.loads((run_root / "state/capabilities.json").read_text(encoding="utf-8"))["use_cases"]}
    pat = {t for t in ids if t in caps}
    check(f"{n_add} add-on(s): ingest, metrics, ticket labels and the expansion triggers run under the new config", rc1 == rc2 == rc3 == rc4 == 0, (o1 + o3 + o4)[-500:])
    check(f"{n_add} add-on(s): the capability profile has one ticket-pattern use case per trigger and names each add-on", pat == set(ids) and all(any(r["product"] in caps[t]["name"] for _, r in trig if _ == t) for t in ids), (pat, ids))
    day = new["today_override"]; cands = [json.loads(l) for l in (run_root / f"signals/expansion/{day}.candidates.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    fired = {c["trigger_id"] for c in cands if c["trigger_id"] in ids}
    check(f"{n_add} add-on(s): every ticket-pattern candidate belongs to a trigger of this company and names its own add-on and play",
          all(c["trigger_id"] in ids for c in cands if c.get("product") and c["trigger_id"] not in ("E-01", "E-05", "E-06", "E-07")) and
          all(c["product"] == dict(trig)[c["trigger_id"]]["product"] and c["recommended_play"] == dict(trig)[c["trigger_id"]]["play"] for c in cands if c["trigger_id"] in ids), str(fired))
    rc, o = rr("scripts/check_playbooks.py"); check(f"{n_add} add-on(s): check_playbooks passes (every named play has a file)", rc == 0, o[-300:])
shutil.rmtree(kit, ignore_errors=True)

# ---------------------------------------------------------------- the set-up copy
SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox"}
SKIP_REL = {"data/accounts", "data/metrics", "data/history", "data/trends", "data/memory", "apps/sentinel/state", "data/inbox_brief_pack", "evals/runs"}
tmpd = Path(tempfile.mkdtemp()); tmp = tmpd / "repo"
def ignore(d, names):
    rel = Path(d).relative_to(ROOT)
    return {n for n in names if n in SKIP or (rel / n).as_posix() in SKIP_REL}
shutil.copytree(ROOT, tmp, ignore=ignore)
fixture = tmpd / "feeds.json"
fixture.write_text(json.dumps({"https://vanturo.example": [{"kind": "rss", "url": "https://vanturo.example/feed", "items": 9, "dated": 9, "newest": "2026-11-10", "announced": True, "sample": "Vanturo adds fuel cards"}]}), encoding="utf-8")
env = {**os.environ, "SETUP_DISCOVER_FIXTURE": str(fixture), "CSM_TODAY": "2026-11-14"}
def run(*a, script="scripts/setup_interview.py", cwd=None, inp=None):
    r = subprocess.run([sys.executable, script, *map(str, a)], cwd=cwd or tmp, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
def nxt(): return json.loads(run("next")[1])

stub = tmp / "data/inbox_marrowlake"; stub.mkdir(parents=True); (stub / "README.txt").write_text("exports go here\n", encoding="utf-8")
ANS = [
    ("company", "Marrowlake"), ("csm_name", "Jo Whitcombe"), ("csm_email", "jo.whitcombe@marrowlake.example"), ("timezone", "Europe/Dublin"), ("date_order", "skip"), ("customer_countries", "skip"), ("customer_languages", "skip"),
    ("core_product", json.dumps({"name": "Marrowlake Tracker Cloud", "what": "Vehicle tracking and management for the vehicle trackers an operator has installed", "words": ["vehicle tracking", "vehicle tracker"]})),
    ("addons", json.dumps([{"name": "Marrowlake Bulk Enrol", "what": "Guided bulk enrolment of new vehicle trackers"}])),
    ("plan_tiers", "none"), ("bundles", "none"), ("value_basis", "units"), ("unit", "device"), ("live", "enrolled/enrolment"), ("telemetry_cadence", "weekly"), ("channel", "direct"), ("segment", "list: Hollin Haulage, MR-003"), ("speaker_marker", "(Marrowlake)"),
    ("core_features", "live tracking, trip reports, driver scoring"), ("ticket_categories", json.dumps([{"name": "enrolment", "definition": "Devices that will not enrol, go missing or stay pending", "keywords": ["enrol"]}, {"name": "How-to", "definition": "How to do something; no fault", "keywords": ["how do", "how to"]}, {"name": "Billing", "definition": "Invoices and contracts", "keywords": ["invoice"]}])),
    ("addon_categories", json.dumps({"Marrowlake Bulk Enrol": "enrolment"})),
    ("quiet_periods", "none"), ("expiring", json.dumps([{"name": "Telematics gateway certificate", "column": "Gateway Cert Expiry"}])),
    ("bundling_suites", "none"), ("platform_phrases", "built into the carrier portal, comes with our telematics suite"), ("thresholds", "yes"),
    ("pillars", json.dumps([{"name": "Vehicle tracking", "scope": "Tracker management", "keywords": ["tracker", "telematics", "depot"]}])),
    ("competitors", "Vanturo (vanturo.example), Pellwick"),
    ("competitor_details", json.dumps({"Vanturo": {"aliases": ["Van Turo"], "competes_with": ["Marrowlake Tracker Cloud"], "tier": "primary", "pillar": "vehicle_tracking"},
                                       "Pellwick": {"competes_with": ["Marrowlake Tracker Cloud"], "tier": "watch", "pillar": "vehicle_tracking"}})),
    ("platforms", "none"), ("publications", "none"), ("own_site", "none"), ("feeds", json.dumps({"Vanturo": ["https://vanturo.example/feed"]})), ("positioning", "none"),
    ("brief_delivery", "monday 07:30"), ("brief_tone", "yes"), ("brief_spend", "yes"), ("brief_regulated", "no"),
    ("ai_approval", "yes, approved, stored in our EU tenant"), ("connect", json.dumps({"status": "done", "inbox": "data/inbox_marrowlake", "stack": "salesforce-gainsight", "history": "off", "ai_approved": "yes", "use_cases": "9 in full, 4 with limits, 27 not assessed"})),
    ("voice", "skip"), ("edit_capture", "no"), ("spend_cap", "none"), ("brand", "default"), ("confirm", "yes")]
ok = True
for qid, raw in ANS:
    q = nxt() if qid not in ("brief_tone", "platform_phrases") else {"id": qid}      # these three are defaults, not asked (si.DEFAULTED)
    if q["id"] != qid: check(f"the interview asks {qid} next", False, q["id"]); ok = False; break
    rc, out = run("answer", qid, raw)
    if rc: check(f"answer {qid} is stored", False, out); ok = False; break
check(f"all {len(ANS)} questions of the interview answered in order (one add-on, one expiring credential, a white-glove list, two competitors)", ok and len(ANS) == 45 and nxt().get("done"))
rc, out = run("apply"); check("apply writes the set-up", rc == 0 and "WRITE" in out, out[-1500:])
check("apply regenerates docs/SETUP_GUIDE.md in the copy (WI-51)", "docs/SETUP_GUIDE.md: regenerated" in out and (tmp / "docs/SETUP_GUIDE.md").read_text(encoding="utf-8") != (ROOT / "docs/SETUP_GUIDE.md").read_text(encoding="utf-8"), out[-900:])
rc, _ = run("is-demo"); check("the copy is no longer the demo", rc != 0)
c = __import__("common").load_company_raw(tmp); m = json.loads((tmp / "config/market.json").read_text(encoding="utf-8"))

# apply: the expiring dependency, its playbook, the pitch playbook, the segment rule, the resources
dep = c["adoption"]["expiring_dependencies"][0]
check("the expiring credential is written with its field, column, aliases and a renewal play of its own",
      dep == {"id": "A-14", "name": "Telematics gateway certificate", "field": "telematics_gateway_certificate_expiry", "playbook": "telematics-gateway-certificate-renewal",
              "column": "Gateway Cert Expiry", "aliases": ["Gateway Cert Expiry"]} and len(c["adoption"]["expiring_dependencies"]) == 1, dep)
check("the renewal playbook was created from the template and is in the company's words",
      (tmp / "playbooks/telematics-gateway-certificate-renewal.md").is_file() and "Telematics gateway certificate" in (tmp / "playbooks/telematics-gateway-certificate-renewal.md").read_text(encoding="utf-8")
      and "[[" not in (tmp / "playbooks/telematics-gateway-certificate-renewal.md").read_text(encoding="utf-8"))
check("the demo's three renewal playbooks and two pitch playbooks are gone from playbooks/ and kept in demo/playbooks",
      all(not (tmp / "playbooks" / f"{p}.md").exists() and (tmp / "demo/playbooks" / f"{p}.md").is_file() for p in ("accounting-sync-renewal", "payroll-key-renewal", "maps-key-renewal", "access-pitch", "assure-pitch")))
check("one add-on: one ticket-pattern trigger (E-02) with its own pitch play, no E-03, and a playbook of that name",
      [(t, r["product"], r["category"], r["play"]) for t, r in sc.ticket_triggers(c["expansion"])] == [("E-02", "Marrowlake Bulk Enrol", "enrolment", "bulk-enrol-pitch")]
      and "E-03" not in c["expansion"] and (tmp / "playbooks/bulk-enrol-pitch.md").is_file() and c["expansion"]["promotional_plays"][0] == "bulk-enrol-pitch" and "bulk-enrol-pitch" in c["expansion"]["buyer_titles"])
check("the segment rule is the CSM's list", c["segment"].get("rule") == "list" and c["segment"]["white_glove_accounts"] == ["Hollin Haulage", "MR-003"], c["segment"])
rs = json.loads((tmp / "config/resources.json").read_text(encoding="utf-8"))["resources"]
check("config/resources.json: no demo link is left; every entry has an empty url and says to add your own link",
      rs and all(r["url"] == "" and "add your own link" in r["link_needed"] for r in rs) and "tallyroot" not in (tmp / "config/resources.json").read_text(encoding="utf-8").lower(), rs[:1])
mf = json.loads((tmp / "demo/MANIFEST.json").read_text(encoding="utf-8"))
check("the demo's manifest records the archived playbooks and the generated ones (so the checks can restore the demo)",
      {"access-pitch.md", "assure-pitch.md", "accounting-sync-renewal.md"} <= set(mf["playbooks"]) and set(mf["generated_playbooks"]) == {"bulk-enrol-pitch", "telematics-gateway-certificate-renewal"}, mf)

# the exports, dropped into the set-up copy's inbox (default tool shape, the company's own words)
inbox = tmp / "data/inbox"
def w(rel, text): p = inbox / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
w("salesforce/accounts.csv", "Id,Name,Type,Industry,BillingCountry,Website,NumberOfEmployees,OwnerName,ARR__c,CurrencyIsoCode,Contract_Start_Date__c,Contract_End_Date__c,Contract_Term_Months__c,Auto_Renew__c,Channel_Model__c,Contract_Year__c\n"
  "MR-001,Hollin Haulage,Customer,Haulage,United Kingdom,https://www.hollinhaulage.example,900,Pat Ng (AE),120000,GBP,2025-02-01,2027-02-01,12,false,direct,1\n"
  "MR-002,Pennine Couriers,Customer,Couriers,United Kingdom,https://www.penninecouriers.example,300,Pat Ng (AE),64000,GBP,2024-05-01,2027-05-01,12,false,direct,1\n"
  "MR-003,Dunmore Cold Chain,Customer,Cold chain,Ireland,https://www.dunmorecoldchain.example,450,Pat Ng (AE),88000,EUR,2024-09-01,2027-09-01,12,false,direct,1\n"
  "MR-004,Eskdale Taxis,Customer,Taxis,United Kingdom,https://www.eskdaletaxis.example,120,Pat Ng (AE),30000,GBP,2025-06-01,2027-06-01,12,false,direct,1\n")
w("salesforce/contacts.csv", "Id,AccountId,FirstName,LastName,Title,Email,Role__c,Status__c,LastActivityDate\n"
  "C1,MR-001,Ivy,Marsh,Transport Manager,ivy.marsh@hollinhaulage.example,Champion,Active,2026-11-02\nC2,MR-002,Owen,Tate,Operations Manager,owen.tate@penninecouriers.example,Champion,Active,2026-11-05\n"
  "C3,MR-003,Rhona,Keane,Head of Logistics,rhona.keane@dunmorecoldchain.example,Champion,Active,2026-11-03\nC4,MR-004,Ewan,Pryce,Owner,ewan.pryce@eskdaletaxis.example,Economic Buyer,Active,2026-11-01\n")
w("salesforce/subscriptions.csv", "Id,AccountId,Product,Quantity,Unit,StartDate,EndDate,ARR\nS1,MR-001,Marrowlake Tracker Cloud,400,device,2025-02-01,2027-02-01,120000\n"
  "S2,MR-002,Marrowlake Tracker Cloud,300,device,2024-05-01,2027-05-01,64000\nS3,MR-003,Marrowlake Tracker Cloud,250,device,2024-09-01,2027-09-01,88000\nS4,MR-004,Marrowlake Tracker Cloud,80,device,2025-06-01,2027-06-01,30000\n")
w("gainsight/company.csv", "Gsid,SFDC_Account_Id,Name,Lifecycle_Stage,Status,CSM,Overall_Health_Score,Last_Touch_Date,Next_Renewal_Date,Gateway Cert Expiry\n"
  "G1,MR-001,Hollin Haulage,Mature,Active,Jo Whitcombe,70,2026-11-02,2027-02-01,\nG2,MR-002,Pennine Couriers,Mature,Active,Jo Whitcombe,80,2026-11-05,2027-05-01,\n"
  "G3,MR-003,Dunmore Cold Chain,Mature,Active,Jo Whitcombe,75,2026-11-03,2027-09-01,2026-11-28\nG4,MR-004,Eskdale Taxis,Growth,Active,Jo Whitcombe,60,2026-11-01,2027-06-01,\n")
w("telemetry/device_counts.csv", "snapshot_date,account_id,licensed_devices,enrolled_devices,active_30d_devices\n"
  "2026-10-10,MR-001,400,300,260\n2026-11-12,MR-001,400,200,150\n2026-10-10,MR-002,300,285,270\n2026-11-12,MR-002,300,290,275\n"
  "2026-10-10,MR-003,250,240,230\n2026-11-12,MR-003,250,242,231\n2026-10-10,MR-004,80,70,60\n2026-11-12,MR-004,80,71,60\n")
w("telemetry/feature_usage.csv", "as_of,account_id,product,feature,in_use,events_30d\n2026-11-13,MR-001,Marrowlake Tracker Cloud,live_tracking,true,500\n2026-11-13,MR-001,Marrowlake Tracker Cloud,trip_reports,false,0\n"
  "2026-11-13,MR-002,Marrowlake Tracker Cloud,live_tracking,true,900\n2026-11-13,MR-002,Marrowlake Tracker Cloud,trip_reports,true,300\n")
w("tickets/cases.csv", "CaseNumber,AccountId,CreatedDate,ClosedDate,Priority,Status,Product,Subject,Description,ContactEmail\n" + "".join(
  f"{9000 + i},MR-002,{d},{d},P3,Closed,Marrowlake Tracker Cloud,{s},{s},{e}\n" for i, (d, s, e) in enumerate([
      ("2026-09-02", "Tracker will not enrol after install", "owen.tate@penninecouriers.example"), ("2026-09-20", "Devices missing after bulk enrolment", "dee.lowe@penninecouriers.example"),
      ("2026-10-05", "New vans not enrolling", "owen.tate@penninecouriers.example"), ("2026-10-18", "Enrolment stuck at pending for ten trackers", "sam.rudd@penninecouriers.example"),
      ("2026-10-29", "Cannot enrol spare trackers", "dee.lowe@penninecouriers.example"), ("2026-11-08", "Enrolment of the new depot vans fails", "owen.tate@penninecouriers.example")])))
w("transcripts/index.csv", "call_id,account_id,date,title,attendees,language\ncall-1,MR-004,2026-11-09,Check-in,ewan.pryce@eskdaletaxis.example; jo.whitcombe@marrowlake.example,en\n")
w("transcripts/call-1.txt", "Jo Whitcombe (Marrowlake): How is the vans doing?\nEwan Pryce (Customer): Fine. We are looking at Vanturo though, they quoted us less for the same trackers.\nJo Whitcombe (Marrowlake): Understood.\n")

# the pipeline
outputs = {}
def step(label, script, *args, ok=True):
    rc, out = run(*args, script=f"scripts/{script}"); outputs[label] = out
    check(f"pipeline: {label} runs on the invented exports", (rc == 0) == ok, out[-500:]); return out
step("ingest", "ingest.py"); step("metrics", "compute_metrics.py"); step("trends", "compute_trends.py"); step("trend candidates", "trend_triggers.py"); step("account memory", "account_history.py")
accs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/accounts").glob("*.json")}
check("ingest honours the list rule: Hollin Haulage (by name) and MR-003 (by id) are white glove, the others scale, each labelled with its source",
      {k: v["segment"] for k, v in accs.items()} == {"MR-001": "white_glove", "MR-002": "scale", "MR-003": "white_glove", "MR-004": "scale"} and "list" in accs["MR-001"]["segment_source"], {k: (v["segment"], v["segment_source"]) for k, v in accs.items()})
caps = json.loads((tmp / "state/capabilities.json").read_text(encoding="utf-8")); uc = {u["id"]: u for u in caps["use_cases"]}
check("the CSM's own expiry column (Gateway Cert Expiry) maps at ingest: A-14 is a use case of this company and runs in full",
      uc["A-14"]["name"].startswith("Telematics gateway certificate expired or expiring") and uc["A-14"]["status"] in ("active", "degraded") and not uc["A-14"]["missing_required"] and not ({"A-15", "A-16"} & set(uc)), uc.get("A-14"))
check("the capability profile has the one add-on's ticket-pattern use case (E-02) and no E-03", "ticket pattern without Marrowlake Bulk Enrol" in uc["E-02"]["name"] and "E-03" not in uc, uc.get("E-02"))
met3 = json.loads((tmp / "data/metrics/MR-003.json").read_text(encoding="utf-8"))
check("metrics: the credential's days to expiry are read from the CSM's column", met3.get("telematics_gateway_certificate_days_to_expiry") == 14, {k: v for k, v in met3.items() if "expiry" in k})
step("adoption candidates", "adoption_triggers.py", "--force"); step("risk candidates", "compute_risk.py", "candidates", "--force"); step("ticket labels", "cluster_tickets.py", "prelabel")
step("expansion candidates", "expansion_triggers.py", "--force"); step("win candidates", "win_triggers.py"); step("quiet-risk candidates", "quiet_risk.py")
for k in ("adoption", "risk", "expansion"): subprocess.run([sys.executable, "scripts/presettle.py", k], cwd=tmp, capture_output=True, text=True, env=env)
day = "2026-11-14"
def cands(kind): return [json.loads(l) for l in (tmp / f"signals/{kind}/{day}.candidates.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
adopt, risk, exp = cands("adoption"), cands("risk"), cands("expansion")
for kind in ("adoption", "risk", "expansion"):       # the analysts' stand-in: every standard candidate confirmed unchanged, then the rule-settled rows
    rows_ = cands(kind); out_ = [{**{k: v for k, v in r.items() if k not in ("tier", "decision")}, "status": "confirmed"} for r in rows_ if r.get("tier") == "standard" and r["trigger_id"] != "X-NOTE"]
    out_ += [{**{k: v for k, v in r.items() if k not in ("tier", "decision")}, "status": "dismissed", "judgement_reason": "test stand-in"} for r in rows_ if r["trigger_id"] == "X-NOTE"]
    (tmp / f"signals/{kind}/{day}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in out_), encoding="utf-8")
    subprocess.run([sys.executable, "scripts/presettle.py", "merge", kind], cwd=tmp, capture_output=True, text=True, env=env)
a14 = [s for s in adopt if s["trigger_id"] == "A-14"]
check("A-14 fires for MR-003 in the company's own words and names the renewal play made for it",
      a14 and a14[0]["account_id"] == "MR-003" and "telematics gateway certificate" in a14[0]["summary"].lower() and a14[0]["recommended_play"] == "telematics-gateway-certificate-renewal", [s["summary"] for s in a14])
check("the adoption triggers speak of enrolment, not activation", any("enrol" in s["summary"].lower() for s in adopt) and not any("activat" in s["summary"].lower() for s in adopt), [s["summary"] for s in adopt][:3])
e02 = [s for s in exp if s["trigger_id"] == "E-02"]
check("E-02 fires for MR-002 (six enrolment tickets) and pitches the one add-on with its own play", e02 and e02[0]["account_id"] == "MR-002" and e02[0]["product"] == "Marrowlake Bulk Enrol" and e02[0]["recommended_play"] == "bulk-enrol-pitch" and not any(s["trigger_id"] == "E-03" for s in exp), [(s["trigger_id"], s["account_id"]) for s in exp] or outputs["ticket labels"][-600:] + outputs["expansion candidates"][-600:])
check("a call that names the competitor Vanturo is picked up (Eskdale Taxis)", any("Vanturo" in json.dumps(s) and s["account_id"] == "MR-004" for s in risk), [(s["trigger_id"], s["account_id"]) for s in risk])
step("risk score", "compute_risk.py", "score"); step("rank", "rank_actions.py"); step("health", "health_status.py", "--md"); step("board", "build_board.py"); step("digest", "scribe.py", "--dry")
step("why", "why.py", "Pennine Couriers"); step("fact sheet", "fact_sheet.py", "--account", "MR-002"); step("playbook check", "check_playbooks.py")
for f in sorted((tmp / "signals").rglob("*.jsonl")):
    if f.name.endswith(".candidates.jsonl") or "/trend/" in str(f) or "/quiet/" in str(f) or "/wins/" in str(f): continue
    rc, out = run(str(f.relative_to(tmp)), script="scripts/validate.py"); check(f"validate.py: {f.relative_to(tmp)}", rc == 0, out[-300:])
rc, out = run(script="scripts/validate_outputs.py"); outputs["validate_outputs"] = out; check("validate_outputs.py: everything the run produced is valid", rc == 0, out[-600:])
plays = sorted(p.stem for p in (tmp / "playbooks").glob("*.md"))
for pl in plays: step(f"render {pl}", "render_playbook.py", pl)
pitch = outputs["render bulk-enrol-pitch"]; ren = outputs["render telematics-gateway-certificate-renewal"]
check("the pitch play is filled with the add-on and the ticket category in the company's words (enrolment)", "Marrowlake Bulk Enrol" in pitch and "enrolment" in pitch and "{{addon" not in pitch and "{{first_name}}" not in pitch, pitch[:300])
check("the renewal play names the credential, the core product and the company", "Telematics gateway certificate" in ren and "Marrowlake Tracker Cloud" in ren and "Marrowlake" in ren and "Subject:" not in ren, ren[:300])
check("a play that counts units says devices and enrolled", "devices" in outputs["render stale-units"] and "enrolled" in outputs["render stale-units"])
board = (tmp / "site/board.html").read_text(encoding="utf-8")
check("the board names the company's accounts, not the demo's, and says device", "Pennine Couriers" in board and "Hollin Haulage" in board and "Tallyroot" not in board and "device" in board.lower())

# links: nothing from the demo can reach a customer draft
fs = outputs["fact sheet"]
check("the fact sheet offers no link: the resources have none yet, and it says so (not available)", "Resources you may link" in fs and "not available: config/resources.json has no link yet" in fs and "http" not in fs.split("Resources you may link")[1], fs[-500:])
def draft(body, stem, aid="MR-002"):
    hdr = {"to": "owen.tate@penninecouriers.example", "cc": [], "subject": "A quick check", "account_id": aid, "action_ids": [], "segment": "scale", "play": "stale-units", "message_class": "stale-units/v1/en",
           "deck": None, "facts_used": [], "web_facts": [], "assumptions": [], "csm_must_check": []}
    p = tmp / f"drafts/{day}/{aid}-{stem}.md"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text("```json\n" + json.dumps(hdr, indent=1) + "\n```\n---\n" + body, encoding="utf-8"); return p
demo_link = draft("Hi Owen,\n\nThe steps are here: https://learn.tallyroot.example/guides/reconnect-accounting-sync\n\nJo Whitcombe\nCustomer Success, Marrowlake\n", "demolink")
rc, out = run(str(demo_link.relative_to(tmp)), script="scripts/check_links.py"); check("check_links refuses a demo link in a customer draft", rc != 0 and "LINK" in out, out)
made_up = draft("Hi Owen,\n\nThe steps are here: https://help.marrowlake.example/renew-certificate\n\nJo Whitcombe\nCustomer Success, Marrowlake\n", "madeup")
rc, out = run(str(made_up.relative_to(tmp)), script="scripts/check_links.py"); check("check_links refuses a link written from memory (it is in no resource)", rc != 0 and "not in config/resources.json" in out, out)

# the brief and the competitors
rc, out = run("--validate", script="apps/sentinel/run.py"); outputs["brief validate"] = out
check("the brief's own market check passes on the written file", rc == 0 and "usable" in out, out[-500:])
check("market.json: Vanturo watched with its feed; Pellwick named as without a feed; one add-on, one category", [v["name"] for v in m["vendors"]] == ["Vanturo"] and [v["name"] for v in m["_without_feeds"]] == ["Pellwick"]
      and [p["name"] for p in m["products"]] == ["Marrowlake Tracker Cloud", "Marrowlake Bulk Enrol"], json.dumps(m)[:400])
rc, out = run("--check", script="scripts/sync_competitors.py"); outputs["sync_competitors"] = out
check("sync_competitors --check: Pellwick is 'watched, no source yet', not missing; the two lists agree; exit 0",
      rc == 0 and "B. on the competitor list, not in the market file: 0" in out and "C. named in set-up, no feed confirmed yet: 1" in out and "Pellwick" in out and "the two lists agree" in out, out)
m2 = json.loads(json.dumps(m)); m2["_without_feeds"] = []; (tmp / "m2.json").write_text(json.dumps(m2), encoding="utf-8")
rc, out = run("--check", "--registry", "m2.json", script="scripts/sync_competitors.py")
check("... without the without-feeds list the same competitor is group B (missing), exit 1", rc == 1 and "B. on the competitor list, not in the market file: 1" in out and "Pellwick" in out, out)
html = subprocess.run([sys.executable, "-c", """
import sys, json; sys.path.insert(0, 'apps/sentinel/src'); sys.path.insert(0, 'apps/sentinel/engine')
import build_site
w = {'label': 'Week', 'feeds': {'pillars': {}, 'empty': [], 'unreachable': [], 'went_empty': [], 'not_watched_yet': ['Pellwick']}, 'cards': [], 'risks': [], 'wins': [], 'battlecards': []}
print(build_site.week_body(w))
"""], cwd=tmp, capture_output=True, text=True)
check("the brief page says plainly which vendors are not watched yet (the page builder, given the market's list)", html.returncode == 0 and "Not watched yet" in html.stdout and "Pellwick" in html.stdout, (html.stdout + html.stderr)[-400:])

# the generators refuse in a copy that is not the demo
rc, out = run(script="scripts/generate_dummy_data.py"); check("generate_dummy_data.py refuses to run in a copy that is not the demo, with a plain message, and writes nothing",
      rc != 0 and "STOP" in out and "not the demo" in out and (inbox / "salesforce/accounts.csv").read_text(encoding="utf-8").startswith("Id,Name,Type") and "MR-001" in (inbox / "salesforce/accounts.csv").read_text(encoding="utf-8") and not (tmp / "data/dummy").exists(), out)
rc, out = run(script="scripts/generate_brief_pack.py"); check("generate_brief_pack.py refuses too (it builds on data/inbox)", rc != 0 and "not the demo" in out and not (tmp / "data/inbox_brief_pack").exists(), out)

# the scan: no demo word in anything produced, in the copy's config or in its playbooks
DEMO_NAMES = re.compile(r"Tallyroot|\bDispatch\b|\bAssure\b|\bAccess\b")
DEMO_UNITS = re.compile(r"\bseats?\b|\bactivat", re.I)
dm = json.loads((tmp / "demo/config/market.json").read_text(encoding="utf-8")); dc = json.loads((tmp / "demo/config/company.json").read_text(encoding="utf-8"))
vendors = sorted({v["name"] for v in dm.get("vendors") or []} | {x["name"] for x in dc.get("competitors") or []} | {p["name"] for p in dm.get("publications") or []}
                 | {k for k in dc["risk"]["keywords"]["bundling"] if k[:1].isupper()})
DEMO_VENDORS = re.compile("|".join(re.escape(v) for v in vendors if len(v) >= 4), re.I)
MASK = re.compile(r"\b(?:stale-units|usage-drop-check|activation-plan|activate-product)\b|\b\w*activation_\w+|\b\w*activated_\w+|\bday30_min_activated\b|\btelemetry\.activated\b|\bgainsight\.\w+"
                  r"|\b(?:feature_usage|data/\w+)\b|\bres-activ\w+(?:-\w+)*|\b001TR\w+|\bhttps?://\S+|\{\{[\w:]+\}\}")
CANON_VALUES = {"activation", "activated"}
def hit(s):
    s = MASK.sub(" ", s); return [m.group(0) for r in (DEMO_NAMES, DEMO_UNITS, DEMO_VENDORS) for m in r.finditer(s)]
def strings(node):
    if isinstance(node, str): yield node
    elif isinstance(node, list):
        for x in node: yield from strings(x)
    elif isinstance(node, dict):
        for v in node.values(): yield from strings(v)
def texts(p):
    t = p.read_text(errors="replace", encoding="utf-8")
    if p.suffix == ".json":
        try:
            j = json.loads(t)
            if p.name == "market.json": j = {k: v for k, v in j.items() if k != "scoring"}      # the brief's matching words (per-seat pricing), as shipped and never changed by set-up
            return list(strings(j))
        except ValueError: return [t]
    if p.suffix == ".jsonl":
        out = []
        for l in t.splitlines():
            try: out += list(strings(json.loads(l)))
            except ValueError: out.append(l)
        return out
    return [t]
produced = []
for base in ("data/accounts", "data/metrics", "data/trends", "data/memory", "signals", "actions", "state", "site", "drafts"):
    produced += [p for p in sorted((tmp / base).rglob("*")) if p.is_file() and p.suffix in (".json", ".jsonl", ".md", ".html", ".txt", ".csv") and "superseded" not in p.parts
                 and not (base == "state" and "setup" in p.parts)]
GUARDED = {"permissions.json", "compliance.json", "do_not_contact.json"}
conf = [p for p in sorted((tmp / "config").rglob("*")) if p.is_file() and not (p.name == "company.json" and (tmp / "config/company.local.json").is_file()) and p.suffix in (".json", ".md") and p.name not in GUARDED and "stacks" not in p.parts
        and p.name not in ("data_contract.json", "company_answers.example.json", "market.example.json", "history.json")]      # history.json: word lists the task matcher reads
pbs = [p for p in sorted((tmp / "playbooks").rglob("*.md"))]
hits = []
for p in produced + conf + pbs:
    for s in texts(p):
        if s.strip() in CANON_VALUES: continue
        for h in hit(s): hits.append(f"{p.relative_to(tmp)}: {h}")
for label, out in outputs.items():
    for h in hit(re.sub(r"allowed labels[^\n]*(?:\n  [a-z_]+: [^\n]*)*", " ", out)): hits.append(f"[{label}]: {h}")
check(f"no demo word in {len(produced)} produced files, {len(conf)} config files, {len(pbs)} playbooks or any script output", not hits, "; ".join(hits[:10]) + (f" ... {len(hits)} in all" if len(hits) > 10 else ""))
alltext = "\n".join(p.read_text(errors="replace", encoding="utf-8") for p in produced) + "\n".join(outputs.values()) + "\n".join(p.read_text(encoding="utf-8") for p in pbs)
for word in ("Marrowlake Tracker Cloud", "Marrowlake Bulk Enrol", "devices", "enrolled", "enrolment", "Telematics gateway certificate", "Vanturo"):
    check(f"the company's own word appears in the output: {word}", word in alltext)

# the checks run in the sandbox for this copy: the guard of run_tests.sh, on a shim that keeps the real guard and prints what it runs on
rt = (ROOT / "run_tests.sh").read_text(encoding="utf-8").splitlines(); guard_end = next(i for i, l in enumerate(rt) if l.startswith("if ! python3 scripts/setup_interview.py is-demo"))
(tmp / "run_tests.sh").write_text("\n".join(rt[:guard_end + 1]) + "\npython3 -c \"import json; c = json.load(open('config/company.json')); print('RAN ON PROFILE', c['profile'], c['company'])\"\n"
                                  "ls playbooks | grep -c -e '^access-pitch.md$' | sed 's/^/DEMO PITCH PLAYBOOKS /' || true\nls playbooks | grep -c -e '^bulk-enrol-pitch.md$' | sed 's/^/OWN PITCH PLAYBOOKS /' || true\n", encoding="utf-8")
(tmp / "run_tests.sh").chmod(0o755)
r = subprocess.run(["bash", "run_tests.sh"], cwd=tmp, capture_output=True, text=True, env=env); out = r.stdout + r.stderr
check("./run_tests.sh's guard sends the checks to a throwaway copy with the demo restored (its playbooks back, the company's own generated ones not there)",
      r.returncode == 0 and "throwaway copy" in out and "RAN ON PROFILE dummy Tallyroot" in out and "DEMO PITCH PLAYBOOKS 1" in out and "OWN PITCH PLAYBOOKS 0" in out, out[-700:])
check("... and the set-up copy's own config and playbooks are untouched by that", __import__("common").load_company_raw(tmp)["company"] == "Marrowlake" and (tmp / "playbooks/bulk-enrol-pitch.md").is_file() and not (tmp / "playbooks/access-pitch.md").exists())
rc, out = run("sandbox", "--", sys.executable, "scripts/check_playbooks.py"); check("sandbox: the demo's own playbooks check passes in the throwaway copy", rc == 0 and "format ok" in out, out[-400:])

shutil.rmtree(tmpd, ignore_errors=True)
check("the repository's own config was never written", all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h for p, h in real.items()))
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

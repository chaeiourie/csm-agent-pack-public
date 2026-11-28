#!/usr/bin/env python3
"""Any toolset: stack files, automatic setup from unfamiliar exports, the generic API puller, and what the guard
does with connectors nobody mapped.   Run: python3 tests/test_stacks.py   (builds everything in a temp folder)
"""
import csv, http.server, json, os, shutil, subprocess, sys, tempfile, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(*args, **kw):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True, **kw)
    return r.returncode, r.stdout + r.stderr

import profile_data, make_stack_export, api_pull
tmp = Path(tempfile.mkdtemp()); base = profile_data.profile(ROOT / "data/inbox")
st = lambda p, i: next(c for c in p["use_cases"] if c["id"] == i)["status"]
def load(inbox, stack=None):
    """Ingest and compute metrics for one inbox into temp folders; return {account_id: (record, metrics)}."""
    acc, met = tmp / f"acc_{inbox.name}", tmp / f"met_{inbox.name}"
    rc, out = run("scripts/ingest.py", inbox, "--out", acc, *(["--stack", stack] if stack else [])); assert rc == 0, out
    rc, out = run("scripts/compute_metrics.py", "--accounts", acc, "--out", met); assert rc == 0, out
    return {p.stem: (json.loads(p.read_text(encoding="utf-8")), json.loads((met / p.name).read_text(encoding="utf-8"))) for p in acc.glob("*.json")}
ref = load(ROOT / "data/inbox")
same = lambda got, keys: [(a, k) for a in ref for k in keys if got[a][1].get(k) != ref[a][1].get(k)]

NOT_BUILT = sum(1 for u in json.loads((ROOT / "config/data_contract.json").read_text(encoding="utf-8"))["use_cases"] if u.get("built") is False)      # listed as not assessed (trigger not built yet)
check(f"the default stack changes nothing: {55 - NOT_BUILT} use cases in full, {NOT_BUILT} not built", base["stack"] == "salesforce-gainsight" and base["summary"]["active"] == 55 - NOT_BUILT, str(base["summary"]))
for name, expect_inactive in (("hubspot", {"A-07", "A-08"}), ("gainsight-zendesk", {"A-06"})):
    inbox = tmp / f"inbox_{name}"; files = make_stack_export.build(name, inbox); p = profile_data.profile(inbox)
    check(f"{name}: the re-shaped export is found through its stack file with no blockers", p["stack"] == name and not p["blockers"], str(p["blockers"]))
    check(f"{name}: what this toolset cannot supply is named as not assessed ({', '.join(sorted(expect_inactive))})", all(st(p, i) == "inactive" for i in expect_inactive), str({i: st(p, i) for i in expect_inactive}))
    check(f"{name}: most use cases still run in full ({p['summary']['active']} of 57)", p["summary"]["active"] >= 40 - NOT_BUILT, str(p["summary"]))
    got = load(inbox)
    check(f"{name}: all 36 accounts load with the same ids", set(got) == set(ref))
    diff = same(got, ["activation_pct", "days_to_renewal", "tickets_90d", "p1_90d", "p1_open", "oldest_open_ticket_days", "accounting_sync_days_to_expiry", "days_since_last_touch", "nps"])
    check(f"{name}: the numbers the agents read are identical to the default export's (activation, renewal, tickets, P1s, expiry dates)", not diff, str(diff[:4]))
    check(f"{name}: priority and status values were translated (Urgent or urgent is P1; solved is closed)", all(got[a][1].get("p1_90d") == ref[a][1].get("p1_90d") for a in ref))
    a0 = sorted(ref)[2]
    check(f"{name}: contacts keep their role and status", [(c["email"], c["status"]) for c in got[a0][0]["contacts"]] == [(c["email"], c["status"]) for c in ref[a0][0]["contacts"]])
zp = profile_data.profile(tmp / "inbox_gainsight-zendesk"); z9 = next(u for u in zp["use_cases"] if u["id"] == "R-09")
check("gainsight-zendesk: with no opportunities R-09 is not silent: it runs with limits from the renewal date (was: not assessed)", z9["status"] == "degraded" and z9["on_fallback"] and "renewal date" in z9["fallback"], str(z9))
hub = profile_data.profile(tmp / "inbox_hubspot")
check("hubspot: two sources reading one file leave no false 'unrecognised column' reports", "hubspot/companies.csv" not in hub["unmapped_headers"], str(hub["unmapped_headers"]))
gz = load(tmp / "inbox_gainsight-zendesk")
check("gainsight-zendesk: with no product export, products owned is null, not an empty list", all(v[0]["products_owned"] is None and v[0]["opportunities"] is None for v in gz.values()))

# ---- a renamed file is still found by pattern
ren = tmp / "renamed"; shutil.copytree(ROOT / "data/inbox", ren)
(ren / "tickets/cases.csv").rename(ren / "tickets/support_tickets_2026-11.csv"); (ren / "telemetry/seat_counts.csv").rename(ren / "telemetry/product_usage_weekly.csv")
p = profile_data.profile(ren)
check("file names: support_tickets_2026-11.csv and product_usage_weekly.csv are found by pattern", p["sources"]["case"]["present"] and p["sources"]["telemetry"]["present"] and p["summary"]["active"] == 55 - NOT_BUILT, str(p["summary"]))

# ---- tools nobody has seen: unfamiliar file names and headers, set up automatically
mys = tmp / "mystery"; shutil.copytree(tmp / "inbox_hubspot", mys); (mys / "_stack").unlink()
REN = {"hubspot/companies.csv": ("crm_dump/customers_2026.csv", {"Record ID": "Cust Ref", "Company name": "Customer Name", "Annual recurring revenue": "ARR (USD)", "Renewal date": "Renewal", "Contract start date": "Start", "Customer segment": "Tier", "Health score": "Health"}),
       "hubspot/contacts.csv": ("crm_dump/people.csv", {"Associated Company ID": "Cust Ref", "Job title": "Position", "Contact status": "State"}),
       "hubspot/tickets.csv": ("helpdesk/all_requests.csv", {"Ticket ID": "Request #", "Associated Company ID": "Org", "Create date": "Opened", "Ticket name": "Summary", "Priority": "Urgency", "Ticket status": "State", "Close date": "Resolved on", "Ticket description": "Details"}),
       "hubspot/deals.csv": ("crm_dump/pipeline.csv", {"Associated Company ID": "Cust Ref", "Deal type": "Kind", "Deal stage": "Phase"}),
       "hubspot/line_items.csv": ("crm_dump/what_they_bought.csv", {"Associated Company ID": "Cust Ref", "Name": "Product"}),
       "telemetry/seat_counts.csv": ("usage/weekly_seats.csv", {"account_id": "customer", "snapshot_date": "week_ending", "licensed_seats": "seats_bought", "activated_seats": "seats_activated"})}
for old, (new, m) in REN.items():
    rows = list(csv.DictReader((mys / old).open(encoding="utf-8"))); (mys / new).parent.mkdir(parents=True, exist_ok=True)
    with (mys / new).open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=[m.get(k, k) for k in rows[0]]); w.writeheader(); w.writerows([{m.get(k, k): v for k, v in r.items()} for r in rows])
    (mys / old).unlink()
name = "zz-test-unfamiliar"; sf = ROOT / "config/stacks" / f"{name}.json"
try:
    rc, out = run("scripts/setup_stack.py", mys, "--name", name, "--force"); check("setup: runs on an export with unfamiliar names", rc == 0, out[-400:])
    s1 = json.loads(sf.read_text(encoding="utf-8"))
    check("setup: every file is recognised for what it is", {k: v.get("file") for k, v in s1["sources"].items() if not v.get("absent")}.items() >=
          {"account": "crm_dump/customers_2026.csv", "contact": "crm_dump/people.csv", "case": "helpdesk/all_requests.csv", "opportunity": "crm_dump/pipeline.csv", "telemetry": "usage/weekly_seats.csv"}.items(), str({k: v.get("file") for k, v in s1["sources"].items()}))
    check("setup: the company id is found by its values, whatever the column is called", s1["sources"]["account"]["aliases"]["id"] == ["Cust Ref"] and s1["sources"]["case"]["aliases"]["account_id"] == ["Org"] and s1["sources"]["telemetry"]["aliases"]["account_id"] == ["customer"])
    check("setup: uncertain columns are listed as guesses and not used", s1["to_confirm"]["case"].get("Urgency") == "priority" and "priority" not in s1["sources"]["case"]["aliases"] and "guess, not used until you confirm" in out)
    check("setup: a required column that is only a guess blocks the run until a person confirms", "BLOCKED" in out and "account.name" in out)
    before = profile_data.profile(mys, name)["summary"]["active"]
    rc, out = run("scripts/setup_stack.py", mys, "--name", name, "--force", "--accept-guesses"); p = profile_data.profile(mys)
    check(f"setup: after the guesses are confirmed there are no blockers and most use cases run ({before} before, {p['summary']['active']} after)", not p["blockers"] and p["summary"]["active"] >= 45 - NOT_BUILT > before, str(p["summary"]))
    check("setup: it proposes how this tool's priority values map to P1", json.loads(sf.read_text(encoding="utf-8"))["value_maps"].get("case.priority", {}).get("Urgent") == "P1")
    got = load(mys); diff = same(got, ["activation_pct", "days_to_renewal", "tickets_90d", "p1_90d", "p1_open"])
    check("setup: the pipeline then produces the same numbers as the default export", set(got) == set(ref) and not diff, str(diff[:4]))
    rc, out = run("scripts/setup_stack.py", mys, "--name", name); check("setup: never overwrites an existing stack file without --force", rc != 0 and "exists" in out)
finally:
    sf.unlink(missing_ok=True)
js = tmp / "jsonbox"; (js / "crm").mkdir(parents=True)
(js / "crm/companies.json").write_text(json.dumps({"results": [{"id": "C1", "properties": {"name": "Acme (fictional)", "arr": 1000}}, {"id": "C2", "properties": {"name": "Bolt (fictional)", "arr": 2000}}]}), encoding="utf-8")
import setup_stack
made = setup_stack.to_csv(js); heads = next(csv.reader((js / "_derived/crm__companies.csv").open(encoding="utf-8")))
check("setup: a JSON list of records is converted to CSV with dotted column names, under _derived/ (the CSM's folder is left as it was)",
      len(made) == 1 and "_derived/crm__companies.csv" in made[0] and heads == ["id", "properties.name", "properties.arr"] and not (js / "crm/companies.csv").exists(), str((made, heads)))

# ---- any REST API, no code per tool
pages = {"/v1/companies?limit=2": {"results": [{"id": "C1", "properties": {"name": "Acme (fictional)"}}, {"id": "C2", "properties": {"name": "Bolt (fictional)"}}], "paging": {"next": {"link": "/v1/companies?limit=2&after=2"}}},
         "/v1/companies?limit=2&after=2": {"results": [{"id": "C3", "properties": {"name": "Cove (fictional)"}}], "paging": {}}}
seen = []
def fake(url, headers):
    seen.append((url, dict(headers))); return pages[url.split("api.test")[1]], {}
cfg = {"name": "t", "url": "https://api.test/v1/companies?limit=2", "auth": {"header": "Authorization", "prefix": "Bearer ", "env": "T_TOKEN"}, "records_path": "results", "next": {"in": "body", "path": "paging.next.link"}}
rows = api_pull.pull(cfg, get=fake, env={"T_TOKEN": "s3cret"})
check("api: follows paging and flattens nested fields", [r["id"] for r in rows] == ["C1", "C2", "C3"] and rows[0]["properties.name"] == "Acme (fictional)")
check("api: the key is read from the environment and sent as a header", all(h["Authorization"] == "Bearer s3cret" for _, h in seen))
try: api_pull.pull(cfg, get=fake, env={}); ok = False
except SystemExit as e: ok = "T_TOKEN" in str(e)
check("api: with no key in the environment it stops and says which variable", ok)
pages["/v1/companies?limit=2"]["paging"]["next"]["link"] = "https://evil.test/v1/x"
try: api_pull.pull(cfg, get=fake, env={"T_TOKEN": "s"}); ok = False
except SystemExit as e: ok = "another host" in str(e)
check("api: a next-page link to another host is refused", ok)
(tmp / "src.json").write_text(json.dumps({**cfg, "capability": "salesforce.write", "write_to": "x.csv"}), encoding="utf-8")
rc, out = run("scripts/api_pull.py", tmp / "src.json"); check("api: a capability that is not allowed stops it before any request", rc != 0 and "not fetched" in out, out)
check("api: the example source file holds no key", "env" in json.loads((ROOT / "config/api_sources/_example.json").read_text(encoding="utf-8"))["auth"] and "token" not in (ROOT / "config/api_sources/_example.json").read_text(encoding="utf-8").lower().replace("crm_api_token", ""))

# ---- connectors nobody mapped: the guard's default
gdir = tmp / "g"
for d in (".claude", "config", "scripts"): shutil.copytree(ROOT / d, gdir / d, ignore=shutil.ignore_patterns("__pycache__"))
(gdir / "state").mkdir()
def guard(tool):
    r = subprocess.run([sys.executable, str(gdir / ".claude/hooks/guard.py")], input=json.dumps({"tool_name": tool, "tool_input": {"x": 1}}), capture_output=True, text=True)
    return r.returncode
for tool in ("mcp__hubspot__create_note", "mcp__hubspot__update_company", "mcp__zendesk__update_ticket", "mcp__intercom__send_message", "mcp__notion__create_page", "mcp__attio__upsert_record", "mcp__planhat__delete_task", "mcp__linear__create_issue"):
    check(f"guard: {tool} is blocked until the owner maps it", guard(tool) == 2)
READS = ("mcp__hubspot__search_companies", "mcp__zendesk__get_ticket", "mcp__planhat__list_companies", "mcp__attio__query_records")
for tool in READS:
    check(f"guard: {tool} (a read) is blocked until the owner adds it to read_allowlist (default deny)", guard(tool) == 2)
pj = json.loads((gdir / "config/permissions.json").read_text(encoding="utf-8"))
pj["read_allowlist"] = pj["read_allowlist"] + ["^mcp__(hubspot|zendesk|planhat|attio)__(get|list|search|read|fetch|query)([-_A-Za-z0-9]*)$"]
(gdir / "config/permissions.json").write_text(json.dumps(pj), encoding="utf-8")
for tool in ("mcp__hubspot__search_companies", "mcp__zendesk__get_ticket", "mcp__planhat__list_companies", "mcp__attio__query_records"):
    check(f"guard: {tool} (a read) is allowed once the owner lists it", guard(tool) == 0)
check("guard: mcp__gong__get_transcript and mcp__fireflies__get_transcript match the transcripts.read pattern and stay allowed", guard("mcp__gong__get_transcript") == 0 and guard("mcp__fireflies__get_transcript") == 0)
check("guard: a write on a listed server is still blocked", guard("mcp__hubspot__update_company") == 2)
for f in sorted((ROOT / "config/stacks").glob("*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    check(f"stack file {f.name}: has a name, a label, sources and a note on what the guard does with its connectors", all(k in d for k in ("name", "label", "sources")) and d.get("connectors", {}).get("guard") is not None)

# ---- seven starting stack files nobody has checked against a real export: the mechanics, not the products' schemas
NEW = {"churnzero": {"gs_company", "gs_cta", "gs_timeline", "gs_plan"}, "totango": {"gs_company", "gs_cta", "gs_timeline"}, "planhat": {"account", "contact", "subscription", "gs_cta"},
       "vitally": {"gs_company", "contact", "gs_cta", "gs_timeline"}, "intercom": {"case"}, "freshdesk": {"case"}, "jira-service-management": {"case"}}
for name, own in NEW.items():
    d = json.loads((ROOT / "config/stacks" / f"{name}.json").read_text(encoding="utf-8"))
    check(f"{name}: marked unverified, with the note that setup_stack.py is the reliable path", d.get("verified") is False and "not been checked against a real one" in d.get("verified_note", "") and "setup_stack.py" in d["verified_note"])
    inbox = tmp / f"inbox_{name}"; make_stack_export.build(name, inbox); p = profile_data.profile(inbox)
    check(f"{name}: the re-shaped export is read from its own files ({', '.join(sorted(own))}) with no blockers",
          p["stack"] == name and not p["blockers"] and all(p["sources"][s]["file"] == d["sources"][s]["file"] and p["sources"][s]["present"] for s in own), str(p["blockers"]))
    absent = sorted(s for s, v in d["sources"].items() if v.get("absent"))
    check(f"{name}: a source it marks absent ({', '.join(absent) or 'none'}) is not assessed, not guessed", all(not p["sources"][s]["present"] for s in absent))
    print(f"INFO  {name}: {p['summary']['active']} of {len(p['use_cases'])} use cases active, {p['summary']['degraded']} degraded, {p['summary']['inactive']} inactive "
          f"({', '.join(c['id'] for c in p['use_cases'] if c['status'] == 'inactive')})")
    check(f"{name}: at least {45 - NOT_BUILT} use cases run in full on the re-shaped data", p["summary"]["active"] >= 45 - NOT_BUILT, str(p["summary"]))
    got = load(inbox)
    diff = same(got, ["activation_pct", "days_to_renewal", "tickets_90d", "p1_90d", "p1_open", "oldest_open_ticket_days", "accounting_sync_days_to_expiry", "days_since_last_touch", "nps"])
    check(f"{name}: all 36 accounts ingest with the same ids and the same numbers the agents read", set(got) == set(ref) and not diff, str(diff[:4]))
    if "contact" in own:
        a0 = sorted(ref)[2]
        check(f"{name}: contacts keep their email and status", [(c["email"], c["status"]) for c in got[a0][0]["contacts"]] == [(c["email"], c["status"]) for c in ref[a0][0]["contacts"]])
ic = list(csv.DictReader((tmp / "inbox_intercom/intercom/conversations.csv").open(encoding="utf-8")))
check("intercom: the export carries only the two values Intercom has (P2 to P4 all become 'Not priority')", {r["Priority"] for r in ic} == {"Priority", "Not priority"})
check("planhat: with no opportunity export, opportunities are null, not an empty list", all(v[0]["opportunities"] is None for v in load(tmp / "inbox_planhat").values()))
shutil.rmtree(tmp)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""WI-40 and WI-41 (UAT): the first data read gets common CRM files right, and ingest names what it changed or dropped.
Runs in a throwaway copy of the repository. Run: python3 tests/test_uat_wi40_41_ingest.py
"""
import csv, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{str(detail)[:600]}]"))

base = Path(tempfile.mkdtemp()); tmp = base / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/inbox", "playbooks"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args, env=None):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=tmp, capture_output=True, text=True, env={**os.environ, **(env or {})})
    return r.returncode, r.stdout + r.stderr
def js(rel):
    p = tmp / rel; return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
def accs(): return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/accounts").glob("*.json")}
def by_name(): return {a["name"]: a for a in accs().values()}

# ---------------------------------------------------------------- pure helpers
from common import parse_money
check("WI-40: FJ$, A$, NZ$ and US$ amounts keep their currency", [parse_money(x)[1] for x in ("FJ$1,200", "A$96,000", "NZ$5k", "US$1.2M")] == ["FJD", "AUD", "NZD", "USD"])
import setup_interview as P, ingest
check("WI-40: the set-up segment question takes a revenue line ('ARR >= 50000', 'over 50k ARR')",
      P.p_segment("ARR >= 50000", {}) == {"rule": "arr_min", "min": 50000} and P.p_segment("over 50k ARR", {}) == {"rule": "arr_min", "min": 50000})
class N(list):
    def add(self, text, kind, fix_in): self.append(text)
rows = [{"id": "A1", "name": "Alder", "arr": "80000"}, {"id": "A2", "name": "Birch", "arr": "20000"}, {"id": "A3", "name": "Cedar", "arr": ""}]
n = N(); out = ingest.assign_segments(rows, {"rule": "arr_min", "white_glove_min_arr": 50000}, n)
check("WI-40: segment rule 'revenue at least N': at or above is white glove, below is scale, no revenue is white glove (safe default, said)",
      {k: v[0] for k, v in out.items()} == {"A1": "white_glove", "A2": "scale", "A3": "white_glove"} and any("Cedar" in x for x in n), (out, n))
check("WI-40: a Region column of regions is not read as the country; a column of countries is",
      ingest.region_not_country("Region", ["Auckland", "Otago"]) and ingest.region_not_country("Region", ["New Zealand", "Australia"]) is None
      and ingest.region_not_country("BillingCountry", ["Auckland"]) is None)
check("WI-40: tier words are guessed (Strategic -> white glove, Mid-Market / SMB -> scale), anything else is not",
      [ingest.tier_guess(x) for x in ("Strategic", "Mid-Market", "SMB", "Gold")] == ["white_glove", "scale", "scale", None])

# ---------------------------------------------------------------- the weekly path: a Salesforce report export, saved under a folder with a space
folder = base / "My Exports"; folder.mkdir()
src = folder / "Accounts Report.csv"
lines = ["Accounts Report", "Filtered By: Owner equals Sam", "",
         "Organization Name,Annual Contract Value (AUD),Tier,Region,Renewal Date,Main Contact",
         "Kauri Freight,120000,Strategic,Auckland,2027-02-31,ops@kauri.example",
         "Matai Health,40000,Mid-Market,Otago,TBD,it@matai.example",
         "Rimu Schools,\"$1,200\",SMB,Canterbury,03/04/2027,admin@rimu.example",
         "Totara Labs,-5000,SMB,Auckland,1/1/70,lab@totara.example",
         "Total Logistics,50000,Strategic,Auckland,2027-06-30,ops@totallog.example",
         "Grand Totals Ltd,60000,Strategic,Otago,2027-07-31,it@gtl.example",
         "Grand Total,155200,,,,",
         "", "Confidential Information - Do Not Distribute"]
src.write_text("\n".join(lines) + "\n", encoding="utf-8")
rc, out = run("scripts/start.py", *str(src).split(" "))      # an unquoted path with spaces
check("WI-40: an unquoted path with spaces is joined and read", rc == 0 and "Accounts read: 6" in out, out[-1500:])
check("WI-40: title lines above the header are skipped and said", "skipped 3 title line(s)" in out or "skipped 2 title line(s)" in out, out[:3000])
check("WI-40: the Grand Total and footer rows are dropped and said", "Grand Total" in out and "dropped 2 total or footer row(s)" in out, out[:3000])
a = by_name()
check("WI-40: 'Organization Name' is the account name and 'Annual Contract Value' is revenue", set(a) == {"Kauri Freight", "Matai Health", "Rimu Schools", "Totara Labs", "Total Logistics", "Grand Totals Ltd"}
      and a["Kauri Freight"]["arr"]["amount"] == 120000, {k: v["arr"] for k, v in a.items()})
check("WI-40: the currency in the header (AUD) is kept", a["Kauri Freight"]["arr"]["currency"] == "AUD", a["Kauri Freight"]["arr"])
check("WI-40: customers named 'Total Logistics' and 'Grand Totals Ltd' are kept (only a bare total row is dropped)", {"Total Logistics", "Grand Totals Ltd"} <= set(a), sorted(a))
check("WI-40: tier words give a white-glove segment labelled as a guess", a["Kauri Freight"]["segment"] == "white_glove"
      and a["Kauri Freight"]["segment_source"].startswith("guess:") and "segment GUESSED" in out, (a["Kauri Freight"]["segment_source"], out[-2500:]))
check("WI-40: a guess never puts an account in scale: a scale tier word stays white glove, pending, with the move command (first run too)",
      a["Matai Health"]["segment"] == "white_glove" and a["Matai Health"].get("segment_pending", {}).get("to") == "scale"
      and "accept_data.py move" in out, (a["Matai Health"]["segment"], a["Matai Health"].get("segment_pending")))
check("WI-40: Region (Auckland, Otago) is not read as the country, and that is said", all(x["country"] is None for x in a.values()) and "not read as the country" in out, out[:3000])
check("WI-40: a Main Contact column of emails is stored as contacts", a["Kauri Freight"]["contacts"] and a["Kauri Freight"]["contacts"][0]["email"] == "ops@kauri.example", a["Kauri Freight"]["contacts"])
check("WI-41: negative revenue is refused and named", a["Totara Labs"]["arr"]["amount"] is None and "negative revenue refused" in out and "Totara Labs" in out, out[-2500:])
check("WI-41: unreadable renewal dates (2027-02-31, TBD) are named per account, not silently blank",
      "Kauri Freight ('2027-02-31')" in out and "Matai Health ('TBD')" in out and a["Kauri Freight"]["renewal"].get("unreadable") == "2027-02-31", out[-2500:])
check("WI-41: a two-digit year is refused and named", "two-digit year is refused" in out and "Totara Labs ('1/1/70')" in out and a["Totara Labs"]["renewal"]["date"] is None, out[-2500:])
check("WI-41 / UI-118: an ambiguous day/month date with no date order set is warned with the rows named", "Rimu Schools (03/04/2027)" in out, out[-2500:])
cfg = json.loads((tmp / "config/company.json").read_text(encoding="utf-8")); cfg["date_order"] = "mdy"; (tmp / "config/company.json").write_text(json.dumps(cfg), encoding="utf-8")
rc, out = run("scripts/weekly.py", src)
check("WI-41: with date_order mdy the same date is read month first", by_name()["Rimu Schools"]["renewal"]["date"] == "2027-03-04", by_name()["Rimu Schools"]["renewal"])
cfg.pop("date_order"); (tmp / "config/company.json").write_text(json.dumps(cfg), encoding="utf-8")
net = folder / "net.csv"; net.write_text("Customer,ARR (Net)\nAlpha Co,1000\n", encoding="utf-8"); rc, out = run("scripts/weekly.py", net)
check("WI-40: 'ARR (Net)' is not read as a currency", rc == 0 and by_name()["Alpha Co"]["arr"]["currency"] is None, by_name().get("Alpha Co", {}).get("arr"))
check("WI-40: region words (EMEA, APAC, ANZ, NA) are not countries, ISO-like codes are", ingest.region_not_country("Region", ["EMEA", "APAC", "NA"])
      and ingest.region_not_country("Market", ["EMEA", "ANZ"]) and ingest.region_not_country("Region", ["NZ", "AU"]) is None)
x = folder / "list.xlsx"; x.write_bytes(b"PK\x03\x04" + b"\0" * 64)
rc, out = run("scripts/weekly.py", x)
check("WI-40: an .xlsx is refused with how to save it as CSV (Excel, Google Sheets, Numbers)", rc == 1 and "CSV UTF-8" in out and "Google Sheets" in out, out)

# ---------------------------------------------------------------- the folder path: the demo exports with the usual damage
inbox = tmp / "data/inbox"
# the quick start above (WI-01) moved the demo aside and left the demo profile: put the demo back for this section
shutil.rmtree(inbox, ignore_errors=True); shutil.copytree(ROOT / "data/inbox", inbox, ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy2(ROOT / "config/company.json", tmp / "config/company.json")
shutil.rmtree(tmp / "signals", ignore_errors=True); shutil.copytree(ROOT / "signals", tmp / "signals", ignore=shutil.ignore_patterns("__pycache__"))
def edit_csv(rel, fn):
    p = inbox / rel; rs = list(csv.reader(p.read_text(encoding="utf-8").splitlines())); rs = fn(rs)
    with p.open("w", newline="", encoding="utf-8") as fh: csv.writer(fh).writerows(rs)
orig = {rel: (inbox / rel).read_bytes() for rel in ("tickets/cases.csv", "transcripts/index.csv", "salesforce/subscriptions.csv", "salesforce/accounts.csv")}
rc, out = run("scripts/ingest.py"); first = accs()
check("demo ingest prints no WI-40/41 lines (nothing to report)", rc == 0 and not any(k in out for k in ("duplicate row", "WARNING: ", "blank account id", "not there", "disagrees", "ingest_unmatched")), out)
check("demo ingest writes no unmatched file", not (tmp / "state/ingest_unmatched.json").exists())
edit_csv("tickets/cases.csv", lambda rs: rs + [rs[1], rs[2]] + [["99001", "Nonesuch Ltd", "2026-11-10", "", "P1", "Open", "", "Site down", "", ""], ["99002", "", "2026-11-10", "", "P3", "Open", "", "x", "", ""]])
edit_csv("transcripts/index.csv", lambda rs: rs + [["call-9999", rs[1][1], "2026-11-12", "Lost call", "", "en"]])
edit_csv("salesforce/subscriptions.csv", lambda rs: rs[:1] + [[*r[:-1], str(int(float(r[-1])) * 3)] if r[1] == rs[1][1] else r for r in rs[1:]])
(inbox / "telemetry/seat_counts_old.csv").write_bytes((inbox / "telemetry/seat_counts.csv").read_bytes())
rc, out = run("scripts/ingest.py")
check("WI-41: exact duplicate ticket rows are kept once, with a count", "case: 2 exact duplicate row(s)" in out, out)
um = js("state/ingest_unmatched.json") or {}
check("WI-41: an urgent ticket for an unmatched name is listed with its priority in state/ingest_unmatched.json",
      any(t["account_value"] == "Nonesuch Ltd" and t["priority"] == "P1" for t in um.get("tickets", [])) and "state/ingest_unmatched.json" in out, um)
check("WI-41: a ticket with a blank account id is counted in one summary line", "case: 1 row(s) with a blank account id" in out, out)
check("WI-41: a call index row pointing to a missing transcript is named", "call-9999" in out and "not there" in out, out)
check("WI-41: revenue that disagrees more than two times between sources is named", "disagrees by more than two times" in out, out)
check("WI-41: a second telemetry file is named, not silently ignored", "seat_counts_old.csv" in out and "not read" in out, out)
for rel, b in orig.items(): (inbox / rel).write_bytes(b)
(inbox / "telemetry/seat_counts_old.csv").unlink()
edit_csv("tickets/cases.csv", lambda rs: [r[1:] for r in rs])      # no ticket id column
rc, out = run("scripts/ingest.py")
t = [x for a_ in accs().values() for x in (a_.get("tickets") or [])]
check("WI-40: a tickets file with no id column keeps every ticket with a made-up id and a loud warning",
      t and all(x["id"] and x["id"].startswith("synth-") for x in t) and "WARNING:" in out and "no ticket id" in out, (len(t), out[-800:]))
tk = lambda x: (x["created"], x["subject"], x["priority"], x["status"], x["id"].split("-")[1])
last = {tk(x): x["id"] for x in t}
edit_csv("tickets/cases.csv", lambda rs: rs[:1] + rs[2:])      # the first ticket drops out
rc, out = run("scripts/ingest.py"); t2 = {tk(x): x["id"] for a_ in accs().values() for x in (a_.get("tickets") or [])}
check("WI-40: made-up ticket ids are stable when another ticket drops out", t2 and all(last.get(k) == v for k, v in t2.items()), [(k, last.get(k), v) for k, v in t2.items() if last.get(k) != v][:3])
for rel, b in orig.items(): (inbox / rel).write_bytes(b)

# ---------------------------------------------------------------- white glove -> scale is held until the CSM confirms
rc, out = run("scripts/ingest.py"); wg = next(k for k, v in accs().items() if v["segment"] == "white_glove" and v["segment_source"] == "export")
edit_csv("salesforce/accounts.csv", lambda rs: [rs[0]] + [[("scale" if (h == "Segment__c" and r[0] == wg) else c) for h, c in zip(rs[0], r)] for r in rs[1:]])
rc, out = run("scripts/ingest.py"); rec = accs()[wg]
check("WI-41: a white-glove account the data now calls scale stays white glove, pending, with the command to confirm",
      rec["segment"] == "white_glove" and rec.get("segment_pending", {}).get("to") == "scale" and f"accept_data.py move {wg}" in out, (rec["segment"], out[-600:]))
rc, out2 = run("scripts/accept_data.py", "move", wg); rc2, out3 = run("scripts/ingest.py")
check("WI-41: after the CSM confirms, the next ingest moves it to scale", rc == 0 and accs()[wg]["segment"] == "scale" and "segment_pending" not in accs()[wg], (out2, accs()[wg]["segment"]))
ap = rec_id = wg
edit_csv("salesforce/accounts.csv", lambda rs: [rs[0]] + [[("white_glove" if (h == "Segment__c" and r[0] == wg) else c) for h, c in zip(rs[0], r)] for r in rs[1:]])
rc, _ = run("scripts/ingest.py")
edit_csv("salesforce/accounts.csv", lambda rs: [rs[0]] + [[("scale" if (h == "Segment__c" and r[0] == wg) else c) for h, c in zip(rs[0], r)] for r in rs[1:]])
rc, out = run("scripts/ingest.py")
check("WI-41: a confirmation is for one move: moving back to white glove and then to scale again is held again", accs()[wg]["segment"] == "white_glove" and accs()[wg].get("segment_pending"), accs()[wg]["segment_source"])
rc, out = run("scripts/accept_data.py", "move", "NOPE")
check("WI-41: a move that was not held cannot be confirmed", rc == 1 and "refused" in out, out)
for rel, b in orig.items(): (inbox / rel).write_bytes(b)

# ---------------------------------------------------------------- the risk register with no reviewed risk file: Red still enrols
for step in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/health_status.py"]): run(*step)
D = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
H = js(f"state/health/{D}.json"); ids = sorted(H["accounts"])
for i, aid in enumerate(ids): H["accounts"][aid].update(status="red" if i == 0 else "yellow", reasons=["risk"], open_risk=[], champion_watch=None)
(tmp / f"state/health/{D}.json").write_text(json.dumps(H), encoding="utf-8")
(tmp / f"signals/risk/{D}.jsonl").unlink()
rc, out = run("scripts/risk_register.py"); reg = js(f"state/risk_register/{D}.json") or {}
check("WI-41: with no reviewed risk file only Red accounts enrol, and that is said", rc == 0 and [r["account_id"] for r in reg.get("rows", [])] == [ids[0]]
      and "not reviewed" in out, (rc, out[-400:]))

shutil.rmtree(base, ignore_errors=True)
print(f"\n{fails} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

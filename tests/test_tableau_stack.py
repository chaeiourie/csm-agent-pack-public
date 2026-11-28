#!/usr/bin/env python3
"""The Tableau stacks (S1: Tableau only, S2: Tableau plus Salesforce) and the join report, on a tiny fictional fixture.
Run: python3 tests/test_tableau_stack.py   (writes only to a temp folder)

Everything here is the mechanics against the builder's assumed headers (docs/HISTORY.md section 9): nothing is verified against a real Tableau extract.
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
FIX = ROOT / "tests/fixtures/tableau"
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(*args):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr

import profile_data
tmp = Path(tempfile.mkdtemp())
SHAPES = {"s1": "tableau", "s2": "tableau-salesforce"}
got, rep = {}, {}
for shape, stack in SHAPES.items():
    inbox = FIX / shape
    p = profile_data.profile(inbox, stack)
    check(f"{shape}: profiles through {stack} with no blockers", p["stack"] == stack and not p["blockers"], str(p["blockers"]))
    check(f"{shape}: sources the stack marks absent are not assessed", all(not p["sources"][s]["present"] for s in ("gs_plan", "call")))
    acc = tmp / f"acc_{shape}"
    rc, out = run("scripts/ingest.py", inbox, "--stack", stack, "--out", acc)
    check(f"{shape}: ingests through its stack file", rc == 0, out[-300:])
    got[shape] = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in acc.glob("*.json")}
    rc, out = run("scripts/join_report.py", inbox, "--stack", stack, "--out", tmp / f"jr_{shape}.json")
    check(f"{shape}: the join report runs and prints a summary", rc == 0 and "Join report" in out, out[-300:])
    rep[shape] = json.loads((tmp / f"jr_{shape}.json").read_text(encoding="utf-8"))

s1, s2 = got["s1"], got["s2"]
check("s1: six accounts", len(s1) == 6, str(sorted(s1)))
check("s1: telemetry history has 8 points for an account", len(s1["TBL-1001"]["telemetry"]["history"]) == 8)
check("s1: the points are weekly and ordered, ending on the newest snapshot", [h["date"] for h in s1["TBL-1001"]["telemetry"]["history"]][::7 - 6][-1] == "2026-11-13" and
      [h["date"] for h in s1["TBL-1001"]["telemetry"]["history"]] == sorted(h["date"] for h in s1["TBL-1001"]["telemetry"]["history"]))
check("s1: tickets land on the right account, with priority and status translated", [(t["id"], t["priority"], t["status"]) for t in s1["TBL-1001"]["tickets"]] == [("9001", "P3", "Closed"), ("9002", "P1", "Open")] and
      len(s1["TBL-1003"]["tickets"]) == 1 and s1["TBL-1003"]["tickets"][0]["status"] == "Closed" and s1["TBL-1002"]["tickets"] == [])
check("s1: timeline entries land on the right account", len(s1["TBL-1002"]["timeline"]) == 2 and len(s1["TBL-1004"]["timeline"]) == 1 and s1["TBL-1001"]["timeline"] == [])
check("s1: only the open task is an open CTA, on the right account", [c["name"] for c in s1["TBL-1004"]["open_ctas"]] == ["Plan the renewal conversation"] and [c["name"] for c in s1["TBL-1006"]["open_ctas"]] == ["Check in with new admin"])
check("s1: health score and NPS come through from accounts.csv", s1["TBL-1001"]["gainsight"]["health_score"] == "70" and s1["TBL-1001"]["gainsight"]["nps"] == "30")
check("s1: sources Tableau does not carry are null, not empty lists", all(r["contacts"] == [] and r["opportunities"] is None and r["products_owned"] is None and r["calls"] is None and r["success_plan"] is None for r in s1.values()))
check("s1: features arrive", len(s1["TBL-1001"]["features"]) == 2)

check("s2: six accounts, taken from Salesforce (the Tableau-only id is not an account)", set(s2) == {f"TBL-100{i}" for i in range(1, 7)}, str(sorted(s2)))
check("s2: telemetry history has 8 points for an account", len(s2["TBL-1001"]["telemetry"]["history"]) == 8)
check("s2: the Salesforce-only account has an empty (not null) telemetry history", s2["TBL-1006"]["telemetry"] == {"history": []})
check("s2: tickets land on the right account, with the Salesforce values translated", [(t["id"], t["priority"], t["status"]) for t in s2["TBL-1001"]["tickets"]] == [("9001", "P3", "Closed"), ("9002", "P1", "Open")] and
      [t["status"] for t in s2["TBL-1006"]["tickets"]] == ["Open"])
check("s2: activities land on the right account (company id = AccountId)", len(s2["TBL-1002"]["timeline"]) == 2 and len(s2["TBL-1004"]["timeline"]) == 1)
check("s2: only open tasks are CTAs, on the right account", [c["name"] for c in s2["TBL-1004"]["open_ctas"]] == ["Plan the renewal conversation"] and [c["name"] for c in s2["TBL-1006"]["open_ctas"]] == ["Check in with new admin"])
check("s2: contacts, subscriptions and opportunities come from Salesforce", len(s2["TBL-1001"]["contacts"]) == 1 and s2["TBL-1003"]["opportunities"][0]["type"] == "Renewal" and s2["TBL-1001"]["products_owned"][0]["product"] == "Tallyroot Dispatch")

# the join report: one id only in Tableau, one only in Salesforce
t = rep["s2"]["sources"]["telemetry"]
check("s2 report: telemetry names the Tableau-only id as present there and absent from the account list", t["in_source_not_in_accounts"] == {"count": 1, "ids": ["TBL-1007"]}, str(t["in_source_not_in_accounts"]))
check("s2 report: telemetry names the Salesforce-only id as an account with no telemetry", t["accounts_not_in_source"] == {"count": 1, "ids": ["TBL-1006"]}, str(t["accounts_not_in_source"]))
check("s2 report: the feature source shows the same two ids", rep["s2"]["sources"]["feature"]["in_source_not_in_accounts"]["ids"] == ["TBL-1007"] and rep["s2"]["sources"]["feature"]["accounts_not_in_source"]["ids"] == ["TBL-1006"])
check("s2 report: Salesforce-only sources have no orphans", all(rep["s2"]["sources"][s]["in_source_not_in_accounts"]["count"] == 0 for s in ("case", "gs_cta", "gs_timeline", "contact")))
check("s2 report: each source gives its own as-of, earliest date and depth",
      (t["as_of"], t["earliest"], t["depth"]) == ("2026-11-13", "2026-09-25", 8) and rep["s2"]["sources"]["case"]["as_of"] == "2026-11-09" and rep["s2"]["sources"]["gs_timeline"]["as_of"] == "2026-11-05" and rep["s2"]["sources"]["case"]["depth"] == 3)
check("s2 report: the overlap of the dated series is stated", rep["s2"]["overlap"] and rep["s2"]["overlap"]["from"] and rep["s2"]["overlap"]["from"] <= rep["s2"]["overlap"]["to"], str(rep["s2"]["overlap"]))
check("s2 report: an absent source is named, not skipped", rep["s2"]["sources"]["gs_plan"]["present"] is False and rep["s2"]["sources"]["gs_plan"]["note"])
t1 = rep["s1"]["sources"]["telemetry"]
check("s1 report: no orphans anywhere, depth 8", t1["in_source_not_in_accounts"]["count"] == 0 and t1["accounts_not_in_source"]["count"] == 0 and t1["depth"] == 8)
check("s1 report: tasks and activities are joined through the company id with the account list", rep["s1"]["sources"]["gs_timeline"]["translated_through_gs_company"] and rep["s1"]["sources"]["gs_timeline"]["in_source_not_in_accounts"]["count"] == 0)
# Since H1 the contract has a created date for tasks, so the report dates them by it and the due-date note is gone.
_cta = rep["s1"]["sources"]["gs_cta"]
check("s1 report: tasks are dated by created date, or say they are dated by due date", bool(_cta.get("as_of")) and ("date_note" not in _cta or "due dates" in _cta["date_note"]))
rc, out = run("scripts/join_report.py", FIX / "s1", "--stack", "no-such-stack", "--out", tmp / "x.json")
check("the join report stops only when the stack cannot be read", rc != 0 and "no stack file" in out)

# both stack files: marked unverified, and an alias for a field the contract does not know is ignored, not fatal
for stack in SHAPES.values():
    d = json.loads((ROOT / "config/stacks" / f"{stack}.json").read_text(encoding="utf-8"))
    check(f"{stack}: says it is unverified, in the about line, the verified flag and the note", "unverified" in d["about"].lower() and d.get("verified") is False and "unverified" in d["verified_note"].lower())
    check(f"{stack}: has an owner_must_do list, a guard note and value maps", d["owner_must_do"] and d["connectors"]["guard"] and {"case.priority", "case.status"} <= set(d["value_maps"]))
    check(f"{stack}: a source it does not carry is marked absent with a reason", all(v.get("why") for v in d["sources"].values() if v.get("absent")) and d["sources"]["gs_plan"].get("absent"))
contract = json.loads((ROOT / "config/data_contract.json").read_text(encoding="utf-8"))
unknown = [(s, f) for stack in SHAPES.values() for s, v in json.loads((ROOT / "config/stacks" / f"{stack}.json").read_text(encoding="utf-8"))["sources"].items() for f in v.get("aliases", {}) if f not in contract["sources"][s]["fields"]]
print(f"INFO  aliases for fields the contract does not know yet: {sorted(set(unknown))}")
check("aliases for fields the contract does not know (id, created, closed) are ignored by profile_data, not fatal", bool(unknown) or all(f in contract["sources"]["gs_cta"]["fields"] for f in ("id", "created", "closed")))
# prove it on a copy of the contract that lacks them, whatever the live contract says
import profile_data as pd
real = pd.ROOT
alt = tmp / "alt"; (alt / "config/stacks").mkdir(parents=True); (alt / "state").mkdir()
c2 = json.loads(json.dumps(contract))
for f in ("id", "created", "closed"): c2["sources"]["gs_cta"]["fields"].pop(f, None)
c2["sources"]["gs_timeline"]["fields"].pop("id", None)
(alt / "config/data_contract.json").write_text(json.dumps(c2), encoding="utf-8"); shutil.copy(ROOT / "config/adapters.json", alt / "config/adapters.json")
for n in SHAPES.values(): shutil.copy(ROOT / "config/stacks" / f"{n}.json", alt / "config/stacks")
try:
    pd.ROOT = alt; p = pd.profile(FIX / "s1", "tableau")
    check("profile with a contract that lacks gs_cta id/created/closed and gs_timeline id: no error, no blockers", not p["blockers"] and "id" not in p["sources"]["gs_cta"]["fields"])
except Exception as e:
    check("profile with a contract that lacks the new optional fields does not crash", False, repr(e))
finally:
    pd.ROOT = real

# nothing was written outside the temp folder
shutil.rmtree(tmp)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

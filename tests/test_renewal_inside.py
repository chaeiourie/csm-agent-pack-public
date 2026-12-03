#!/usr/bin/env python3
"""Renewal already inside 90 days: the playbook block reaches the fact sheet, the note checks and the expansion gate.
Run: python3 tests/test_renewal_inside.py   (reads the dummy portfolio; writes only to a temp folder)
"""
import json, shutil, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "evals"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
import draft_lib, check_playbooks, expansion_triggers
from common import company, load_json, accounts, renewal_motion_unknown
from case_lib import by_name
cfg = company(); day = cfg["today_override"]
kopi = by_name("Kopi Lane Facilities")["account_id"]; iron = by_name("Ironbark Construction")["account_id"]; teak = by_name("Teak and Tin Appliance Repair")["account_id"]

check("playbook: the renewal-t120 headings still pass the format check", check_playbooks.problems()[0] == [])
pb90, pb30 = check_playbooks.tagged("renewal-t120", "inside 90 days"), check_playbooks.tagged("renewal-t120", "inside 30 days")
check("playbook: four inside-90 internal tasks and one inside-30 escalation", len(pb90) == 4 and len(pb30) == 1 and "manager" in pb30[0], str((pb90, pb30)))

fs = draft_lib.fact_sheet(kopi, day)["facts"]; pf = [f for f in fs if f["kind"] == "playbook" and f.get("playbook") == "renewal-t120"]
txt = " | ".join(f["text"] for f in pf)
check("fact sheet, 74 days (Kopi Lane): the inside-90 steps are playbook facts", len(pf) == 4 and "renewal in 74 days, not yet in motion" in txt and "Secure renewal" in txt and "2 working days" in txt and "value summary" in txt, txt)
check("fact sheet, 74 days: no escalation line yet, and the facts are never customer-safe", "manager" not in txt and not any(f["customer_safe"] for f in pf))
import health_status
st = health_status.status_for(kopi, {kopi: {"band": "green", "score": 0, "pending_band": None}}, load_json(f"data/metrics/{kopi}.json", {}), [], [], {"renewal_parked": True, "would_have_fired": []}, cfg)      # a scored green band: without one it is Not assessed (WI-02)
check("status: a green account with the renewal gate record shows expansion parked for the renewal", st["status"] == "green" and st["parked_expansion"] and "renewal inside 90 days" in st["parked_expansion"]["note"], str(st["parked_expansion"]))

# inside 30 days: Ironbark renews in 18 days with a renewal opportunity, so remove it in a copy of the record
real = draft_lib.load_json
def patched(rel, default=None):
    d = real(rel, default)
    if rel == f"data/accounts/{iron}.json": d = {**d, "opportunities": []}
    return d
draft_lib.load_json = patched
try:
    fs30 = draft_lib.fact_sheet(iron, day)["facts"]
finally: draft_lib.load_json = real
t30 = [f for f in fs30 if f["kind"] == "playbook" and f.get("playbook") == "renewal-t120"]
check("fact sheet, 18 days with no renewal opportunity: inside-90 steps plus the escalation line", len(t30) == 5 and any("manager" in f["text"] and f["inside"] == "inside 30 days" for f in t30), str([f["text"] for f in t30]))
check("fact sheet, 18 days WITH a renewal opportunity (as recorded): no inside-90 block", not any(f.get("playbook") == "renewal-t120" for f in draft_lib.fact_sheet(iron, day)["facts"]))
check("fact sheet, 1 day with an opportunity: still no block", not any(f.get("playbook") == "renewal-t120" for f in draft_lib.fact_sheet(teak, day)["facts"]))

# draft_checks: a note that states the playbook timing passes (no D6 fail)
tmp = Path(tempfile.mkdtemp()); nd = tmp / "internal" / day; nd.mkdir(parents=True)
sheet = draft_lib.fact_sheet(kopi, day); (nd / f"{kopi}.facts.json").write_text(json.dumps(sheet) + "\n", encoding="utf-8")
fid = lambda start: next(f["id"] for f in sheet["facts"] if f["text"].startswith(start))
a = load_json(f"data/accounts/{kopi}.json")
used = [fid("Account name"), fid("Renews")] + [f["id"] for f in pf]

ren = next(f for f in sheet["facts"] if f["kind"] == "renewal")["text"]
body = (f"Renewal in 74 days, not yet in motion. {ren}\n\nBlockers on file: none found in the fact sheet.\n\nAsk: please open the renewal opportunity today; the CTA 'Secure renewal' is due in 2 working days.\n\nBy when: today.")
steps = "Your next steps\n- [ ] Tell the AE today.\n- [ ] Open the CTA 'Secure renewal', owner you with the AE, due in 2 working days.\n- [ ] One customer check-in: who signs, purchase steps, timeline.\n- [ ] One-page value summary from the fact sheet for the AE."
h = {"kind": "internal_note", "audience": "ae", "subject": "Renewal in 74 days at Kopi Lane Facilities", "account_id": kopi, "action_ids": ["act-x"], "segment": a["segment"], "play": "renewal-t120", "facts_used": used, "csm_must_check": ["Confirm no renewal opportunity exists."]}
p = nd / f"{kopi}-internal-ae.md"; p.write_text("```json\n" + json.dumps(h, indent=2) + "\n```\n---\n" + body + "\n\n" + steps + "\n", encoding="utf-8")
fl = [c["check"].split()[0] + ": " + c.get("detail", "") for c in draft_lib.check_draft(p)["checks"] if c["result"] == "fail"]
check("draft_checks: a note stating 74 days and 2 working days from the playbook facts has no fail", not fl, str(fl))
p.write_text(p.read_text(encoding="utf-8").replace("74 days, not yet", "75 days, not yet", 1), encoding="utf-8")
check("draft_checks: a wrong day count in the note fails D6", any(x.startswith("D6") for x in [c["check"].split()[0] for c in draft_lib.check_draft(p)["checks"] if c["result"] == "fail"]))
shutil.rmtree(tmp)

# expansion gate: reuse of the existing gate mechanism, new entry beside the old ones
ex = cfg["expansion"]; rk = cfg["risk"]; accs = accounts(); mk = load_json(f"data/metrics/{kopi}.json", {})
why = expansion_triggers.gate_reasons(kopi, mk, None, [], ex, accs[kopi], rk)
check("gate: Kopi Lane (74 days, no renewal opportunity) is gated; the reason names the renewal", any(w.startswith("renewal inside 90 days, not yet in motion") for w in why), str(why))
check("gate: without the account record the old behaviour is unchanged (no renewal reason)", not any("renewal" in w for w in expansion_triggers.gate_reasons(kopi, mk, None, [], ex)))
check("gate: an account with a renewal opportunity is not gated for the renewal", not any("renewal" in w for w in expansion_triggers.gate_reasons(iron, load_json(f"data/metrics/{iron}.json", {}), None, [], ex, accs[iron], rk)))
check("gate: an anniversary (not a final year) is not gated", not expansion_triggers.gate_reasons(kopi, {**mk, "is_final_term_year": False}, None, [], ex, accs[kopi], rk))
check("gate: 120 days out is not gated", not expansion_triggers.gate_reasons(kopi, {**mk, "days_to_renewal": 120}, None, [], ex, accs[kopi], rk))
check("gate: no opportunity export is unknown, not empty: not gated", not expansion_triggers.gate_reasons(kopi, mk, None, [], ex, {**accs[kopi], "opportunities": None}, rk))
check("gate: switching the new entry off removes the gate", not expansion_triggers.gate_reasons(kopi, mk, None, [], {**ex, "gate": {**ex["gate"], "renewal_inside_no_motion": False}}, accs[kopi], rk))
check("gate: the existing gate values are unchanged", ex["gate"]["bands"] == ["orange", "red"] and ex["gate"]["open_p1"] is True and ex["gate"]["open_high_adoption"] is True)

# unknown motion: the weekly one-CSV path has no opportunities file, so the same steps arrive as conditional facts
import subprocess
PRE = "if the renewal is not yet in motion (no renewal record in this file): "
w = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "playbooks", "data/inbox"): shutil.copytree(ROOT / d, w / d, ignore=shutil.ignore_patterns("__pycache__"))
wrun = lambda *a: subprocess.run([sys.executable, *a], cwd=w, capture_output=True, text=True)
wday = json.loads((w / "config/company.json").read_text(encoding="utf-8"))["today_override"]
r = wrun("scripts/weekly.py", str(ROOT / "tests/fixtures/weekly_rich.csv"))
wacc = {json.loads(f.read_text(encoding="utf-8"))["name"]: json.loads(f.read_text(encoding="utf-8")) for f in (w / "data/accounts").glob("*.json")}
check("weekly csv: no opportunities source on the accounts (unknown)", r.returncode == 0 and wacc and all(a.get("opportunities") is None for a in wacc.values()), r.stdout[-200:] + r.stderr[-200:])
def wfacts(name):
    aid = wacc[name]["account_id"]; wrun("scripts/fact_sheet.py", "--account", aid)
    return aid, [f for f in json.loads((w / f"drafts/{wday}/{aid}.facts.json").read_text(encoding="utf-8"))["facts"] if f["kind"] == "playbook" and f.get("playbook") == "renewal-t120"]
for nm in ("Saltmarsh Credit Union", "Hollowell Medical Group"):
    aid, pf2 = wfacts(nm); first = pf2[0]["text"] if pf2 else ""
    check(f"weekly csv, {nm}: four prefixed playbook facts, first step is to confirm with the AE, none customer-safe",
          len(pf2) == 4 and all(PRE in f["text"] for f in pf2) and "confirm with the AE whether the renewal is in motion" in first and not any(f["customer_safe"] for f in pf2), str([f["text"] for f in pf2]))
    print("      " + first)
    m = json.loads((w / f"data/metrics/{aid}.json").read_text(encoding="utf-8")); a2 = wacc[nm]
    sys.path.insert(0, str(w / "scripts"))
    check(f"weekly csv, {nm}: the expansion gate does not fire for the unknown renewal",
          not any("renewal" in x for x in expansion_triggers.gate_reasons(aid, m, None, [], cfg["expansion"], a2, cfg["risk"])))
check("unknown motion: a confirmed-empty or confirmed-present pipeline never takes the unknown branch", not renewal_motion_unknown({"opportunities": []}, {"days_to_renewal": 30}, cfg) and renewal_motion_unknown({"opportunities": None}, {"days_to_renewal": 30}, cfg) and not renewal_motion_unknown({"opportunities": None}, {"days_to_renewal": 120}, cfg))
shutil.rmtree(w.parent)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

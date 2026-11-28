#!/usr/bin/env python3
"""Cycle-4 import defects, end to end in throwaway copies of the repository (the repository itself is never written).

  a  a CS-platform company file (semicolons, byte-order mark) keyed by a CRM id, with the platform's own id and a workspace id, plus a
     DAILY usage file keyed by the workspace id (epoch-millisecond dates, one active count): the usage joins through the account file
  b  a usage file whose ids match no account: never attached in silence (ingest says NOT JOINED, capabilities mark it not assessed,
     selfcheck lists it)
  c  call-recorder JSON with the transcript inline as one text: read as calls, speakers kept
  d  one active count and no live count: A-04 runs on the active share (capabilities and candidates agree), E-01 fires when the active
     count is over the licensed number, no candidate prints None or n/a inside a sentence, validate.py rejects one that does, and the fact
     sheet and draft_checks run for every account
  e  an expiring item's column typed at set-up as 'SSO cert expiry' while the export says 'SSO certificate expiry': offered for confirmation
  f  duplicate spellings ('Acme Ltd', 'ACME Limited', 'Acme') are flagged; a blank Partner cell is direct, a filled one partner-led
  g  join_report reads a semicolon + BOM file
  h  wins: a one-week, two-seat climb is not a recovery; an account over 100% is never 'headroom closing'
All data is invented. Run: python3 tests/test_import_c4.py
"""
import csv, json, shutil, subprocess, sys, tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:900]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp(prefix="imp_c4_"))
BASE = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
END = date(2026, 11, 24)

def sandbox(name, edit=None):
    root = tmp / name
    for d in ("scripts", "config", "schemas", "playbooks"): shutil.copytree(ROOT / d, root / d, ignore=shutil.ignore_patterns("__pycache__"))
    for d in ("data", "signals", "state"): (root / d).mkdir(parents=True, exist_ok=True)
    cfg = json.loads(json.dumps(BASE)); cfg.update(profile="own", today_override="2026-11-25", company="Brightco", core_product="Brightco Hub",
                                                   unit={"singular": "seat", "plural": "seats", "live_word": "live", "live_noun": "go-live"})
    cfg["products"] = {"core": "Brightco Hub", "addons": [], "bundles": []}
    cfg["expansion"] = {k: v for k, v in cfg["expansion"].items() if not k.startswith("E-")}
    cfg["segment"] = {**cfg["segment"], "rule": "top_n", "white_glove_top_n_by_arr_when_unknown": 2}
    cfg["adoption"]["expiring_dependencies"] = [{"id": "A-14", "name": "SSO certificate", "field": "single_sign_on_certificate_expiry", "playbook": "accounting-sync-renewal", "column": "SSO cert expiry"}]
    cfg["adoption"]["core_features"] = []; cfg["speaker_marker"] = "(Brightco)"
    if edit: edit(cfg)
    (root / "config/company.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    h = json.loads((root / "config/history.json").read_text(encoding="utf-8")); h["enabled"] = False; (root / "config/history.json").write_text(json.dumps(h), encoding="utf-8")
    return root

def run(root, *args):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=root, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "CSM_HISTORY": "0"})
    return r.returncode, r.stdout + r.stderr

# name, partner, licensed, active (start, end of the last 30 days), ARR
ACC = [("Acme Ltd", "", 300, (240, 150), 400000), ("Oriel Health Group", "Meridian Resale", 300, (330, 340), 300000), ("Kestrel Freight", "", 120, (90, 92), 90000),
       ("ACME Limited", "", 40, (30, 30), 0), ("Acme", "", 20, (15, 15), 0)]
GS = [f"GS{100 + i}" for i in range(len(ACC))]; SF = [f"0015x00{i:04d}" for i in range(len(ACC))]; WS = [f"ws_{i + 1:03d}" for i in range(len(ACC))]

def write_inbox(inbox, usage_key="workspace"):
    (inbox / "gainsight").mkdir(parents=True); (inbox / "telemetry").mkdir(); (inbox / "gong").mkdir()
    with open(inbox / "gainsight/company.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Gsid", "SFDC_Account_Id", "Name", "Partner", "Next_Renewal_Date", "ARR", "Seats_Licensed", "SSO certificate expiry", "Workspace_Id"])
        for i, (n, p, lic, _, arr) in enumerate(ACC): w.writerow([GS[i], SF[i], n, p, "2027-06-30", arr, lic, "2026-12-05" if i == 0 else "2027-09-01", WS[i]])
    with open(inbox / "telemetry/workspace_usage_daily.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["workspace_id" if usage_key == "workspace" else "customer_ref", "timestamp_ms", "active_users"])
        for i, (_, _, _, (a0, a1), _) in enumerate(ACC):
            for k in range(60):
                d = END - timedelta(days=59 - k); act = a0 if k < 30 else round(a0 + (a1 - a0) * (k - 29) / 30)
                ms = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)
                w.writerow([WS[i] if usage_key == "workspace" else f"ZZ-{i}", ms, act])
    json.dump([{"id": "CALL-1", "account": "Kestrel Freight", "date": "2026-11-12", "title": "Quarterly review",
                "transcript": "Sam Rivera (Brightco): Thanks for joining. Dana Whit (Kestrel): Our data lead who championed this has left the company. Sam Rivera (Brightco): Understood."}],
              open(inbox / "gong/calls.json", "w", encoding="utf-8"))

def cands(root, kind): return [json.loads(l) for f in sorted((root / "signals" / kind).glob("*.candidates.jsonl")) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]

# ---------------------------------------------------------------- a, c, d, e, f, g
ra = sandbox("a"); inbox = ra / "data/inbox_a"; write_inbox(inbox)
rc, o = run(ra, "scripts/setup_stack.py", "data/inbox_a", "--name", "a")
st = json.loads((ra / "config/stacks/a.json").read_text(encoding="utf-8"))
check("a: setup_stack runs and nothing required is BLOCKED", rc == 0 and "BLOCKED" not in o, o[-900:])
check("a: the usage file joins through the account file's workspace column (stack join_keys), said in plain words",
      (st.get("join_keys") or {}).get("telemetry") == "Workspace_Id" and "joined through the account file" in o, (st.get("join_keys"), o[-600:]))
check("e: the column typed at set-up ('SSO cert expiry') is matched to the nearest real header and offered, not used",
      "nearest real column is \"SSO certificate expiry\"" in o and (st.get("to_confirm") or {}).get("gs_company", {}).get("SSO certificate expiry") == "single_sign_on_certificate_expiry", o[-900:])
rc, o2 = run(ra, "scripts/setup_stack.py", "data/inbox_a", "--name", "a", "--force", "--accept-guesses")
st = json.loads((ra / "config/stacks/a.json").read_text(encoding="utf-8"))
check("e: once accepted, the expiry column is mapped and no 'to confirm' line for it is printed again",
      (st["sources"].get("gs_company") or {}).get("aliases", {}).get("single_sign_on_certificate_expiry") == ["SSO certificate expiry"] and "nearest real column" not in o2, o2[-700:])
check("c: the call JSON with an inline transcript is read as calls", not st["sources"]["call"].get("absent") and "call transcript(s) from JSON" in o2, (st["sources"]["call"], o2[-500:]))
for step in (["scripts/ingest.py", "data/inbox_a"], ["scripts/compute_metrics.py"], ["scripts/adoption_triggers.py"], ["scripts/expansion_triggers.py"], ["scripts/compute_trends.py"],
             ["scripts/win_triggers.py"], ["scripts/quiet_risk.py"], ["scripts/compute_risk.py", "candidates"]):
    rc, out = run(ra, *step); check(f"a: {step[0].split('/')[-1]} runs", rc == 0, out[-600:])
    if step[0].endswith("ingest.py"): ingest_out = out
acc = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ra / "data/accounts").glob("*.json")}
check("a: every account has its usage attached (none silently empty)", acc and all(len((a.get("telemetry") or {}).get("history") or []) == 60 for a in acc.values()),
      {a["name"]: len((a.get("telemetry") or {}).get("history") or []) for a in acc.values()})
check("c: the call joins its account by the name in the export, speakers kept", len(acc[SF[2]].get("calls") or []) == 1
      and "Dana Whit (Kestrel):" in Path(acc[SF[2]]["calls"][0]["transcript"]).read_text(encoding="utf-8") if (acc[SF[2]].get("calls") or []) and Path(acc[SF[2]]["calls"][0]["transcript"]).is_file()
      else (ra / acc[SF[2]]["calls"][0]["transcript"]).read_text(encoding="utf-8").count("(Kestrel):") == 1 if acc[SF[2]].get("calls") else False, acc[SF[2]].get("calls"))
check("f: 'Acme Ltd', 'ACME Limited' and 'Acme' are flagged as possible duplicates", "possible duplicate accounts: Acme Ltd / ACME Limited / Acme" in ingest_out, ingest_out[-800:])
check("f: a filled Partner cell is partner-led, a blank one direct (no company default set)", acc[SF[1]]["channel_model"] == "partner_led" and acc[SF[1]]["partner_name"] == "Meridian Resale"
      and acc[SF[0]]["channel_model"] == "direct", [(a["name"], a["channel_model"]) for a in acc.values()])
cp = json.loads((ra / "state/capabilities.json").read_text(encoding="utf-8")); uc = {u["id"]: u for u in cp["use_cases"]}
check("d: with one active count, A-04 and E-01 run on it with limits (labelled), never 'not assessed' while a candidate fires",
      uc["A-04"]["status"] == "degraded" and "one active count" in uc["A-04"]["fallback"].lower() and uc["E-01"]["status"] == "degraded", (uc["A-04"], uc["E-01"]))
ad, ex = cands(ra, "adoption"), cands(ra, "expansion")
a04 = [s for s in ad if s["trigger_id"] == "A-04" and s["account_id"] == SF[0]]
check("d: the active-share fall fires A-04 for Acme Ltd, quoting active of licensed", a04 and "of 300 licensed" in a04[0]["evidence"][0]["quote"], [(s["trigger_id"], s["summary"], s["evidence"]) for s in ad])
e01 = [s for s in ex if s["trigger_id"] == "E-01" and s["account_id"] == SF[1]]
check("d: 340 active on 300 licensed fires E-01 on the active count, and says which measure", e01 and "active count" in e01[0]["summary"] and "340 of 300" in e01[0]["evidence"][0]["quote"],
      [(s["trigger_id"], s["account_id"], s["summary"]) for s in ex])
inactive = {u["id"] for u in cp["use_cases"] if u["status"] == "inactive"}
allc = [s for k in ("adoption", "expansion", "risk", "wins", "quiet") for s in cands(ra, k)]
check("d: no candidate is written for a use case capabilities marks not assessed", not [s["trigger_id"] for s in allc if s["trigger_id"] in inactive], [s["trigger_id"] for s in allc if s["trigger_id"] in inactive])
import re
bad = [s["summary"] + " | " + " ".join(e.get("quote", "") for e in s["evidence"]) for s in allc if re.search(r"None\s*%|\(None|n/a of|of n/a", s["summary"] + " ".join(e.get("quote", "") for e in s["evidence"]))]
check("d: no candidate prints None or n/a inside a sentence", not bad, bad)
for k in ("adoption", "expansion", "risk"):
    f = next((ra / "signals" / k).glob("*.candidates.jsonl"), None)
    rc, out = run(ra, "scripts/validate.py", f.relative_to(ra)) if f else (1, "no file")
    check(f"d: validate.py accepts the {k} candidates", rc == 0, out[-400:])
badrow = dict(a04[0]); badrow["evidence"] = [{**a04[0]["evidence"][0], "quote": "active n/a of 180 licensed (None%)"}]
(ra / "signals/adoption/bad.jsonl").write_text(json.dumps(badrow) + "\n", encoding="utf-8")
rc, out = run(ra, "scripts/validate.py", "signals/adoption/bad.jsonl")
check("d: validate.py rejects a placeholder printed inside a sentence ('n/a of', 'None%')", rc != 0 and "missing value inside a sentence" in out, out[-400:])
for aid in acc:
    rc, out = run(ra, "scripts/fact_sheet.py", "--account", aid)
    check(f"d: fact_sheet runs for {acc[aid]['name']} (one active count, no live count)", rc == 0 and "Traceback" not in out, out[-500:])
fs = (ra / "drafts").rglob(f"{SF[0]}.facts.json"); fs = next(fs, None)
facts = json.loads(fs.read_text(encoding="utf-8"))["facts"] if fs else []
fa = next((f for f in facts if "were active" in f["text"] and "licensed" in f["text"]), None)
check("d: the fact sheet states the active share of licensed, labelled derived", fa and "derived" in fa["text"], [f["text"] for f in facts][:12])
if fs and fa:
    draft = fs.parent / f"{SF[0]}-usage-drop-check.md"
    head = {"kind": "internal_note", "audience": "ae", "subject": "Acme Ltd: active use fell", "account_id": SF[0], "action_ids": [], "segment": acc[SF[0]]["segment"],
            "play": "usage-drop-check", "facts_used": [fa["id"]], "csm_must_check": ["Confirm the active count with the customer."]}
    draft.write_text("```json\n" + json.dumps(head, indent=2) + "\n```\n---\nA heads-up on Acme Ltd.\n\n" + fa["text"] + f" ({fa['id']}).\n\nAsk: can we talk today?\n", encoding="utf-8")
    rc, out = run(ra, "scripts/draft_checks.py", draft)
    check("d: draft_checks runs on a draft for an account with one active count", rc == 0 and "Traceback" not in out and draft.with_name(draft.stem + ".checks.json").is_file(), out[-500:])
rc, out = run(ra, "scripts/join_report.py", "data/inbox_a", "--stack", "a", "--out", "state/jr.json")
jr = json.loads((ra / "state/jr.json").read_text(encoding="utf-8")) if rc == 0 else {}
check("g: join_report reads the semicolon + BOM company file and joins the usage through the workspace column", rc == 0 and "Traceback" not in out
      and jr["sources"]["telemetry"]["in_source_not_in_accounts"]["count"] == 0, out[-600:])

# ---------------------------------------------------------------- b: a usage file whose ids join nothing
rb = sandbox("b"); write_inbox(rb / "data/inbox_b", usage_key="other")
run(rb, "scripts/setup_stack.py", "data/inbox_b", "--name", "b")
sb = json.loads((rb / "config/stacks/b.json").read_text(encoding="utf-8"))
sb["sources"]["telemetry"].setdefault("aliases", {})["account_id"] = ["customer_ref"]      # the tester's alias: makes the source 'mapped' with ids that match nothing
(rb / "config/stacks/b.json").write_text(json.dumps(sb), encoding="utf-8")
rc, out = run(rb, "scripts/ingest.py", "data/inbox_b")
cpb = json.loads((rb / "state/capabilities.json").read_text(encoding="utf-8")) if (rb / "state/capabilities.json").is_file() else {"sources": {}, "use_cases": []}
check("b: a usage file that joins no account is said loudly by ingest, with its id column and example ids on both sides",
      rc == 0 and "NOT JOINED" in out and "0 of 300 rows matched an account" in out and "'customer_ref'" in out and "ZZ-0" in out and SF[0] in out, out[-900:])
check("b: ... and it is not assessed (capabilities), never read as 'no usage' for every account",
      not cpb["sources"].get("telemetry", {}).get("present") and next(u for u in cpb["use_cases"] if u["id"] == "A-05")["status"] == "inactive", cpb["sources"].get("telemetry"))
(rb / "config/adapters.json").write_text(json.dumps({**json.loads((ROOT / "config/adapters.json").read_text(encoding="utf-8")), "stack": "b"}), encoding="utf-8")
rc, out = run(rb, "scripts/selfcheck.py", "data/inbox_b")
check("b: selfcheck lists it under what to fix", "NOT JOINED" in out.split("What to fix next")[-1], out[-900:])

# ---------------------------------------------------------------- h: wins
sys.path.insert(0, str(ROOT / "scripts"))
import trend_triggers
from compute_trends import trend_config
cfgt = trend_config(); ad_ = BASE["adoption"]
def series(points):
    vals = [{"date": d, "value": v, "count": None} for d, v in points]
    lo = min(vals, key=lambda x: (x["value"], x["date"])); hi = max(vals, key=lambda x: x["value"])
    return {"status": "assessed", "first": vals[0], "last": vals[-1], "trough": [x for x in vals if x["value"] == lo["value"]][-1], "peak": hi, "points": len(vals),
            "span_days": 63, "change": round(vals[-1]["value"] - vals[0]["value"], 1), "direction": "rising", "consecutive_falls": 0,
            "evidence": [{"source": "telemetry", "record_id": "X", "date": vals[0]["date"], "quote": "live 33 of 40 licensed"}, {"source": "telemetry", "record_id": "X", "date": vals[-1]["date"], "quote": "live 35 of 40 licensed"}]}
acct = {"account_id": "X", "name": "X", "segment": "scale"}
week = series([("2026-09-21", 86.0), ("2026-10-05", 85.0), ("2026-10-19", 84.0), ("2026-11-02", 83.0), ("2026-11-16", 82.5), ("2026-11-23", 87.5)])
got = {s["trigger_id"] for s in trend_triggers.evaluate({"account_id": "X", "series": {"activation_pct": week}}, acct, {}, cfgt, ad_, date(2026, 11, 25))}
check("h: a one-week climb of 5 points (two seats) is not a recovery (T-02, so no W-01)", "T-02" not in got, got)
over = series([("2026-09-21", 90.0), ("2026-10-19", 98.0), ("2026-11-23", 107.8)])
got = {s["trigger_id"]: s for s in trend_triggers.evaluate({"account_id": "X", "series": {"activation_pct": over}}, acct, {}, cfgt, ad_, date(2026, 11, 25))}
check("h: an account at 107.8% is never 'within 5 points ... headroom is closing' (T-08, so no W-06)", "T-08" not in got, [s["summary"] for s in got.values()])

shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)

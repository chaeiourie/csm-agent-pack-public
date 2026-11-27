#!/usr/bin/env python3
"""A fact that rests on a column a rule mapped and the CSM has not confirmed is labelled assumed on the fact sheet, and a draft that uses it must name the
column (check D28). After the CSM confirms, the label is gone. Run: python3 tests/test_assumed_facts.py   (throwaway copy; the repository is not written)"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
TMP = Path(tempfile.mkdtemp()); r = TMP / "copy"
shutil.copytree(ROOT, r, ignore=shutil.ignore_patterns(".git", "__pycache__", "dist"))
def sh(*args):
    p = subprocess.run([sys.executable, *args], cwd=r, capture_output=True, text=True, timeout=600, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "CSM_IGNORE_PERSONAL": "1"})
    return p.returncode, p.stdout + p.stderr
AID = "001TR00010000DUMMY"
tel = r / "data/inbox/telemetry/seat_counts.csv"
tel.write_text(tel.read_text().replace("activated_seats", "Seats Onboarded Total", 1))
sh("scripts/ingest.py"); sh("scripts/compute_metrics.py")

SNIP = r'''
import json, sys
sys.path.insert(0, "scripts")
import draft_lib
aid = "%s"; sheet = draft_lib.fact_sheet(aid, "2026-11-14")
act = next(f for f in sheet["facts"] if "licensed" in f["text"] and "are activated" in f["text"])
acct = next(f for f in sheet["facts"] if f["kind"] == "account")
out = {"fact": act, "others_assumed": [f["id"] for f in sheet["facts"] if f.get("label") and "assumed" in f["label"] and f["id"] != act["id"] and "licensed" not in f["text"]]}
import tempfile, pathlib
d = pathlib.Path(tempfile.mkdtemp()); (d / f"{aid}.facts.json").write_text(json.dumps(sheet))
def note(extra):
    h = {"kind": "internal_note", "audience": "self", "subject": "Activation check", "account_id": aid, "action_ids": ["a"], "segment": sheet["segment"], "play": "usage-drop-check",
         "facts_used": [act["id"]], "csm_must_check": ["Confirm the count."]}
    body = "Activation stands at 1173 of 1300 licensed seats, as of 13 November 2026" + extra + "\n\nYour next steps\n- [ ] Look at the account.\n- [ ] Ask the champion.\n- [ ] Note it."
    p = d / f"{aid}-internal-x.md"; p.write_text("```json\n" + json.dumps(h) + "\n```\n---\n" + body + "\n"); return p
res = {}
for k, extra in (("silent", "."), ("named", " (read from the column 'Seats Onboarded Total', not yet confirmed).")):
    r = draft_lib.check_draft(note(extra)); res[k] = [c for c in r["checks"] if c["check"].startswith("D28")]
out["d28"] = res
print(json.dumps(out))
''' % AID
def snippet():
    rc, o = sh("-c", SNIP); return json.loads(o.strip().splitlines()[-1]) if rc == 0 else o
o = snippet()
check("a fact resting on a column a rule mapped says so and names the column", isinstance(o, dict) and "assumed" in (o["fact"].get("label") or "") and "Seats Onboarded Total" in o["fact"]["text"] and o["fact"]["assumed_columns"] == ["Seats Onboarded Total"], o)
check("a draft that uses it without naming the column fails D28", isinstance(o, dict) and [c["result"] for c in o["d28"]["silent"]] == ["fail"], o)
check("a draft that names the column passes D28", isinstance(o, dict) and [c["result"] for c in o["d28"]["named"]] == ["ok"], o)
rc, out = sh("scripts/accept_data.py", "confirm", "telemetry.activated"); check("the CSM confirms the mapping", rc == 0 and "no longer labelled assumed" in out, out)
sh("scripts/ingest.py"); sh("scripts/compute_metrics.py"); o2 = snippet()
check("after the confirmation the fact carries no assumed label and D28 does not apply", isinstance(o2, dict) and "assumed" not in (o2["fact"].get("label") or "") and "assumed" not in o2["fact"]["text"] and o2["d28"]["silent"] == [], o2)
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

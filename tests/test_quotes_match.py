#!/usr/bin/env python3
"""WI-18: quotes must match their source. In a throwaway copy of the repository:
- scripts/validate.py rejects a quoted string (evidence quote, or a quoted phrase in a summary or reason) that is not verbatim in the record;
  whitespace, quote marks and "..." elisions between verbatim fragments are allowed;
- the shipped demo signals pass it;
- an R-10 summary keeps the customer's own words for the data they asked to export;
- a seasonality dismissal is refused when the same window a year earlier shows the level did not fall;
- history "dismissed before" never counts the same day's file;
- when Gainsight and a contact disagree on the last contact, both dates show and the more recent is used.
Run: python3 tests/test_quotes_match.py   (the repository itself is not written)
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/inbox", "playbooks"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def js(rel): return json.loads((tmp / rel).read_text(encoding="utf-8"))
for s in ("ingest.py", "compute_metrics.py"): run(f"scripts/{s}")
D = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]

for kind in ("adoption", "risk", "expansion"):
    rc, out = run("scripts/validate.py", f"signals/{kind}/{D}.jsonl")
    check(f"the shipped demo {kind} signals pass the quote check", rc == 0, out[-400:])

SAND = "001TR00220000DUMMY"
word = "export our job and seat data"
def sig(**kw):
    s = {"signal_id": "x-1", "account_id": SAND, "segment": "scale", "agent": "risk-sentinel", "trigger_id": "R-10", "severity": "high",
         "summary": "They asked how to export their job and seat data if they leave.",
         "evidence": [{"source": "tickets", "record_id": "48057", "date": D, "quote": f"explain how we {word} if we leave."}],
         "confidence": 0.75, "status": "confirmed"}
    s.update(kw); return s
def validate(sigs):
    p = tmp / "signals/risk/zz-test.jsonl"; p.write_text("\n".join(json.dumps(s) for s in sigs) + "\n", encoding="utf-8")
    rc, out = run("scripts/validate.py", str(p.relative_to(tmp))); p.unlink(); return rc, out

rc, out = validate([sig()]); check("a verbatim quote passes", rc == 0, out[-300:])
rc, out = validate([sig(evidence=[{"source": "tickets", "record_id": "48057", "date": D, "quote": "explain  how we export our\njob and seat data if we leave."}])])
check("whitespace differences in a quote are ignored", rc == 0, out[-300:])
rc, out = validate([sig(evidence=[{"source": "tickets", "record_id": "48057", "date": D, "quote": "Please send our current contract ... explain how we export our job and seat data"}])])
check('"..." between verbatim fragments passes', rc == 0, out[-300:])
rc, out = validate([sig(evidence=[{"source": "tickets", "record_id": "48057", "date": D, "quote": "explain how we export our seat inventory data if we leave."}])])
check("a reworded evidence quote fails", rc != 0 and "not verbatim" in out, out[-300:])
rc, out = validate([sig(summary='They wrote "how we export our seat inventory data if we leave" in the ticket.')])
check("a reworded phrase in quote marks inside a summary fails", rc != 0 and "not verbatim" in out, out[-300:])
rc, out = validate([sig(summary="Sandalwood asked in ticket 48057 how to export seat inventory data if they leave.")])
check("an R-10 summary that rewords the data the customer named fails", rc != 0 and "own wording" in out, out[-300:])
rc, out = validate([sig(summary="Sandalwood asked in ticket 48057 how to export their job and seat data if they leave.")])
check("an R-10 summary in the customer's own words passes", rc == 0, out[-300:])
rc, out = validate([sig(summary="Contract copy requested.", evidence=[{"source": "compute_risk", "record_id": SAND, "date": D, "quote": "score 43.1; R-10 43.1"}])])
check("a script's own formatted score line is not held to verbatim", rc == 0, out[-300:])

# seasonality dismissal
SEAS = "001TR00020000DUMMY"
(tmp / "data/trends").mkdir(parents=True, exist_ok=True)
def trend(sentence, change=None, status="available"):
    (tmp / f"data/trends/{SEAS}.json").write_text(json.dumps({"series": {"activation_pct": {"same_window_last_year": {"status": status, "sentence": sentence, "change": change}}}}), encoding="utf-8")
dis = dict(account_id=SEAS, trigger_id="A-05", agent="adoption-monitor", segment="white_glove", severity="medium", status="dismissed",
           summary="Active seats are 62%.", judgement_reason="Seasonality note on the record: active seats dip in winter.",
           evidence=[{"source": "telemetry", "record_id": SEAS, "date": D, "quote": "active in 30 days 984 of 1587 activated (62.0%)"}], confidence=1.0)
p = tmp / "signals/adoption/zz-test.jsonl"
def vseason():
    p.write_text(json.dumps({"signal_id": "a-1", **dis}) + "\n", encoding="utf-8"); rc, out = run("scripts/validate.py", str(p.relative_to(tmp))); p.unlink(); return rc, out
trend("Same window a year earlier: active share fell 9.0 points", -9.0)
rc, out = vseason(); check("a seasonality dismissal stands when the level fell in the same window a year earlier", rc == 0 and "seasonality dismissal" not in out, out[-300:])
trend("Same window a year earlier: the word fell appears here but the number says otherwise", 0.4)
rc, out = vseason(); check("a seasonality dismissal is refused when the level held a year earlier", rc != 0 and "seasonality dismissal" in out, out[-300:])
trend("not available: 1 snapshot", status="not available")
rc, out = vseason(); check("no judgement is made when last year's window is not available", rc == 0 and "seasonality dismissal" not in out, out[-300:])

# word edges, case, evidence-free signals, missing and unreadable records
TEL = "active in 30 days 984 of 1587 activated (62.0%)"
def vq(q, acct=SEAS, **kw):
    s = dict(dis, status="confirmed", judgement_reason="", account_id=acct, evidence=[{"source": "telemetry", "record_id": acct, "date": D, "quote": q}]); s.update(kw)
    p.write_text(json.dumps({"signal_id": "a-2", **s}) + "\n", encoding="utf-8"); rc, out = run("scripts/validate.py", str(p.relative_to(tmp))); p.unlink(); return rc, out
rc, out = vq(TEL); check("the exact telemetry quote passes", rc == 0, out[-300:])
rc, out = vq(TEL[1:]); check("a quote clipped mid-word fails", rc == 1 and "not verbatim" in out, out[-300:])
rc, out = vq(TEL.upper()); check("an all-caps version of a quote fails", rc == 1 and "not verbatim" in out, out[-300:])
rc, out = vq("active in 30 days 84 of 1587 activated (62.0%)"); check("a quote whose number is clipped fails", rc == 1 and "not verbatim" in out, out[-300:])
rc, out = vq(TEL, summary='They said "this phrase is nowhere in the record at all" today.', evidence=[])
check("a quoted phrase in a summary is checked even when there is no evidence", rc == 1 and "not verbatim" in out, out[-300:])
rc, out = vq(TEL, account_id="001TR00020000DUMMY", status="dismissed", judgement_reason='Note: "Expect active seats near 60-65% from November to January." applies')
check("a misquoted reason fails", rc == 1 and "not verbatim" in out, out[-300:])
good = (tmp / f"data/accounts/{SEAS}.json").read_text(encoding="utf-8"); (tmp / f"data/accounts/{SEAS}.json").write_text("{not json", encoding="utf-8")
rc, out = vq(TEL); check("a malformed record is reported, not a crash", rc == 1 and "Traceback" not in out and "not valid JSON" in out, out[-300:])
(tmp / f"data/accounts/{SEAS}.json").write_text(good, encoding="utf-8")

# history: today's own file is not "before"
code = ("import sys; sys.path.insert(0, 'scripts'); import account_history as A; "
        "print(json.dumps({k: sorted(v) for k, v in A.signal_index(30).get('%s', {}).items()}))" % SEAS)
rc, out = run("-c", "import json; " + code)
check("history: the run day's own reviewed file is not counted as an earlier day", rc == 0 and json.loads(out.strip().splitlines()[-1]) == {}, out[-300:])

# two contact sources
rc, out = run("scripts/compute_metrics.py")
m = js("data/metrics/001TR00150000DUMMY.json")
check("two contact sources: the more recent date is used for the days since last contact", m["days_since_last_touch"] == 21, str(m.get("days_since_last_touch")))
gf = [json.loads(l) for l in (tmp / f"signals/risk/{D}.jsonl").read_text(encoding="utf-8").splitlines() if "R-05-001TR00150000DUMMY" in l][0]
check("two contact sources: the shipped Granite Fern R-05 cites the contact's date as evidence", any("2026-10-24" in e["quote"] for e in gf["evidence"]), str(gf["evidence"]))
check("two contact sources: both dates appear in the source line", "2026-10-24" in m.get("last_touch_source", "") and "2026-06-27" in m.get("last_touch_source", ""), m.get("last_touch_source", ""))
sys.path.insert(0, str(ROOT / "scripts")); import validate as V
check("a script's own row (agent ends -script) is not held to the analyst quote rule", V.quote_errors({"agent": "quiet-script", "account_id": "NO-SUCH-ACCOUNT-1", "evidence": [{"source": "x", "quote": "formatted by a script"}]}) == [])
errs = V.quote_errors({"account_id": "NO-SUCH-ACCOUNT-1", "summary": "x", "evidence": [{"source": "tickets", "record_id": "1", "date": "2026-01-01", "quote": "some customer words here"}]})
check("an account with no record cannot have its quote checked: an error, not silence", len(errs) == 1 and "no record" in errs[0], str(errs))
shutil.rmtree(tmp.parent)
print(f"\n{fails} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

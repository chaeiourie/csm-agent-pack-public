#!/usr/bin/env python3
"""The renewal risk register (scripts/risk_register.py, docs/RISK_REGISTER.md), in a throwaway copy of the repository.
Enrolment follows each rule; the stale flag starts at 14 days; `update` records only the fields given and refuses bad input;
ARR and forecast say "not available" when missing; nothing changes a status or sends; the board shows the register; the digest
and the briefing-writer's context carry the stale count (and the writer may state it, but not a number that is not there).
Run: python3 tests/test_risk_register.py   (the repository itself is not written)
"""
import hashlib, json, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/inbox", "playbooks"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args, env=None):
    import os
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env={**os.environ, **(env or {})}); return r.returncode, r.stdout + r.stderr
def js(rel): p = tmp / rel; return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
def put(rel, obj): (tmp / rel).write_text(json.dumps(obj), encoding="utf-8")
cfgp = tmp / "config/company.json"; D = json.loads(cfgp.read_text(encoding="utf-8"))["today_override"]
for step in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/health_status.py"]):
    rc, out = run(*step); check("set-up step runs: " + step[0], rc == 0, out[-200:])

H = js(f"state/health/{D}.json"); ids = sorted(H["accounts"])
# a clean slate: every account green, nothing open, no champion flag, no watch, renewal far away
for aid in ids:
    v = H["accounts"][aid]; v.update(status="green", label="Green", reasons=[], open_risk=[], champion_watch=None, watch=None)
    m = js(f"data/metrics/{aid}.json"); m["days_to_renewal"] = 900; put(f"data/metrics/{aid}.json", m)
put(f"state/health/{D}.json", H)
def register():
    rc, out = run("scripts/risk_register.py"); return rc, out, js(f"state/risk_register/{D}.json")
def rows(reg): return {r["account_id"]: r for r in reg["rows"]}
rc, out, reg = register()
check("a clean portfolio enrols nobody and says so", rc == 0 and reg["rows"] == [] and "no account is enrolled" in out, out)

def setup(aid, status=None, reasons=None, open_risk=None, champion=None, watch=None, dtr=None):
    H = js(f"state/health/{D}.json"); v = H["accounts"][aid]
    for k, val in (("status", status), ("reasons", reasons), ("open_risk", open_risk), ("champion_watch", champion), ("watch", watch)):
        if val is not None: v[k] = val
    put(f"state/health/{D}.json", H)
    if dtr is not None: m = js(f"data/metrics/{aid}.json"); m["days_to_renewal"] = dtr; put(f"data/metrics/{aid}.json", m)
def risk(trig, sev, scores=True):
    # the signal is also in today's reviewed file: only a reviewed signal enrols (WI-41)
    with (tmp / f"signals/risk/{D}.jsonl").open("a", encoding="utf-8") as fh: fh.write(json.dumps({"signal_id": f"s-{trig}", "trigger_id": trig, "status": "confirmed", "severity": sev}) + "\n")
    return [{"trigger_id": trig, "severity": sev, "status": "confirmed", "signal_id": f"s-{trig}", "points": 10.0, "scores": scores}]
def reset(aid): setup(aid, status="green", reasons=[], open_risk=[], champion={} and None, watch=None, dtr=900); H = js(f"state/health/{D}.json"); H["accounts"][aid]["champion_watch"] = None; put(f"state/health/{D}.json", H)
def enrolled(aid): return rows(register()[2]).get(aid)
a, b, c, d, e = ids[:5]

setup(a, status="red", dtr=900)
r = enrolled(a); check("red enrols whatever the renewal date", r and r["enrolled_by"] == ["red"], r)
reset(a)
setup(b, status="yellow", reasons=["risk"], dtr=179); r = enrolled(b)
check("a risk reason with renewal inside 180 days enrols", r and r["enrolled_by"] == ["risk_renewal"], r)
setup(b, dtr=180); check("... 180 days is inside", enrolled(b) is not None)
setup(b, dtr=181); check("... 181 days is outside: not enrolled", enrolled(b) is None)
cfg = json.loads(cfgp.read_text(encoding="utf-8")); cfg["risk"]["register"]["enrol_risk_within_days"] = 200; cfgp.write_text(json.dumps(cfg), encoding="utf-8")
check("... the window is read from config (200)", enrolled(b) is not None)
cfg["risk"]["register"]["enrol_risk_within_days"] = 180; cfgp.write_text(json.dumps(cfg), encoding="utf-8")
setup(b, reasons=["adoption"], dtr=10); check("an adoption reason alone does not enrol, however near the renewal", enrolled(b) is None)
setup(b, reasons=["champion"], dtr=100); check("a champion reason with renewal near enrols", enrolled(b) is not None)
reset(b)

REVIEWED = (tmp / f"signals/risk/{D}.jsonl").read_bytes()
setup(c, status="yellow", open_risk=[dict(x, signal_id="s-unreviewed") for x in risk("R-10", "medium")], dtr=900)
check("WI-41: an open risk row that is not in today's reviewed file (an unreviewed candidate) does not enrol", enrolled(c) is None)
setup(c, status="yellow", open_risk=risk("R-10", "medium"), dtr=900); r = enrolled(c)
check("a listed trigger open at the minimum severity enrols, renewal far away", r and r["enrolled_by"] == ["trigger:R-10"], r)
setup(c, open_risk=risk("R-10", "low")); check("a listed trigger below the minimum severity does not", enrolled(c) is None)
setup(c, open_risk=risk("R-02", "high")); check("a trigger not in enrol_triggers does not", enrolled(c) is None)
setup(c, open_risk=risk("R-10", "high", scores=False)); check("a context-only signal that does not score does not", enrolled(c) is None)
cfg["risk"]["register"]["enrol_triggers"] = ["R-02"]; cfgp.write_text(json.dumps(cfg), encoding="utf-8")
setup(c, open_risk=risk("R-02", "high")); check("the trigger list is read from config", enrolled(c) is not None)
cfg["risk"]["register"]["enrol_triggers"] = ["R-01", "R-04", "R-10"]; cfgp.write_text(json.dumps(cfg), encoding="utf-8")
reset(c); (tmp / f"signals/risk/{D}.jsonl").write_bytes(REVIEWED)

cw = {"arr": 1000.0, "currency": "USD", "share_pct": 1.0, "days_to_renewal": 100, "rank": 1}
setup(d, champion=cw, dtr=100); r = enrolled(d)
check("green churn (champion left, still green) with the renewal near enrols", r and r["enrolled_by"] == ["green_churn"] and r["status"] == "green", r)
setup(d, dtr=400); check("... with the renewal far away it does not", enrolled(d) is None)
cfg["risk"]["register"]["enrol_green_churn"] = False; cfgp.write_text(json.dumps(cfg), encoding="utf-8"); setup(d, dtr=100)
check("... and the switch enrol_green_churn false turns it off", enrolled(d) is None)
cfg["risk"]["register"]["enrol_green_churn"] = True; cfgp.write_text(json.dumps(cfg), encoding="utf-8")
reset(d)
setup(e, watch={"points": 8, "families": 2}, dtr=100); check("a quiet-risk watch account is not enrolled by the watch", enrolled(e) is None)
reset(e)

# fields: ARR and forecast say "not available"; the renewal opportunity's forecast is shown
setup(a, status="red", dtr=30)
acc = js(f"data/accounts/{a}.json"); acc["arr"] = {"amount": None, "currency": None}; acc["opportunities"] = []; put(f"data/accounts/{a}.json", acc)
rc, out = run("scripts/risk_register.py", "--md"); r = rows(js(f"state/risk_register/{D}.json"))[a]
check("ARR missing shows 'not available', never blank", r["arr"]["text"] == "not available" and "ARR: not available" in out, r["arr"])
check("no renewal opportunity: forecast 'not available'", r["forecast_category"] == "not available")
acc["arr"] = {"amount": 96000.0, "currency": None}; put(f"data/accounts/{a}.json", acc)
check("ARR without a currency says so", "currency not available" in enrolled(a)["arr"]["text"])
acc["arr"] = {"amount": 96000.0, "currency": "AUD"}
acc["opportunities"] = [{"type": "Renewal", "close_date": "2027-03-01", "forecast": "Commit"}, {"type": "Expansion", "close_date": "2027-01-01", "forecast": "Best Case"}]; put(f"data/accounts/{a}.json", acc)
r = enrolled(a); check("ARR with currency; forecast from the Renewal opportunity, not an expansion one", r["arr"]["text"] == "96,000 AUD" and r["forecast_category"] == "Commit", r)
check("days to renewal and the renewal date come from data/metrics and the account", r["days_to_renewal"] == 30 and r["renewal_date"] == acc["renewal"]["date"])
check("a row has no main risk when nothing is open: said, not invented", r["main_risk"] is None and "no open risk signal on record" in run("scripts/risk_register.py", "--md")[1])

# main risk with evidence ids, from a reviewed signal that is really in the file
real = json.loads((tmp / f"signals/risk/{D}.jsonl").read_text(encoding="utf-8").splitlines()[0]); want = list(dict.fromkeys(f"{x['source']} {x['record_id']} {x['date']}" for x in real["evidence"]))
setup(a, open_risk=[{"trigger_id": "R-01", "severity": "high", "status": "confirmed", "signal_id": real["signal_id"], "points": 10.0, "scores": True},
                    {"trigger_id": "R-03", "severity": "medium", "status": "confirmed", "signal_id": "s-other", "points": 99.0, "scores": True}])
mr = enrolled(a)["main_risk"]
check("main risk is the highest severity, with its evidence ids once each", mr["trigger_id"] == "R-01" and mr["evidence"] == want and mr["signal_id"] == real["signal_id"] and mr["summary"] != "not available", mr)

# the CSM's own entries
def upd(*args, day=None): return run("scripts/risk_register.py", "update", *args, env={"CSM_TODAY": day} if day else None)
store = tmp / "reviews/risk_register.jsonl"
name = acc["name"]
rc, out = upd(name, "--owner", "the CSM", day="2026-11-01"); lines = store.read_text(encoding="utf-8").splitlines()
ent = json.loads(lines[0])
check("update records only the fields given", rc == 0 and set(ent) == {"date", "account_id", "account_name", "owner"} and ent["date"] == "2026-11-01" and ent["owner"] == "the CSM", ent)
before = store.read_text(encoding="utf-8")
for label, args in (("no field given", (name,)), ("a bad due date", (name, "--due", "tomorrow")), ("an unknown account", ("No Such Customer", "--note", "x")),
                    ("an unknown option", (name, "--colour", "red")), ("an option with no value", (name, "--plan")), ("no account", ())):
    rc, out = upd(*args); check(f"update refuses {label} and records nothing", rc != 0 and store.read_text(encoding="utf-8") == before, out[-150:])
rc, out = upd("a", "--note", "x"); check("update refuses an ambiguous account name and records nothing", rc != 0 and store.read_text(encoding="utf-8") == before and "matches" in out, out[-150:])
r = enrolled(a); check("13 days since the update (the CSM's entry of 1 Nov, run date 14 Nov): not stale; owner shown; plan not set", not r["stale"] and r["owner"] == "the CSM" and r["plan"] is None and r["days_since_update"] == 13, r)
upd(name, "--plan", "Executive call, then a value review", "--due", "2026-12-01", "--note", "call booked", day="2026-10-31")
r = enrolled(a)
check("the latest entry of each field wins and an earlier owner stays; the newest entry date is the last update", r["owner"] == "the CSM" and r["plan"].startswith("Executive call") and r["due"] == "2026-12-01" and r["last_update"] == "2026-11-01", r)
upd(name, "--note", "fresh", day="2026-10-31"); upd(name, "--owner", "x", day="2026-10-31")
store.write_text("\n".join(l for l in store.read_text(encoding="utf-8").splitlines() if '"2026-11-01"' not in l) + "\n", encoding="utf-8")      # leave only entries dated 31 Oct: 14 days before the run date
r = enrolled(a); check("14 days with no update is stale", r["stale"] and r["days_since_update"] == 14 and r["stale_reason"] == "no update in 14 days", r)
check("a row with no entry at all reads 'New: needs an owner and a plan', not stale wording", all(x["stale_reason"] == "New: needs an owner and a plan" for x in register()[2]["rows"] if x["account_id"] != a) or len(register()[2]["rows"]) == 1)
upd(name, "--note", "x", day="2026-11-14"); check("an entry on the run date clears the flag", not enrolled(a)["stale"])
reg = register()[2]; check("counts: rows and stale from the rows themselves", reg["counts"] == {"rows": len(reg["rows"]), "stale": sum(x["stale"] for x in reg["rows"]), "no_entry_yet": sum(x["last_update"] is None for x in reg["rows"] if x["stale"])}, reg["counts"])
setup(a, status="green", reasons=[], open_risk=[], dtr=900); check("an account that stops qualifying leaves the register; its entries stay on file", enrolled(a) is None and store.exists())
setup(a, status="red", dtr=30)

# never changes a status, never sends
snap = lambda: hashlib.sha256(json.dumps(js(f"state/health/{D}.json"), sort_keys=True).encode()).hexdigest()
h0 = snap(); run("scripts/risk_register.py", "--md"); upd(name, "--note", "again", day="2026-11-14")
check("the register changes no status", snap() == h0)
check("the register sends nothing and writes nothing outward", not (tmp / "outbox").exists() and not (tmp / "state/writes.jsonl").exists())
src = (ROOT / "scripts/risk_register.py").read_text(encoding="utf-8")
check("the script holds no connector, mail or network call", not any(w in src for w in ("urllib", "requests", "smtplib", "mcp__", "subprocess", "socket")))
check("generic wording: no company or product name in the script or the config block", json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))["company"].lower() not in (src + json.dumps(json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))["risk"]["register"])).lower())

# the board, the digest, the briefing
(tmp / "state/KILL_SWITCH").unlink(missing_ok=True)
rc, out = run("scripts/rank_actions.py"); check("ranking runs in the copy", rc == 0, out[-300:]); rc2, out2 = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8") if (tmp / "site/board.html").is_file() else ""
check("the board builds with the register", rc2 == 0, out2[-300:])
check("the board shows the counts first, then the Today list, then the register among the collapsed sections", 0 <= page.find('id="h-states"') < page.find('id="h-top"') < page.find('id="h-reg"'))
check("the board lists the enrolled account with its owner, plan and ARR", f'data-register="{a}"' in page and "Owner: x" in page and "96,000 AUD" in page)
bd = js(f"state/board/{D}.json"); check("the board's data file carries the register", bd["risk_register"]["counts"]["rows"] == len(register()[2]["rows"]))
os_ = js("state/health/2026-11-14.json"); (tmp / f"state/health/{D}.json").rename(tmp / "h.bak")
rc, out = run("scripts/risk_register.py"); check("no status file: the command stops and says why", rc != 0 and "is missing" in out and "/scan" in out, out)
(tmp / "h.bak").rename(tmp / f"state/health/{D}.json")

rc, ctx = run("scripts/briefing.py", "context"); line = [l for l in ctx.splitlines() if l.startswith("Renewal risk register:")]
check("the briefing-writer's context carries the register's count line and no plan, owner or note text", len(line) == 1 and "stale" in line[0] and "Executive call" not in ctx and "call booked" not in ctx, line)
code = ("import sys; sys.path.insert(0, 'scripts'); import briefing, json\n"
        "acts = briefing.digest_actions(); ctx = briefing.context_text(); ids = [a['action_id'] for a in acts]\n"
        "def errs(story): return briefing.validate({'headline': 'Where to start.', 'story': [story], 'order': ids}, acts, ctx)\n"
        "n = [int(x) for x in __import__('re').findall(r'\\d+', %r)]\n"
        "print(json.dumps({'ok': errs('The register has %%d rows and %%d stale.' %% (n[0], n[1])), 'bad': errs('The register has 999 stale rows.'), 'acts': len(acts)}))" % line[0])
rc, out = run("-c", code); res = json.loads(out.strip().splitlines()[-1])
check("the writer may state the stale count from its context", res["acts"] > 0 and res["ok"] == [], res)
check("... and is refused a count that is not in its context", any("999" in x for x in res["bad"]), res["bad"])

rc, out = run("scripts/scribe.py", "--dry"); check("the digest (scribe --dry) carries the count line", rc == 0 and line[0] in out, out[-300:])
print(f"\n{fails} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

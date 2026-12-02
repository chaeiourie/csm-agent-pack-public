#!/usr/bin/env python3
"""The daily loop closes (WI-07): what the CSM decided on one day still counts on the next, in ranking and in /today.
Runs several simulated days in a throwaway copy (CSM_TODAY moves the date; the reviewed signals are copied forward and edited).
Run: python3 tests/test_daily_loop.py
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/dummy", "data/inbox", "playbooks"):
    if (ROOT / d).is_dir(): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir(exist_ok=True)
for f in ("capabilities.json", "capabilities.md"):
    if (ROOT / "state" / f).is_file(): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
D1 = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
env = {k: v for k, v in os.environ.items() if k != "CSM_TODAY"}
def run(*args, day=None):
    e = dict(env, **({"CSM_TODAY": day} if day else {}))
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env=e)
    return r.returncode, r.stdout + r.stderr
def jl(p): return [json.loads(l) for l in (tmp / p).read_text(encoding="utf-8").splitlines() if l.strip()] if (tmp / p).is_file() else []
def queue(): return json.loads((tmp / "actions/queue.json").read_text(encoding="utf-8"))
def act(q, name, tid): return next((a for a in q["actions"] if a["account_name"].startswith(name) and a["trigger_id"] == tid), None)
def day_of(n):
    from datetime import date, timedelta
    return (date.fromisoformat(D1) + timedelta(days=n)).isoformat()

steps = ([] if (tmp / "data/inbox/salesforce").is_dir() else [["scripts/generate_dummy_data.py"]]) + [["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"]]
for s in steps:
    rc, out = run(*s)
    if rc: check(f"setup: {' '.join(s)}", False, out[-300:]); sys.exit(1)

def day_run(d, edit=None):
    """Copy D1's reviewed signals to day d (edit(kind, rows) may change them), then rank and compute the status for that day."""
    for k in ("adoption", "risk", "expansion"):
        rows = jl(f"signals/{k}/{D1}.jsonl")
        if edit: rows = edit(k, rows)
        (tmp / f"signals/{k}/{d}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    for s in (["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"]):
        rc, out = run(*s, day=d)
        if rc: check(f"day {d}: {' '.join(s)}", False, out[-300:]); return None
    return queue()

q1 = queue()
check("each ranking run leaves a run record (actions/runs/<date>.json) and a portfolio-changes file",
      (tmp / f"actions/runs/{D1}.json").is_file() and (tmp / f"state/portfolio_changes/{D1}.json").is_file())
SC, MQ, OB, KL, TJ, MP = act(q1, "Southern Cross", "R-04"), act(q1, "Meridian Quay", "R-01"), act(q1, "Orchid Bay", "R-07"), act(q1, "Kopi Lane", "R-09"), act(q1, "Tanjong", "A-04"), act(q1, "Monsoon Peak", "R-03")
check("the demo has the actions this test decides on", all([SC, MQ, OB, KL, TJ, MP]), [bool(x) for x in (SC, MQ, OB, KL, TJ, MP)])

# day 1: the CSM decides
F = "scripts/feedback.py"
rc, o = run(F, SC["action_id"], "done", "called the new ops lead"); check("done is recorded and echoes the account name", rc == 0 and "Southern Cross Refrigeration" in o and "Recorded" in o, o)
rc, o = run(F, MQ["action_id"], "wrong", "they mentioned Wrenchly only as a comparison"); check("wrong is recorded", rc == 0, o)
rc, o = run(F, OB["action_id"], "dismissed"); check("dismissed is recorded", rc == 0, o)
rc, o = run(F, KL["action_id"], "snoozed"); check("snoozed without a date records nothing", rc != 0 and "--until" in o and len(jl("actions/history.jsonl")) == 3, o)
rc, o = run(F, KL["action_id"], "snoozed", "--until", day_of(40)); check("snoozed with --until is recorded", rc == 0 and "parked until" in o, o)
rc, o = run(F, TJ["action_id"], "done", "emailed the admin", "--follow-up", day_of(3)); check("done with a follow-up date is recorded", rc == 0 and "follow up on" in o, o)
rc, o = run(F, MP["action_id"], "done"); check("done on a medium action", rc == 0, o)
rc, o = run(F, TJ["action_id"], "sent_edited"); check("sent_edited is refused for an action with no draft", rc != 0 and "no draft" in o, o)
row = [r for r in jl("actions/history.jsonl") if r["action_id"] == TJ["action_id"]][-1]
check("the record carries the date, the evidence keys and the follow-up", row["date"] == D1 and row.get("evidence_keys") and row["follow_up"]["due"] == day_of(3), row)

rc, o = run("scripts/today.py", "--no-write")
check("/today marks what was handled after the run, and counts it", "Handled today:" in o and "[done by you" in o, o[:1500])
check("/today has 'Since your last run' and 'Waiting on you or due today' sections", "## 2. Since your last run" in o and "## 3. Waiting on you or due today" in o and "Waiting: follow up with Tanjong" in o, o[:1500])

# a draft for an action: sent_edited is accepted
dd = tmp / f"drafts/{D1}"; dd.mkdir(parents=True, exist_ok=True)
ka = act(q1, "Driftwood", "A-14")
(dd / "x-draft.md").write_text("```json\n" + json.dumps({"account_id": ka["account_id"], "action_ids": [ka["action_id"]], "kind": "email"}) + "\n```\n---\nHello.\n", encoding="utf-8")
rc, o = run(F, ka["action_id"], "sent_edited", "softened the opening"); check("sent_edited is accepted for an action that has a draft", rc == 0 and "sent_edited" in o, o)

# day 2: the same signals come in again
D2 = day_of(1); q2 = day_run(D2)
st = lambda q, a: (act(q, a["account_name"], a["trigger_id"]) or {}).get("state")
check("done stays closed while the signal continues", st(q2, SC) == "closed" and "marked it done" in act(q2, SC["account_name"], "R-04")["state_reason"], act(q2, SC["account_name"], "R-04"))
check("wrong stays closed while the evidence is the same", st(q2, MQ) == "closed")
check("dismissed stays closed", st(q2, OB) == "closed" and "parked until" in act(q2, OB["account_name"], "R-07")["state_reason"])
check("snoozed stays closed until its date", st(q2, KL) == "closed")
check("sent with edits closes the action like done", st(q2, ka) == "closed")
check("a closed action takes no digest place", not any(a["in_digest"] for a in q2["actions"] if a["state"] == "closed"))
check("the queue counts closed actions", q2["counts"].get("closed", 0) >= 6, q2["counts"])
rc, o = run("scripts/today.py", "--no-write", day=D2)
check("day 2 /today says what you closed since the last run, and what is parked", "Closed by you: Southern Cross Refrigeration" in o and "Parked: Kopi Lane Facilities" in o, o[:2000])

# day 3: Southern Cross's champion signal clears; Monsoon Peak's rises to high; new evidence on Meridian Quay
D3 = day_of(2)
def edit3(k, rows):
    out = []
    for r in rows:
        if r["account_id"] == SC["account_id"] and r["trigger_id"] == "R-04": continue
        if r.get("account_name") == "Coral Shelf Marine" and r["trigger_id"] == "A-14": continue
        if r["account_id"] == MP["account_id"] and r["trigger_id"] == "R-03": r = {**r, "severity": "high"}
        if r["account_id"] == MQ["account_id"] and r["trigger_id"] == "R-01": r = {**r, "evidence": r["evidence"] + [{**r["evidence"][0], "record_id": "call-new-1", "date": D3}]}
        out.append(r)
    return out
q3 = day_run(D3, edit3)
check("a cleared signal leaves no action", act(q3, SC["account_name"], "R-04") is None)
m3 = act(q3, MP["account_name"], "R-03")
check("a rise in severity reopens a done action and says so", m3["state"] != "closed" and "now high" in (m3.get("csm_earlier") or ""), m3.get("csm_earlier"))
w3 = act(q3, MQ["account_name"], "R-01")
check("wrong reopens when new evidence comes in, and shows 'you said wrong on <date>: <reason>'", w3["state"] != "closed" and "you said wrong on" in (w3.get("csm_earlier") or "") and "comparison" in w3["csm_earlier"], w3.get("csm_earlier"))
rc, o = run("scripts/today.py", "--no-write", day=D3)
check("/today shows the earlier call beside a reopened action in the digest", ("you said wrong on" in o) if w3.get("in_digest") else True, o[:2500])
cs2 = act(q2, "Coral Shelf Marine", "A-14")
check("/today names an action the data closed since the last run", cs2 is None or cs2["state"] != "open" or "Closed by the data: Coral Shelf Marine" in o, o[:2500])
rc, o = run("scripts/today.py", "--no-write", day=day_of(3))
check("a follow-up shows as due on its day", "Due today: follow up with Tanjong" in o, o[:2000])

# day 4: Southern Cross's signal fires again
D4 = day_of(3); q4 = day_run(D4)
s4 = act(q4, SC["account_name"], "R-04")
check("done reopens when the signal clears and fires again, and says so", s4["state"] != "closed" and "cleared and has fired again" in (s4.get("csm_earlier") or ""), s4)

# day 16: the dismissal has run out
D16 = day_of(15); q16 = day_run(D16)
check("dismissed comes back after the dismiss window", st(q16, OB) != "closed", act(q16, OB["account_name"], "R-07"))
check("snoozed is still parked before its date", st(q16, KL) == "closed")

# withdrawal, duplicates and folded leads (decision memory, in the copy)
rc, o = run(F, OB["action_id"], "dismissed"); check("the same decision twice is recorded once", rc == 0 and "Already recorded" in o, o)
n = len(jl("actions/history.jsonl"))
rc, o = run(F, OB["action_id"], "withdrawn"); check("withdrawn takes the decision back and says so", rc == 0 and "Taken back" in o and len(jl("actions/history.jsonl")) == n + 1, o)
code = ("import daily_loop as L\n"
        "rows=[{'date':'2026-11-14','account_id':'A','trigger_id':'R-01','csm_decision':'done','action_id':'act-A-R-01-2026-11-14','folded':[{'action_id':'act-A-R-02-2026-11-14','trigger_id':'R-02'}]}]\n"
        "d=L.latest(rows); print(sorted(k[1] for k in d)); print(d[('A','R-02')].get('via_lead'))\n"
        "rows.append({'date':'2026-11-15','account_id':'A','trigger_id':'R-01','csm_decision':'withdrawn','action_id':'act-A-R-01-2026-11-14','folded':[{'trigger_id':'R-02'}]}); print(len(L.latest(rows)))\n"
        "w=[{'date':'2026-11-14','account_id':'B','trigger_id':'A-01','csm_decision':'done','action_id':'x'},{'date':'2026-11-14','account_id':'B','trigger_id':'A-01','csm_decision':'wrong','action_id':'x'},{'date':'2026-11-14','account_id':'B','trigger_id':'A-01','csm_decision':'withdrawn','action_id':'x'}]\n"
        "print(L.latest(w)[('B','A-01')]['csm_decision'], L.latest_by_action(w)['x']['csm_decision'])\n"
        "import datetime as dt; t=dt.date(2026,11,14)\n"
        "print(L.when('snooze until January', t)[0], L.when('chase in 3 days', t)[0], L.when('park for 2 weeks', t)[0], L.when('until 5 Jan', t)[0], L.when('follow up friday', t)[0])\n")
r = subprocess.run([sys.executable, "-c", code], cwd=tmp / "scripts", capture_output=True, text=True, env=env); o = r.stdout.splitlines()
check("a decision on a lead also covers its folded actions", o[:2] == ["['R-01', 'R-02']", "act-A-R-01-2026-11-14"], r.stdout + r.stderr)
check("withdrawing the lead's decision reopens the folded ones too", o[2:3] == ["0"], o)
check("withdrawing drops only the withdrawn decision: the one before counts again", o[3:4] == ["done done"], o)
check("the script, not the model, works out dates from the CSM's words", o[4:5] == ["2027-01-01 2026-11-17 2026-11-28 2027-01-05 2026-11-20"], o)

# accounts that leave: named once, register rows kept
rc, o = run("scripts/risk_register.py", day=D16)
reg = json.loads((tmp / f"state/risk_register/{D16}.json").read_text(encoding="utf-8"))
gone = reg["rows"][0]
rc, o = run("scripts/risk_register.py", "update", gone["account_name"], "--plan", "exec call booked", day=D16)
(tmp / f"data/accounts/{gone['account_id']}.json").unlink()
D17 = day_of(16); q17 = day_run(D17)
ch = json.loads((tmp / f"state/portfolio_changes/{D17}.json").read_text(encoding="utf-8"))
check("an account that left is named in the portfolio-changes file", any(x["account_id"] == gone["account_id"] for x in ch["left"]), ch["left"])
rc, o = run("scripts/risk_register.py", "--md", day=D17)
reg17 = json.loads((tmp / f"state/risk_register/{D17}.json").read_text(encoding="utf-8"))
kept = [r for r in reg17.get("left_rows") or [] if r["account_id"] == gone["account_id"]]
check("its register row is kept, marked as left, with the CSM's plan", kept and kept[0]["left"] and kept[0].get("plan") == "exec call booked" and "LEFT" in o, (kept, o[-400:]))
rc, o = run("scripts/today.py", "--no-write", day=D17)
check("/today says the account left", f"{gone['account_name']} left your account list" in o, o[:2500])

shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)

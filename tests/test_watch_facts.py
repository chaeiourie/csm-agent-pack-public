#!/usr/bin/env python3
"""Watch facts on the fact sheet (docs/GREEN_CHURN.md section 2): the dated evidence behind each fired quiet-risk indicator, formatted by draft_lib and
computed by quiet_risk.py; internal kinds are not customer-safe. Also: history_pack accepts agent names for --for.
Run: python3 tests/test_watch_facts.py    (works in a throwaway copy of the repository; writes nothing in the repository)
"""
import json, os, shutil, subprocess, sys, tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()); work = tmp / "repo"
shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(".git", "__pycache__", "worktrees", "dist", "site"))
day = "2026-11-14"; NOW = date.fromisoformat(day)
os.environ["CSM_TODAY"] = day
sys.path.insert(0, str(work / "scripts"))
import draft_lib, quiet_risk
from common import accounts
assert Path(draft_lib.__file__).resolve().is_relative_to(work), "must test the copy"
iso = lambda n: (NOW - timedelta(days=n)).isoformat()

aid = next(i for i, a in accounts().items() if a["segment"] == "scale")
a = json.loads((work / f"data/accounts/{aid}.json").read_text(encoding="utf-8")); m = json.loads((work / f"data/metrics/{aid}.json").read_text(encoding="utf-8"))
a["contacts"] = [{"first_name": "Cora", "last_name": "Champ", "email": "cora@x.example", "role": "Champion", "status": "Active", "last_activity": iso(5)},
                 {"first_name": "Bea", "last_name": "Buyer", "email": "bea@x.example", "role": "economic  BUYER", "status": "Active", "last_activity": iso(200)}]
a["opportunities"] = []; a["tickets"] = [{"id": f"T{i}", "created": iso(120 + 30 * i)} for i in range(4)]
a["renewal"] = {"date": "2027-03-14"}
m.update(as_of=day, days_to_renewal=121, days_since_contract_start=700, activated=1000, licensed=1200)
rows = [{"date": NOW - timedelta(days=80), "activated": 1000, "active": 928, "licensed": 1200}, {"date": NOW, "activated": 1000, "active": 797, "licensed": 1200}]
raw = {"tel": rows, "scores": [], "tickets": [{"id": t["id"], "created": date.fromisoformat(t["created"])} for t in a["tickets"]], "tickets_known": True}
c, pts = quiet_risk.quiet_config()
summary, cands = quiet_risk.evaluate(a, m, NOW, c, pts, raw=raw)
fired = {x["trigger_id"] for x in cands}
check("the synthetic account fires Q-02, Q-04, Q-07 and Q-09", {"Q-02", "Q-04", "Q-07", "Q-09"} <= fired, fired)
(work / "data/metrics/quiet").mkdir(parents=True, exist_ok=True)
(work / f"data/metrics/quiet/{aid}.json").write_text(json.dumps(summary), encoding="utf-8")
(work / "signals/quiet").mkdir(parents=True, exist_ok=True)
(work / f"signals/quiet/{day}.candidates.jsonl").write_text("".join(json.dumps(x) + "\n" for x in cands), encoding="utf-8")

sheet = draft_lib.fact_sheet(aid, day); wf = [f for f in sheet["facts"] if f["kind"].startswith("watch")]
kinds = {f["kind"] for f in wf}
check("watch facts exist for each kind of evidence", {"watch", "watch_contact", "watch_support", "watch_usage", "watch_renewal"} <= kinds, kinds)
REVIEW = ("success_plan", "success_objective", "success_status", "success_owner", "monthly", "support_summary", "review_error", "deck_names") + __import__("decision_facts").KINDS      # review-deck facts follow even the watch facts (scripts/review_facts.py); the decision facts (scripts/decision_facts.py) follow them
body = [f for f in sheet["facts"] if f["kind"] not in REVIEW]; pre = body[:len(body) - len(wf)]
check("watch facts come last (before the review facts): no earlier fact id changes", [f["id"] for f in pre] == [f"F{i + 1}" for i in range(len(pre))] and body[len(pre):] == wf
      and all(not f["kind"].startswith("watch") for f in pre))
txt = " | ".join(f["text"] for f in wf)
check("Q-07 carries its figures and dates", "92.8% on" in txt and "79.7% on 14 November 2026" in txt and "fall of 13.1 points" in txt, txt)
check("Q-02: the silent buyer with normalised role, date and a script-computed days figure", "Bea Buyer (Economic Buyer) was last in touch on 28 April 2026 (200 days before the run date)" in txt, txt)
check("Q-04: last ticket date and the prior count", "the last ticket was opened on 17 July 2026 (120 days before the run date); 4 tickets" in txt, txt)
check("Q-09: renewal date and no renewal opportunity on record, dated by the export", "Renewal date 14 March 2027 (in 121 days); no renewal opportunity on record (0 opportunities, as of 14 November 2026)" in txt, txt)
check("who is silent and the watch itself are not customer-safe, each with a reason", all(not f["customer_safe"] and f["not_safe_because"] for f in wf))
usage = next(f for f in wf if f["kind"] == "watch_usage")
enr_safe = next((f["customer_safe"] for f in sheet["facts"] if str(f["source"]).endswith("activation_pct")), True)
check("the active-share fact is internal (never a check-in line) and labelled derived", usage["customer_safe"] is False and usage["label"] == "derived" and usage["first_share"] == 92.8 and usage["last_date"] == day, usage)
# a dismissed row adds no fact (the reviewed file wins); no quiet summary adds none
(work / f"signals/quiet/{day}.jsonl").write_text("".join(json.dumps({**x, "status": "dismissed" if x["trigger_id"] == "Q-07" else "confirmed"}) + "\n" for x in cands), encoding="utf-8")
txt2 = " | ".join(f["text"] for f in draft_lib.fact_sheet(aid, day)["facts"] if f["kind"].startswith("watch"))
check("a dismissed indicator adds no watch fact", "Active share" not in txt2 and "Bea Buyer" in txt2, txt2)
(work / f"data/metrics/quiet/{aid}.json").unlink()
check("no quiet summary: no watch facts and no crash", not [f for f in draft_lib.fact_sheet(aid, day)["facts"] if f["kind"].startswith("watch")])

# history_pack: agent names are aliases
env = {**os.environ, "CSM_TODAY": day}
def hp(who):
    r = subprocess.run([sys.executable, "scripts/history_pack.py", "--account", aid, "--for", who], cwd=work, capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr
for agent, short in (("engagement-drafter", "drafter"), ("risk-sentinel", "risk"), ("adoption-monitor", "adoption"), ("expansion-scout", "expansion"), ("evidence-verifier", "verifier")):
    c1, o1 = hp(agent); c2, o2 = hp(short)
    check(f"history_pack --for {agent} works like --for {short}", c1 == 0 and c2 == 0 and o1.split("\n", 1)[1:] == o2.split("\n", 1)[1:], o1[:200])
check("an unknown --for still stops", hp("nobody")[0] != 0)

shutil.rmtree(tmp, ignore_errors=True)
print("\nall passed" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)

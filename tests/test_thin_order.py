#!/usr/bin/env python3
"""The thin one-CSV run (no ARR column): order of work, the CSM's own note on the page, the competitor wording, R-05 from a note.
No model: tests/analyst_stub.py stands in for the analysts. Run: python3 tests/test_thin_order.py
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "tests"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))
import plain, rank_actions, draft_lib, analyst_stub

# ---- pure functions
accs = {**{f"m{i}": {"account_id": f"m{i}", "arr": {"amount": 200 + i}} for i in range(3)}, "a": {"account_id": "a", "arr": {"amount": 100}}, "b": {"account_id": "b", "arr": {"amount": 900}}, "c": {"account_id": "c"}, "d": {"account_id": "d", "arr": None}}
q = rank_actions.quintiles(accs)
check("impact: an account with no ARR gets the middle of the scale, the same for every such account", q["c"] == q["d"] == 3 and q["a"] == 1 and q["b"] == 5 and set(q.values()) == {1, 2, 3, 4, 5}, str(q))
check("impact: with no ARR anywhere every account is neutral", set(rank_actions.quintiles({k: {"account_id": k} for k in "xyz"}).values()) == {3})
check("urgency: unknown term type (is_final_term_year None) still counts renewal proximity; a known anniversary does not",
      rank_actions.urgency_of({"trigger_id": "R-09", "agent": "risk-sentinel", "severity": "medium"}, {"days_to_renewal": 31, "is_final_term_year": None}, {"due_days_5": 7, "renewal_days_5": 30, "due_days_4": 30, "renewal_days_4": 60, "renewal_days_3": 120})[0] == 4
      and rank_actions.urgency_of({"trigger_id": "R-09", "agent": "risk-sentinel", "severity": "medium"}, {"days_to_renewal": 31, "is_final_term_year": False}, {"due_days_5": 7, "renewal_days_5": 30, "due_days_4": 30, "renewal_days_4": 60, "renewal_days_3": 120})[0] == 2)
check("wording: unclear class or a downgraded row is 'Find out what is behind the competitor mention'",
      plain.verb("competitive-defence", {"context_class": "unclear"}) == plain.WEAK_COMPETITIVE == "Find out what is behind the competitor mention"
      and plain.verb("competitive-defence", {"context_class": "evaluating", "downgraded": True}) == plain.WEAK_COMPETITIVE)
check("wording: the stronger phrase stays for an evaluating class; other plays and a bare play are unchanged",
      plain.verb("competitive-defence", {"context_class": "evaluating", "downgraded": False}) == "Respond to the competitor evaluation" and plain.verb("re-engage", {"context_class": "unclear"}) == "Get back in touch" and plain.verb("competitive-defence") == "Respond to the competitor evaluation")
res = []
for t in ("No price, term or discount has been discussed.", "No discount was agreed.", "no pricing promised"): draft_lib.neg_claim_check(t, lambda c, r, d="": res.append(r))
draft_lib.neg_claim_check("Confirm whether price has come up.", lambda c, r, d="": res.append(r))
check("draft check N9: 'no price|discount|term ... discussed|agreed|promised' warns; a point to confirm does not", res == ["warn", "warn", "warn", "ok"], str(res))
for f in (".claude/agents/engagement-drafter.md", ".claude/skills/draft-email/SKILL.md"):
    t = (ROOT / f).read_text(encoding="utf-8"); check(f"{f}: never state something has not happened without a fact; a passed playbook step is 'already due'", "NOT happened" in t and "already due" in t)
check("risk-sentinel: a note-review row may be re-filed under any trigger with a notes fallback", "any trigger that has a notes" in " ".join((ROOT / ".claude/agents/risk-sentinel.md").read_text(encoding="utf-8").split()))
contract = {u["id"]: u for u in json.loads((ROOT / "config/data_contract.json").read_text(encoding="utf-8"))["use_cases"]}
check("data contract: R-05 has a notes fallback like the other note-based triggers", contract["R-05"]["notes_requires"] == ["gs_timeline.notes"] and "not a customer quote" in contract["R-05"]["notes_fallback"] and "0.75" in contract["R-05"]["notes_fallback"])
check(".gitignore: site/weekly.html is run output", "site/weekly.html" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())

# ---- the thin run, end to end
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "playbooks"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "data/inbox/brief").mkdir(parents=True); shutil.copy(ROOT / "data/inbox/brief/week.json", tmp / "data/inbox/brief/week.json")
def run(script, *args):
    r = subprocess.run([sys.executable, f"scripts/{script}", *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
rc, out = run("weekly.py", str(ROOT / "tests/fixtures/weekly_thin.csv"))
check("thin: the weekly path runs and R-05 now runs from the CSM's notes (degraded, not 'not assessed')", rc == 0 and "rebuild it again after the drafts are verified" in out.split("Next, in this order:")[1] and
      any(u["id"] == "R-05" and u["status"] == "degraded" and u["from_notes"] for u in json.loads((tmp / "state/capabilities.json").read_text(encoding="utf-8"))["use_cases"]), out[-500:])
run("presettle.py", "risk"); analyst_stub.stand_in(tmp)
# the stand-in analyst also files two downgraded 'unclear' competitor rows, as the real analyst did for the price-comparison and rival-promotion notes
cands = {c["account_name"]: c for c in map(json.loads, (tmp / f"signals/risk/{day}.candidates.jsonl").read_text(encoding="utf-8").splitlines()) if c["trigger_id"] == "X-NOTE"}
final = [json.loads(l) for l in (tmp / f"signals/risk/{day}.jsonl").read_text(encoding="utf-8").splitlines()]
for name in ("Aspen Reach Logistics", "Driftwood Analytics"):
    c = cands[name]; ev = c["evidence"]
    final.append({**{k: v for k, v in c.items() if k not in ("tier", "decision", "account_context", "scores")}, "signal_id": f"risk-R-01-{c['account_id']}-note-{day}", "dedupe_key": f"{c['account_id']}:R-01:note",
                  "trigger_id": "R-01", "severity": "medium", "status": "downgraded", "scores": False, "context_class": "unclear", "recommended_play": "competitive-defence",
                  "summary": f"CSM note: {ev[0]['quote']}", "judgement_reason": "Class unclear: the note names no intent", "from_candidate": c["signal_id"], "needs_judgement": ["context_class"], "speakers": ["csm_note"], "source_label": c["source_label"]})
    final = [r for r in final if r["signal_id"] != c["signal_id"]]
(tmp / f"signals/risk/{day}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in final), encoding="utf-8")
for s in ("compute_risk.py score", "rank_actions.py", "health_status.py", "weekly_page.py"): rc, out = run(*s.split()); check(f"thin: {s} runs", rc == 0, out[-300:])
queue = json.loads((tmp / "actions/queue.json").read_text(encoding="utf-8")); acts = queue["actions"]
first_seen = []
for a in acts:
    if a["account_name"] not in first_seen: first_seen.append(a["account_name"])
check("order: Cedarfall Mutual (31 days to renewal) is first", first_seen[0] == "Cedarfall Mutual", str(first_seen))
check("order: Aspen Reach Logistics is ahead of Driftwood Analytics", first_seen.index("Aspen Reach Logistics") < first_seen.index("Driftwood Analytics"), str(first_seen))
check("order: every action has the same neutral impact (3) and says ARR was not available", all(a["impact"] == 3 and a["arr_available"] is False for a in acts), str([(a["account_name"], a["impact"]) for a in acts]))
check("order: the queue says 'ARR not available: ordered by urgency and confidence'", queue.get("order_note") == "ARR not available: ordered by urgency and confidence")
for x, y in zip(acts, acts[1:]):
    if x["severity"] == y["severity"] != "low" and x["priority"] == y["priority"]:
        check("order: equal priority breaks by days to renewal, nearer first", x["days_to_renewal"] <= y["days_to_renewal"], str((x["account_name"], y["account_name"])))
aspen = [a for a in acts if a["account_name"] == "Aspen Reach Logistics" and a["trigger_id"] == "R-01"][0]
check("wording: the unclear Aspen row reads 'Find out what is behind the competitor mention' on the page", plain.verb(aspen["play"], aspen) == plain.WEAK_COMPETITIVE and "Find out what is behind the competitor mention" in (tmp / "site/weekly.html").read_text(encoding="utf-8") and "Respond to the competitor evaluation" not in (tmp / "site/weekly.html").read_text(encoding="utf-8"))
page = (tmp / "site/weekly.html").read_text(encoding="utf-8"); pj = json.loads((tmp / f"state/weekly/{day}.page.json").read_text(encoding="utf-8"))
check("page: says 'ARR not available: ordered by urgency and confidence'", "ARR not available: ordered by urgency and confidence" in page and pj["order_note"])
rows = {a["account_name"]: a for a in pj["in_order"] + pj["everyone_else"]}
check("page: every account with a CSM note shows it as a 'from your note' line", all(rows[n]["note"] and rows[n]["note"]["text"] for n in ("Aspen Reach Logistics", "Cedarfall Mutual", "Driftwood Analytics", "Foxglove Textiles")) and rows["Elmstead Care Homes"]["note"] is None and page.count("From your note:") >= 4, page.count("From your note:"))
check("page: a note the analyst dismissed shows '(read; no risk seen)'; one that stands behind a signal does not",
      rows["Foxglove Textiles"]["note"]["read_no_risk"] and "Planning SSO review.” (read; no risk seen)" in page and not rows["Aspen Reach Logistics"]["note"]["read_no_risk"])
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

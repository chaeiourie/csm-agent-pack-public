#!/usr/bin/env python3
"""The account review may change the play of an open action (scripts/account_review.py lead_action, applied by scripts/rank_actions.py), in a throwaway copy.
Run: python3 tests/test_review_lead.py
It may name the lead, choose a better-fitting play (checked: the play exists and its trigger is on the account today; a pitch play needs green + expansion) and fold same-story
actions into the lead. Refused: a play that does not fit, a fold that hides a higher severity, a fold across message types, an id not open on the account, no reason or
evidence, another lead above exit language. Applied: the script's play and rank are kept, a folded action takes no budget or digest place, no other account's order moves, the
green-churn watch and the wins are untouched, the computed status is untouched."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
shutil.copytree(ROOT, tmp, ignore=shutil.ignore_patterns(".git", "__pycache__", "deck", "site", "docs", "outbox", "drafts"))
shutil.rmtree(tmp / "state/account_review", ignore_errors=True); shutil.rmtree(tmp / "signals/review", ignore_errors=True)
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def queue(): return json.loads((tmp / "actions/queue.json").read_text(encoding="utf-8"))
subprocess.run([sys.executable, "scripts/bootstrap_state.py"], cwd=tmp, capture_output=True, text=True)
# WI-11 holds a customer-facing adoption action while an exit or high competitor signal is open, and routes an adoption drop near the renewal to the AE first. Both stay ON
# in this copy. This test is about the reviewer's fold and lead choices, so it picks the accounts it needs (any state, an A-04 that is not routed to the AE) and records the CSM's
# release for those accounts only (the hold and the routing are tested in tests/test_exit_budget.py).
(tmp / "state").mkdir(exist_ok=True)
run("scripts/rank_actions.py"); run("scripts/health_status.py")
def by_account(q):
    d = {}
    for a in q["actions"]: d.setdefault(a["account_id"], {})[a["trigger_id"]] = a
    return d
allq = by_account(queue())
_A = next((i for i, t in allq.items() if {"A-04", "A-11"} <= set(t)), None)
# AE-first stays on for every account. The chosen account's renewal is moved out of the window in this copy only, so its A-04 keeps its own play for the reviewer to work on.
_mp = tmp / f"data/metrics/{_A}.json"; _m = json.loads(_mp.read_text(encoding="utf-8")); _m["days_to_renewal"] = 200; _mp.write_text(json.dumps(_m), encoding="utf-8")
_B = next((i for i, t in allq.items() if {"R-01", "R-02", "A-11"} <= set(t)), None)
(tmp / "state/adoption_release.json").write_text(json.dumps({i: day for i in (_A, _B) if i}), encoding="utf-8")
run("scripts/rank_actions.py"); run("scripts/health_status.py")
health0 = (tmp / f"state/health/{day}.json").read_text(encoding="utf-8"); q0 = queue()
rc, out = run("scripts/account_review.py", "plan"); plan = json.loads((tmp / f"state/account_review/{day}/plan.json").read_text(encoding="utf-8"))["accounts"]
open_by = {}
for a in q0["actions"]:
    if a["state"] == "open": open_by.setdefault(a["account_id"], {})[a["trigger_id"]] = a
sys.path.insert(0, str(tmp / "scripts")); os.chdir(tmp)
import account_review as AR

def pick(want):
    """A planned account whose open actions include every trigger in `want`."""
    return next((aid for aid in plan if all(t in open_by.get(aid, {}) for t in want)), None)

A = _A if _A in plan and all(t in open_by.get(_A, {}) for t in ("A-04", "A-11")) else None; B = _B if _B in plan and all(t in open_by.get(_B, {}) for t in ("R-01", "R-02", "A-11")) else None
check("the demo has a planned account with a high and a low service action and one with two internal risk actions and a service action", A and B, f"{A} {B}")
id_ = lambda aid, t: open_by[aid][t]["action_id"]
def base(aid, t="A-04"):
    a = open_by[aid][t]; sid = a["signal_ids"][0]; quote = " ".join(a["summary"].split()[:8])
    ev = [{"record_id": sid, "quote": quote}]
    return {"story": "The signals on this account point the same way.", "main_concern": "One concern shows on more than one action.", "proposed_status": q0 and json.loads(health0)["accounts"][aid]["status"],
            "status_reason": "The computed status fits what the signals show.", "confidence": "medium", "evidence": ev, "what_would_change_my_mind": "A clear answer from the customer.", "originate_action": None}, ev
def attempt(aid, lead, t="A-04"):
    r, ev = base(aid, t)
    if lead is not None and isinstance(lead, dict) and "evidence" not in lead and lead.get("_noev") is None: lead = {**lead, "evidence": ev}
    lead = {k: v for k, v in (lead or {}).items() if k != "_noev"} if lead is not None else None
    f = tmp / "r.json"; f.write_text(json.dumps({**r, "lead_action": lead}), encoding="utf-8"); return run("scripts/account_review.py", "record", "--account", aid, str(f))

# refusals
rc, out = attempt(A, {"action_id": id_(A, "A-11"), "fold": [id_(A, "A-04")], "why": "Same usage story."}, "A-11")
check("a fold that hides a higher severity is refused", rc != 0 and "higher severity is never folded" in out, out[-300:])
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "play": "multi-thread", "why": "Needs a wider conversation."})
check("a play whose trigger is not on the account is refused", rc != 0 and "none of them is on this account today" in out, out[-300:])
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "play": "no-such-play", "why": "x"})
check("a play that does not exist is refused", rc != 0 and "not a playbook" in out, out[-300:])
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "play": "access-pitch", "why": "A pitch fits."})
check("a pitch play is refused for an account that is not green + expansion", rc != 0 and ("pitch play" in out or "none of them is on this account today" in out), out[-300:])
rc, out = attempt(B, {"action_id": id_(B, "R-01"), "fold": [id_(B, "A-11")], "why": "One conversation."}, "R-01")
check("a fold across message types is refused", rc != 0 and "same message type" in out, out[-300:])
rc, out = attempt(A, {"action_id": "act-nope", "why": "x"})
check("a lead that is not an open action of the account is refused", rc != 0 and "not an open action" in out, out[-300:])
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "fold": [id_(B, "R-02")], "why": "x"})
check("a folded id from another account is refused", rc != 0 and "not an open action of this account" in out, out[-300:])
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "fold": [id_(A, "A-04")], "why": "x"})
check("an action cannot be folded into itself", rc != 0 and "itself" in out, out[-300:])
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "fold": [id_(A, "A-11")]})
check("a lead choice with no reason is refused", rc != 0 and "reason is required" in out, out[-300:])
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "fold": [id_(A, "A-11")], "why": "Same story.", "evidence": [{"record_id": open_by[A]["A-04"]["signal_ids"][0], "quote": "a quote that is not in the record at all"}]})
check("a lead choice with a quote that is not in the record is refused", rc != 0 and "verbatim" in out, out[-300:])
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "why": "Offer a discount to keep them.", "fold": []})
check("a promise in the reason is refused", rc != 0 and "discount" in out, out[-300:])
none_acc = next((aid for aid in plan if aid not in open_by), None)
if none_acc:
    r0, ev0 = None, None
    sid = next(r for r, d in AR.known_records(none_acc).items() if d["source"] != "csm-notes" and any(len(t.split()) >= 4 for t in d["texts"]))
    quote = " ".join(next(t for t in AR.known_records(none_acc)[sid]["texts"] if len(t.split()) >= 4).split()[:6])
    good = {"story": "Quiet on the surface.", "main_concern": "Nothing fired.", "proposed_status": json.loads(health0)["accounts"][none_acc]["status"], "status_reason": "The status fits.", "confidence": "low",
            "evidence": [{"record_id": sid, "quote": quote}], "lead_action": {"action_id": "act-x", "why": "x", "evidence": [{"record_id": sid, "quote": quote}]}}
    (tmp / "r.json").write_text(json.dumps(good), encoding="utf-8"); rc, out = run("scripts/account_review.py", "record", "--account", none_acc, str(tmp / "r.json"))
    check("a lead choice on an account with no open action is refused", rc != 0 and "needs an open action" in out, out[-300:])
# an exit-language action leads its own account
qx = queue()
for a in qx["actions"]:
    if a["action_id"] == id_(A, "A-04"): a["trigger_id"] = "R-10"
(tmp / "actions/queue.json").write_text(json.dumps(qx), encoding="utf-8")
rc, out = attempt(A, {"action_id": id_(A, "A-11"), "why": "Start with the small one."}, "A-11")
check("another action cannot be named the lead above exit language", rc != 0 and "exit language" in out, out[-300:])
run("scripts/rank_actions.py")

# a valid fold, applied
nothing_else = {(a["account_id"], a["trigger_id"]): (a["rank"], a["state"], a["in_digest"]) for a in q0["actions"] if a["account_id"] != A}
ordered0 = [a["action_id"] for a in q0["actions"] if a["account_id"] != A]
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "fold": [id_(A, "A-11")], "why": "Both come from the same drop in use."})
check("a same-story fold under the higher-severity lead is stored", rc == 0 and "folds 1" in out, out[-300:])
rev = json.loads((tmp / f"state/account_review/{day}/{A}.json").read_text(encoding="utf-8"))
check("the review records the lead, the script's play and rank, and what was folded", rev["lead"]["action_id"] == id_(A, "A-04") and rev["lead"]["script_play"] == "usage-drop-check" and rev["lead"]["script_rank"] == open_by[A]["A-04"]["rank"] and rev["lead"]["fold"] == [id_(A, "A-11")] and not rev["lead"]["play_changed"], str(rev["lead"]))
check("the computed status file is untouched", (tmp / f"state/health/{day}.json").read_text(encoding="utf-8") == health0)
rc, out = run("scripts/rank_actions.py"); q1 = queue(); by1 = {a["action_id"]: a for a in q1["actions"]}
lead, folded = by1[id_(A, "A-04")], by1[id_(A, "A-11")]
check("the ranking marks the folded action and names the lead", folded["state"] == "folded" and folded["folded_into"] == lead["action_id"] and not folded["in_digest"], str(folded)[:300])
check("the lead lists what it folded, with the evidence merged", [f["trigger_id"] for f in lead["folded"]] == ["A-11"] and all(s in lead["signal_ids"] for s in folded["signal_ids"]) and all(e in lead["evidence"] for e in folded["evidence"]))
check("a folded action takes no budget: the lead is still open and the count of actions is the same", lead["state"] == "open" and q1["counts"]["actions"] == q0["counts"]["actions"] and q1["counts"].get("folded") == 1, str(q1["counts"]))
check("no other account's order, state or digest place moved", [a["action_id"] for a in q1["actions"] if a["account_id"] != A] == ordered0 and all((a["rank"], a["state"], a["in_digest"]) == nothing_else[(a["account_id"], a["trigger_id"])] for a in q1["actions"] if a["account_id"] != A))
check("the green-churn watch and the wins are exactly as before", q1["watch"] == q0["watch"] and q1["wins"] == q0["wins"])
check("the lead's rank reason says the account review chose it", "account review" in lead["rank_reason"] and "script rank" in lead["rank_reason"], lead["rank_reason"])
rc, out = run("scripts/scribe.py", "--dry"); check("the digest says one response covers the folded action", "one response covers" in out, out[-300:])
rc, out = run("scripts/why.py", A); check("why names the lead and what was folded", "lead action" in out and id_(A, "A-11") in out, out[-300:])
# the review can be recorded again after it was applied: the script's own play and rank are still the ones recorded
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "fold": [id_(A, "A-11")], "why": "Both come from the same drop in use."})
rev2 = json.loads((tmp / f"state/account_review/{day}/{A}.json").read_text(encoding="utf-8"))
check("recording again after the fold was applied keeps the script's play and rank", rc == 0 and rev2["lead"]["script_play"] == "usage-drop-check" and rev2["lead"]["script_rank"] == rev["lead"]["script_rank"], out[-300:])

# a changed play, applied: the lead's play is the reviewer's, the script's is kept
rc, out = attempt(A, {"action_id": id_(A, "A-04"), "play": "feature-adoption", "why": "The drop is in one feature; the feature play fits better."})
check("a play whose trigger is on the account is accepted", rc == 0 and "script's: usage-drop-check" in out, out[-300:])
run("scripts/rank_actions.py"); l2 = {a["action_id"]: a for a in queue()["actions"]}[id_(A, "A-04")]
check("the lead carries the reviewer's play, the script's play and rank, and the reason", l2["play"] == "feature-adoption" and l2["script_play"] == "usage-drop-check" and l2["script_rank"] == open_by[A]["A-04"]["rank"] and l2["play_changed_by"] == "account-reviewer" and l2["review_reason"].startswith("The drop"), str({k: l2.get(k) for k in ("play", "script_play", "script_rank", "play_changed_by")}))
check("the folded action from the earlier review is open again once the review no longer folds it", {a["action_id"]: a for a in queue()["actions"]}[id_(A, "A-11")]["state"] != "folded")

# two internal risk actions of one account fold, medium into high
rc, out = attempt(B, {"action_id": id_(B, "R-01"), "fold": [id_(B, "R-02")], "why": "Competitor and bundling are one story."}, "R-01")
check("two actions of the same message type fold, medium into high", rc == 0, out[-300:])
run("scripts/rank_actions.py"); qb = {a["action_id"]: a for a in queue()["actions"]}
check("the lower action is folded and the service action on the account is untouched", qb[id_(B, "R-02")]["state"] == "folded" and qb[id_(B, "R-01")]["state"] == "open" and qb[id_(B, "A-11")]["state"] != "folded")

# a review that no longer fits is skipped by the ranking, never forced
import rank_actions as RA
acts = [{"action_id": "a1", "account_id": "x", "trigger_id": "A-04", "severity": "low", "education_only": False, "play": "usage-drop-check", "signal_ids": ["s1"], "evidence": [1], "summary": "s"},
        {"action_id": "a2", "account_id": "x", "trigger_id": "R-01", "severity": "high", "education_only": False, "play": "competitive-defence", "signal_ids": ["s2"], "evidence": [2], "summary": "s"}]
notes = RA.apply_leads(acts, {"x": {"action_id": "a1", "fold": ["a2"], "play": "usage-drop-check", "why": "x"}})
check("the ranking skips a fold that would hide a higher severity", notes and not acts[1].get("folded_into") and not acts[0].get("folded"), str(notes))
acts[1]["trigger_id"] = "R-10"
notes = RA.apply_leads(acts, {"x": {"action_id": "a1", "fold": [], "play": "usage-drop-check", "why": "x"}})
check("the ranking never moves a lead above exit language", notes and acts[0]["action_id"] == "a1" and "script_rank" not in acts[0], str(notes))
rv = (ROOT / ".claude/agents/account-reviewer.md").read_text(encoding="utf-8"); dr = (ROOT / ".claude/agents/engagement-drafter.md").read_text(encoding="utf-8")
for need in ("lead_action", "Never fold a higher", "exit language", "same message type", "green + expansion"): check(f"account-reviewer.md says: {need}", need in rv)
for need in ("script_play", "folded", "ONE response", "play_changed_by", "review_reason"): check(f"engagement-drafter.md says: {need}", need in dr)
print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

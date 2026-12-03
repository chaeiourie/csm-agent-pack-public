#!/usr/bin/env python3
"""Record what the CSM did with a ranked action.

Usage: python3 scripts/feedback.py <action_id> <decision> [note] [--until YYYY-MM-DD] [--follow-up YYYY-MM-DD]
  decision: done | dismissed | wrong | snoozed | sent_unchanged | sent_edited | withdrawn
    done            you did it (an email, a call, a meeting)
    dismissed       not needed; it stays closed for 14 days (ranking.dismiss_days), or until --until
    wrong           the signal is wrong; it stays closed until new evidence comes in
    snoozed         park it until --until (required)
    sent_unchanged  you sent the action's draft as it was (only for an action that has a draft)
    sent_edited     you sent the action's draft after editing it (only for an action that has a draft)
    withdrawn       take back your last decision on this action
  --follow-up DATE  when to chase: shown in /today under "Waiting on you or due today" from that date

Appends to actions/history.jsonl. The latest row per action counts, and ranking reads it the next day (scripts/daily_loop.py).
The same decision twice is recorded once; a changed decision replaces the earlier one and says so. A decision on a lead action
also covers the actions folded into it. The dismissed rate per trigger is what tells the CSM a threshold is wrong (above 40%
dismissed means the trigger needs tuning); the system-maintainer reads this file, counting the latest row per action.
Never edit actions/history.jsonl by hand: take a decision back with "withdrawn".
"""
import json, sys
from datetime import date
from common import ROOT, today, run_stamp
from common import plural as count_noun
import argcheck, daily_loop as L, plain

VALUED = ("--until", "--follow-up")
argcheck.check(sys.argv, __doc__, valued=VALUED)
pos = argcheck.positional(sys.argv, VALUED)
if len(pos) < 2 or pos[1] not in L.DECISIONS:
    sys.exit("NOT RECORDED: usage: feedback.py <action_id> <done|dismissed|wrong|snoozed|sent_unchanged|sent_edited|withdrawn> [note] [--until YYYY-MM-DD] [--follow-up YYYY-MM-DD]")
if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was recorded.")
aid_, dec, note = pos[0], pos[1], " ".join(pos[2:]) or None
day = today()
a = L.find_action(aid_)
if not a: sys.exit(f"NOT RECORDED: no action {aid_[:80]} in today's ranked actions or in the run it names. Nothing was written.")

def date_arg(name):
    v = None
    for i, x in enumerate(sys.argv):
        if x == name: v = sys.argv[i + 1]
    if v is None: return None
    try: d = date.fromisoformat(v)
    except ValueError: sys.exit(f"NOT RECORDED: {name} must be a date like 2026-12-15, not {v[:40]!r}. Nothing was written.")
    if d <= day: sys.exit(f"NOT RECORDED: {name} {v} is not after the run date {day.isoformat()}. Nothing was written.")
    return d.isoformat()
until, follow = date_arg("--until"), date_arg("--follow-up")
if dec == "snoozed" and not until: sys.exit("NOT RECORDED: snoozed needs a return date: --until YYYY-MM-DD. Nothing was written.")
if until and dec not in ("snoozed", "dismissed"): sys.exit("NOT RECORDED: --until goes with snoozed or dismissed. Nothing was written.")
if dec in ("sent_unchanged", "sent_edited") and not L.drafts_for(a["action_id"]):
    sys.exit(f"NOT RECORDED: there is no draft on file for this action, so '{dec}' cannot apply. If you did it another way, say done. Nothing was written.")

name, what = a.get("account_name") or a["account_id"], plain.verb(a.get("play"), a)
label = f"{name}, '{what}'"
prior = L.latest_by_action().get(a["action_id"])
if dec == "withdrawn":
    if not prior: sys.exit(f"NOT RECORDED: there is no decision on record for {label} to take back. Nothing was written.")
elif prior and prior.get("csm_decision") == dec and prior.get("snooze_until") == until and (prior.get("follow_up") or {}).get("due") == follow:
    print(f"Already recorded: {label} -> {dec} on {L.short(L.rec_date(prior))}. Nothing added; the same decision counts once.")
    sys.exit(0)

row = {**run_stamp(), "date": day.isoformat(), "action_id": a["action_id"], "account_id": a["account_id"], "account_name": name,
       "trigger_id": a["trigger_id"], "play": a.get("play"), "severity": a.get("severity"), "csm_decision": dec, "note": note,
       "snooze_until": until, "follow_up": {"due": follow, "note": note} if follow else None,
       "evidence_keys": a.get("evidence_keys") or L.evidence_keys(a.get("evidence")),
       "folded": [{"action_id": f.get("action_id"), "trigger_id": f.get("trigger_id")} for f in a.get("folded") or []],
       "replaces": (prior or {}).get("csm_decision")}
p = ROOT / L.HISTORY; p.parent.mkdir(parents=True, exist_ok=True)
with p.open("a", encoding="utf-8") as f: f.write(json.dumps(row) + "\n")
if dec == "withdrawn":
    back = L.latest_by_action().get(a["action_id"])
    print(f"Taken back: your '{prior['csm_decision']}' on {L.short(L.rec_date(prior))} for {label} no longer counts. ({a['action_id']})")
    print(f"Your earlier call counts again: {back['csm_decision']} on {L.short(L.rec_date(back))}." if back else "No decision is left on it: it is open again from the next run.")
    sys.exit(0)
extra = (f"; parked until {L.short(until)}" if until else "") + (f"; follow up on {L.short(follow)}" if follow else "")
fold = f"; it also covers {count_noun(len(row['folded']), 'folded action')}" if row["folded"] else ""
print(f"Recorded: {label} -> {dec}{extra}{fold}. ({a['action_id']})")
if prior: print(f"This replaces your earlier call ({prior['csm_decision']} on {L.short(L.rec_date(prior))} -> {dec}). Your latest call is the one that counts.")
print(f"To take it back: /feedback undo {name}")

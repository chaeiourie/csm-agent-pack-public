#!/usr/bin/env python3
"""How often each trigger was wrong, from what the CSM recorded on actions. Proposes trigger or threshold reviews; changes nothing. No model.

Usage: python3 scripts/trigger_outcomes.py [--since <date>]    print, and write state/trigger_outcomes.json

The Friday review (/review, learn-from-reviews) used to read only held scale emails, so a week of "wrong" and "dismissed" calls on actions
produced "nothing to propose" (WI-59). This reads actions/history.jsonl (written by /feedback: scripts/feedback.py, feedback_text.py), takes
the latest decision per action, and reports per trigger and per play: decided, done, dismissed, wrong, sent unchanged, sent after edits,
and the "wrong" rate (wrong / decided) with her reasons. Decisions it does not know are counted as "other", never guessed.
A trigger with at least MIN_WRONG "wrong" calls and a wrong rate of at least WRONG_RATE gets a proposal to review the trigger or its threshold,
with her reasons listed; one with at least MIN_WRONG dismissals and a dismissed rate above DISMISSED_RATE gets a threshold proposal (the same
40% line scripts/feedback.py names). It proposes only: a person changes a trigger, in config/company.json or with the pack owner.
"""
import json, sys
from common import ROOT, read_jsonl, flag
from common import plural as count_noun

MIN_WRONG = 3
WRONG_RATE = 0.4
DISMISSED_RATE = 0.4
KNOWN = ("done", "dismissed", "wrong", "sent_unchanged", "sent_edited")

def decision(r): return r.get("csm_decision") or r.get("decision")
def note_of(r): return r.get("note") or r.get("reason") or r.get("csm_edit_summary")

def latest(rows, since=None):
    """The newest row per action (by file order: the history is append-only), from `since` (YYYY-MM-DD) on."""
    last = {}
    for r in rows:
        if since and str(r.get("at") or "")[:10] < since: continue
        key = r.get("action_id") or f"{r.get('account_id')}:{r.get('trigger_id')}:{str(r.get('at') or '')[:10]}"
        last[key] = r
    return list(last.values())

def tally(rows, key):
    out = {}
    for r in rows:
        k = r.get(key) or "unknown"; d = decision(r)
        t = out.setdefault(k, {"decided": 0, **{x: 0 for x in KNOWN}, "other": 0, "wrong_reasons": [], "dismissed_reasons": []})
        t["decided"] += 1; t[d if d in KNOWN else "other"] += 1
        if d in ("wrong", "dismissed") and note_of(r):
            t[f"{d}_reasons"].append({"account": r.get("account_name") or r.get("account_id"), "at": str(r.get("at") or "")[:10], "reason": note_of(r)})
    for t in out.values():
        t["wrong_rate"] = round(t["wrong"] / t["decided"], 2) if t["decided"] else 0.0
        t["dismissed_rate"] = round(t["dismissed"] / t["decided"], 2) if t["decided"] else 0.0
    return out

def proposals(by_trigger):
    out = []
    for tid, t in sorted(by_trigger.items()):
        if t["wrong"] >= MIN_WRONG and t["wrong_rate"] >= WRONG_RATE:
            out.append({"trigger_id": tid, "kind": "trigger", "why": f"{t['wrong']} of {t['decided']} decided actions were marked wrong (rate {t['wrong_rate']}, line {WRONG_RATE})",
                        "reasons": [x["reason"] for x in t["wrong_reasons"]],
                        "proposal": f"review what {tid} reads or add an exception for the reasons below; a person decides and changes it"})
        elif t["dismissed"] >= MIN_WRONG and t["dismissed_rate"] > DISMISSED_RATE:
            out.append({"trigger_id": tid, "kind": "threshold", "why": f"{t['dismissed']} of {t['decided']} decided actions were dismissed (rate {t['dismissed_rate']}, line {DISMISSED_RATE})",
                        "reasons": [x["reason"] for x in t["dismissed_reasons"]],
                        "proposal": f"review {tid}'s threshold: it fires on cases you do not act on; a person decides and changes it"})
    return out

def analyse(rows, since=None):
    rows = latest(rows, since)
    bt = tally(rows, "trigger_id"); bp = tally(rows, "play")
    return {"since": since, "actions_decided": len(rows), "by_trigger": bt, "by_play": bp, "proposals": proposals(bt)}

def main(a):
    if a[:1] in (["-h"], ["--help"]): print(__doc__); return 0
    since = flag(a, "--since"); hist = read_jsonl("actions/history.jsonl")
    res = analyse(hist, since)
    p = ROOT / "state/trigger_outcomes.json"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    if not hist: print("No action decisions are recorded yet (actions/history.jsonl is empty or missing): nothing to report. Record them with /feedback."); return 0
    print(f"Action decisions{' since ' + since if since else ''}: {count_noun(res['actions_decided'], 'action')} with a decision (the latest per action).")
    for tid, t in sorted(res["by_trigger"].items(), key=lambda kv: (-kv[1]["wrong_rate"], kv[0])):
        print(f"  trigger {tid}: {t['decided']} decided; done {t['done']}, dismissed {t['dismissed']}, wrong {t['wrong']}, sent unchanged {t['sent_unchanged']}, sent after edits {t['sent_edited']}"
              + (f", other {t['other']}" if t["other"] else "") + f"; wrong rate {t['wrong_rate']}")
        for x in t["wrong_reasons"]: print(f"    wrong ({x['account']}, {x['at']}): {x['reason']}")
    for play, t in sorted(res["by_play"].items()):
        print(f"  play {play}: {t['decided']} decided; wrong {t['wrong']}, dismissed {t['dismissed']}, sent after edits {t['sent_edited']}; wrong rate {t['wrong_rate']}")
    for pr in res["proposals"]:
        print(f"PROPOSE ({pr['kind']}): {pr['trigger_id']}: {pr['why']}. {pr['proposal']}." + (" Her reasons: " + "; ".join(pr["reasons"]) if pr["reasons"] else ""))
    if not res["proposals"]: print(f"No trigger reaches the proposal line ({MIN_WRONG} or more wrong calls at a rate of {WRONG_RATE} or more, or {MIN_WRONG} or more dismissals above {DISMISSED_RATE}).")
    print("Nothing was changed: these are proposals for the CSM.")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

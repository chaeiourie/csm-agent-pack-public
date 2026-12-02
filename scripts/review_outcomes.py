#!/usr/bin/env python3
"""What the CSM did with the messages the gatekeeper held, and what follows from it.

Usage: python3 scripts/review_outcomes.py
Reads state/review_ledger.jsonl (one line per gatekeeper decision; the CSM's decision is recorded
on it by scripts/record_decision.py or /feedback). Prints, and writes to state/graduation_proposals.json:
  - per class: held, sent unchanged, sent after edits, discarded, still waiting
  - a graduation proposal for a class whose last N held messages were all sent unchanged
    (N = unedited_approvals_to_graduate in config/permissions.json, default 20)
  - a demotion proposal for a graduated class with any correction or discard since
  - per check: how often the CSM sent past a hold raised on it (the false-alarm rate): sent unchanged, or sent after edits that did not
    address that check. An edit counts as addressing a check only when the decision record says so (addressed_checks, from
    record_decision.py --addressed <check,...>); an edit to the opening line is not a fix for a country or recipient hold (WI-59).
It proposes. Only a person graduates a class (scripts/graduate.py) or accepts a lesson.
"""
import json, sys
from pathlib import Path
from common import ROOT, load_json, read_jsonl

def analyse(ledger, need, graduated):
    by = {}
    for e in ledger: by.setdefault(e.get("class_key") or "unknown", []).append(e)
    classes, proposals, demotions = {}, [], []
    for cls, es in sorted(by.items()):
        decided = [e for e in es if e.get("csm_decision")]
        c = {k: sum(1 for e in decided if e["csm_decision"] == k) for k in ("sent_unchanged", "sent_edited", "discarded")}
        streak = 0
        for e in reversed(decided):
            if e["csm_decision"] == "sent_unchanged": streak += 1
            else: break
        classes[cls] = {"decisions": len(es), "waiting_for_csm": len(es) - len(decided), **c, "unchanged_streak": streak}
        if cls in graduated:
            since = [e for e in decided if e["at"] >= graduated[cls].get("graduated_at", "")]
            bad = [e for e in since if e["csm_decision"] != "sent_unchanged"]
            if bad: demotions.append({"class_key": cls, "reason": f"{len(bad)} message(s) corrected or discarded since graduation", "cases": [e["ticket"] for e in bad]})
        elif streak >= need:
            proposals.append({"class_key": cls, "reason": f"the last {streak} held messages were all sent unchanged (bar: {need})"})
    checks = {}
    for e in ledger:
        if not e.get("csm_decision"): continue
        for f in e.get("flags") or []:
            cid = str(f).split(" ")[0]; k = checks.setdefault(cid, {"holds_decided": 0, "sent_unchanged": 0, "sent_edited_not_addressed": 0, "sent_edited_addressed": 0, "sent_past": 0})
            fixed = cid in {str(x).strip() for x in (e.get("addressed_checks") or [])}
            k["holds_decided"] += 1; k["sent_unchanged"] += e["csm_decision"] == "sent_unchanged"
            if e["csm_decision"] == "sent_edited": k["sent_edited_addressed" if fixed else "sent_edited_not_addressed"] += 1
            k["sent_past"] += e["csm_decision"] == "sent_unchanged" or (e["csm_decision"] == "sent_edited" and not fixed)
    for cid, k in checks.items():
        k["false_alarm_rate"] = round(k["sent_past"] / k["holds_decided"], 2)
        k["needs_sharpening"] = k["holds_decided"] >= 3 and k["false_alarm_rate"] > 0.5
    return {"classes": classes, "graduation_proposals": proposals, "demotion_proposals": demotions, "checks": checks}

if __name__ == "__main__":
    ledger = read_jsonl("state/review_ledger.jsonl")
    need = load_json("config/permissions.json")["limits"]["scale_send"]["unedited_approvals_to_graduate"]
    graduated = (load_json("state/graduated_classes.json") or {}).get("classes", {})
    res = analyse(ledger, need, graduated)
    (ROOT / "state").mkdir(exist_ok=True); (ROOT / "state/graduation_proposals.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(f"{len(ledger)} gatekeeper decision(s) on the ledger; {sum(1 for e in ledger if not e.get('csm_decision'))} still waiting for the CSM.")
    for cls, c in res["classes"].items():
        print(f"  {cls}: {c['decisions']} held; sent unchanged {c['sent_unchanged']}, sent after edits {c['sent_edited']}, discarded {c['discarded']}, waiting {c['waiting_for_csm']}; unchanged streak {c['unchanged_streak']} of {need}" + (" [graduated]" if cls in graduated else ""))
    for e in ledger:
        if e.get("csm_decision") == "sent_edited": print(f"  edited: {e['ticket']} ({e.get('class_key')}): {e.get('csm_edit_summary') or 'no note'}")
    for p in res["graduation_proposals"]: print(f"PROPOSE GRADUATION: {p['class_key']}: {p['reason']}. A person decides: /graduate {p['class_key']}")
    for p in res["demotion_proposals"]: print(f"PROPOSE DEMOTION: {p['class_key']}: {p['reason']}")
    for cid, k in sorted(res["checks"].items()):
        print(f"  check {cid}: {k['holds_decided']} decided hold(s); sent past it {k['sent_past']} ({k['sent_unchanged']} unchanged, {k['sent_edited_not_addressed']} edited without fixing this check), "
              f"fixed by an edit {k['sent_edited_addressed']} (false-alarm rate {k['false_alarm_rate']})" + (" -> needs sharpening, not removing" if k["needs_sharpening"] else ""))
    if not res["graduation_proposals"]: print("No class qualifies for graduation.")

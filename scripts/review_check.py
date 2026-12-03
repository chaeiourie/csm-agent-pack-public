#!/usr/bin/env python3
"""Did an analyst agent write its file? Run it right after each analyst call, before presettle.py merge. No model.

Usage: python3 scripts/review_check.py <adoption|risk|expansion|wins> [--reason "<what stopped it, when known>"]
       python3 scripts/review_check.py status        the steps recorded as not run today, in plain words

It compares the candidates that need a reviewer (tier "standard"; every row when the file carries no presettle marks; every
win candidate) for the accounts the review plan gave the analysts, with the rows in signals/<kind>/<today>.jsonl and its
.part*.jsonl files:
  DONE      every such candidate has a reviewed row, or nothing needed a reviewer
  PARTIAL   some have no reviewed row
  NOT RUN   none has: the step did not run (for example its command was denied, or it stopped early)
PARTIAL and NOT RUN are recorded in state/review_gaps/<today>.json (with the reason, when given); the board shows them at the, plural as count_noun
top as "Review not run" so a result is never presented as complete. A later DONE for the same kind clears it.
Exit 0 for DONE, 1 otherwise. It never writes a signal and never changes a status.
"""
import json, sys
from common import ROOT, today, load_json, read_jsonl, flag

STEPS = {"adoption": ("adoption-monitor", "adoption review"), "risk": ("risk-sentinel", "risk review"),
         "expansion": ("expansion-scout", "expansion review"), "wins": ("adoption-monitor", "good-news (wins) review")}
MARKS = ("tier", "decision", "settled_by")

def gaps_path(day): return ROOT / f"state/review_gaps/{day}.json"

def carried(day):
    """Account ids the change-watcher carried forward today (the analysts were not given them)."""
    p = load_json(f"state/review_plan/{day}.json") or {}
    if not p.get("enabled") or not p.get("previous_run") or p.get("rules_changed"): return set()
    return {aid for aid, e in (p.get("accounts") or {}).items() if not e.get("review")}

def check(kind, day=None):
    """(status, need, missing ids, sentence)."""
    day = day or today().isoformat(); agent, step = STEPS[kind]; folder = "wins" if kind == "wins" else kind
    cand_p = ROOT / f"signals/{folder}/{day}.candidates.jsonl"
    if not cand_p.is_file():
        if kind == "wins": return "DONE", 0, [], "No win candidates today: nothing to review."
        return "NOT RUN", 0, [], f"The {step} did not run: signals/{folder}/{day}.candidates.jsonl does not exist" + (" (the expansion-scout builds it and did not)." if kind == "expansion" else ".")
    cands = read_jsonl(cand_p); skip = carried(day)
    marked = kind != "wins" and any(any(k in c for k in MARKS) for c in cands)
    need = [c["signal_id"] for c in cands if c.get("account_id") not in skip and (not marked or c.get("tier") == "standard")]
    done = set()
    for f in [ROOT / f"signals/{folder}/{day}.jsonl"] + sorted((ROOT / f"signals/{folder}").glob(f"{day}.part*.jsonl")):
        for r in read_jsonl(f): done |= {r.get("signal_id"), r.get("from_candidate")}
    missing = [s for s in need if s not in done]
    if not need: return "DONE", 0, [], f"The {step} had nothing that needed a reviewer today."
    if not missing: return "DONE", len(need), [], f"The {step} wrote its file: {'the' if len(need) == 1 else 'all ' + str(len(need))} {'candidate that needed' if len(need) == 1 else 'candidates that needed'} a reviewer {'has a reviewed row' if len(need) == 1 else 'have a reviewed row'}."
    if len(missing) == len(need): return "NOT RUN", len(need), missing, f"The {step} did not run: the {agent} ended without writing its file, so {'the candidate' if len(need) == 1 else 'none of the ' + str(len(need)) + ' candidates'} that needed a reviewer {'was not reviewed' if len(need) == 1 else 'was reviewed'}."
    return "PARTIAL", len(need), missing, f"The {step} is incomplete: {len(missing)} of {count_noun(len(need), 'candidate')} that needed a reviewer {'has' if len(missing) == 1 else 'have'} no reviewed row."

def record(kind, status, need, missing, sentence, reason, day):
    p = gaps_path(day); g = load_json(str(p.relative_to(ROOT))) or {}
    if status == "DONE": g.pop(kind, None)
    else:
        accts = sorted({c.get("account_id") for c in read_jsonl(f"signals/{'wins' if kind == 'wins' else kind}/{day}.candidates.jsonl") if c.get("signal_id") in set(missing)})
        g[kind] = {"status": status, "agent": STEPS[kind][0], "step": STEPS[kind][1], "need": need, "missing": len(missing),
                   "accounts": accts, "sentence": sentence, "reason": reason or "not known"}
    if g or p.exists():
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(g, indent=1) + "\n", encoding="utf-8")

def board_lines(day=None):
    """One plain line per step that did not run today, for the board and the run summary."""
    g = load_json(f"state/review_gaps/{day or today().isoformat()}.json") or {}
    return [f"Review not run: {v['sentence']} Why: {v.get('reason') or 'not known'}. "
            f"The states on this page do not include this review for {count_noun(len(v.get('accounts') or []), 'account')}; it is not complete." for v in g.values()]

def main(argv):
    if (ROOT / "state/KILL_SWITCH").exists(): print("STOP: state/KILL_SWITCH exists. Nothing was read."); return 1
    day = today().isoformat()
    if argv[:1] == ["status"]:
        lines = board_lines(day); print("\n".join(lines) if lines else "Every analyst step checked today wrote its file."); return 1 if lines else 0
    if not argv or argv[0] not in STEPS: print(__doc__); return 2
    kind = argv[0]; status, need, missing, sentence = check(kind, day)
    record(kind, status, need, missing, sentence, flag(argv, "--reason"), day)
    print(f"{status}: {sentence}")
    if status != "DONE":
        print("Say this to the CSM in plain words, with the reason if you know it (for example: a command was denied). The board will show this step as \"review not run\"; do not present the result as complete.")
    return 0 if status == "DONE" else 1

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

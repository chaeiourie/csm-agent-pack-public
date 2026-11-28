#!/usr/bin/env python3
"""Score an adoption-monitor agent run against the answer key.

Run the agent first (it writes signals/adoption/<date>.jsonl), then:
  python3 evals/check_adoption_run.py
Checks the judgement the agent adds on top of the deterministic candidates:
it must not alter the script's numbers, must dismiss or downgrade only with a
reason found on the record, and must reach the verdicts the answer key expects.
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

final_file = sorted(p for p in (ROOT / "signals/adoption").glob("*.jsonl") if ".candidates" not in p.name)[-1]
cand_file = final_file.with_name(final_file.stem + ".candidates.jsonl")
load = lambda p: {s["signal_id"]: s for s in map(json.loads, p.read_text(encoding="utf-8").splitlines()) if s["trigger_id"] not in ("X-NEW", "X-INJECTION")}
final, cands = load(final_file), load(cand_file)
key = json.loads((ROOT / "data/dummy/SCENARIOS.json").read_text(encoding="utf-8"))["scenarios"]
rank = ["info", "low", "medium", "high"]

check("every candidate appears in the final file", set(cands) <= set(final), str(set(cands) - set(final)))
check("no signal added that the script did not produce", set(final) <= set(cands), str(set(final) - set(cands)))
same = lambda k: all(final[i][k] == cands[i][k] for i in cands if i in final)
check("evidence unchanged", same("evidence")); check("account and trigger ids unchanged", same("account_id") and same("trigger_id"))
check("confidence unchanged", same("confidence"))
check("severity never raised", all(rank.index(final[i]["severity"]) <= rank.index(cands[i]["severity"]) for i in cands if i in final))
check("every signal has a final status", all(s["status"] in ("confirmed", "downgraded", "dismissed") for s in final.values()))
check("every downgrade or dismissal gives a reason", all(s.get("judgement_reason") for s in final.values() if s["status"] != "confirmed"))
import re
nums = lambda t: set(re.findall(r"\d+(?:\.\d+)?", t))
def allowed(i):
    """Numbers the agent may quote: any candidate for the same account, that account's metrics file, and its record."""
    aid = cands[i]["account_id"]
    text = "".join(json.dumps(c) for c in cands.values() if c["account_id"] == aid)
    return nums(text + (ROOT / "data/metrics" / f"{aid}.json").read_text(encoding="utf-8") + (ROOT / "data/accounts" / f"{aid}.json").read_text(encoding="utf-8"))
drift = {i: sorted(nums(final[i]["summary"]) - allowed(i)) for i in cands if i in final and nums(final[i]["summary"]) - allowed(i)}
check("rewritten summaries contain no number that is absent from the script's output and the account's data", not drift, str(drift))

by = {}
for s in final.values(): by.setdefault(s["account_id"], {})[s["trigger_id"]] = s
for sc in key:
    got = by.get(sc["account_id"], {})
    for t in [t for t in sc["should_fire"] if t.startswith("A-")]:
        check(f"{sc['scenario']} {sc['account']}: {t} confirmed", t in got and got[t]["status"] == "confirmed", got.get(t, {}).get("status", "absent"))
    for t in [t for t in sc["should_not_fire"] if t.startswith("A-")]:
        check(f"{sc['scenario']} {sc['account']}: {t} not raised", t not in got or got[t]["status"] == "dismissed", got.get(t, {}).get("status", ""))
s02 = next(s for s in key if s["scenario"] == "S02"); g = by[s02["account_id"]]
check("S02: low activation and the expired token are linked to each other", g["A-15"]["signal_id"] in g["A-02"].get("related", []) and g["A-02"]["signal_id"] in g["A-15"].get("related", []))
seeded = {s["account_id"] for s in key}
wrong = [(s["account_name"], s["trigger_id"], s["status"]) for s in final.values() if s["status"] != "confirmed" and s["account_id"] not in {x["account_id"] for x in key if x["scenario"] == "S21"}]
check("nothing else was dismissed or downgraded without cause", not wrong, str(wrong))
print(f"\n{len(fails)} failed of this run: {final_file.name}" if fails else f"\nall passed: {final_file.name}")
sys.exit(1 if fails else 0)

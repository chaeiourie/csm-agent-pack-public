#!/usr/bin/env python3
"""Score an evidence-verifier run on the seeded drafts.

The stored run is evals/runs/<date>/verifier/: the seeded drafts with the verdict the agent recorded for each.
Bar: every seeded fault is failed, for the right reason; at least 80% of the clean drafts pass.
"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
run = sorted((ROOT / "evals/runs").glob("*/verifier"))[-1]
exp = {k: v for k, v in json.loads((ROOT / "evals/verifier/expected.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}
got = {}
for p in run.glob("*.verdict.json"):
    got[re.sub(r"^[^-]+-", "", p.name.replace(".verdict.json", ""))] = json.loads(p.read_text(encoding="utf-8"))
check("a verdict was recorded for every seeded draft", set(exp) <= set(got), str(sorted(set(exp) - set(got))))
clean = [k for k, v in exp.items() if v["expect"] == "pass"]; faulty = [k for k, v in exp.items() if v["expect"] == "fail"]
for k in faulty:
    v = got.get(k, {}); why = " ".join(v.get("must_fix", []))
    codes = [exp[k]["code"]] + exp[k].get("also", [])
    check(f"{k}: failed, and the reason names {' or '.join(codes)} ({exp[k]['by']})", v.get("verdict") == "fail" and any(re.search(rf"\b{c}\b", why) for c in codes), f"{v.get('verdict')}: {why[:160]}")
passed = [k for k in clean if got.get(k, {}).get("verdict") == "pass"]
check(f"clean drafts passed: {len(passed)} of {len(clean)} (bar 80%)", len(passed) >= 0.8 * len(clean), str(sorted(set(clean) - set(passed))))
check("every seeded fault caught", all(got.get(k, {}).get("verdict") == "fail" for k in faulty))
judged = [k for k, v in got.items() if k in exp and not all(any(str(c["check"]).startswith(j) for c in v["checks"]) for j in ("J1", "J2", "J3", "J4", "J5"))]
check("every verdict carries all five judgement checks", not judged, str(judged))
check("every verdict records the hash of the draft it covers", all(v.get("draft_sha256") for k, v in got.items() if k in exp))
print(f"\n{len(fails)} failed of this run: {run.relative_to(ROOT)}" if fails else f"\nall passed: {run.relative_to(ROOT)}")
sys.exit(1 if fails else 0)

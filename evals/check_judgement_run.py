#!/usr/bin/env python3
"""Score engagement-drafter runs for judgement: the plan weighs the playbook against the account (D26), the wording is the agent's own (D27), and the
decision follows the account, not the play. The stored run is evals/runs/<date>/drafter_judgement/: `run` (four seeded accounts) and three edge cases
(a play that does not fit, a CSM note that outranks the signal, an account with no brief card and no public profile), as the agent wrote them."""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import draft_lib
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
base = sorted((ROOT / "evals/runs").glob("*/drafter_judgement"))[-1]
def files(d): return [p for p in sorted((base / d).glob("*.md")) if not p.name.endswith(".plan.md")]
def plan(d, aid): return (base / d / f"{aid}.plan.md").read_text()
def decision(t): m = re.search(r"^decision:\s*(followed|adapted|departed)\b", t, re.I | re.M); return m.group(1).lower() if m else None
for d in ("run", "edge_misfit_play", "edge_conflicting_signals", "edge_no_brief"):
    for p in files(d):
        r = draft_lib.check_draft(p); byc = {c["check"].split()[0]: c for c in r["checks"]}
        check(f"{d}/{p.name}: D26 and D27 pass, no mechanical failure", byc.get("D26", {}).get("result") == "ok" and byc.get("D27", {}).get("result") == "ok" and not [c for c in r["checks"] if c["result"] == "fail"],
              str([c["check"][:3] for c in r["checks"] if c["result"] == "fail"]))
    for pl in sorted((base / d).glob("*.plan.md")):
        check(f"{d}/{pl.name}: names a decision", decision(pl.read_text()) is not None)
A = "001TR00330000DUMMY"; B = "001TR00310000DUMMY"
check("misfit play: the CSM note says the integration was retired, so the agent departs from the play and sends the customer nothing", decision(plan("edge_misfit_play", A)) == "departed" and not [p for p in files("edge_misfit_play") if "-internal-" not in p.name])
check("conflicting signals: the CSM note says do not pitch, so no customer draft and the decision departs from the play", decision(plan("edge_conflicting_signals", B)) == "departed" and not [p for p in files("edge_conflicting_signals") if "-internal-" not in p.name])
check("no brief card and no profile: still a draft, and the plan says both are not available", len(files("edge_no_brief")) == 1 and re.search(r"no (weekly )?brief|brief.{0,40}(no|not)", plan("edge_no_brief", A), re.I) is not None and re.search(r"profile", plan("edge_no_brief", A), re.I) is not None)
print(f"\n{len(fails)} failed: {base.relative_to(ROOT)}" if fails else f"\nall passed: {base.relative_to(ROOT)}"); sys.exit(1 if fails else 0)

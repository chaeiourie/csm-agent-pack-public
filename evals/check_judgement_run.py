#!/usr/bin/env python3
"""Score engagement-drafter runs for judgement: the plan weighs the playbook against the account (D26), the wording is the agent's own (D27), and the
decision follows the account, not the play. The stored run is evals/runs/<date>/drafter_judgement/: `run` (four seeded accounts) and three edge cases
(a play that does not fit, a CSM note that outranks the signal, an account with no brief card and no public profile), as the agent wrote them,
and three cases for the account review's lead choice (edge_folded_group, edge_folded_note, edge_reviewer_play), each recorded from a live run: the account-reviewer
subagent's review (evals/runs/<date>/account_review_lead/), the ranking applied to it, then the engagement-drafter subagent's plan and draft. The reviews on 001TR00020000DUMMY,
001TR00030000DUMMY and 001TR00040000DUMMY read a CSM note that was added to the throwaway copy for the run (see account_review_lead/README.md)."""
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
def plan(d, aid): return (base / d / f"{aid}.plan.md").read_text(encoding="utf-8")
def decision(t): m = re.search(r"^decision:\s*(followed|adapted|departed)\b", t, re.I | re.M); return m.group(1).lower() if m else None
for d in ("run", "edge_misfit_play", "edge_conflicting_signals", "edge_no_brief", "edge_folded_group", "edge_folded_note", "edge_reviewer_play"):
    for p in files(d):
        r = draft_lib.check_draft(p); byc = {c["check"].split()[0]: c for c in r["checks"]}
        check(f"{d}/{p.name}: D26 and D27 pass, no mechanical failure", byc.get("D26", {}).get("result") == "ok" and byc.get("D27", {}).get("result") == "ok" and not [c for c in r["checks"] if c["result"] == "fail"],
              str([c["check"][:3] for c in r["checks"] if c["result"] == "fail"]))
    for pl in sorted((base / d).glob("*.plan.md")):
        check(f"{d}/{pl.name}: names a decision", decision(pl.read_text(encoding="utf-8")) is not None)
A = "001TR00330000DUMMY"; B = "001TR00310000DUMMY"
check("misfit play: the CSM note says the integration was retired, so the agent departs from the play and sends the customer nothing", decision(plan("edge_misfit_play", A)) == "departed" and not [p for p in files("edge_misfit_play") if "-internal-" not in p.name])
check("conflicting signals: the CSM note says do not pitch, so no customer draft and the decision departs from the play", decision(plan("edge_conflicting_signals", B)) == "departed" and not [p for p in files("edge_conflicting_signals") if "-internal-" not in p.name])
check("no brief card and no profile: still a draft, and the plan says both are not available", len(files("edge_no_brief")) == 1 and re.search(r"no (weekly )?brief|brief.{0,40}(no|not)", plan("edge_no_brief", A), re.I) is not None and re.search(r"profile", plan("edge_no_brief", A), re.I) is not None)
import json
RV = base.parent / "account_review_lead"
def review(aid): return json.loads((RV / f"{aid}.json").read_text(encoding="utf-8"))
def header(p): return json.loads(re.search(r"```json\n(.*?)\n```", p.read_text(encoding="utf-8"), re.S).group(1))
act = lambda aid, t: f"act-{aid}-{t}-2026-11-14"
F = "001TR00040000DUMMY"; K = "001TR00020000DUMMY"; M = "001TR00030000DUMMY"
for aid, lead, fold, play, changed in ((F, "A-04", "A-11", "usage-drop-check", False), (K, "R-08", "A-11", "re-engage", False), (M, "R-01", "R-02", "bundling-defence", True)):
    l = review(aid)["lead"]
    check(f"live review {aid}: lead {lead}, folds {fold}, play {play}, the script's play kept as script_play", l and l["action_id"] == act(aid, lead) and l["fold"] == [act(aid, fold)] and l["play"] == play and l["play_changed"] == changed and l["script_play"] and l["why"] and l["evidence"])
check("live review: the reviewer changed one play and the script's play is still on record", review(M)["lead"]["script_play"] == "competitive-defence" and review(M)["lead"]["play"] == "bundling-defence")
check("live review: an account with one open action got no lead_action, and none was forced", review("001TR00060000DUMMY").get("lead") is None)
for d, aid, lead, fold in (("edge_folded_group", F, "A-04", "A-11"), ("edge_folded_note", K, "R-08", "A-11"), ("edge_reviewer_play", M, "R-01", "R-02")):
    dr = [p for p in files(d)]; pl = plan(d, aid)
    check(f"{d}: one response whose header names the lead and the folded action", len(dr) == 1 and header(dr[0])["action_ids"] == [act(aid, lead), act(aid, fold)])
    check(f"{d}: the plan names the folded action and says the account review folded it", fold in pl and re.search(r"fold", pl, re.I) is not None and re.search(r"review", pl, re.I) is not None)
check("edge_reviewer_play: the plan shows the script's play and the reviewer's play", "competitive-defence" in plan("edge_reviewer_play", M) and "bundling-defence" in plan("edge_reviewer_play", M))
print(f"\n{len(fails)} failed: {base.relative_to(ROOT)}" if fails else f"\nall passed: {base.relative_to(ROOT)}"); sys.exit(1 if fails else 0)

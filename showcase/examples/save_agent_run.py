#!/usr/bin/env python3
"""Keep what the model agents wrote in one example run, so the showcase can show it.

Usage: python3 save_agent_run.py device|usage <the run copy> [--first-verdict <draft file name>=<verdict json> ...]

The agents (adoption-monitor, risk-sentinel, expansion-scout, transcript-reader, account-reviewer, briefing-writer, engagement-drafter,
evidence-verifier, send-gatekeeper) cannot be run by a script, so a person runs them in the copy that run_example.py made (the daily-scan
steps), then saves their files here. showcase/build.py reads showcase/examples/agent_runs/<kind>/ and shows it, labelled as the agents' own.
Only fictional data is ever in a run copy. Nothing here is edited by hand.
"""
import json, shutil, sys
from pathlib import Path
kind, run = sys.argv[1], Path(sys.argv[2]).resolve()
firsts = dict(a.split("=", 1) for a in sys.argv[3:])
day = json.loads((run / "EXAMPLE_CONFIG.json").read_text(encoding="utf-8"))["run_date"]
dst = Path(__file__).resolve().parent / "agent_runs" / kind
if dst.exists(): shutil.rmtree(dst)
dst.mkdir(parents=True)
def keep(rel, to=None):
    s = run / rel
    if s.is_file(): (dst / (to or rel)).parent.mkdir(parents=True, exist_ok=True); shutil.copy(s, dst / (to or rel))
for k in ("adoption", "risk", "expansion", "quiet", "wins"):
    keep(f"signals/{k}/{day}.jsonl")
keep(f"signals/expansion/{day}.ticket_labels.json")
keep(f"state/briefing/{day}.json", f"briefing/{day}.json")
for p in sorted((run / f"state/account_review/{day}").glob("*.json")):
    keep(f"state/account_review/{day}/{p.name}", f"account_review/{day}/{p.name}")
for p in sorted((run / f"drafts/{day}").glob("*")):
    if p.name.endswith((".md", ".verdict.json", ".send_request.json", ".review.json")) and ".plan" not in p.name and ".prep" not in p.name: keep(f"drafts/{day}/{p.name}", f"draft_files/{day}/{p.name}")
    if p.name.endswith((".plan.md", ".prep.md")): keep(f"drafts/{day}/{p.name}", f"draft_files/{day}/{p.name}")
for p in sorted((run / f"drafts/{day}").glob("*.verdict.first.json")):      # write_verdict.py keeps a draft's first fail beside its verdict
    firsts.setdefault(p.name[:-len(".verdict.first.json")], p)
for name, v in firsts.items():
    (dst / "first_verdicts").mkdir(exist_ok=True); shutil.copy(v, dst / "first_verdicts" / f"{name}.json")
(dst / "RUN.json").write_text(json.dumps({"kind": kind, "run_date": day}) + "\n", encoding="utf-8")
print("saved", sum(1 for _ in dst.rglob("*") if _.is_file()), "files to", dst)

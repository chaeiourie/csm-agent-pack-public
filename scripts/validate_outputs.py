#!/usr/bin/env python3
"""Check everything a run produced before any of it is used or written outward.

Usage: python3 scripts/validate_outputs.py [date]
An internal note (kind "internal_note", drafts/<day>/<account>-internal-<play>.md) is checked the same way: it needs a verdict, and it fails here if
it carries a recipient or has a send request.
Rejects: a signals file with an invalid line (a signal with no evidence is invalid); an action with no
evidence; a draft with no verifier verdict, or edited after its verdict; a send request with no
gatekeeper review, or whose review covers different text. Exit 1 lists every problem.

This is the logic of a Stop hook. It is not wired as a hook: .claude/settings.json is a
guardrail file agents may not edit, so a person adds the hook. Until then the
systems-scribe runs it first and the /daily-scan command runs it before committing.
"""
import json, subprocess, sys
from pathlib import Path
from common import ROOT, today, load_json, read_jsonl
from common import plural as count_noun
import draft_lib

def second_review_problem(p, rel):
    """WI-14: a white-glove customer draft passed once is not ready until a second, independent verifier has judged the same text."""
    try:
        import second_review
        return [f"{rel}: passed by one verifier only; a white-glove customer draft needs the second review (python3 scripts/second_review.py plan, then write_verdict.py --second)"] if second_review.missing_second(p) else []
    except Exception as ex: return [f"{rel}: the second-review check could not run ({type(ex).__name__}); it is not filed until it can"]

def problems(day):
    out = []
    files = [p for k in ("adoption", "risk", "expansion") for p in sorted((ROOT / f"signals/{k}").glob(f"{day}*.jsonl"))]
    if files:
        r = subprocess.run([sys.executable, str(ROOT / "scripts/validate.py"), *map(str, files)], capture_output=True, text=True, cwd=ROOT / "scripts")
        if r.returncode: out += [f"signals: {l}" for l in r.stdout.splitlines() if l and l != "valid"][:20]
    q = load_json("actions/queue.json")
    if q and q.get("date") == day:
        out += [f"action {a['action_id']} has no evidence" for a in q["actions"] if not a.get("evidence")]
    d = ROOT / f"drafts/{day}"
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        if p.name.endswith((".plan.md", ".prep.md")): continue
        rel = str(p.relative_to(ROOT)); v = load_json(rel[:-3] + ".verdict.json")
        try: h = draft_lib.parse_draft(p)[0]
        except Exception: h = {}
        if draft_lib.is_internal_note(h):      # an internal note is verified like a draft, and is never a send request
            miss = [k for k in draft_lib.INTERNAL_REQUIRED if k not in h]
            if miss: out.append(f"{rel}: internal note header is missing {miss}")
            if any(k in h for k in ("to", "cc", "message_class")): out.append(f"{rel}: an internal note must not carry a recipient or message class")
            if (ROOT / (rel[:-3] + ".send_request.json")).exists(): out.append(f"{rel}: an internal note must never have a send request")
        if h.get("account_id") and not (p.parent / f"{h['account_id']}.plan.md").is_file(): out.append(f"{rel}: no plan file {h['account_id']}.plan.md: the drafter's weighing of the playbook against the account is missing")
        if v is None: out.append(f"{rel}: no verifier verdict")
        elif v.get("draft_sha256") != draft_lib.sha(p): out.append(f"{rel}: edited after its verdict; it must be verified again")
        else: out += second_review_problem(p, rel)
    for p in sorted(d.glob("*.send_request.json")) if d.is_dir() else []:
        rel = str(p.relative_to(ROOT)); rv = load_json(rel.replace(".send_request.json", ".review.json"))
        v = load_json(rel.replace(".send_request.json", ".verdict.json"))
        if (v or {}).get("verdict") != "pass": continue      # a draft the verifier did not pass is never offered for sending; its request is inert
        if rv is None: out.append(f"{rel}: no gatekeeper review")
        elif rv.get("request_sha256") != draft_lib.request_digest(json.loads(p.read_text(encoding="utf-8"))): out.append(f"{rel}: the gatekeeper reviewed different text")
    return out

if __name__ == "__main__":
    day = sys.argv[1] if len(sys.argv) > 1 else today().isoformat()
    bad = problems(day)
    for b in bad: print(f"PROBLEM: {b}")
    import prep_check      # a prep sheet over its cap is a warning, not a stop: it is the CSM's own reading (WI-35)
    for p in sorted((ROOT / f"drafts/{day}").glob("*.prep.md")) if (ROOT / f"drafts/{day}").is_dir() else []:
        for b in prep_check.problems(p)[1]: print(f"WARNING: drafts/{day}/{p.name}: {b}")
    if not any(r.get("date") == day for r in read_jsonl("state/run_costs.jsonl")): print(f"WARNING: state/run_costs.jsonl has nothing for {day}: record each agent call with scripts/run_cost.py record.")
    print(f"outputs for {day}: " + ("valid" if not bad else f"{count_noun(len(bad), 'problem')}. Nothing may be written outward until these are fixed."))
    sys.exit(1 if bad else 0)

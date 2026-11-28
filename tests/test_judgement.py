#!/usr/bin/env python3
"""Drafts come from the drafter's judgement, not from a template (CAVEATS: no ready-made customer wording).
Checks: no playbook carries ready-made wording; the drafter's prompt makes it weigh the playbook against the account using internal and outside
signals; D26 (the plan shows that weighing) and D27 (no wording copied from the playbook or the skill's example) fire; no script writes draft text.
Run: python3 tests/test_judgement.py   (builds nothing; writes only in a temp copy)"""
import json, os, re, shutil, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()); work = tmp / "repo"
shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(".git", "__pycache__", "worktrees", "dist", "site", "showcase"))
os.environ["CSM_TODAY"] = "2026-11-14"
sys.path.insert(0, str(work / "scripts"))
import check_playbooks, draft_lib
from common import accounts

# 1. no playbook (shipped or generated) holds ready-made wording
bad = {}
for f in sorted((work / "playbooks").glob("*.md")) + sorted((work / "playbooks/_templates").glob("*.md")):
    raw = f.read_text(encoding="utf-8")
    g = re.search(r"## Drafting guidance\n(.*?)(?=\n## )", raw, re.S)
    why = check_playbooks.wording_problems(g.group(1)) if g else ["no Drafting guidance section"]
    if "## Draft template" in raw: why.append("still has a Draft template section")
    if why: bad[f.name] = why
check("no playbook, and no set-up template for one, holds a fenced block, Subject line, greeting, sign-off or per-account slot", not bad, str(bad))
check("render_playbook has no --template flag", "--template" not in (work / "scripts/render_playbook.py").read_text(encoding="utf-8"))
check("check_playbooks rejects a Subject line, a fenced block and a slot", all(check_playbooks.wording_problems(x) for x in ("Subject: x\nSay it.", "Say.\n```\nHi\n```", "Say {{first_name}}.")))

# 2. the drafter is told to weigh both, from internal and outside signals, and to write its own words
ag = (work / ".claude/agents/engagement-drafter.md").read_text(encoding="utf-8")
for need in ("account_review.py show", "X-REVIEW", "Playbook suggestion", "My read of the account", "Sources weighed", "Decision: followed | adapted | departed", "never copy", "weekly brief", "public profile"):
    check(f"engagement-drafter.md says: {need}", need in ag)
sk = (work / ".claude/skills/draft-email/SKILL.md").read_text(encoding="utf-8")
check("the draft-email skill says its example is for format only and is never reused", "format only" in sk and "never reuse" in sk)
vf = (work / ".claude/agents/evidence-verifier.md").read_text(encoding="utf-8") + (work / ".claude/skills/verify-output/SKILL.md").read_text(encoding="utf-8")
check("the verifier answers D26 and D27", "D26" in vf and "D27" in vf)

# 3. D26 and D27 on a real draft
day = "2026-11-14"; aid = next(i for i, a in accounts().items() if a["segment"] == "scale")
d = work / f"drafts/{day}"; d.mkdir(parents=True, exist_ok=True)
a = accounts()[aid]; c = next(c for c in a["contacts"] if (c.get("status") or "Active") == "Active")
def write(body, name="t.md", play="activation-plan"):
    hdr = {"to": c["email"], "cc": [], "subject": "A note", "account_id": aid, "action_ids": [], "segment": "scale", "play": play, "message_class": f"{play}/v1/en",
           "deck": None, "facts_used": [], "web_facts": [], "assumptions": [], "csm_must_check": []}
    p = d / name; p.write_text("```json\n" + json.dumps(hdr, indent=1) + "\n```\n---\n" + body, encoding="utf-8"); return p
def res(p, code):
    return next((x for x in draft_lib.check_draft(p)["checks"] if x["check"].startswith(code)), None)
own = write("Hi,\n\nCould we talk through how the rest of the rollout is going?\n\nJo\nCustomer Success, X")
check("no plan beside the draft: D26 records nothing", res(own, "D26") is None)
plan = d / f"{aid}.plan.md"
plan.write_text("## Playbook suggestion\nx\n## My read of the account\nx\n", encoding="utf-8")
r = res(own, "D26"); check("a plan without 'Sources weighed' and 'Decision' fails D26", r and r["result"] == "fail" and "Sources weighed" in r["detail"] and "Decision" in r["detail"], str(r))
plan.write_text("## Playbook suggestion\nx\n## My read of the account\nx\n## Sources weighed\nx\nDecision: departed, because x\n", encoding="utf-8")
r = res(own, "D26"); check("a plan with the four parts passes D26", r and r["result"] == "ok", str(r))
r = res(own, "D27"); check("own wording passes D27", r and r["result"] == "ok", str(r))
guid = check_playbooks.load("activation-plan")["guidance"]
copied = " ".join(guid.split()[12:30])
r = res(write(f"Hi,\n\n{copied}\n\nJo", "c.md"), "D27"); check("a run of words from the playbook guidance fails D27", r and r["result"] == "fail", str(r))
ex = re.search(r"````text\n.*?\n---\n(.*?)\n````", sk, re.S).group(1)
r = res(write(" ".join(ex.split()[:20]), "e.md"), "D27"); check("the skill's example sentence fails D27", r and r["result"] == "fail", str(r))

# 4. no script writes draft wording: the scripts that touch drafts only read, check, file or park them
writers = []
for f in (work / "scripts").glob("*.py"):
    s = f.read_text(encoding="utf-8")
    if re.search(r"Hi \{|\"Hi \"|f\"Hi |Dear \{|Kind regards|Best regards", s): writers.append(f.name)
check("no script holds a greeting, a sign-off or a letter body", not writers, str(writers))
print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

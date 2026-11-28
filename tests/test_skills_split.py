#!/usr/bin/env python3
"""Instructions that load only when used: the command list, the quiet-risk watch, the wins review and the shared history rules live in
skills, the agents and CLAUDE.md point to them, and nothing the agents relied on was lost. Also the three CSM-facing skills, and the call order.
Run: python3 tests/test_skills_split.py"""
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def rd(p): return (ROOT / p).read_text(encoding="utf-8")

cl = rd("CLAUDE.md")
# CLAUDE.md keeps every rule and the first-message greeting; the command list is a pointer
check("CLAUDE.md keeps the nine Never rules", all(f"\n{i}. " in cl.split("## Never")[1].split("## Always")[0] for i in range(2, 10)) and "1. Never send, reply to or forward" in cl)
check("CLAUDE.md keeps the Always rules 0 to 9", all(re.search(rf"^{i}\. ", cl.split("## Always")[1].split("## Segments")[0], re.M) for i in range(10)))
check("CLAUDE.md keeps the greeting step and the kill switch", "setup_interview.py greet" in cl and "state/KILL_SWITCH" in cl)
check("CLAUDE.md no longer carries the command list", "python3 scripts/ingest.py [inbox]" not in cl and "## Commands that exist today" not in cl)
check("CLAUDE.md points to the command-reference skill", ".claude/skills/command-reference/SKILL.md" in cl)
check("CLAUDE.md stays small (a ceiling so the list does not creep back)", len(cl.encode()) < 6500, str(len(cl.encode())))
check("CLAUDE.md still names the slash commands", "/daily-scan" in cl and "/tune-status" in cl)

# the command reference
cr = rd(".claude/skills/command-reference/SKILL.md")
named = set(re.findall(r"(?:scripts|evals/[a-z_]+)/[A-Za-z0-9_]+\.py", cr))
check("command-reference names scripts (more than 60)", len(named) > 60, str(len(named)))
check("every script command-reference names exists", all((ROOT / n).is_file() for n in named), ", ".join(sorted(n for n in named if not (ROOT / n).is_file())))
check("command-reference keeps the important ones", all(k in cr for k in ("scripts/scribe.py", "scripts/history_pack.py", "scripts/validate.py", "scripts/fact_sheet.py", "./run_tests.sh", "scripts/connector_lines.py", "scripts/setup_interview.py greet")))

# the quiet-risk watch
rs = rd(".claude/agents/risk-sentinel.md"); qw = rd(".claude/skills/quiet-risk-watch/SKILL.md")
check("the quiet-risk skill holds the whole procedure", all(k in qw for k in ("Q-01 to Q-12", "signals/quiet/<today>.jsonl", "never write an", "R- signal from a Q- indicator", "A contact dated after the run date", "not assessed: <field>")))
check("the risk-sentinel points to it and only for the named run", ".claude/skills/quiet-risk-watch/SKILL.md" in rs and "run only when the orchestrator names it" in rs)
check("the risk-sentinel no longer carries the procedure", "A contact dated after the run date" not in rs and "single-threaded by design" not in rs)
check("the daily scan still calls the quiet review", "Quiet-risk watch" in rd(".claude/commands/daily-scan.md"))

# the wins review
am = rd(".claude/agents/adoption-monitor.md"); wr = rd(".claude/skills/wins-review/SKILL.md")
check("the wins skill holds the dismissal table and the rules", all(k in wr for k in ("W-01 Climbing", "W-06 Growing into the licence", "Never write a win from nothing", "signals/wins/<today>.jsonl", "validate.py signals/wins")))
check("the adoption-monitor points to it, and does nothing when there is no candidates file", ".claude/skills/wins-review/SKILL.md" in am and "If it does not exist, there is nothing to review" in am)
check("the adoption-monitor no longer carries the table", "Valid reasons to dismiss" not in am)

# shared history rules
SHARED = "cite it as evidence in a\nsignal you already have reason to write"
hp = rd(".claude/skills/history-pack-rules/SKILL.md")
check("history-pack-rules holds the shared paragraph", SHARED in hp and "shadow context" in hp and "possible injection" in hp and "stale" in hp)
for a in ("risk-sentinel", "adoption-monitor", "expansion-scout", "evidence-verifier", "send-gatekeeper"):
    t = rd(f".claude/agents/{a}.md")
    check(f"{a}: points to history-pack-rules, keeps the history_pack.py line and the never-open-the-store rule, and no copy of the paragraph",
          ".claude/skills/history-pack-rules/SKILL.md" in t and "history_pack.py --account <id> --for" in t and "Never open the store" in t and "shadow context" in t and SHARED not in t)
check("the verifier keeps its own D23 line", "D23" in rd(".claude/agents/evidence-verifier.md"))
check("the adoption-monitor keeps its seasonal-note line", "seasonal note against the series" in am)
check("the expansion-scout keeps its derived-trend line", "labelled derived" in rd(".claude/agents/expansion-scout.md"))

# every skill path anyone reads exists, and every skill has a valid header
refs = set()
for d in (".claude/agents", ".claude/commands", ".claude/skills"):
    for f in (ROOT / d).rglob("*.md"): refs |= set(re.findall(r"\.claude/skills/([a-z0-9-]+)/SKILL\.md", f.read_text(encoding="utf-8")))
refs |= set(re.findall(r"\.claude/skills/([a-z0-9-]+)/SKILL\.md", cl))
check("every skill an agent, command or skill names exists", all((ROOT / ".claude/skills" / r / "SKILL.md").is_file() for r in refs), ", ".join(sorted(r for r in refs if not (ROOT / ".claude/skills" / r / "SKILL.md").is_file())))
bad = []
for f in sorted((ROOT / ".claude/skills").glob("*/SKILL.md")):
    h = f.read_text(encoding="utf-8").split("---")
    m = re.search(r"^name: (.+)$", h[1], re.M) if len(h) > 2 else None
    d = re.search(r"^description: (.+)$", h[1], re.M) if len(h) > 2 else None
    if not (m and d and m.group(1).strip() == f.parent.name and 20 < len(d.group(1)) < 1024): bad.append(f.parent.name)
check("every skill has a name that matches its folder and a description", not bad, ", ".join(bad))

# the three CSM-facing skills
g = rd(".claude/skills/glossary/SKILL.md")
ids = {f"R-{i:02d}" for i in range(1, 14)} | {f"Q-{i:02d}" for i in range(1, 13)} | {f"W-{i:02d}" for i in range(1, 7)} | {f"T-{i:02d}" for i in range(1, 10)}
ids |= {m for m in re.findall(r"^\| (A-\d\d)", rd(".claude/skills/adoption-triggers/SKILL.md"), re.M)}
check("the glossary names every R, A, Q, W and T code", all(i in g for i in ids), ", ".join(sorted(i for i in ids if i not in g)))
check("the glossary covers X codes, the send checks and the deck checks", all(k in g for k in ("X-NEW", "X-INJECTION", "X-NOTE", "P3", "B2", "L1", "K3", "K12")))
ts = rd(".claude/skills/troubleshooting/SKILL.md")
check("troubleshooting covers the stops a CSM meets", all(k in ts for k in ("KILL_SWITCH", "FLOOD", "run_costs", "country", "not assessed", "scripts/scribe.py --plan", "selfcheck.py")))
check("troubleshooting keeps the protected-file rule", "config/permissions.json" in ts and "ask first" in ts)
fw = rd(".claude/skills/first-week/SKILL.md")
check("first-week names the real commands", all(k in fw for k in ("/setup", "/start", "/scan", "/prep", "/feedback", "/review")) and all((ROOT / ".claude/commands" / (c + ".md")).is_file() for c in ("setup", "start", "scan", "prep", "feedback", "review", "why", "connect")))
check("first-week says nothing is sent without the CSM", "Nothing is sent without you" in fw)
check("CLAUDE.md points to the three CSM skills", all(f"`{k}`" in cl for k in ("glossary", "troubleshooting", "first-week")))
check("no demo company name in the new CSM skills", not re.search(r"Tallyroot|Marrowlake|Streamwell", g + ts + fw))

# call order
ds = rd(".claude/commands/daily-scan.md")
check("the daily scan states the call order: one type together, first call alone, id last", all(k in ds for k in ("Make all calls of one agent type together", "make the first call alone", "put that last")))
check("the call order keeps one account per call and changes nothing an agent reads", "never put two customers in one call" in ds and "never change which files an agent is told to read" in ds)

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

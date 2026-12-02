#!/usr/bin/env python3
"""WI-20: list and count answers come from a script (portfolio.py), and /week is built only from logged decisions (week.py), never from the commit log or memory.
Run in a throwaway copy (needs the demo run state: python3 tests/test_adoption.py, compute_metrics.py, health_status.py).
Run: python3 tests/test_portfolio_week.py
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:700]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "signals"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
shutil.copytree(ROOT / "state/health", tmp / "state/health")
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr

H = max(p for p in (tmp / "state/health").glob("2*.json"))
health = json.loads(H.read_text(encoding="utf-8"))["accounts"]
accs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/accounts").glob("*.json")}
asof = json.loads(next((tmp / "data/metrics").glob("*.json")).read_text(encoding="utf-8"))["as_of"]
by = {}
for v in health.values(): by.setdefault(v["status"], []).append(v["account_name"])

# ---- portfolio.py
rc, out = run("scripts/portfolio.py", "status", "yellow")
check("status yellow starts with the as-of date", rc == 0 and out.startswith(f"As of {asof}"), out[:200])
check("it lists exactly the yellow accounts the status file holds, with the count", f"Yellow: {len(by.get('yellow', []))} account(s)" in out and all(n in out for n in by.get("yellow", [])) and not any(n in out for n in by.get("green", [])), out)
rc, out = run("scripts/portfolio.py", "counts")
check("counts by status and segment match the files, and the total is every account", f"Yellow {len(by.get('yellow', []))}" in out and f"Total: {len(accs)}" in out and "By segment:" in out, out)
rc, out = run("scripts/portfolio.py", "status", "all")
check("status all groups every status", all(w in out for w in ("Red:", "Yellow:", "Green:")), out[:300])
soon = sorted((a["renewal"]["date"], a["name"]) for a in accs.values() if (a.get("renewal") or {}).get("date"))
cut = soon[2][0]
rc, out = run("scripts/portfolio.py", "renewals", "--before", cut)
check("renewals before a date lists the accounts renewing on or before it and no later one", rc == 0 and all(n in out for d, n in soon if d <= cut) and not any(n in out for d, n in soon if d > cut), out)
rc, out = run("scripts/portfolio.py", "renewals")
check("renewals without a date refuses with the usage line", rc != 0 and "--before" in out)
aid = next(k for k, a in accs.items() if a.get("tickets"))
openn = sum(1 for t in accs[aid]["tickets"] if not t.get("closed") and str(t.get("status") or "").lower() != "closed")
rc, out = run("scripts/portfolio.py", "tickets", accs[aid]["name"])
check("open tickets for an account is counted by the script", f"{openn} open ticket(s) of {len(accs[aid]['tickets'])}" in out, out)
rc, out = run("scripts/portfolio.py", "tickets", "No Such Customer Ltd")
check("an unknown account is said so, never guessed", rc != 0 and "not found" in out)
rc, out = run("scripts/portfolio.py", "--help")
check("--help prints usage and changes nothing", rc == 0 and "Usage:" in out)

# ---- week.py
def jl(rel, rows):
    p = tmp / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
yellow_id = next(k for k, v in health.items() if v["status"] == "yellow"); yname = health[yellow_id]["account_name"]
jl("actions/history.jsonl", [{"at": f"{asof}T08:00:00+00:00", "action_id": "x1", "account_id": yellow_id, "trigger_id": "A-01", "play": "adoption-check", "csm_decision": "done", "note": None},
                             {"at": "2026-01-02T08:00:00+00:00", "action_id": "x0", "account_id": yellow_id, "trigger_id": "A-01", "play": "ancient-play", "csm_decision": "dismissed"}])
jl("reviews/status_feedback.jsonl", [{"at": f"{asof}T09:00:00+00:00", "date": asof, "account_id": yellow_id, "account_name": yname, "script_status": "yellow", "csm_status": "red", "why": "she said she is leaving"}])
jl("state/review_ledger.jsonl", [{"at": f"{asof}T10:00:00+00:00", "ticket": "abcd1234abcd1234", "gatekeeper_verdict": "hold", "csm_decision": None}])
(tmp / f"drafts/{asof}").mkdir(parents=True)
(tmp / f"drafts/{asof}/{yellow_id}-check-in.md").write_text("x", encoding="utf-8")
rc, out = run("scripts/week.py")
check("the week page runs and names its as-of date", rc == 0 and out.startswith("Your week:") and f"as of {asof}" in out, out[:300])
check("it lists the logged action decision with the account and the CSM's decision", f"{yname}: adoption-check marked done" in out, out)
check("an action decided long before the window is left out", "ancient-play" not in out)
check("it lists the CSM's status call with the script's call and theirs", "the script said yellow, you said red (she said she is leaving)" in out, out)
check("it lists the held message and says no decision yet", "ticket abcd1234abcd1234: gatekeeper said hold, your decision: none yet" in out, out)
check("it lists the draft as a draft, never as sent", f"{yname}: draft" in out and "never sent by the pack" in out, out)
check("next week's renewals have their own section", "Renewals in the next 7 days" in out)
check("meetings are said to be not available, not invented", "meetings: not available" in out)
check("it is written to state/week/<as-of>.md", (tmp / f"state/week/{asof}.md").read_text(encoding="utf-8").strip() == out.strip())
rc, bare = run("scripts/week.py", "--days", "1", "--no-write")
check("a source that does not exist is said so, not skipped", rc == 0 and "none on record (reviews/risk_register.jsonl does not exist)" in bare, bare)
src = (ROOT / "scripts/week.py").read_text(encoding="utf-8")
check("week.py reads no commit log and runs no command", "subprocess" not in src and "os.system" not in src and "'git'" not in src and '"git"' not in src)
cmd = (ROOT / ".claude/commands/week.md").read_text(encoding="utf-8")
check("/week runs the script and adds nothing of its own, and never uses the commit log", "scripts/week.py" in cmd and "never the commit log" in cmd and "Add nothing of your own" in cmd)

shutil.rmtree(tmp / "data/metrics")
rc, out = run("scripts/portfolio.py", "counts")
check("with no metrics the as-of date is said to be not available, never the system clock", "As of date not available" in out and not re.search(r"As of \d{4}-", out), out)
rc, out = run("scripts/week.py", "--bogus")
check("week.py refuses an unknown option", rc != 0 and "unknown option" in out, out)

# ---- the rule, in CLAUDE.md, the command reference and the drafter
claude = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
check("CLAUDE.md says list and count answers come from scripts/portfolio.py and an email request goes to /prep", "scripts/portfolio.py" in claude and "write me an email" in claude.lower() and "/prep" in claude)
ref = (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8")
check("the command reference lists portfolio.py and week.py", "scripts/portfolio.py" in ref and "scripts/week.py" in ref)
drafter = (ROOT / ".claude/agents/engagement-drafter.md").read_text(encoding="utf-8")
check("the drafter marks its own plans and constraints as proposed, not as context the CSM gave", "proposed" in drafter.lower() and "never write that the CSM gave" in drafter)

print(f"\n{'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""No terminal commands in the CSM's to-do list (WI-28), in a throwaway copy of the repository.
/today phrases every to-do as something the CSM says in chat (never python3 scripts/...), before any run and after one; a held
message and a register row say what to say; the assistant records a save plan the CSM states in words (risk_register.py say), with
owner, plan, due date and milestones read from the words, and today's register is rebuilt at once; feedback_text.py routes a save
plan, recovery plan or escalation there; never-touched register rows read "New: needs an owner and a plan", not STALE; the board's
register says how to fill it in chat; the first-week guide sends the CSM to no python script.
Run: python3 tests/test_chat_todos.py   (the repository itself is not written)
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "data/inbox", "playbooks"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
D = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
CMD = re.compile(r"python3? scripts/(?!confirm_recipients\.py|confirm_csm_email\.py|graduate\.py)")      # a step only a person may take stays a command they type themselves

# before any run
rc, out = run("scripts/today.py", "--no-write")
check("/today before any run: no terminal command anywhere", rc == 0 and not CMD.search(out), [l for l in out.splitlines() if CMD.search(l)])
check("/today before any run: the next step is a chat command (/start or /scan)", "say /start" in out, out[:600])

# after a run (no model: the analysts' stored files are the demo's)
shutil.copytree(ROOT / "signals", tmp / "signals")
for step in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/health_status.py"], ["scripts/rank_actions.py"], ["scripts/risk_register.py"]):
    rc, out = run(*step); check("set-up step runs: " + " ".join(step), rc == 0, out[-300:])
reg = json.loads((tmp / f"state/risk_register/{D}.json").read_text(encoding="utf-8"))
check("the demo enrols register rows", reg["rows"], reg["counts"])
row = reg["rows"][0]; name = row["account_name"]
check("a never-touched register row reads 'New: needs an owner and a plan'", all(r["stale_reason"] == "New: needs an owner and a plan" for r in reg["rows"] if r["last_update"] is None))
rc, md = run("scripts/risk_register.py", "--md")
check("the register in words never calls a day-one row STALE", "STALE" not in md and "New: needs an owner and a plan" in md and "new (need an owner and a plan)" in md, md[:400])
(tmp / "state").mkdir(exist_ok=True)
(tmp / "state/review_ledger.jsonl").write_text(json.dumps({"ticket": "525dc9b0750f469e", "class_key": "scale|adoption", "gatekeeper_verdict": "hold", "flags": ["P8 no confirmed recipient list"], "csm_decision": None}) + "\n", encoding="utf-8")
rc, out = run("scripts/today.py", "--no-write")
check("/today after a run: no terminal command anywhere", rc == 0 and not CMD.search(out), [l for l in out.splitlines() if CMD.search(l)])
check("/today: a held message says what to say in chat", 'say "ticket 525dc9b0750f469e discarded"' in out, out)
check("/today: a register row says what to say in chat", f'say "{name} plan is <your plan>, owner me, due <date>"' in " ".join(out.split()), out)  # /today wraps long lines

# run-status lines in a few states: a failed run, a partial run, an interrupted one, an unreadable one (WI-28)
(tmp / "state/run_status").mkdir(parents=True, exist_ok=True)
def _status_case(label, files):
    for f in (tmp / "state/run_status").glob("*.json"): f.unlink()
    for name_, body in files.items():
        if isinstance(body, dict): body.setdefault("run_date", D)
        (tmp / "state/run_status" / f"{name_}.json").write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
    rc_, o_ = run("scripts/run_status.py"); rc2, t_ = run("scripts/today.py", "--no-write")
    check(f"run status ({label}): no terminal command in run_status or /today", rc_ == 0 and rc2 == 0 and not CMD.search(o_) and not CMD.search(t_), [l for l in (o_ + t_).splitlines() if CMD.search(l)])
    return o_
o_ = _status_case("failed ingest", {"ingest": {"status": "done", "exit_code": 2, "message": "boom"}})
check("run status: a failed ingest is still reported", "FAILED" in o_, o_)
o_ = _status_case("interrupted ingest", {"ingest": {"status": "running", "at": "x"}})
check("run status: an interrupted ingest says /scan", "/scan" in o_, o_)
_status_case("unreadable ingest", {"ingest": "{not json"})
o_ = _status_case("partial run: risk merge incomplete", {"merge_risk": {"complete": False, "undecided": ["a", "b"]}})
check("run status: an incomplete merge is reported", "review incomplete" in o_, o_)
o_ = _status_case("scribe stopped", {"scribe": {"status": "stopped", "why": "no token"}})
check("run status: a stopped scribe is reported", "scribe stopped" in o_.lower(), o_)

# the assistant records a save plan the CSM stated in words
short = " ".join(name.split()[:2])
rc, out = run("scripts/risk_register.py", "say", f"{short} plan is exec call with the ops director, owner me, due 5 Dec, milestone send the outage report by 1 Dec", "--dry")
check("say --dry: shows what it would record and records nothing", rc == 0 and "I will record" in out and not (tmp / "reviews/risk_register.jsonl").exists(), out)
rc, out = run("scripts/risk_register.py", "say", f"{short} plan is exec call with the ops director, owner me, due 5 Dec, milestone send the outage report by 1 Dec")
ent = json.loads((tmp / "reviews/risk_register.jsonl").read_text(encoding="utf-8").splitlines()[-1]) if (tmp / "reviews/risk_register.jsonl").exists() else {}
check("say: the account named by its first words, and plan, owner, due and a milestone read from the words",
      rc == 0 and ent.get("account_id") == row["account_id"] and ent.get("plan") == "exec call with the ops director" and ent.get("owner") == "the CSM"
      and ent.get("due") == "2026-12-05" and ent.get("milestones") == [{"step": "send the outage report", "due": "2026-12-01"}], (out, ent))
reg2 = json.loads((tmp / f"state/risk_register/{D}.json").read_text(encoding="utf-8"))
r2 = next(r for r in reg2["rows"] if r["account_id"] == row["account_id"])
check("say: today's register is rebuilt at once (no stale flag, plan and milestone shown)", not r2["stale"] and r2["plan"] == "exec call with the ops director" and r2["milestones"], r2)
rc, out = run("scripts/today.py", "--no-write")
check("/today shows the update right away (the row is no longer listed as needing one)", f'say "{name} plan' not in out)
rc, out = run("scripts/risk_register.py", "say", f"{short} plan is x, due someday")
check("say: an unreadable due date records nothing and says how to say it", rc != 0 and "5 Dec" in out, out)
rc, out = run("scripts/risk_register.py", "say", "the plan is to call them")
check("say: a sentence that names no account records nothing", rc != 0 and "no account is named" in out, out)
n = len((tmp / "reviews/risk_register.jsonl").read_text(encoding="utf-8").splitlines())
rc, out = run("scripts/feedback_text.py", f"{short} recovery plan: weekly check-ins with the director")
check("feedback_text.py routes a recovery plan to the register", rc == 0 and len((tmp / "reviews/risk_register.jsonl").read_text(encoding="utf-8").splitlines()) == n + 1, out)
rc, out = run("scripts/feedback_text.py", f"escalated {short} to the VP of customer success")
last = json.loads((tmp / "reviews/risk_register.jsonl").read_text(encoding="utf-8").splitlines()[-1])
check("feedback_text.py routes an escalation to the register, kept whole as the note", rc == 0 and last.get("note", "").startswith("escalated"), (out, last))

# the board and the docs
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8") if rc == 0 else ""
sec = page[page.find('id="h-reg"'):].split("</section>", 1)[0]
check("the board's register says how to fill it in chat, with no terminal command", rc == 0 and "tell the assistant" in sec and "risk_register.py" not in sec, out[-300:])
check("the board never says 'stale: New'", "stale: New" not in sec)
fw = (ROOT / ".claude/skills/first-week/SKILL.md").read_text(encoding="utf-8")
check("the first-week guide sends the CSM to no python script", not CMD.search(fw), [l for l in fw.splitlines() if CMD.search(l)])
check("the first-week guide says how to open a terminal for the person-only steps", "open a terminal" in fw)
td = (ROOT / ".claude/commands/today.md").read_text(encoding="utf-8")
check("/today: the assistant records a decision stated in words and never tells the CSM to run a command", "risk_register.py say" in td and "never tell the CSM to run a command" in td)
fb = (ROOT / ".claude/commands/feedback.md").read_text(encoding="utf-8")
import sys as _s; _s.path.insert(0, str(ROOT / "scripts")); import importlib.util as _u; _sp = _u.spec_from_file_location("ft", ROOT / "scripts/feedback_text.py"); _ft = _u.module_from_spec(_sp); _sp.loader.exec_module(_ft)
check("a call about an escalation ('the escalation was wrong') is feedback, not a register plan", not _ft.REGISTER.search("the escalation was wrong, it is green") and _ft.REGISTER.search("escalated it to the VP"))
check("/feedback: save plans, recovery plans and escalations go to the register", "risk_register.py say" in fb and "escalation" in fb.lower())

shutil.rmtree(tmp.parent, ignore_errors=True)
# a status call that mentions a save plan is still a status call, not a register entry
_o = subprocess.run([sys.executable, "scripts/feedback_text.py", "Meridian Quay Building Services is red for me: they are shopping around, save plan agreed", "--dry"], capture_output=True, text=True, cwd=ROOT)
check("a status call naming a save plan stays a status call", "-> red" in _o.stdout + _o.stderr and "owner the CSM" not in _o.stdout, (_o.stdout + _o.stderr)[-300:])
_o = subprocess.run([sys.executable, "scripts/feedback_text.py", "Meridian Quay Building Services save plan is exec call with ops, owner me, due 5 Dec", "--dry"], capture_output=True, text=True, cwd=ROOT)
check("a save plan without a status call goes to the register", "-> red" not in _o.stdout and "owner the CSM" in _o.stdout, (_o.stdout + _o.stderr)[-300:])
print("\nall passed" if not fails else f"\n{fails} failed"); sys.exit(1 if fails else 0)


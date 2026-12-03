#!/usr/bin/env python3
"""A finish to set-up that a CSM can act on (WI-39): apply shows "For you now" (one line) and the one step only the CSM can take (the
demo's address is still trusted, with the exact line to copy into the Terminal app), and saves the admin's notes in a file it points
to; data/inbox exists after apply, with a README, git-ignored; status ticks every stage once nothing is pending; /start takes a
customer file from anywhere (spaces, unquoted) and, after set-up, keeps a copy in the exports folder; one folder rule in the docs.
Run in a throwaway copy: python3 tests/test_setup_finish.py
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox", "reviews"}
SKIP_REL = {"data/accounts", "data/metrics", "data/history", "data/trends", "data/memory", "apps/sentinel/state", "data/inbox_brief_pack", "evals/runs", "site/weekly.html"}
tmpd = Path(tempfile.mkdtemp(prefix="finish-")); tmp = tmpd / "repo"
shutil.copytree(ROOT, tmp, ignore=lambda d, names: {n for n in names if n in SKIP or (Path(d).relative_to(ROOT) / n).as_posix() in SKIP_REL})
env = {**os.environ, "CSM_TODAY": "2026-11-14"}; env.pop("SETUP_DISCOVER_FIXTURE", None)
def run(*a, script="scripts/setup_interview.py"):
    r = subprocess.run([sys.executable, script, *map(str, a)], cwd=tmp, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr

ANS = {"company": "Pellmoor Payroll", "csm_name": "Ada Brook", "csm_email": "ada.brook@pellmoor.example", "timezone": "Europe/Berlin",
       "core_product": json.dumps({"name": "Pellmoor Core", "what": "Payroll runs and payslips", "words": ["payroll"]}),
       "addons": "none", "bundles": "none", "value_basis": "units", "channel": "direct", "unit": "employee", "core_features": "pay runs, payslips, time off",
       "quiet_periods": "none", "expiring": "none", "bundling_suites": "none", "thresholds": "yes",
       "pillars": json.dumps([{"name": "Payroll software", "scope": "Payroll", "keywords": ["payroll"]}]), "competitors": "Tandemly, Quillpay", "competitor_details": "yes",
       "platforms": "none", "publications": "none", "own_site": "none", "feeds": "none", "positioning": "none", "brief_delivery": "monday 07:30",
       "ai_approval": "no", "voice": "none", "brand": "default", "confirm": "yes"}
run("choose", "setup")
for _ in range(60):
    rc, out = run("next")
    try: q = json.loads(out)
    except ValueError: break
    if "id" not in q: break
    ok = any(run("answer", q["id"], raw)[0] == 0 for raw in [ANS.get(q["id"], "yes"), "yes", "none", "skip"])
    if not ok: check(f"interview: {q['id']} takes an answer", False, out); break
rc, ap = run("apply")
check("apply runs", rc == 0 and "Done: this copy is now set up for Pellmoor Payroll" in ap, ap[-800:])
head = ap.split("----- Details")[0]
check("the part the CSM sees is short: Done, For you now, the one step only they can take, For your admin", len([l for l in head.splitlines() if l.strip()]) <= 10
      and head.lstrip().startswith("Done:") and "For you now: /start" in head and "For your admin:" in head, head)
check("'For you now' is one line, naming /start with their customer list", sum(l.startswith("For you now:") for l in head.splitlines()) == 1 and "customer list" in head, head)
check("no cron, GitHub secret, git or guarded-file talk in the CSM's part", not any(w in head for w in ("cron", "MODEL_API_KEY", "git ", "permissions.json", "compliance.json", "sentinel/run.py")), head)
check("the demo's address is named plainly as still trusted, with the exact one line to copy into the Terminal app", "the demo's made-up address" in head and "Terminal app" in head
      and "copy this one line" in head and f"cd {tmp}" in head.replace("'", "") and "python3 scripts/confirm_csm_email.py ada.brook@pellmoor.example" in head, head)
admin = tmp / "state/setup/for_your_admin.md"
check("the admin's notes are written to the file the CSM is pointed to", admin.is_file() and "state/setup/for_your_admin.md" in head and "Weekly brief schedule" in admin.read_text(encoding="utf-8")
      and "cron" in admin.read_text(encoding="utf-8"), admin.read_text(encoding="utf-8")[:300] if admin.is_file() else "missing")
check("the details still follow for the assistant to answer from", "Weekly brief schedule" in ap.split("----- Details")[1] if "----- Details" in ap else False)
box = tmp / "data/inbox"
check("data/inbox exists after apply, with a README and no demo file", box.is_dir() and (box / "README.md").is_file() and [p.name for p in box.rglob("*") if p.is_file()] == ["README.md"], [p.name for p in box.rglob("*")][:10])
check("git ignores data/inbox after apply", "/data/inbox/" in (tmp / ".gitignore").read_text(encoding="utf-8").split("\n"))
sys.path.insert(0, str(tmp / "scripts")); import setup_interview as si
check("a README alone is not an export", not si.has_exports(box))
rc, st = run("status")
check("status ticks every stage once nothing is pending (questions not asked count as done)", rc == 0 and "[ ]" not in st and st.count("[x]") == len(si.STAGES) and "not asked" in st, st)
check("status gives the same next step as apply", "Done. Next: /start with your customer list" in st, st)
# /start takes a file from anywhere, and keeps a copy once set-up is applied
far = tmpd / "My exports"; far.mkdir()
(far / "customers.csv").write_text("Account Name,Renewal Date,ARR\nHollin Haulage,2027-03-01,120000\nMarsh Row,2027-05-01,80000\n", encoding="utf-8")
r = subprocess.run([sys.executable, "scripts/start.py", *str(far / "customers.csv").split(" ")], cwd=tmp, capture_output=True, text=True, env=env)      # unquoted: the path arrives in two pieces
out = r.stdout + r.stderr
check("/start reads a customer file from outside the folder, given unquoted with a space in its path", "is not a folder I can find" not in out and (box / "customers.csv").is_file(), out[-600:])
check("after set-up, the file is copied into the exports folder and the CSM is told, their file unchanged", "a copy is now in data/inbox/customers.csv" in out and (far / "customers.csv").is_file(), out[:600])
# one folder rule, the same in the three places
setup_md = (ROOT / ".claude/commands/setup.md").read_text(encoding="utf-8"); connect_md = (ROOT / ".claude/commands/connect.md").read_text(encoding="utf-8"); readme = (ROOT / "README.md").read_text(encoding="utf-8")
check("README, /connect and /setup state one folder rule: a folder of their own before set-up, data/inbox after", all("data/inbox_<" in t for t in (setup_md, connect_md, readme))
      and "One folder rule" in readme and "One folder rule" in connect_md and "one folder rule" in setup_md)
check("the shipped .gitignore keeps a CSM's own data/inbox_<name> folder out of git, but not the demo's sparse sample", "/data/inbox_*/" in (ROOT / ".gitignore").read_text(encoding="utf-8") and "!/data/inbox_sparse/" in (ROOT / ".gitignore").read_text(encoding="utf-8"))
start_md = (ROOT / ".claude/commands/start.md").read_text(encoding="utf-8")
check("/start says the file can be anywhere and is never copied by hand", "anywhere" in start_md and "Never copy or move the file yourself" in start_md)
check("/setup shows only the short part of apply and points to the admin file", "for_your_admin.md" in setup_md and "Terminal app" in setup_md)
shutil.rmtree(tmpd)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

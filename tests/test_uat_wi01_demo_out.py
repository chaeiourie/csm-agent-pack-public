#!/usr/bin/env python3
"""WI-01 (UAT 2 Dec 2026): keep the demo out of the CSM's own data.
A quick start (/start <one customer list>) in the demo profile, in a throwaway git copy:
- moves the demo's exports, reviewed signals, board and pages aside first (demo/), so no demo account name reaches /today, the board,
  the queue or the risk register;
- leaves the demo profile (profile quick_start), drops the pinned demo date (the run date is today in the CSM's zone) and says so;
- every view carries one line that wording, thresholds and competitors are still the demo's until /setup;
- the checks still have a demo to run on (demo/config kept; setup_interview.py is-demo says no);
- a second, different list says "replacing 3 accounts with 2", moves the earlier list's board and queue aside with the undo command,
  and records are tagged with the portfolio they were made on.
Run: python3 tests/test_uat_wi01_demo_out.py"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

SKIP = {".git", "__pycache__", "worktrees", "demo", "dist"}
SKIP_REL = {"data/history", "data/trends", "data/memory", "apps/sentinel/state", "evals/runs", "data/inbox_brief_pack"}
tmpd = Path(tempfile.mkdtemp()); tmp = tmpd / "repo"
def ignore(d, names):
    rel = Path(d).relative_to(ROOT)
    return {n for n in names if n in SKIP or (rel / n).as_posix() in SKIP_REL}
try:
    shutil.copytree(ROOT, tmp, ignore=ignore)
    demo_names = {json.loads(p.read_text(encoding="utf-8"))["name"] for p in (tmp / "data/accounts").glob("*.json")} if (tmp / "data/accounts").is_dir() else set()
    if not demo_names:      # no demo run in this copy yet: build the demo's accounts the way the first run would
        subprocess.run([sys.executable, "scripts/ingest.py"], cwd=tmp, capture_output=True, text=True)
        demo_names = {json.loads(p.read_text(encoding="utf-8"))["name"] for p in (tmp / "data/accounts").glob("*.json")}
    demo_names |= {"Quillfeather Fire Protection"}
    g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], cwd=tmp, capture_output=True, text=True)
    g("init", "-q", "-b", "main"); g("add", "-A"); g("commit", "-q", "-m", "demo")
    env = {k: v for k, v in os.environ.items() if k != "CSM_TODAY"}
    def run(*a):
        r = subprocess.run([sys.executable, *map(str, a)], cwd=tmp, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
    csv1 = tmpd / "mylist.csv"; csv1.write_text("Account Name,ARR,Renewal Date,Health Score\nAcme Pty,50000,2027-01-10,35\nBolt Co,20000,2026-12-20,80\nCobalt Ltd,9000,2027-06-01,60\n", encoding="utf-8")
    rc, out = run("scripts/start.py", csv1)
    check("quick start runs", rc == 0, out[-800:])
    check("quick start says the demo was moved aside, before anything else", out.startswith("Quick start: the demo's customers"), out[:300])
    cfg = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))
    check("config leaves the demo profile and drops the pinned date", cfg.get("profile") == "quick_start" and "today_override" not in cfg, str({k: cfg.get(k) for k in ("profile", "today_override")}))
    check("the run date is today in the CSM's zone, and the run says so", "today in your time zone" in out and "as of 2026-11-14" not in out, out[:600])
    check("the demo is kept for the checks (demo/config) and is-demo now says no", (tmp / "demo/config/company.json").is_file() and run("scripts/setup_interview.py", "is-demo")[0] == 1)
    check("no demo signal file is left where a run reads", not any((tmp / "signals").rglob("2026-11-14*")) if (tmp / "signals").is_dir() else True)
    ids = {json.loads(p.read_text(encoding="utf-8"))["name"] for p in (tmp / "data/accounts").glob("*.json")}
    check("data/accounts holds only the CSM's three accounts", ids == {"Acme Pty", "Bolt Co", "Cobalt Ltd"}, str(sorted(ids)))
    for a in (["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"], ["scripts/build_board.py"], ["scripts/risk_register.py"]): run(*a)
    rc, today_txt = run("scripts/today.py", "--no-write")
    surfaces = {"/today": today_txt}
    for rel in ("site/board.html", "actions/queue.json"):
        if (tmp / rel).is_file(): surfaces[rel] = (tmp / rel).read_text(encoding="utf-8")
    for p in (tmp / "state/risk_register").glob("*.json") if (tmp / "state/risk_register").is_dir() else []: surfaces[str(p.relative_to(tmp))] = p.read_text(encoding="utf-8")
    leaks = {k: sorted(n for n in demo_names if n in v) for k, v in surfaces.items()}
    check("no demo account name in /today, the board, the queue or the register", not any(leaks.values()), str({k: v[:3] for k, v in leaks.items() if v}))
    check("/today says once that wording, thresholds and competitors are the demo's until /setup", today_txt.count("still the demo's until /setup") == 1 and "fictional demo data" not in today_txt, today_txt[:400])
    if "site/board.html" in surfaces: check("the board says the same, and no 'Fictional data' chip", "until /setup" in surfaces["site/board.html"] and "Fictional data" not in surfaces["site/board.html"])
    rc, greet = run("scripts/setup_interview.py", "greet")
    check("the greeting does not call the copy 'set up for' the demo company", "quick start" in greet and "set up for" not in greet, greet)
    csv2 = tmpd / "list2.csv"; csv2.write_text("Account Name,ARR,Renewal Date\nDelta Inc,5000,2027-02-10\nEcho Ltd,7000,2027-03-01\n", encoding="utf-8")
    rc, out2 = run("scripts/start.py", csv2)
    check("a second list says what it replaces", "replacing 3 accounts with 2" in out2, out2[:500])
    check("the earlier list's board is moved aside with the undo command", "To undo: mv state/superseded/" in out2 and not (tmp / "site/board.html").exists(), out2[:800])
    sys.path.insert(0, str(tmp / "scripts")); os.chdir(tmp)
    import importlib, common; importlib.reload(common)
    pid = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["quick_start"]["portfolio"]
    check("records are tagged with the portfolio they were made on", common.run_stamp().get("portfolio") == pid, str(common.run_stamp()))
finally:
    os.chdir(ROOT); shutil.rmtree(tmpd, ignore_errors=True)

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

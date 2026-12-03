#!/usr/bin/env python3
"""Undo set-up and return to the demo (WI-48): apply keeps a .bak of each file it rewrites; `restore-demo` asks first (--yes), puts the
shipped demo back, moves the CSM's exports to data/inbox_<company> and their settings and run output to setup_backup/<time>/ (never
deleted, both git-ignored), leaves the guarded files as they are, keeps the answers so apply brings the set-up back, and works without
git (a plugin folder) as well as in a git checkout; `reset` after apply no longer leaves status saying "applied".
Run in throwaway copies: python3 tests/test_setup_restore.py
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox", "reviews", "setup_backup"}
SKIP_REL = {"data/accounts", "data/metrics", "data/history", "data/trends", "data/memory", "apps/sentinel/state", "data/inbox_brief_pack", "evals/runs", "site/weekly.html"}
ANS = {"company": "Pellmoor Payroll", "csm_name": "Ada Brook", "csm_email": "ada.brook@pellmoor.example", "timezone": "Europe/Berlin",
       "core_product": json.dumps({"name": "Pellmoor Core", "what": "Payroll runs and payslips", "words": ["payroll"]}),
       "addons": "none", "bundles": "none", "value_basis": "units", "channel": "direct", "unit": "employee", "core_features": "pay runs, payslips, time off",
       "quiet_periods": "none", "expiring": "none", "bundling_suites": "none", "thresholds": "yes",
       "pillars": json.dumps([{"name": "Payroll software", "scope": "Payroll", "keywords": ["payroll"]}]), "competitors": "Tandemly, Quillpay", "competitor_details": "yes",
       "platforms": "none", "publications": "none", "own_site": "none", "feeds": "none", "positioning": "none", "brief_delivery": "monday 07:30",
       "ai_approval": "no", "voice": "none", "brand": "default", "confirm": "yes"}
SHIPPED_CO = (ROOT / "config/company.json").read_bytes(); SHIPPED_MK = (ROOT / "config/market.json").read_bytes()
SHIPPED_INBOX = sorted(p.relative_to(ROOT / "data/inbox").as_posix() for p in (ROOT / "data/inbox").rglob("*") if p.is_file() and "_derived" not in p.parts)

def scenario(git):
    tag = "[git checkout] " if git else "[plugin folder, no git] "
    tmpd = Path(tempfile.mkdtemp(prefix="restore-")); tmp = tmpd / "repo"
    shutil.copytree(ROOT, tmp, ignore=lambda d, names: {n for n in names if n in SKIP or (Path(d).relative_to(ROOT) / n).as_posix() in SKIP_REL})
    g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], cwd=tmp, capture_output=True, text=True)
    if git: g("init", "-q", "-b", "main"); g("add", "-A"); g("commit", "-q", "-m", "shipped demo")
    env = {**os.environ, "CSM_TODAY": "2026-11-14"}; env.pop("SETUP_DISCOVER_FIXTURE", None)
    def run(*a):
        r = subprocess.run([sys.executable, "scripts/setup_interview.py", *map(str, a)], cwd=tmp, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
    run("choose", "setup")
    for _ in range(60):
        rc, out = run("next")
        try: q = json.loads(out)
        except ValueError: break
        if "id" not in q: break
        if not any(run("answer", q["id"], raw)[0] == 0 for raw in [ANS.get(q["id"], "yes"), "yes", "none", "skip"]): check(tag + f"interview: {q['id']}", False, out); break
    rc, ap = run("apply")
    check(tag + "apply runs", rc == 0, ap[-500:])
    check(tag + "apply leaves config/company.json as shipped (the overlay holds the settings) and keeps the shipped market file as config/market.json.bak", (tmp / "config/company.json").read_bytes() == SHIPPED_CO and (tmp / "config/company.local.json").is_file() and (tmp / "config/market.json.bak").read_bytes() == SHIPPED_MK and "<file>.bak" in ap)
    rc, ap2 = run("apply")
    check(tag + "a second apply never overwrites the .bak with the CSM's own version", (tmp / "config/market.json.bak").read_bytes() == SHIPPED_MK)
    # the CSM's own files after set-up
    (tmp / "data/inbox/customers.csv").write_text("Account Name,Renewal Date\nHollin Haulage,2027-03-01\n", encoding="utf-8")
    (tmp / "data/accounts").mkdir(parents=True, exist_ok=True); (tmp / "data/accounts/PM-1.json").write_text("{}", encoding="utf-8")
    ident = tmp / "config/csm_identity.json"; mine = ident.read_text(encoding="utf-8").replace("csm@", "kept-guard-check@"); ident.write_text(mine, encoding="utf-8")
    # asks first
    rc, out = run("restore-demo")
    check(tag + "restore-demo without --yes says what it would do and changes nothing", rc != 0 and "Nothing was changed" in out and "--yes" in out and "never deleted" not in out.split("Nothing")[1]
          and __import__("common").load_company_raw(tmp)["company"] == "Pellmoor Payroll", out)
    check(tag + "it says what it keeps", "data/inbox_pellmoor_payroll" in out and "setup_backup/" in out and "guarded" in out and "answers" in out, out)
    rc, out = run("restore-demo", "--yes")
    check(tag + "restore-demo --yes runs and says what it kept", rc == 0 and "Kept, not deleted" in out and "data/inbox_pellmoor_payroll" in out, out)
    check(tag + "the shipped company settings are back (the copy is the demo again)", (tmp / "config/company.json").read_bytes() == SHIPPED_CO and run("is-demo")[0] == 0)
    inbox = sorted(p.relative_to(tmp / "data/inbox").as_posix() for p in (tmp / "data/inbox").rglob("*") if p.is_file() and "_derived" not in p.parts)
    check(tag + "the demo's exports are back in data/inbox, and nothing of the CSM's is mixed in", inbox == SHIPPED_INBOX, sorted(set(inbox) ^ set(SHIPPED_INBOX))[:6])
    check(tag + "the CSM's exports were moved, not deleted", (tmp / "data/inbox_pellmoor_payroll/customers.csv").is_file())
    kept = sorted((tmp / "setup_backup").glob("*"))
    check(tag + "the CSM's settings and run output were moved to setup_backup/<time>/", kept and json.loads((kept[0] / "config/company.local.json").read_text(encoding="utf-8"))["company"] == "Pellmoor Payroll" and not (tmp / "config/company.local.json").exists()
          and (kept[0] / "data/accounts/PM-1.json").is_file(), [str(k) for k in kept])
    check(tag + "the guarded files are left as they were", ident.read_text(encoding="utf-8") == mine)
    check(tag + "the answers are kept and status no longer says applied", (tmp / "state/setup/answers.json").is_file() and "applied" not in run("status")[1], run("status")[1])
    gi = (tmp / ".gitignore").read_text(encoding="utf-8").split("\n")
    check(tag + "git ignores the moved-aside folders", "/data/inbox_*/" in gi and "/setup_backup/" in gi and "*.bak" in gi)
    check(tag + "no .bak of a file set-up rewrote is left behind", not list((tmp / "config").glob("*.bak")))
    if git:
        st = g("status", "--porcelain", "--", "data/inbox", "signals", "config/company.json").stdout
        check(tag + "git sees the demo exactly as committed again (index put back)", st.strip() == "", st[:500])
    rc, ap3 = run("apply")
    check(tag + "apply after restore-demo brings the set-up back from the kept answers", rc == 0 and __import__("common").load_company_raw(tmp)["company"] == "Pellmoor Payroll", ap3[-400:])
    rc, out = run("reset", "--yes")
    st = run("status")[1]
    check(tag + "reset after apply: status no longer says applied, and it says the written settings stay until the next apply", rc == 0 and "applied" not in st.split("\n")[0]
          and "stay as they are until you apply again" in out and "restore-demo" in out, (out, st))
    shutil.rmtree(tmpd)

scenario(git=False)
scenario(git=True)
setup_md = (ROOT / ".claude/commands/setup.md").read_text(encoding="utf-8")
check("/setup documents restore-demo, asks first and never says 'restore from git'", "restore-demo" in setup_md and "--yes" in setup_md and "Never tell them to \"restore from git\"" in setup_md)
check("the README says how to undo set-up", "restore-demo" in (ROOT / "README.md").read_text(encoding="utf-8"))
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""What set-up leaves behind, and the weekly brief after set-up, for an invented company with no confirmed feed.

In throwaway copies of the repository (one a git checkout, one not), the CSM first explores the demo (a run moves the
reviewed demo signals aside, a history folder is chosen, a history store is started from their own exports while the
copy is still the demo), then answers the interview and applies it. Checked:
  - the demo kept for the checks is the SHIPPED demo: reviewed signals present, history choice as shipped (git and no git);
  - the history store started before apply is adopted (it holds none of the demo's accounts), and the report says so;
  - apply's brief line says "passed" only when a build for this market passes; here it does not, and it says why;
  - the offline brief for the new company is honest (its company, no demo vendor, true feed counts) and fails its check;
  - a demo sweep left in the engine's state is moved aside, never built for the new company;
  - fetch_brief and mirror_brief refuse that week; brief_match never reads another company's brief;
  - apply's "still names the demo" report is truthful (it lists the skills and agents that still tell the demo's story);
  - apply tells the CSM in plain words what to change by hand in the guarded files, and never edits them;
  - a new session during an unfinished set-up is reminded once (greet prints RESUME).
Run: python3 tests/test_setup_after.py   (the repository itself is never written)
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:700]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

real = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in ("config/company.json", "config/market.json", "config/permissions.json", "config/history.json", ".gitignore")}
SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox", "reviews"}
SKIP_REL = {"data/accounts", "data/metrics", "data/history", "data/trends", "data/memory", "apps/sentinel/state", "data/inbox_brief_pack", "evals/runs", "site/weekly.html"}
DEMO_VENDORS = [v["name"] for v in json.loads((ROOT / "config/market.json").read_text(encoding="utf-8"))["vendors"]]
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "scripts"))
DEMO_CO = __import__("common").load_company_raw(ROOT)["company"]
DAY = "2026-11-14"
ANS = {"company": "Pellmoor Payroll", "csm_name": "Ada Brook", "csm_email": "ada.brook@pellmoor.example", "timezone": "Europe/Berlin",
       "core_product": json.dumps({"name": "Pellmoor Core", "what": "Payroll runs and payslips for mid-size employers", "words": ["payroll", "payslip"]}),
       "addons": "none", "bundles": "none", "value_basis": "units", "channel": "direct", "unit": "employee", "core_features": "pay runs, payslips, time off",
       "quiet_periods": "none", "expiring": "none", "bundling_suites": "none", "platform_phrases": "none", "thresholds": "none",
       "pillars": json.dumps([{"name": "Payroll software", "scope": "Payroll runs and payslips", "keywords": ["payroll", "payslip"]}]),
       "competitors": "Tandemly, Quillpay", "platforms": "none", "publications": "none", "own_site": "none", "feeds": "none", "positioning": "none",
       "ai_approval": "no", "connect": "later", "voice": "none", "brand": "default", "confirm": "yes"}

def make_copy(git):
    tmpd = Path(tempfile.mkdtemp(prefix="setup-after-")); tmp = tmpd / "repo"
    def ignore(d, names):
        rel = Path(d).relative_to(ROOT)
        return {n for n in names if n in SKIP or (rel / n).as_posix() in SKIP_REL}
    shutil.copytree(ROOT, tmp, ignore=ignore)
    if git:
        g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], cwd=tmp, capture_output=True, text=True)
        g("init", "-q", "-b", "main"); g("add", "-A"); g("commit", "-q", "-m", "shipped demo")
    return tmpd, tmp

def runner(tmp, env):
    def run(*a, script="scripts/setup_interview.py", stdin=None):
        r = subprocess.run([sys.executable, *([script] if script else []), *map(str, a)], cwd=tmp, capture_output=True, text=True, env=env, stdin=stdin)
        return r.returncode, r.stdout + r.stderr
    return run

def explore_demo_then_setup(tmpd, tmp, run):
    """The CSM explores the demo first, then sets up. Returns apply's output."""
    shipped = (tmp / f"signals/risk/{DAY}.jsonl").read_bytes()
    sup = tmp / "state/superseded" / DAY; sup.mkdir(parents=True)        # what a demo run (/start -> compute_risk candidates) does
    for kind in ("risk", "adoption"): (tmp / f"signals/{kind}/{DAY}.jsonl").replace(sup / f"{kind}.101500.jsonl")
    hist = tmpd / "history"
    run("choose", "folder", "--in-demo", hist, script="scripts/history.py")     # an older copy let a demo explorer choose a folder; adopt still handles such a store
    (hist / "accounts").mkdir(parents=True, exist_ok=True)               # a store started from their own exports while the copy was still the demo
    (hist / "manifest.json").write_text(json.dumps({"version": 1, "profile": "dummy", "mode": "folder", "series": {}, "ingests": [], "restatements": [], "prunes": [], "forgets": []}), encoding="utf-8")
    (hist / "accounts/PM-1001.json").write_text(json.dumps({"account_id": "PM-1001", "series": {}}), encoding="utf-8")
    run("choose", "setup")
    for _ in range(60):
        rc, out = run("next")
        try: q = json.loads(out)
        except ValueError: break
        if not isinstance(q, dict) or "id" not in q: break
        ok = False
        for raw in [ANS.get(q["id"], "yes"), "yes", "none", "skip"]:
            if run("answer", q["id"], raw)[0] == 0: ok = True; break
        if not ok: check(f"interview: {q['id']} takes an answer", False, out); break
        if q["id"] == "timezone":
            rc, g = run("greet")
            check("greet: a new session during an unfinished set-up says so once (RESUME, how far, /setup carries on)", g.startswith("RESUME") and "/setup" in g and "Pellmoor Payroll" in g, g)
    planted = tmp / ".claude/skills/evidence-rules/SKILL.md"; planted.write_text(planted.read_text(encoding="utf-8") + "\nExample: the Tallyroot Dispatch crew group of a demo customer.\n", encoding="utf-8")      # a demo word left in a file an agent reads
    rc, out = run("apply")
    check("apply writes the set-up", rc == 0 and "WRITE" in out, out[-1500:])
    return out, shipped, hist

for git in (True, False):
    label = "git checkout" if git else "no git"
    tmpd, tmp = make_copy(git)
    env = {**os.environ, "CSM_TODAY": DAY, "SETUP_DISCOVER_FIXTURE": str(tmpd / "no_feeds.json")}
    (tmpd / "no_feeds.json").write_text("{}", encoding="utf-8")
    run = runner(tmp, env)
    out, shipped, hist = explore_demo_then_setup(tmpd, tmp, run)
    if os.environ.get("SHOW_APPLY"): print(out)

    # the demo the checks run on is the shipped one
    kept = tmp / "demo/signals/risk" / f"{DAY}.jsonl"
    check(f"[{label}] the demo archive holds the shipped reviewed signals although a demo run had moved them aside", kept.is_file() and kept.read_bytes() == shipped)
    h = json.loads((tmp / "demo/config/history.json").read_text(encoding="utf-8"))
    check(f"[{label}] the demo archive's history choice is the shipped one (never the CSM's own folder)", h["store"].get("mode") == "unset" and not h.get("enabled") and str(hist) not in json.dumps(h), h.get("store"))
    rc, sb = run("sandbox", "--", sys.executable, "-c",
                 f"import json,pathlib,sys; ok=pathlib.Path('signals/risk/{DAY}.jsonl').is_file() and pathlib.Path('signals/adoption/{DAY}.jsonl').is_file() "
                 f"and json.load(open('config/history.json'))['store']['mode']=='unset' and json.load(open('config/company.json'))['profile']=='dummy'; print('SANDBOX_OK' if ok else 'SANDBOX_BAD'); sys.exit(0 if ok else 1)")
    check(f"[{label}] sandbox: the checks see the shipped demo (reviewed signals, history unset, demo profile)", rc == 0 and "SANDBOX_OK" in sb, sb[-600:])

    # history store started before apply
    m = json.loads((hist / "manifest.json").read_text(encoding="utf-8"))
    check(f"[{label}] apply adopts a history store started from the CSM's own exports before set-up, and says so", m["profile"] == "own" and "History store:" in out and "now belongs to profile own" in out, out[-1200:])

    # apply's brief line is true
    check(f"[{label}] apply never says the brief passed when a build for this company does not", "not passed yet" in out and "a build passed" not in out and "Weekly brief settings: passed" not in out, out[-1500:])
    # truthful leftover report
    check(f"[{label}] apply's demo report is truthful: it lists the files an agent reads that still name the demo", "What still names the demo" in out and "nothing found" not in out and ".claude/skills/evidence-rules/SKILL.md" in out, out[out.find("What still names"):][:1500])
    left_ = out[out.find("What still names"):out.find("Yours to change")]
    check(f"[{label}] and it lists nothing else: after set-up no shipped config, playbook, skill, agent or command names the demo (only the planted line)",
          re.search(r"\b1 file\b", left_.splitlines()[0]), left_[:1500])
    check(f"[{label}] apply saves the CSM's address in company.json (csm.email) for the guard to read, asks for no hand edit of permissions.json, and changes only its profile (WI-15)",
          __import__("common").load_company_raw(tmp)["csm"]["email"] == "ada.brook@pellmoor.example" and '"csm_email"' not in out
          and (tmp / "config/permissions.json").read_text(encoding="utf-8") == (ROOT / "config/permissions.json").read_text(encoding="utf-8").replace('"profile": "dummy"', '"profile": "own"', 1), out[-1200:])
    pj = tmp / "config/personal.local.json"; pd = json.loads(pj.read_text(encoding="utf-8")) if pj.is_file() else {}
    check(f"[{label}] apply saves the CSM's own name, address, time zone and exports folder in the git-ignored config/personal.local.json, and leaves the guard's csm_identity.json as shipped",
          pd.get("csm") == {"name": "Ada Brook", "email": "ada.brook@pellmoor.example", "timezone": "Europe/Berlin"} and pd.get("inbox") and "personal.local.json" in out
          and (tmp / "config/csm_identity.json").read_bytes() == (ROOT / "config/csm_identity.json").read_bytes() and "personal.local.json" in (tmp / ".gitignore").read_text(encoding="utf-8"), out[-900:])
    if git:
        gi = (tmp / ".gitignore").read_text(encoding="utf-8")
        st = subprocess.run(["git", "ls-files", "--", "data/inbox", "signals"], cwd=tmp, capture_output=True, text=True).stdout
        check("[git checkout] after apply, git ignores and no longer tracks the CSM's inbox and signals", "/data/inbox/" in gi and "/signals/" in gi and not st.strip(), st[:300])

    # the offline brief for this company: honest, never the demo's
    (tmp / "apps/sentinel/state").mkdir(parents=True, exist_ok=True)
    for f in (tmp / "apps/sentinel/seed").glob("*.json"): shutil.copy(f, tmp / "apps/sentinel/state" / f.name)   # the demo's sweep left behind
    rc, bo = run("--check-only", "--offline", script="apps/sentinel/run.py")
    wk = json.loads((tmp / "apps/sentinel/state/week.json").read_text(encoding="utf-8")) if (tmp / "apps/sentinel/state/week.json").is_file() else {}
    text = json.dumps(wk) + "".join(f.read_text(encoding="utf-8") for f in (tmp / "apps/sentinel/state/dist").rglob("*.html"))
    check(f"[{label}] offline brief after set-up: for this company, no demo vendor or demo company anywhere", wk.get("company") == "Pellmoor Payroll"
          and not [v for v in DEMO_VENDORS + [DEMO_CO] if v in text], [v for v in DEMO_VENDORS + [DEMO_CO] if v in text])
    check(f"[{label}] offline brief after set-up: the demo's sweep in the state folder was moved aside, not built", (tmp / "apps/sentinel/state/_other_company").is_dir() and "moved aside" in bo, bo[:600])
    check(f"[{label}] offline brief after set-up: it says no source answered, counts are true, and its publish check fails", rc != 0 and "no source answered" in wk.get("headline", "")
          and wk.get("stats", {}).get("feeds_ok") == 0 and wk.get("feeds", {}).get("live") == 0 and not wk.get("cards") and "publish check: FAILED" in bo
          and sorted(wk.get("feeds", {}).get("not_watched_yet") or []) == ["Quillpay", "Tandemly"], bo[-800:])
    rc, fo = run(script="scripts/fetch_brief.py")
    check(f"[{label}] fetch_brief refuses a week whose publish check failed, and copies nothing", rc == 1 and "REFUSED" in fo and not (tmp / "data/inbox/brief/week.json").exists(), fo)
    rc, mo = run(script="scripts/mirror_brief.py")
    check(f"[{label}] mirror_brief refuses it too, and writes no page", rc == 2 and "REFUSED" in mo and not (tmp / "site/brief").exists(), mo)
    (tmp / "data/inbox/brief").mkdir(parents=True, exist_ok=True)
    shutil.copy(tmp / "demo/data/inbox/brief/week.json", tmp / "data/inbox/brief/week.json")
    w = json.loads((tmp / "data/inbox/brief/week.json").read_text(encoding="utf-8")); w["company"] = DEMO_CO; (tmp / "data/inbox/brief/week.json").write_text(json.dumps(w), encoding="utf-8")
    rc, bm = run("-c", "import sys; sys.path.insert(0, 'scripts'); import common, json; "
                 "w = json.load(open('data/inbox/brief/week.json')); print('OTHER:', common.brief_for_other_company(w)); "
                 "w['company'] = 'Pellmoor Payroll'; print('MINE:', common.brief_for_other_company(w))", script="")
    check(f"[{label}] the brief loader never reads a brief built for another company (common.brief returns none for it)", f"OTHER: {DEMO_CO}" in bm and "MINE: None" in bm, bm[-400:])
    shutil.rmtree(tmpd, ignore_errors=True)

check("the repository's own files were never written", all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h for p, h in real.items()))
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

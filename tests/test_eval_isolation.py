#!/usr/bin/env python3
"""WI-54 (UAT E2E 14g): evals/run.py scores a throwaway copy, never the working folder, so run state a scan left behind cannot change a result.
No model, no network. Run: python3 tests/test_eval_isolation.py"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))
from isolate import isolated_copy, RUN_DATA
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp(prefix="eval-iso-"))
def w(p, t): p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t, encoding="utf-8")
git = lambda root, *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *a], cwd=root, capture_output=True, text=True)
try:
    # ---- 1. a git checkout with a finished scan's leftovers -----------------------------------------------------------------------------
    src = tmp / "pack"
    w(src / ".gitignore", "state/\ndata/metrics/\n/drafts/\n"); w(src / "scripts/a.py", "print('committed')\n"); w(src / "signals/risk/2026-11-14.jsonl", '{"shipped": 1}\n')
    w(src / "signals/adoption/2026-11-14.jsonl", '{"staged": 0}\n'); w(src / "data/inbox/accounts.csv", "id\n1\n")
    git(src, "init", "-q", "-b", "main"); git(src, "add", "-A"); git(src, "commit", "-q", "-m", "shipped")
    w(src / "state/risk/2026-11-14.json", '{"stray": "a finished scan"}'); w(src / "data/metrics/X.json", "{}"); w(src / "drafts/2026-11-14/x.md", "draft")
    w(src / "signals/risk/2026-11-14.jsonl", '{"rewritten by a scan": 1}\n'); w(src / "signals/risk/2026-12-04.jsonl", '{"new day file": 1}\n')
    w(src / "signals/adoption/2026-11-14.jsonl", '{"staged": 1}\n'); git(src, "add", "signals/adoption/2026-11-14.jsonl")
    w(src / "scripts/a.py", "print('edited, not committed')\n"); w(src / "tests/test_new.py", "print('new test')\n"); w(src / "scripts/__pycache__/a.pyc", "x")
    dst = isolated_copy(src, tmp / "copy1")
    check("ignored run state (state/, data/metrics/, drafts/) is not copied", not any((dst / p).exists() for p in ("state", "data/metrics", "drafts")), sorted(str(p.relative_to(dst)) for p in dst.rglob("*") if ".git" not in p.parts))
    check("a signals day file a scan rewrote is copied as shipped (git's index), not as the scan left it",
          (dst / "signals/risk/2026-11-14.jsonl").read_text(encoding="utf-8") == '{"shipped": 1}\n', (dst / "signals/risk/2026-11-14.jsonl").read_text(encoding="utf-8"))
    check("a new signals day file a scan left is not copied", not (dst / "signals/risk/2026-12-04.jsonl").exists())
    check("a staged change to the demo's run data is scored", (dst / "signals/adoption/2026-11-14.jsonl").read_text(encoding="utf-8") == '{"staged": 1}\n')
    check("an uncommitted code change is scored (working folder content)", "edited, not committed" in (dst / "scripts/a.py").read_text(encoding="utf-8"))
    check("a new test file git does not ignore is copied", (dst / "tests/test_new.py").is_file())
    check("byte code is not copied", not (dst / "scripts/__pycache__").exists())
    check("the copy is a git repository of its own (the edge cases archive its HEAD)", git(dst, "rev-parse", "HEAD").returncode == 0 and git(dst, "status", "--porcelain").stdout.strip() == "", git(dst, "status", "--porcelain").stdout)
    check("the source folder is left as it was", (src / "state/risk/2026-11-14.json").is_file() and "rewritten" in (src / "signals/risk/2026-11-14.jsonl").read_text(encoding="utf-8"))

    # ---- 2. not a git checkout (a zip download or a plugin folder) ------------------------------------------------------------------
    plain = tmp / "plain"; w(plain / "scripts/a.py", "x\n"); w(plain / "state/KILL_SWITCH", "stop"); w(plain / "data/metrics/X.json", "{}")
    w(plain / "config/personal.local.json", "{}"); w(plain / "config/company.json", "{}"); w(plain / "data/inbox_acme/a.csv", "x"); w(plain / "data/inbox_manifest.json", "{}")
    dst2 = isolated_copy(plain, tmp / "copy2")
    check("outside git: state/, data/metrics, the CSM's local config and own exports folder are not copied",
          not any((dst2 / p).exists() for p in ("state", "data/metrics", "config/personal.local.json", "data/inbox_acme")), sorted(str(p.relative_to(dst2)) for p in dst2.rglob("*") if ".git" not in p.parts))
    check("outside git: the code, the shipped config and the inbox manifest are copied", all((dst2 / p).is_file() for p in ("scripts/a.py", "config/company.json", "data/inbox_manifest.json")))

    # ---- 3. end to end: a stray file planted in this working folder is not seen by evals/run.py --------------------------------------
    tag = f"eval-isolation-{os.getpid()}"
    planted = [ROOT / "state" / f"{tag}.json", ROOT / "signals/adoption" / f"2099-01-01.{tag}.jsonl", ROOT / "drafts" / tag / "x.md"]
    health = ROOT / "state/health.jsonl"; before = health.read_bytes() if health.is_file() else None
    try:
        for p in planted: w(p, '{"stray": "left by a finished scan"}\n')
        env = {k: v for k, v in os.environ.items() if k != "CSM_EVALS_ISOLATED"}       # as a person runs it, even when this test itself runs inside evals/run.py
        r = subprocess.run([sys.executable, "evals/run.py", "--only", "test_suite_lists", "--keep-copy"], cwd=ROOT, capture_output=True, text=True, env=env, timeout=600)
        out = r.stdout + r.stderr; m = re.search(r"isolated copy: (\S+)", out); work = Path(m.group(1)) if m else None
        check("evals/run.py says it runs the suites in an isolated copy", work is not None and work.is_dir() and work.resolve() != ROOT.resolve(), out[-600:])
        if work:
            check("the planted stray files are not in the copy the suites run in", not any((work / p.relative_to(ROOT)).exists() for p in planted),
                  [str(p.relative_to(ROOT)) for p in planted if (work / p.relative_to(ROOT)).exists()])
            check("the suite ran there and passed", r.returncode == 0 and re.search(r"^ok\s+tests/test_suite_lists", out, re.M), out[-600:])
            shutil.rmtree(work.parent, ignore_errors=True)
        check("the stray files in the working folder are left alone", all(p.is_file() for p in planted))
        check("a partial run (--only) appends no row to the daily health log", (health.read_bytes() if health.is_file() else None) == before)
    finally:
        for p in planted: p.unlink(missing_ok=True)
        shutil.rmtree(ROOT / "drafts" / tag, ignore_errors=True)
        for d in (ROOT / "drafts", ROOT / "state"):
            try: d.rmdir()          # only when this test made it and it is empty
            except OSError: pass

    # ---- 4. the runner is wired: every profile isolates, and the edge suite is a scored suite ---------------------------------------
    run = (ROOT / "evals/run.py").read_text(encoding="utf-8")
    check("evals/run.py isolates in the demo profile too (not only after set-up)", "isolated_copy(ROOT, work)" in run and run.index("isolated_copy(ROOT, work)") < run.index("SUITES = "))
    check("the demo's tracked run data comes from git's index", {"signals", "site", "data/inbox"} <= set(RUN_DATA))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

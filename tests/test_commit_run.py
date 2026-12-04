#!/usr/bin/env python3
"""scripts/commit_run.py: daily-scan step 9 commits run output through one narrow script, since agents no longer hold `git add` / `git commit`.

In a throwaway git repository (a copy of scripts/ and config/ plus the pack's .gitignore):
  - off the `runtime` branch it STOPs with exit 2 and changes nothing;
  - in the demo profile it STOPs without --owner-asked, and commits with it;
  - on `runtime` it commits only the run-output paths (git-ignored, so added with -f); a pre-staged scripts/ change stays staged and uncommitted;
  - state/writes.jsonl is never committed; data/history only when the CSM chose the runtime branch for history;
  - it never pushes or switches branch; .claude/settings.json no longer allows git add / git commit; step 9 names the script.
Run: python3 tests/test_commit_run.py   (works in throwaway copies; the repository is not written)"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k not in ("CSM_HISTORY", "CSM_HISTORY_DIR")},
       "CSM_IGNORE_PERSONAL": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1", "HOME": tempfile.mkdtemp()}
def git(repo, *a): return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True, env=ENV)
def run(repo, *a):
    r = subprocess.run([sys.executable, "scripts/commit_run.py", *a], cwd=repo, capture_output=True, text=True, env=ENV, timeout=120)
    return r.returncode, r.stdout + r.stderr
def profile(repo, prof):
    f = repo / "config/company.json"; co = json.loads(f.read_text(encoding="utf-8")); co["profile"] = prof
    f.write_text(json.dumps(co, indent=2), encoding="utf-8")

def make(branch="runtime", prof="custom"):
    repo = Path(tempfile.mkdtemp()) / "repo"; repo.mkdir()
    for d in ("scripts", "config", "schemas"): shutil.copytree(ROOT / d, repo / d, ignore=shutil.ignore_patterns("__pycache__", "*.local.json"))
    shutil.copy(ROOT / ".gitignore", repo / ".gitignore")
    profile(repo, prof)
    git(repo, "init", "-q", "-b", "main"); git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "code")
    if branch != "main": git(repo, "checkout", "-q", "-b", branch)
    for rel, txt in (("signals/risk/2026-01-01.jsonl", "{}\n"), ("actions/queue.json", "[]\n"), ("drafts/2026-01-01/a.md", "draft\n"),
                     ("data/accounts/A-1.json", "{}\n"), ("data/metrics/A-1.json", "{}\n"), ("state/run_tracker.json", "{}\n"),
                     ("state/writes.jsonl", "{\"w\": 1}\n"), ("data/history/manifest.json", "{}\n")):
        p = repo / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(txt, encoding="utf-8")
    return repo
def head(repo): return git(repo, "rev-parse", "HEAD").stdout.strip()
def committed(repo): return set(git(repo, "show", "--name-only", "--format=", "HEAD").stdout.split())

# 1. off the runtime branch: STOP, exit 2, nothing changes
repo = make(branch="main"); h = head(repo)
rc, out = run(repo)
check("on main it refuses with a STOP line and exit 2", rc == 2 and out.startswith("STOP:") and "runtime" in out and "Traceback" not in out, out)
check("on main nothing was staged or committed", head(repo) == h and not git(repo, "diff", "--cached", "--name-only").stdout.strip())
repo = make(branch="feature"); h = head(repo)
rc, out = run(repo, "--owner-asked")
check("on another code branch it refuses too, even with --owner-asked", rc == 2 and "STOP:" in out and head(repo) == h, out)
check("it never switched branch", git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == "feature")

# 2. the demo profile: refused without --owner-asked
repo = make(prof="dummy"); h = head(repo)
rc, out = run(repo)
check("demo profile without --owner-asked: STOP, exit 2, nothing committed", rc == 2 and "STOP:" in out and "--owner-asked" in out and head(repo) == h
      and not git(repo, "diff", "--cached", "--name-only").stdout.strip(), out)
rc, out = run(repo, "--owner-asked")
check("demo profile with --owner-asked commits the run output", rc == 0 and head(repo) != h and "signals/risk/2026-01-01.jsonl" in committed(repo), out)

# 3. on runtime: only the run-output paths; a pre-staged scripts/ change stays staged
repo = make(); h = head(repo)
(repo / "scripts/common.py").write_text((repo / "scripts/common.py").read_text(encoding="utf-8") + "\n# local edit\n", encoding="utf-8")
git(repo, "add", "scripts/common.py")
(repo / "README.extra").write_text("x", encoding="utf-8"); git(repo, "add", "README.extra")
rc, out = run(repo, "-m", "run output test")
files = committed(repo)
check("on runtime it commits and says it did not push", rc == 0 and head(repo) != h and "Not pushed" in out, out)
check("the commit holds the run output (git-ignored folders added with -f)",
      {"signals/risk/2026-01-01.jsonl", "actions/queue.json", "drafts/2026-01-01/a.md", "data/accounts/A-1.json", "data/metrics/A-1.json", "state/run_tracker.json"} <= files, files)
check("the commit holds nothing outside the run-output paths", all(f.split("/")[0] in ("data", "signals", "actions", "drafts", "decks", "state") for f in files), files)
check("the pre-staged scripts/ change is not committed and is still staged",
      "scripts/common.py" not in files and "README.extra" not in files and {"scripts/common.py", "README.extra"} <= set(git(repo, "diff", "--cached", "--name-only").stdout.split()), files)
check("state/writes.jsonl is never committed", "state/writes.jsonl" not in files and not git(repo, "ls-files", "state/writes.jsonl").stdout.strip(), files)
check("data/history is not committed while the CSM has not chosen the runtime branch for it", not any(f.startswith("data/history/") for f in files), files)
check("the message is the one given", git(repo, "log", "-1", "--format=%s").stdout.strip() == "run output test")
check("still on runtime, no remote touched", git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == "runtime" and not git(repo, "remote").stdout.strip())
check("main was not moved", git(repo, "rev-parse", "main").stdout.strip() == h)
h2 = head(repo); rc, out = run(repo)
check("a second run with nothing new commits nothing and exits 0", rc == 0 and head(repo) == h2 and "Nothing to commit" in out, out)

# 4. writes.jsonl already staged by hand: still not committed
repo = make(); git(repo, "add", "-f", "state/writes.jsonl")
rc, out = run(repo)
check("a hand-staged state/writes.jsonl is still left out of the commit", rc == 0 and "state/writes.jsonl" not in committed(repo), out)

# 5. history kept on the runtime branch: data/history is committed
repo = make()
(repo / "config/history.json").write_text(json.dumps({"enabled": True, "store": {"mode": "runtime_branch", "path": "data/history"}}), encoding="utf-8")
rc, out = run(repo)
check("data/history is committed when the CSM chose the runtime branch for it", rc == 0 and "data/history/manifest.json" in committed(repo), out)
repo = make()
(repo / "config/history.json").write_text(json.dumps({"enabled": True, "store": {"mode": "folder", "path": str(Path(tempfile.mkdtemp()))}}), encoding="utf-8")
rc, out = run(repo)
check("history in the CSM's own folder: data/history is never added", rc == 0 and not any(f.startswith("data/history/") for f in committed(repo)), out)

# 6. kill switch, unknown option
repo = make(); (repo / "state/KILL_SWITCH").write_text("", encoding="utf-8"); h = head(repo)
rc, out = run(repo)
check("the kill switch stops it before anything is staged", rc != 0 and "kill switch" in out and head(repo) == h and not git(repo, "diff", "--cached", "--name-only").stdout.strip(), out)
rc, out = run(make(), "--push")
check("an unknown option is a STOP, not a push", rc == 2 and "STOP:" in out and "unknown option" in out, out)

# 7. the wiring: settings, step 9, the script has no push or branch switch
src = (ROOT / "scripts/commit_run.py").read_text(encoding="utf-8")
check("the script never pushes, switches or checks out a branch", not any(w in src for w in ('"push"', '"checkout"', '"switch", ', '"reset"', '"merge"')))
allow = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["allow"]
check("settings.json no longer allows git add / git commit without asking", "Bash(git add*)" not in allow and "Bash(git commit*)" not in allow, allow)
check("settings.json keeps git status / git diff", "Bash(git status*)" in allow and "Bash(git diff*)" in allow, allow)
ds = (ROOT / ".claude/commands/daily-scan.md").read_text(encoding="utf-8")
step9 = next((l for l in ds.splitlines() if l.startswith("9. [tracker: commit]")), "")
check("daily-scan step 9 uses scripts/commit_run.py, not git add / git commit", "python3 scripts/commit_run.py" in step9 and "git add -f" not in step9, step9)
check("the command reference names the script", "scripts/commit_run.py" in (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8"))

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

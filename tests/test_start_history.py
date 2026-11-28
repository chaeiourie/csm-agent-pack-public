#!/usr/bin/env python3
"""/start and the history choice: the disclosure while nothing is chosen, one line once it is; the trend steps; the command files.
Runs start.py in a throwaway copy of the repository (the repository itself is not written).
Run: python3 tests/test_start_history.py
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.startswith("CSM_HISTORY")}
base = Path(tempfile.mkdtemp()); tmp = base / "repo"
for d in ("scripts", "config", "schemas"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
if (ROOT / "data/inbox/salesforce").is_dir(): shutil.copytree(ROOT / "data/inbox", tmp / "data/inbox")
repo_before = {p: (ROOT / p).read_bytes() for p in ("config/history.json", "config/company.json")}
had_store = (ROOT / "data/history").exists()

def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env=CLEAN_ENV)
    return r.returncode, r.stdout + r.stderr
def start(): return run("scripts/start.py")

rc, disc_src = run("-c", "import sys; sys.path.insert(0, 'scripts'); import history_store as h; sys.stdout.write(h.DISCLOSURE)")
disclosure = disc_src.strip()
check("the copy's history config starts unset and off", json.loads((tmp / "config/history.json").read_text(encoding="utf-8"))["store"]["mode"] == "unset"
      and json.loads((tmp / "config/history.json").read_text(encoding="utf-8"))["enabled"] is False)
check("the disclosure can be read from the copy", rc == 0 and "YOUR OWN FOLDER" in disclosure, disc_src[:200])

# 0. the demo: no history choice at all, one plain line (history.py refuses a folder there)
rc, out = start()
check("demo: start runs to the end and prints one plain history line, not the disclosure", rc == 0 and "STOP" not in out and disclosure not in out
      and "History: none kept for the demo, and nothing to choose" in out, out[:600])
cfgp = tmp / "config/company.json"; c = json.loads(cfgp.read_text(encoding="utf-8")); c["profile"] = "own"; cfgp.write_text(json.dumps(c, indent=1), encoding="utf-8")   # from here on, a copy set up for a company

# 1. nothing chosen: the disclosure, in full, near the top
rc, out = start()
check("start runs to the end while history is unset", rc == 0 and "STOP" not in out, out[-400:])
check("it prints the disclosure in full", disclosure in out)
check("the disclosure gives both options and says the folder is recommended",
      "recommended" in out and "choose folder" in out and "choose runtime_branch" in out)
check("it prints the line that says nothing is kept until a choice", "No history is kept until you choose. Everything below works without it." in out)
check("the disclosure comes near the beginning of the output", out.find(disclosure) < out.find("Not assessed with this data"), "")
check("no 'History: on' or 'History: off' line while unset", "History: on" not in out and "History: off" not in out)

# 2. the trend steps: run when the script is there, a one-line note when it is not
for script, label in (("compute_trends.py", "trends"), ("trend_triggers.py", "trend candidates"), ("account_history.py", "account memory")):
    present = (tmp / "scripts" / script).is_file()
    if present: check(f"it runs {script} and reports it", f"  [x] {label}" in out, out[-300:])
    else: check(f"it skips missing {script} with a one-line note", f"  [-] {label}: scripts/{script} is not in this copy yet; skipped" in out)

# 3. a choice made: one line, not the disclosure
rc, msg = run("scripts/history.py", "choose", "runtime_branch")
check("history.py choose runtime_branch works in the copy", rc == 0, msg[-300:])
rc, out = start()
check("start runs to the end after the choice", rc == 0 and "STOP" not in out, out[-400:])
check("it prints the one-line 'History: on' form for runtime_branch", "History: on, kept in runtime_branch (" in out and "data/history)" in out)
check("it no longer prints the disclosure or the unset line", disclosure not in out and "No history is kept until you choose" not in out)

# 4. the choice recorded as off
cfg = json.loads((tmp / "config/history.json").read_text(encoding="utf-8")); cfg["enabled"] = False
(tmp / "config/history.json").write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
rc, out = start()
check("a chosen mode that is switched off prints 'History: off'", rc == 0 and "History: off" in out and "History: on" not in out, out[-200:])

# 5. the command files point at the commands
cmd = ROOT / ".claude/commands"
for name in ("start", "connect"):
    text = (cmd / f"{name}.md").read_text(encoding="utf-8")
    check(f"/{name} runs scripts/history.py status as its first step", "Where the history is kept" in text and "python3 scripts/history.py status" in text)
check("/daily-scan names compute_trends.py and history_pack.py",
      "scripts/compute_trends.py" in (cmd / "daily-scan.md").read_text(encoding="utf-8") and "scripts/history_pack.py" in (cmd / "daily-scan.md").read_text(encoding="utf-8"))
check("/connect names the Tableau stacks and join_report.py",
      "config/stacks/tableau.json" in (cmd / "connect.md").read_text(encoding="utf-8") and "scripts/join_report.py" in (cmd / "connect.md").read_text(encoding="utf-8"))

st_md, cn_md, su_md = ((cmd / f).read_text(encoding="utf-8") for f in ("start.md", "connect.md", "setup.md"))
check("/start and /connect step 1: a DEMO line means no history question in the demo", all('starting "DEMO:"' in x and "say nothing about history" in x for x in (st_md, cn_md)))
check("/start: a stop that names the history store is fixed with choose folder --start-empty, not /connect",
      "A stop that names the history store is fixed with python3 scripts/history.py choose folder <a new full path> --start-empty, not /connect." in st_md)
check("/setup and /start end by offering the read-only selfcheck", "python3 scripts/selfcheck.py" in st_md and "python3 scripts/selfcheck.py" in su_md)
check("/connect says name-keyed tickets are matched by name and then scanned like any other", "matched to the account by its name, then read like any other ticket" in cn_md)

# 6. the repository itself was not written
check("the repository's history config and company pack are unchanged", all((ROOT / p).read_bytes() == b for p, b in repo_before.items()))
check("the repository has no history store written by this test", (ROOT / "data/history").exists() == had_store)

shutil.rmtree(base, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)

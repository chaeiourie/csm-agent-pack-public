#!/usr/bin/env python3
"""What a run cost, in a throwaway copy of the repository.
Run: python3 tests/test_run_cost.py   (needs today's signals, queue and risk state; the repo itself is not written)
Totals add up; tokens and minutes only, no money anywhere; the digest's "What this run used" section appears only when
calls were recorded.
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
for d in ("risk", "health"):
    if (ROOT / "state" / d).is_dir(): shutil.copytree(ROOT / "state" / d, tmp / "state" / d)
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr

check("no price file: money is not part of the repository any more", not (ROOT / "config/model_prices.json").exists())
rc, out = run("scripts/run_cost.py", "summary"); check("nothing recorded: summary says so", rc == 0 and "nothing recorded" in out, out)
rc, out = run("scripts/rank_actions.py"); check("ranking runs in the copy", rc == 0, out[-300:])
rc, out = run("scripts/scribe.py", "--dry"); check("no calls recorded: the digest has no usage section", rc == 0 and "What this run used" not in out, out[-300:])

for a, m, t, s, k in (("risk-sentinel", "model-a", 118000, 180, 36), ("expansion-scout", "model-a", 98000, 175, None), ("signal-triage", "model-b", 21000, 50, None), ("risk-sentinel", "model-a", 2000, 5, None)):
    rc, out = run("scripts/run_cost.py", "record", "--agent", a, "--model", m, "--tokens", str(t), "--seconds", str(s), *(["--accounts", str(k)] if k else []))
    check(f"record {a} {t}", rc == 0, out)
rc, out = run("scripts/run_cost.py", "record", "--agent", "x", "--model", "m", "--tokens", "lots", "--seconds", "1"); check("a non-number is refused", rc != 0 and "STOP" in out)
check("one line per agent call in state/run_costs.jsonl", len((tmp / "state/run_costs.jsonl").read_text(encoding="utf-8").splitlines()) == 4)

sys.path.insert(0, str(tmp / "scripts")); import run_cost
s = run_cost.summary(day); by = {a["agent"]: a for a in s["agents"]}
check("per-agent totals add up", by["risk-sentinel"]["tokens"] == 120000 and by["risk-sentinel"]["calls"] == 2 and by["risk-sentinel"]["minutes"] == 3.1, str(by["risk-sentinel"]))
check("the run total adds up", s["total"]["tokens"] == 239000 and s["total"]["calls"] == 4 and s["total"]["minutes"] == 6.8, str(s["total"]))
check("the agent totals add up to the run total", sum(a["tokens"] for a in s["agents"]) == s["total"]["tokens"])
rc, out = run("scripts/run_cost.py", "summary")
check("tokens and minutes only, and no money figure", "239,000 tokens" in out and "6.8 min" in out and not re.search(r"USD|\$|money|estimated", out, re.I), out)
rc, out = run("scripts/scribe.py", "--dry")
check("calls recorded: the digest has the usage section, with tokens and minutes", "*What this run used*" in out and "239,000 tokens" in out and "money" not in out.lower(), out[-600:])
check("another day's calls are not counted", run_cost.summary("2000-01-01") is None)
shutil.rmtree(tmp.parent)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

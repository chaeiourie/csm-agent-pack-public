#!/usr/bin/env python3
"""/start: a first day from nothing but exports, in a throwaway copy of the repository (the repo itself is not written).
Run: python3 tests/test_start.py
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

base = Path(tempfile.mkdtemp()); tmp = base / "repo"
for d in ("scripts", "config", "schemas"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
if (ROOT / "data/inbox/salesforce").is_dir(): shutil.copytree(ROOT / "data/inbox", tmp / "data/inbox")
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
def run(*args):
    r = subprocess.run([sys.executable, "scripts/start.py", *args], cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
def tracked(): return {str(p.relative_to(tmp)): p.read_bytes() for d in ("scripts", "config", "schemas") for p in (tmp / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts}

check("the copy starts with no run output", not any((tmp / d).exists() for d in ("signals", "state", "data/accounts", "data/metrics")))
before = tracked(); rc, out = run()
check("start on the fictional exports runs to the end", rc == 0, out[-400:])
for kind in ("adoption", "risk", "expansion"):
    p = tmp / f"signals/{kind}/{day}.candidates.jsonl"
    check(f"it ends with {kind} candidates", p.is_file() and p.read_text(encoding="utf-8").strip() != "" and f"{kind} candidates:" in out)
check("it ends with a capabilities file", (tmp / "state/capabilities.json").is_file() and (tmp / "state/capabilities.md").is_file())
_caps = json.loads((tmp / "state/capabilities.json").read_text(encoding="utf-8"))
_sec = out.split("Not assessed with this data", 1)[-1].split("Next, in this order", 1)[0]
_n = sum(1 for u in _caps["use_cases"] if u["status"] == "inactive" and not u.get("not_built"))
_said = sum(int(x) for x in __import__("re").findall(r": (\d+) not assessed", _sec))
check("it says what could not be assessed, grouped in plain words from the capabilities file (counts add up; the full list is behind selfcheck)",
      "Not assessed with this data" in out and "selfcheck.py" in _sec and _said == _n, (_said, _n, _sec[:600]))
check("the summary prints no trigger codes, no internal field names and no 'trigger not built yet' lines (C4-08)",
      not __import__("re").search(r"\b[ARE]-\d\d\b|telemetry\.|gs_cta\.|trigger not built yet", _sec), _sec[:600])
for n, words in enumerate([("adoption-monitor",), ("risk-sentinel", "compute_risk.py score"), ("expansion-scout",), ("rank_actions.py",), ("health_status.py",), ("five accounts", "/feedback")], 1):
    check(f"it prints next step {n}: {words[0]}", any(l.strip().startswith(f"{n}.") and all(w in l for w in words) for l in out.splitlines()), out[-600:])
check("it changes no code or config on the fictional data", tracked() == before)

shutil.rmtree(tmp / "data/inbox"); rc, out = run()
check("with no exports at all it builds the fictional ones first", rc == 0 and "freshly built" in out and (tmp / "data/inbox/salesforce").is_dir(), out[-300:])

rc, out = run("no/such/folder"); check("an unknown folder stops with the reason", rc != 0 and "STOP" in out and "not a folder" in out, out)
(tmp / "emptybox").mkdir(); rc, out = run("emptybox"); check("an empty folder stops with the reason", rc != 0 and "is empty" in out, out)

# another tool's exports with no stack named: the configured stack does not fit, so one is worked out (guesses left for a person)
r = subprocess.run([sys.executable, "scripts/make_stack_export.py", "hubspot", str(base / "my_exports")], cwd=tmp, capture_output=True, text=True)
(base / "my_exports/_stack").unlink(missing_ok=True); before = tracked()
rc, out = run(str(base / "my_exports"))
new = sorted(set(tracked()) - set(before))
check("a folder from another tool: the stack is worked out into its own new file and nothing else changes", rc == 0 and new == ["config/stacks/my-exports.json"] and all(before[k] == tracked()[k] for k in before), out[-400:] + str(new))
check("... and the run still reaches the analysts' candidates", "expansion candidates:" in out and "Next, in this order" in out)
rc, out = run(str(base / "my_exports")); check("a second start on that folder uses the stack it named, and overwrites nothing", rc == 0 and "fits these files" in out, out[-300:])
(base / "my_exports/_stack").unlink(); rc, out = run(str(base / "my_exports"))
check("an existing stack file is never overwritten: it stops and says so", rc != 0 and "exists" in out and "STOP" in out, out[-300:])

(tmp / "state/KILL_SWITCH").write_text("stop", encoding="utf-8"); rc, out = run(); check("the kill switch stops it", rc != 0 and "KILL_SWITCH" in out)
shutil.rmtree(base, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)

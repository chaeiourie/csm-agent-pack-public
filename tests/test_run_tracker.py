#!/usr/bin/env python3
"""The run tracker (scripts/run_tracker.py): a daily or weekly run cannot take a step out of order, and says what comes next.
The two slips from the 28 Nov rehearsal are the cases: the scribe ran before the gatekeeper finished, and signal-triage was skipped.
Run in a throwaway copy; the repository's own state is not touched.
Run: python3 tests/test_run_tracker.py
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
DAY = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
def run(*a):
    r = subprocess.run([sys.executable, "scripts/run_tracker.py", *a], cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
def set_cfg(**kv):
    p = tmp / "config/company.json"; c = json.loads(p.read_text(encoding="utf-8"))
    for k, v in kv.items():
        a, b = k.split("__"); c.setdefault(a, {})[b] = v
    p.write_text(json.dumps(c), encoding="utf-8")
def settle_through(step, mode="daily"):
    """Record every step before `step` as done or skipped, the way a run would."""
    sys.path.insert(0, str(tmp / "scripts")); import run_tracker as rt
    for s in rt._ids(mode):
        if s == step: break
        rc, _ = run("done", s)
        if rc: rc, _ = run("skip", s, "--reason", "test")
        assert rc == 0, s

check("no run open: begin says to start one", run("begin", "data")[0] != 0 and "start" in run("begin", "data")[1])
(tmp / "state").mkdir(exist_ok=True); (tmp / "state/KILL_SWITCH").write_text("x", encoding="utf-8")
rc, out = run("start", "daily"); check("the kill switch stops the run before it starts", rc != 0 and "KILL_SWITCH" in out, out)
(tmp / "state/KILL_SWITCH").unlink()
rc, out = run("start", "daily"); check("start opens a daily run and names the first step", rc == 0 and "'data'" in out, out)
rc, out = run("start", "monthly"); check("an unknown mode is refused", rc != 0)

rc, out = run("begin", "scribe")
check("the scribe cannot begin first: refused, and it names the step that is next", rc != 0 and "'data'" in out and "Next step" in out, out)
rc, out = run("done", "adoption"); check("a later step cannot be recorded done either", rc != 0 and "STOP" in out and "'data'" in out, out)
check("a refusal changes nothing", json.loads((tmp / f"state/run_tracker/{DAY}.daily.json").read_text(encoding="utf-8"))["steps"] == {})
rc, out = run("done", "data"); check("done in order is recorded and names what is next", rc == 0 and "'watch'" in out, out)
rc, out = run("done", "data"); check("done twice is harmless", rc == 0 and "already" in out, out)
rc, out = run("begin", "nonsense"); check("an unknown step is refused with the list", rc != 0 and "Steps:" in out, out)

# conditional skips: only when the code can see why
set_cfg(watch__enabled=True)
rc, out = run("skip", "watch", "--reason", "no time"); check("the change-watcher cannot be skipped while watch.enabled is true", rc != 0 and "watch.enabled" in out, out)
set_cfg(watch__enabled=False)
rc, out = run("skip", "watch", "--reason", "off"); check("it can be skipped when the setting is off", rc == 0, out)
rc, out = run("skip", "presettle", "--reason", "x"); check("a step that is always required cannot be skipped", rc != 0 and "never" in out, out)
rc, out = run("done", "presettle"); check("presettle done", rc == 0, out)

# the signal-triage slip
(tmp / "signals/risk").mkdir(parents=True); (tmp / "signals/adoption").mkdir(parents=True)
rows = [{"id": "r1", "tier": "small"}, {"id": "r2", "tier": "small", "decision": {"verdict": "confirm"}}, {"id": "r3", "tier": "standard"}]
(tmp / f"signals/risk/{DAY}.candidates.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
rc, out = run("skip", "triage", "--reason", "nothing small"); check("signal-triage cannot be skipped while a candidate is still tiered small", rc != 0 and "1 candidate" in out, out)
rc, out = run("done", "triage"); check("it cannot be recorded done while one is left", rc != 0 and "signal-triage" in out, out)
rows[0]["decision"] = {"verdict": "confirm"}
(tmp / f"signals/risk/{DAY}.candidates.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
rc, out = run("done", "triage"); check("once every small one has a decision it is done", rc == 0, out)

# the scribe slip
settle_through("draft")
rc, out = run("skip", "draft"); check("a free skip needs a reason", rc != 0 and "reason" in out, out)
rc, out = run("done", "draft"); check("draft done", rc == 0, out)
rc, out = run("done", "verify"); check("verify done", rc == 0, out)
(tmp / f"drafts/{DAY}").mkdir(parents=True); (tmp / f"drafts/{DAY}/a.send_request.json").write_text("{}", encoding="utf-8")
rc, out = run("skip", "gatekeeper", "--reason", "none"); check("the gatekeeper cannot be skipped when a send request exists", rc != 0 and "send request" in out, out)
rc, out = run("begin", "scribe")
check("the scribe cannot begin while the gatekeeper has not finished", rc != 0 and "'gatekeeper'" in out and "Next step" in out, out)
sys.path.insert(0, str(tmp / "scripts")); import run_tracker as rt
g = rt.gate("scribe", DAY); check("gate() names the open step for a script that acts outward", g and "gatekeeper" in g and "nothing was written" in g, g)
rc, out = subprocess.run([sys.executable, "scripts/scribe.py"], cwd=tmp, capture_output=True, text=True).returncode, ""
r = subprocess.run([sys.executable, "scripts/scribe.py"], cwd=tmp, capture_output=True, text=True)
check("scribe.py itself stops, and writes nothing, while the gatekeeper step is open", r.returncode != 0 and "run tracker" in (r.stdout + r.stderr) and not (tmp / "outbox").exists(), (r.stdout + r.stderr)[-400:])
rc, out = run("done", "gatekeeper"); check("done on the gatekeeper is fine once it is next", rc == 0, out)
check("gate() still stops the scribe until the costs are recorded", "validate" in (rt.gate("scribe", DAY) or ""))
rc, out = run("done", "validate"); check("gate() then names the costs step", "'costs'" in (rt.gate("scribe", DAY) or ""))
rc, out = run("done", "costs")
check("gate() lets the scribe through when every step before it is settled", rt.gate("scribe", DAY) is None)
rc, out = run("begin", "scribe"); check("begin scribe now passes", rc == 0, out)
rc, out = run("status"); check("status lists the steps and marks the next one", "<- next" in out and "[done" in out and "[skipped" in out, out)
rc, out = run("start", "daily"); check("start again resumes and says where the run stopped", rc == 0 and "resuming" in out and "'scribe'" in out, out)

# with no tracker for the day the gate is silent (a script run on its own)
check("no tracker for another day: gate() is silent", rt.gate("scribe", "2000-01-01") is None)
# weekly mode
rc, out = run("start", "weekly", "--day", "2031-01-01"); check("a weekly run opens", rc == 0 and "'brief'" in out, out)
rc, out = run("begin", "scribe", "--day", "2031-01-01", "--mode", "weekly"); check("weekly: the scribe cannot begin first either", rc != 0 and "'brief'" in out, out)

# the command files name every step, so the order cannot drift from the files the orchestrator follows
for mode, f in (("daily", "daily-scan"), ("weekly", "weekly-plan")):
    t = (ROOT / f".claude/commands/{f}.md").read_text(encoding="utf-8")
    missing = [s for s in rt._ids(mode) if f"[tracker: {s}]" not in t]
    check(f"/{f} tells the orchestrator to record every {mode} step", not missing, missing)
    check(f"/{f} opens the tracker and says how to record a step", f"run_tracker.py start {mode}" in t and "run_tracker.py begin" in t and "run_tracker.py done" in t and "run_tracker.py skip" in t)
claude = (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8")
check("CLAUDE.md lists run_tracker.py", "scripts/run_tracker.py" in claude)
shutil.rmtree(tmp.parent)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

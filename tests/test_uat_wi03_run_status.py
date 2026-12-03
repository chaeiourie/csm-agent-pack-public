#!/usr/bin/env python3
"""WI-03: say what ran, what failed and how old it is. Each step leaves a status file (scripts/run_status.py); /today, the board,
the weekly page and deliver.py lead with any failure, staleness or stop; a missing analyst batch never drops a risk; an interrupted
ingest never leaves mixed account files; an export that lost sources is refused; the daily scan has one plain status line per step.
Each case runs in its own throwaway copy (the repository itself is not written).
Run: python3 tests/test_uat_wi03_run_status.py
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:700]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

MERIDIAN = "001TR00030000DUMMY"

def make():
    tmp = Path(tempfile.mkdtemp()) / "repo"
    for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs", ".claude/commands"):
        shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp / "state").mkdir()
    for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
    for d in ("risk", "health"):
        if (ROOT / "state" / d).is_dir(): shutil.copytree(ROOT / "state" / d, tmp / "state" / d)
    return tmp

def runner(tmp, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}; e.update(CSM_IGNORE_PERSONAL="1", **env)
    def run(*args):
        r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env=e)
        return r.returncode, r.stdout + r.stderr
    return run

def section1(out):
    m = re.search(r"## 1\. [^\n]*\n(.*?)\n## 2\.", out, re.S)
    return m.group(1) if m else ""

def finish_tracker(tmp, day):
    """Today's daily run with every step recorded, with old timestamps: a finished week."""
    sys.path.insert(0, str(tmp / "scripts")); import run_tracker as rt
    steps = {s: {"status": "done", "at": "2026-01-01T00:00:00+00:00"} for s in rt._ids("daily")}
    p = tmp / f"state/run_tracker/{day}.daily.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"mode": "daily", "day": day, "started_at": "2026-01-01T00:00:00+00:00", "steps": steps}), encoding="utf-8")

def acct_hashes(tmp):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((tmp / "data/accounts").glob("*.json"))}

def ready_baseline(tmp, run, day):
    run("scripts/rank_actions.py"); run("scripts/health_status.py"); run("scripts/build_board.py"); finish_tracker(tmp, day)
    rc, out = run("scripts/deliver.py", "--no-write")
    return rc == 0 and out.startswith(f"Your week is ready (run date {day})"), out

DAY = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))["today_override"]

# ---------------------------------------------------------------- 0. a clean finished run still says the week is ready
t0 = make(); r0 = runner(t0)
ok, out = ready_baseline(t0, r0, DAY)
check("baseline: a finished tracked run with nothing failed says 'Your week is ready'", ok, out[:300])
rc, out = r0("scripts/today.py", "--no-write")
check("baseline: /today's first section has no failure line", "FAILED" not in section1(out) and "incomplete" not in section1(out) and "stopped before" not in section1(out), section1(out))

# ---------------------------------------------------------------- 1. a failed ingest
t1 = make(); r1 = runner(t1); ready_baseline(t1, r1, DAY)
bad = t1 / "bad_inbox"; shutil.copytree(t1 / "data/inbox", bad)
acc = bad / "salesforce/accounts.csv"; acc.write_text(acc.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
before = acct_hashes(t1)
rc, out = r1("scripts/ingest.py", "bad_inbox")
st = json.loads((t1 / "state/run_status/ingest.json").read_text(encoding="utf-8"))
check("failed ingest: it exits non-zero and records the failure (exit code, message)", rc != 0 and st["status"] == "failed" and st["exit_code"] != 0 and "no rows" in st["message"], (rc, st))
check("failed ingest: the account files are unchanged", acct_hashes(t1) == before)
rc, out = r1("scripts/today.py", "--no-write"); s1 = section1(out)
check("failed ingest: /today names it at the top", s1.lstrip().startswith("- The last ingest FAILED") and "no rows" in s1, s1)
rc, out = r1("scripts/deliver.py", "--no-write")
check("failed ingest: deliver.py does not say the week is ready", "Your week is ready" not in out and out.startswith("Not ready yet") and "ingest FAILED" in out, out[:400])
r1("scripts/build_board.py"); board = (t1 / "site/board.html").read_text(encoding="utf-8")
check("failed ingest: the board leads with one run-status line naming it", "data-run-status" in board and board.index("data-run-status") < board.index("<header") and "The last ingest FAILED" in board)

# ---------------------------------------------------------------- 2. a sub-folder ingest that would wipe sources is refused
rc, out = r1("scripts/ingest.py")      # a good ingest of the whole inbox first: the previous run read every source
check("lost sources: a full ingest records what it read", rc == 0 and "telemetry" in json.loads((t1 / "state/run_status/ingest.json").read_text(encoding="utf-8"))["sources"], out[-300:])
before = acct_hashes(t1); caps = (t1 / "state/capabilities.json").read_bytes()
rc, out = r1("scripts/ingest.py", "data/inbox/salesforce")
check("lost sources: ingest of data/inbox/salesforce stops, names what would be lost and the override", rc != 0 and out.startswith("STOP:") and "telemetry" in out and "case" in out and "--allow-fewer-sources" in out, out[-500:])
check("lost sources: nothing was changed (account files, capabilities)", acct_hashes(t1) == before and (t1 / "state/capabilities.json").read_bytes() == caps)
rc, out = r1("scripts/ingest.py", "data/inbox/salesforce", "--allow-fewer-sources")
check("lost sources: with --allow-fewer-sources it runs", rc == 0 and "ingested 36 accounts" in out, out[-300:])

# ---------------------------------------------------------------- 3. an interrupted ingest leaves the old folder whole
t3 = make(); r3 = runner(t3); ready_baseline(t3, r3, DAY)
r3("scripts/ingest.py"); r3("scripts/compute_metrics.py")
before = acct_hashes(t3)
kill = ("import os, sys, pathlib; sys.path.insert(0, 'scripts'); sys.argv = ['ingest.py']\n"
        "import ingest\norig = pathlib.Path.write_text; n = [0]\n"
        "def wt(self, *a, **k):\n"
        "    if '.accounts.new-' in str(self):\n"
        "        n[0] += 1\n"
        "        if n[0] > 5: os._exit(9)\n"      # the process dies like a kill -9, part way through the account files
        "    return orig(self, *a, **k)\n"
        "pathlib.Path.write_text = wt\ningest._record_status()\n")
r = subprocess.run([sys.executable, "-c", kill], cwd=t3, capture_output=True, text=True, env={**os.environ, "CSM_IGNORE_PERSONAL": "1"})
check("interrupted ingest: the process died part way", r.returncode == 9, r.stdout[-200:] + r.stderr[-300:])
check("interrupted ingest: data/accounts holds the previous complete set, not a mix", acct_hashes(t3) == before and len(before) == 36)
rc, out = r3("scripts/today.py", "--no-write"); s1 = section1(out)
check("interrupted ingest: /today names it at the top", "did not finish" in s1 and "ingest" in s1, s1)
rc, out = r3("scripts/deliver.py", "--no-write")
check("interrupted ingest: deliver.py does not say the week is ready", "Your week is ready" not in out and "did not finish" in out, out[:400])
rc, out = r3("scripts/compute_metrics.py")
check("interrupted ingest: the next step still runs on whole files", rc == 0, out[-300:])
rc, out = r3("scripts/ingest.py")
check("interrupted ingest: a rerun finishes and leaves no temp folder", rc == 0 and not list((t3 / "data").glob(".accounts.*"))
      and json.loads((t3 / "state/run_status/ingest.json").read_text(encoding="utf-8"))["status"] == "finished", out[-300:])

# ---------------------------------------------------------------- 4. a missing analyst batch (round 9: Meridian's competitor risk vanished, Green)
t4 = make(); r4 = runner(t4); ready_baseline(t4, r4, DAY)
(t4 / f"signals/risk/{DAY}.jsonl").replace(t4 / "reviewed-aside.jsonl")      # the analyst's batch was never written
r4("scripts/compute_risk.py", "candidates", "--force"); r4("scripts/presettle.py", "risk")
rc, out = r4("scripts/presettle.py", "merge", "risk")
ms = json.loads((t4 / "state/run_status/merge_risk.json").read_text(encoding="utf-8"))
check("missing batch: merge exits non-zero with a plain STOP and marks the day incomplete", rc == 1 and "STOP: risk review incomplete:" in out and ms["complete"] is False and len(ms["undecided"]) > 0, out[-400:])
n = len(ms["undecided"])
rc, out = r4("scripts/compute_risk.py", "score")
risk = json.loads((t4 / f"state/risk/{DAY}.json").read_text(encoding="utf-8"))
check("missing batch: score warns and carries the undecided rows instead of dropping them", rc == 0 and f"risk review incomplete: {n} rows" in out and risk.get("incomplete", {}).get("undecided") == n, out[-400:])
check("missing batch: Meridian keeps its competitor risk (R-01) and is not green", risk["accounts"][MERIDIAN]["band"] != "green" and any("R-01" in p["triggers"] for p in risk["accounts"][MERIDIAN]["contributions"]),
      risk["accounts"][MERIDIAN])
day_rows = [json.loads(l) for l in (t4 / f"signals/risk/{DAY}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
check("missing batch: carried rows are scored, never written into the reviewed day file", not any(x.get("carried_undecided") for x in day_rows))
r4("scripts/health_status.py")
h = json.loads((t4 / f"state/health/{DAY}.json").read_text(encoding="utf-8"))["accounts"][MERIDIAN]
check("missing batch: Meridian does not show Green", h.get("status") != "green", h)
rc, out = r4("scripts/today.py", "--no-write"); s1 = section1(out)
check("missing batch: /today leads with 'risk review incomplete: N rows'", s1.lstrip().startswith(f"- risk review incomplete: {n} rows"), s1)
rc, out = r4("scripts/deliver.py", "--no-write")
check("missing batch: deliver.py does not say the week is ready", "Your week is ready" not in out and "risk review incomplete" in out, out[:400])
have = {json.loads(l)["signal_id"] for l in (t4 / f"signals/risk/{DAY}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
(t4 / f"signals/risk/{DAY}.partA.jsonl").write_text("".join(l + "\n" for l in (t4 / "reviewed-aside.jsonl").read_text(encoding="utf-8").splitlines()
    if l.strip() and json.loads(l)["signal_id"] not in have and json.loads(l)["trigger_id"] != "R-BAND"), encoding="utf-8")      # the missing batch arrives: merge again
rc, out = r4("scripts/presettle.py", "merge", "risk")
check("missing batch: once the batch is written, merge completes and clears the mark", rc == 0 and json.loads((t4 / "state/run_status/merge_risk.json").read_text(encoding="utf-8"))["complete"] is True, out[-300:])

# ---------------------------------------------------------------- 5. a stopped scribe
t5 = make(); r5 = runner(t5); ready_baseline(t5, r5, DAY)
rc, out = r5("scripts/scribe.py")      # no cost record for the day: the scribe stops
st = json.loads((t5 / "state/run_status/scribe.json").read_text(encoding="utf-8"))
check("stopped scribe: it stops and the status says stopped and why", rc != 0 and st["status"] == "stopped" and "run_costs" in st["why"], (rc, st))
rc, out = r5("scripts/today.py", "--no-write"); s1 = section1(out)
check("stopped scribe: /today names it at the top", "The scribe stopped" in s1 and "run_costs" in s1, s1)
rc, out = r5("scripts/deliver.py", "--no-write")
check("stopped scribe: deliver.py does not say the week is ready", "Your week is ready" not in out and "scribe stopped" in out, out[:400])
rc, out = r5("scripts/scribe.py", "--dry")
check("stopped scribe: a dry run records nothing new", json.loads((t5 / "state/run_status/scribe.json").read_text(encoding="utf-8")) == st)

# ---------------------------------------------------------------- 6. a stale brief
t6 = make(); r6 = runner(t6); ready_baseline(t6, r6, DAY)
bp = t6 / "data/inbox/brief/week.json"; w = json.loads(bp.read_text(encoding="utf-8")); w["built_at"] = "2026-09-28T07:00:00+08:00"; w["week"] = "2026-09-28"
bp.write_text(json.dumps(w), encoding="utf-8")
rc, out = r6("scripts/fetch_brief.py")
st = json.loads((t6 / "state/run_status/fetch_brief.json").read_text(encoding="utf-8"))
check("stale brief: fetch_brief records the week and its age, worked out by the script", st["week"] == "2026-09-28" and isinstance(st["age_days"], int) and st["age_days"] > st["max_age_days"], st)
rc, out = r6("scripts/today.py", "--no-write"); s1 = section1(out)
check("stale brief: /today names it at the top with its week", "brief" in s1 and "2026-09-28" in s1 and "stale" in s1, s1)
rc, out = r6("scripts/deliver.py", "--no-write")
check("stale brief: deliver.py does not say the week is ready", "Your week is ready" not in out and "stale" in out, out[:400])

# ---------------------------------------------------------------- 7. runs: in progress, stopped, the last unfinished run whatever its date, a missed day
t7 = make(); r7 = runner(t7)
rc, out = r7("scripts/run_tracker.py", "start", "daily"); r7("scripts/run_tracker.py", "done", "data")
rc, out = r7("scripts/today.py", "--no-write"); s1 = section1(out)
check("tracker: a run with a step recorded minutes ago is 'in progress', not 'stopped'", "is in progress" in s1 and "stopped" not in s1, s1)
rc, out = r7("scripts/deliver.py", "--no-write")
check("tracker: deliver.py does not say the week is ready while the run is at an early step", "Your week is ready" not in out and "has not finished" in out, out[:300])
(t7 / f"state/run_tracker/{DAY}.daily.json").unlink()
old = {"mode": "daily", "day": "2026-11-11", "started_at": "2026-11-11T06:40:00+00:00", "steps": {"data": {"status": "done", "at": "2026-11-11T06:50:00+00:00"}}}
(t7 / "state/run_tracker/2026-11-11.daily.json").write_text(json.dumps(old), encoding="utf-8")
rc, out = r7("scripts/today.py", "--no-write"); s1 = section1(out)
check("tracker: an older run that never finished is named, whatever its date", "daily run of 2026-11-11 stopped before 'watch'" in s1 and "never finished" in s1, s1)
check("tracker: a missed working day (no run on Friday 2026-11-13) is said the next day", "No daily run was recorded on 2026-11-13" in s1, s1)
rc, out = r7("scripts/run_tracker.py", "start", "daily")
check("tracker: starting today's run says both, too", "note:" in out and "2026-11-11" in out and "2026-11-13" in out, out)
sys.path.insert(0, str(t7 / "scripts")); import run_tracker as rt7
fin = {"mode": "daily", "day": "2026-11-12", "started_at": "2026-11-12T06:40:00+00:00", "steps": {s: {"status": "done", "at": "2026-11-12T07:00:00+00:00"} for s in rt7._ids("daily")}}
(t7 / "state/run_tracker/2026-11-12.daily.json").write_text(json.dumps(fin), encoding="utf-8")
rc, out = r7("scripts/today.py", "--no-write"); s1 = section1(out)
check("tracker: an old unfinished run is no longer named once a later run of the same kind finished", "2026-11-11" not in s1, s1)

# ---------------------------------------------------------------- 8. one plain status line per scan step
rc, out = r7("scripts/run_tracker.py", "say", "risk", "--accounts", "9")
check("say: 'Step 7 of 21: reviewing risk on 9 accounts'", rc == 0 and out.strip() == "Step 7 of 21: reviewing risk on 9 accounts", out)
rc, out = r7("scripts/run_tracker.py", "say", "nonsense")
check("say: an unknown step is refused plainly", rc != 0 and "not a step" in out, out)
ds = (ROOT / ".claude/commands/daily-scan.md").read_text(encoding="utf-8")
check("daily-scan.md tells the orchestrator to show the say line before each step", "run_tracker.py say <id>" in ds and "Step 7 of 21" in ds)
check("daily-scan.md never lets the orchestrator add --allow-fewer-sources itself", "never add `--allow-fewer-sources` yourself" in ds)

# ---------------------------------------------------------------- 10. review fixes: damaged status files never crash the views
t10 = make(); r10 = runner(t10); ready_baseline(t10, r10, DAY)
(t10 / "state/run_status").mkdir(parents=True, exist_ok=True); (t10 / "state/run_status/ingest.json").write_text("[1]", encoding="utf-8")
(t10 / "state/run_status/fetch_brief.json").write_text(json.dumps({"result": "stale", "age_days": "many", "max_age_days": None}), encoding="utf-8")
(t10 / f"state/risk/{DAY}.json").write_text("{not json", encoding="utf-8")
rc, out = r10("scripts/today.py", "--no-write"); s1 = section1(out)
check("damaged status: /today still runs and says the ingest status cannot be read", rc == 0 and "cannot be read" in s1 and "ingest" in s1, out[-500:])
check("damaged status: a corrupt risk file and a non-number age are said, not a crash", "state/risk/" in s1 and "unknown number of" in s1, s1)
rc, out = r10("scripts/deliver.py", "--no-write")
check("damaged status: deliver.py still runs and is not ready", rc == 0 and out.startswith("Not ready yet"), out[-400:])

# ---------------------------------------------------------------- 11. review fixes: scoring without a merge is unchanged (bootstrap, backtests)
t11 = make(); r11 = runner(t11)
(t11 / f"signals/risk/{DAY}.jsonl").replace(t11 / "aside.jsonl")
r11("scripts/compute_risk.py", "candidates", "--force"); r11("scripts/presettle.py", "risk")
(t11 / f"signals/risk/{DAY}.jsonl").write_text("", encoding="utf-8")      # a day file written without presettle merge
rc, out = r11("scripts/compute_risk.py", "score")
check("no merge mark: score carries nothing and warns nothing (normal pipelines score as before)", rc == 0 and "risk review incomplete" not in out
      and "incomplete" not in json.loads((t11 / f"state/risk/{DAY}.json").read_text(encoding="utf-8")), out[-300:])

# ---------------------------------------------------------------- 12. review fixes: optional feeds warn, sub-folders survive, a live ingest's folder is left alone
t12 = make(); r12 = runner(t12)
rc, out = r12("scripts/ingest.py"); check("optional feeds: a full ingest first", rc == 0, out[-300:])
(t12 / "data/accounts/notes").mkdir(); (t12 / "data/accounts/notes/keep.txt").write_text("mine", encoding="utf-8")
live = t12 / f"data/.accounts.new-{os.getpid()}"; live.mkdir(); dead = t12 / "data/.accounts.new-999999999"; dead.mkdir()
shutil.rmtree(t12 / "data/inbox/web"); shutil.rmtree(t12 / "data/inbox/transcripts")
rc, out = r12("scripts/ingest.py")
check("optional feeds: losing web pages and transcripts warns and still ingests", rc == 0 and "WARNING" in out and "ingested 36 accounts" in out and "STOP" not in out, out[-400:])
check("staging: a sub-folder of data/accounts is carried over", (t12 / "data/accounts/notes/keep.txt").read_text(encoding="utf-8") == "mine")
check("staging: a live ingest's temp folder is left alone, a dead one is cleared", live.is_dir() and not dead.exists())
shutil.rmtree(t12 / "data/inbox/telemetry")
rc, out = r12("scripts/ingest.py")
check("core source: losing telemetry from the same inbox still stops", rc != 0 and out.startswith("STOP:") and "telemetry" in out, out[-300:])

# ---------------------------------------------------------------- 9. a fresh copy: nothing ingested, no run
t9 = make(); shutil.rmtree(t9 / "data/accounts"); r9 = runner(t9)
rc, out = r9("scripts/deliver.py", "--no-write")
check("fresh copy: deliver.py never says the week is ready", "Your week is ready" not in out and out.startswith("Not ready yet"), out[:300])

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

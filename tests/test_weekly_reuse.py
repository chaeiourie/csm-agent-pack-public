#!/usr/bin/env python3
"""The weekly plan after the daily scan on the same date (WI-57): it reuses the daily's account reviews instead of dead-ending, writes its own
digest and never rewrites the daily digest.md, keeps its cost apart from the daily's, leads the weekly page with what only the weekly has,
and step 1b (the monthly sweep) is decided by a script. Run in a throwaway copy (needs today's signals, risk and health state).
Run: python3 tests/test_weekly_reuse.py
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

sys.path.insert(0, str(ROOT / "tests")); import run_state      # the copy builds its own run state: no dependence on what an earlier suite left
tmp = Path(tempfile.mkdtemp()) / "repo"
run_state.copy_repo(tmp)
ENV = {k: v for k, v in os.environ.items() if k != "CSM_RUN"}; ENV["CSM_IGNORE_PERSONAL"] = "1"
run_state.build(tmp, ENV)
DAY = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
def run(*a):
    r = subprocess.run([sys.executable, *a], cwd=tmp, capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout + r.stderr
def tr(*a): return run("scripts/run_tracker.py", *a)
sys.path.insert(0, str(tmp / "scripts")); os.chdir(tmp)
import run_tracker as rt

# before any daily scan: FRESH, and the analysts cannot be skipped (the old behaviour stays when there is nothing to reuse)
rc, out = tr("reuse"); check("no daily scan today: the weekly is told to run fresh, and why", rc == 0 and "FRESH" in out and "no daily scan" in out, out)

# the daily scan of the day, through the scribe
rc, out = tr("start", "daily"); check("daily run opens", rc == 0, out)
for s in rt._ids("daily"):
    if s == "scribe": break
    rc, _ = tr("done", s)
    if rc: rc, _ = tr("skip", s, "--reason", "test")
check("daily steps before the scribe recorded", rt.next_step(rt.load(DAY, "daily")) == "scribe")
rc, out = run("scripts/rank_actions.py"); check("ranking runs", rc == 0, out[-300:])
rc, out = run("scripts/run_cost.py", "record", "--agent", "risk-sentinel", "--model", "m", "--tokens", "200000", "--seconds", "300")
check("a daily agent call is recorded", rc == 0, out)
rows = [json.loads(l) for l in (tmp / "state/run_costs.jsonl").read_text(encoding="utf-8").splitlines()]
check("a call recorded with no run named is untagged and counts as the daily's", "run" not in rows[-1], rows[-1])
rc, out = run("scripts/scribe.py"); check("the daily scribe writes digest.md", rc == 0 and (tmp / f"outbox/slack/{DAY}/digest.md").is_file(), out[-500:])
for s in ("scribe", "commit", "publish", "summary"):
    rc, _ = tr("done", s)
    if rc: tr("skip", s, "--reason", "test")
daily_digest = (tmp / f"outbox/slack/{DAY}/digest.md").read_bytes(); h0 = hashlib.sha256(daily_digest).hexdigest()
_dlog = tmp / f"outbox/slack/{DAY}/digest-log.md"      # what the run used moved to the log file beside the message (WI-23)
check("the daily digest says what the daily run used", b"daily run only" in daily_digest + (_dlog.read_bytes() if _dlog.is_file() else b"") and b"200,000" in daily_digest + (_dlog.read_bytes() if _dlog.is_file() else b""))

# the weekly plan on the same date: REUSE, with no dead end
rc, out = tr("start", "weekly")
check("start weekly says REUSE and why", rc == 0 and "REUSE" in out and "reused from the daily scan" in out, out)
check("start weekly says whether the monthly sweep is due (a script decides step 1b)", "Monthly sweep (step 1b): RUN" in out, out)
rc, out = tr("done", "brief"); check("brief done", rc == 0, out)
rc, out = tr("monthly"); check("monthly prints RUN before the first sweep of the month", rc == 0 and out.startswith("RUN"), out)
rc, out = tr("done", "sentinel"); check("recording the sweep done writes the monthly marker", rc == 0 and json.loads((tmp / "state/monthly_sweep.json").read_text(encoding="utf-8"))["month"] == DAY[:7], out)
rc, out = tr("monthly"); check("after it, monthly prints SKIP for the rest of the month", out.startswith("SKIP"), out)
rc, out = tr("skip", "data"); check("data may be skipped with no reason: reused from the daily", rc == 0 and "reused" in out, out)
rc, out = tr("skip", "watch"); check("the change-watcher step too", rc == 0, out)
rc, out = tr("done", "brand"); rc, out = tr("done", "match"); check("match done", rc == 0, out)
rc, out = tr("skip", "analysts")
check("the analysts step is skipped, not dead-ended, and records where the reviews came from", rc == 0 and rt.load(DAY, "weekly")["steps"]["analysts"].get("reused_from") == f"{DAY}.daily", out)
for s in ("rank", "plan", "page"): tr("done", s)
tr("skip", "verify", "--reason", "no new drafts"); tr("done", "costs")
rc, out = run("scripts/scribe.py")
check("without --weekly the scribe is the daily's, even with the weekly tracker newest: it never guesses (and the daily digest is refused nothing)",
      "digest.md" in out and not (tmp / f"outbox/slack/{DAY}/digest.weekly.md").exists(), out[-300:])
(tmp / f"outbox/slack/{DAY}/digest.md").write_bytes(daily_digest)      # put the daily's own digest back for the byte check below
runs_before = [json.loads(l) for l in (tmp / "state/runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
(tmp / "state/runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in runs_before[:-1]), encoding="utf-8")
rc, out = run("scripts/scribe.py", "--weekly")
wk = tmp / f"outbox/slack/{DAY}/digest.weekly.md"
check("the weekly scribe writes its own digest.weekly.md", rc == 0 and wk.is_file() and "digest.weekly.md" in out, out[-500:])
check("the daily digest.md is byte-for-byte unchanged", hashlib.sha256((tmp / f"outbox/slack/{DAY}/digest.md").read_bytes()).hexdigest() == h0)
w = wk.read_text(encoding="utf-8") if wk.is_file() else ""
_wl = tmp / f"outbox/slack/{DAY}/digest.weekly-log.md"; w += _wl.read_text(encoding="utf-8") if _wl.is_file() else ""
check("the weekly digest names itself and points at the daily one", w.startswith("*Weekly plan digest") and "is left as it was" in w, w[:300])
check("the weekly digest does not repeat the daily's cost: no weekly call was made", "No agent call was recorded for the weekly plan" in w and "200,000" not in w, w[-900:])
check("the weekly scribe plan is its own file", (tmp / f"state/scribe_plan/{DAY}.weekly.json").is_file() and (tmp / f"state/scribe_plan/{DAY}.json").is_file())
runs = [json.loads(l) for l in (tmp / "state/runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
check("state/runs.jsonl tags each scribe row with its run", [r.get("run") for r in runs if r.get("step") == "scribe"] == ["daily", "weekly"], runs)

# separate cost footers: a weekly call is tagged weekly and kept out of the daily's figure
rc, out = run("scripts/run_cost.py", "record", "--agent", "market-sentinel", "--model", "m", "--tokens", "1", "--seconds", "1")
rows = [json.loads(l) for l in (tmp / "state/run_costs.jsonl").read_text(encoding="utf-8").splitlines()]
check("a call recorded with no --run and no CSM_RUN is not guessed from the newest tracker: untagged (the daily's)", "run" not in rows[-1], rows[-1])
(tmp / "state/run_costs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows[:-1]), encoding="utf-8")
rc, out = run("scripts/run_cost.py", "record", "--agent", "market-sentinel", "--model", "m", "--tokens", "30000", "--seconds", "60", "--run", "weekly")
rows = [json.loads(l) for l in (tmp / "state/run_costs.jsonl").read_text(encoding="utf-8").splitlines()]
check("a call recorded with --run weekly is tagged weekly", rows[-1].get("run") == "weekly", rows[-1])
env2 = {**ENV, "CSM_RUN": "weekly"}
sys.path.insert(0, str(tmp / "scripts")); import run_cost as _rc
os.environ["CSM_RUN"] = "weekly"; check("CSM_RUN=weekly (the scheduled weekly's environment, which the cost hook inherits) tags it too", _rc.run_tag() == "weekly"); del os.environ["CSM_RUN"]
import run_cost
check("summary per run: daily 200,000, weekly 30,000, the day 230,000",
      run_cost.summary(DAY, "daily")["total"]["tokens"] == 200000 and run_cost.summary(DAY, "weekly")["total"]["tokens"] == 30000 and run_cost.summary(DAY)["total"]["tokens"] == 230000)
rc, out = run("scripts/run_cost.py", "summary", "--run", "weekly"); check("run_cost.py summary --run weekly prints only the weekly", "30,000" in out and "200,000" not in out, out)
with (tmp / "state/run_costs.jsonl").open("a", encoding="utf-8") as f: f.write(json.dumps({"date": DAY, "agent": "old", "model": "m", "tokens": 5, "seconds": 1}) + "\n")
check("an untagged row (recorded before tagging) counts as the daily's", run_cost.summary(DAY, "daily")["total"]["tokens"] == 200005)

# deliver: the weekly digest is listed and is not counted as a Slack alert
import deliver
c = deliver.counts(DAY); alerts = len([f for f in (tmp / f"outbox/slack/{DAY}").glob("*.md") if not f.name.startswith("digest")])
check("deliver does not count either digest as an alert", c["slack_alerts"] == alerts, (c["slack_alerts"], alerts))
rc, out = run("scripts/deliver.py", "--no-write"); check("deliver lists the weekly digest", "Weekly digest:" in out and "digest.weekly.md" in out, out)

# a new brief since the daily: FRESH (the brief-based checks must run again)
mp = tmp / f"state/brief/{DAY}.match.json"; m0 = mp.read_text(encoding="utf-8")
check("REUSE holds while the brief is the one the daily matched", rt.reuse_daily(DAY)[0], rt.reuse_daily(DAY))
bp = tmp / "data/inbox/brief/week.json"; b0 = bp.read_text(encoding="utf-8"); b = json.loads(b0)
b["label"] = (b.get("label") or "") + " (re-published)"
for c in b.get("cards") or []: c["title"] = (c.get("title") or "") + " (updated)"
bp.write_text(json.dumps(b), encoding="utf-8")
ok, why = rt.reuse_daily(DAY)
check("same week label, changed content (a re-publication): FRESH, because the content hash differs", not ok and "changed" in why and json.loads(m0)["week"] == b.get("week"), why)
check("and the analysts cannot then be skipped by reuse", rt.skip_problem("analysts", ("reuse", None), DAY, "") is not None)
bp.write_text(b0, encoding="utf-8")
check("the original brief back: REUSE again", rt.reuse_daily(DAY)[0], rt.reuse_daily(DAY))
mp.unlink(); ok, why = rt.reuse_daily(DAY)
check("no match file for the day: FRESH, never a silent skip of the check", not ok and "missing or incomplete" in why, why)
m = json.loads(m0); m.pop("brief_sha256", None); mp.write_text(json.dumps(m), encoding="utf-8"); ok, why = rt.reuse_daily(DAY)
check("a match file without its content hash: FRESH", not ok and "missing or incomplete" in why, why)
m = json.loads(m0); m.pop("week", None); mp.write_text(json.dumps(m), encoding="utf-8")
check("a match file without its week but with its hash still compares the content", rt.reuse_daily(DAY)[0], rt.reuse_daily(DAY))
mp.write_text(m0, encoding="utf-8")

# the weekly page leads with what only the weekly has
rc, out = run("scripts/health_status.py"); rc, out = run("scripts/weekly_page.py"); check("weekly page builds", rc == 0, out[-400:])
page = (tmp / "site/weekly.html").read_text(encoding="utf-8")
check("the page's first section is 'Only in this week's plan', before the ranked order", 0 < page.find("data-only-weekly") < page.find('id="h-a"'))
data = json.loads((tmp / f"state/weekly/{DAY}.page.json").read_text(encoding="utf-8"))["only_weekly"]
risk = json.loads((tmp / f"state/risk/{DAY}.json").read_text(encoding="utf-8"))["accounts"]
gated = {aid for aid, v in risk.items() if v.get("renewal_gates_passed")}
shown = {a["account_id"] for g in data["renewal_gates"] for a in g["accounts"]}
check("every account past a renewal gate is listed, each with its action or 'no action'", shown == gated and all(a["action"] for g in data["renewal_gates"] for a in g["accounts"]), (len(shown), len(gated)))
noact = [a for g in data["renewal_gates"] for a in g["accounts"] if a["action"] == "no action"]
import plain
check("each gate line uses the one renewal sentence (plain.renewal_text, WI-04)", all(a["renewal_text"] == plain.renewal_text(plain.renewal(a["account_id"])) and a["renewal_text"] in page.replace("&#x27;", "'") for g in data["renewal_gates"] for a in g["accounts"]))
check("an account at a gate with no action is shown as 'no action', not left out", bool(noact) or all(a["action"] != "no action" for g in data["renewal_gates"] for a in g["accounts"]))
q = json.loads((tmp / "actions/queue.json").read_text(encoding="utf-8"))["actions"]
check("queued scale work is counted from the ranked list", data["queued"]["scale_queued"] == sum(a["state"] == "queued" and a["segment"] == "scale" for a in q) and "data-queued" in page)
check("the page says the order below is the daily digest's", "same ranked list as today" in page)

# the command says how
cmd = (ROOT / ".claude/commands/weekly-plan.md").read_text(encoding="utf-8")
check("weekly-plan.md: REUSE skips data, watch and analysts; scribe --weekly; step 1b asks the script",
      "REUSE" in cmd and "skip <data|watch|analysts>" in cmd and "scribe.py --weekly" in cmd and "run_tracker.py monthly" in cmd and "--run weekly" in cmd)

shutil.rmtree(tmp.parent, ignore_errors=True)
print("all passed" if not fails else f"\n{len(fails)} failed"); sys.exit(1 if fails else 0)

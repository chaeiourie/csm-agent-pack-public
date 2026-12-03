#!/usr/bin/env python3
"""The run tracker: the daily scan and the weekly plan are long ordered procedures, and this refuses a step taken out of order.
No model. It records which step is done and tells you the next one; it judges nothing about the accounts.

Usage: python3 scripts/run_tracker.py start <daily|weekly> [--day <date>]   open today's run, or resume it (it says where it stopped)
       python3 scripts/run_tracker.py begin <step>                          before a step: refuses unless every earlier step is done or validly skipped
       python3 scripts/run_tracker.py done <step>                           after a step: records it (refuses if an earlier step is open)
       python3 scripts/run_tracker.py skip <step> --reason "<why>"          a step that does not apply today; some can only be skipped when the code can see why
       python3 scripts/run_tracker.py next | status [--mode <m>] [--day <d>]   what is done and what comes next (a stopped run resumes from here)
       python3 scripts/run_tracker.py say <step> [--accounts <n>] [--mode <m>]  the one line the CSM sees before a step ("Step 7 of 21: reviewing risk on 9 accounts"); changes nothing
       python3 scripts/run_tracker.py reuse [--day <d>]                     may the weekly plan reuse today's daily scan (REUSE) or must it run fresh (FRESH)
       python3 scripts/run_tracker.py monthly [--day <d>]                   is the monthly sweep (weekly step 1b) due: RUN or SKIP

State: state/run_tracker/<day>.<mode>.json. Nothing is sent and no outside system is touched. scripts/scribe.py asks this file
before it writes anything (gate()): while a tracker is open for the day, the scribe stops unless the steps before it are done.
Use as many `begin` calls as you like (a step may run again, for example rank_actions.py after the account reviews), but `begin` before
the steps that depend on earlier agents (draft, verify, gatekeeper, scribe) is the one that matters.
"""
import json, sys
from datetime import datetime, timezone
from common import ROOT, today, load_json, flag
from common import plural as count_noun

DIR = "state/run_tracker"

# (id, what it is, rule). Rule: None = always required; ("config", "a.b") = may be skipped only when that setting is false;
# ("free",) = may be skipped with a reason; ("triage",) = done/skipped only when no candidate is left tiered "small";
# ("send_request",) = may be skipped only when drafts/<day>/ holds no send request.
# ("reuse", base) = weekly only: may be skipped, with no reason needed, when today's daily scan already reviewed every account and the brief
#   is the one it read (reuse_daily()); otherwise the base rule applies. ("monthly",) = the monthly sweep: skipped with no reason once this
#   calendar month's sweep is recorded (state/monthly_sweep.json, written when the step is recorded done); before that a skip needs a reason.
DAILY = [
    ("data", "Data: brief, ingest, metrics, trends, candidates (step 1)", None),
    ("watch", "Change-watcher (step 1b)", ("config", "watch.enabled")),
    ("presettle", "Settle clear-cut candidates by rule (step 1c)", None),
    ("triage", "signal-triage on the candidates tiered small (step 1c)", ("triage",)),
    ("adoption", "adoption-monitor (step 2)", None),
    ("transcripts", "transcript-reader (step 2)", ("config", "llm_read.enabled")),
    ("risk", "risk-sentinel (step 2)", None),
    ("expansion", "expansion-scout (step 2)", None),
    ("rank", "Rank actions and compute the status (step 3)", None),
    ("quiet", "Quiet-risk watch on green accounts (step 3b)", None),
    ("review", "Whole-account review (step 3c)", ("config", "account_review.enabled")),
    ("briefing", "briefing-writer (step 3d)", None),
    ("draft", "engagement-drafter, one account per call (step 4)", ("free",)),
    ("verify", "evidence-verifier on every draft (step 5)", ("free",)),
    ("gatekeeper", "send-gatekeeper on the send requests (step 6)", ("send_request",)),
    ("validate", "validate_outputs.py (step 7)", None),
    ("costs", "Every agent call recorded with run_cost.py (step 8)", None),
    ("scribe", "systems-scribe (step 8)", None),
    ("commit", "Run output to the runtime branch (step 9)", ("free",)),
    ("publish", "Publish the weekly page when in the cloud (step 10)", ("free",)),
    ("summary", "Final summary and the delivery block (step 11)", None),
]
WEEKLY = [
    ("brief", "fetch_brief.py (step 1)", None),
    ("sentinel", "market-sentinel monthly job, first plan of the month (step 1b)", ("monthly",)),
    ("data", "ingest.py and compute_metrics.py (step 2)", ("reuse", None)),
    ("watch", "change_watch.py plan --no-build --market (step 2b)", ("reuse", ("config", "watch.enabled"))),
    ("brand", "brand_setup.py --ask-line --weekly (step 2c)", None),
    ("match", "brief_match.py (step 3)", None),
    ("analysts", "adoption-monitor, risk-sentinel, expansion-scout (step 4)", ("reuse", None)),
    ("rank", "rank_actions.py (step 5)", None),
    ("plan", "state/weekly_plan/<today>.md written (step 6)", None),
    ("page", "health_status.py and weekly_page.py (step 6b)", None),
    ("verify", "drafts verified by the evidence-verifier (step 6c)", ("free",)),
    ("costs", "Every agent call recorded with run_cost.py (step 6c)", None),
    ("scribe", "scribe.py, then weekly_page.py again (step 6c)", None),
    ("publish", "Publish the weekly page when in the cloud (step 8)", ("free",)),
    ("deliver", "deliver.py, printed last (step 9)", None),
]
RENEWALS = [
    ("data", "ingest.py and compute_metrics.py (step 2)", None),
    ("analysts", "adoption-monitor and risk-sentinel (step 2)", None),
    ("review", "state/renewal_review/<today>.md written (step 6)", None),
]
MODES = {"daily": DAILY, "weekly": WEEKLY, "renewals": RENEWALS}
# The steps no later step may start before: the scribe is the only one that acts on outside systems.
GATED = {"scribe"}


def _now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _path(day, mode): return ROOT / DIR / f"{day}.{mode}.json"

def _cfg(dotted):
    cur = load_json("config/company.json") or {}
    for k in dotted.split("."):
        if not isinstance(cur, dict): return None
        cur = cur.get(k)
    return cur

def _enabled(dotted, default):
    v = _cfg(dotted)
    if v is None: return default
    return v if isinstance(v, bool) else str(v).strip().lower() not in ("false", "no", "0", "off")

# Defaults when the setting is absent: the change-watcher is off, the other two are on (the code that reads them uses the same defaults).
_DEFAULTS = {"watch.enabled": False, "llm_read.enabled": True, "account_review.enabled": True}

def small_left(day):
    """Candidates still tiered "small" with no decision, in the adoption and risk files (what signal-triage must clear)."""
    n = 0
    for kind in ("adoption", "risk"):
        p = ROOT / f"signals/{kind}/{day}.candidates.jsonl"
        if not p.is_file(): continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip(): continue
            try: c = json.loads(line)
            except ValueError: continue
            if c.get("tier") == "small" and not c.get("decision") and not c.get("label_source"): n += 1
    return n

def send_requests(day):
    d = ROOT / f"drafts/{day}"
    return len(list(d.glob("*.send_request.json"))) if d.is_dir() else 0

DAILY_ANALYSTS = ("adoption", "risk", "expansion", "rank")
MONTHLY = "state/monthly_sweep.json"

def reuse_daily(day):
    """(True, why) when the weekly plan may reuse today's daily scan instead of running ingest and the analysts again: the daily run of the same
    day recorded the three analysts and the ranking, their day files exist, and the brief in the inbox has the same content (brief_sha256) the daily matched; a missing or partial match file means FRESH.
    (False, why not) otherwise. A script decides this, never the model."""
    d = load(day, "daily")
    if not d: return False, f"no daily scan was run on {day}"
    left = [s for s in DAILY_ANALYSTS if (d["steps"].get(s) or {}).get("status") != "done"]
    if left: return False, f"the daily scan of {day} has not recorded {', '.join(left)}"
    miss = [k for k in ("adoption", "risk", "expansion") if not (ROOT / f"signals/{k}/{day}.jsonl").is_file()]
    if miss: return False, f"the daily scan's reviewed files are missing: {', '.join(f'signals/{k}/{day}.jsonl' for k in miss)}"
    m = load_json(f"state/brief/{day}.match.json")
    if not isinstance(m, dict) or m.get("date") != day or not m.get("brief_sha256"):
        return False, f"the daily scan's brief match for {day} (state/brief/{day}.match.json) is missing or incomplete, so it cannot be shown that the brief is unchanged"
    try:
        import brief_match
        from common import brief
        wk = brief()
        now_hash = brief_match.content_hash(wk) if wk is not None else None
    except Exception as ex: return False, f"the brief in the inbox could not be read ({type(ex).__name__})"
    if now_hash is None: return False, "no brief is in the inbox to compare with the one the daily scan matched"
    if now_hash != m["brief_sha256"]:      # the content, not the week label: a same-week re-publication with changed cards counts as new
        return False, f"the brief changed after the daily scan (week {(wk or {}).get('week') or 'not stated'}; its content differs from what the daily matched), so the brief-based checks must run again"
    at = (d["steps"].get("rank") or {}).get("at") or d.get("started_at") or ""
    return True, f"today's daily scan already reviewed every account (ranked at {at[11:16] or 'a time not recorded'} UTC); reused from the daily scan of {day}"

def monthly_due(day):
    """(due, line): is this the first weekly plan of the calendar month? Read from state/monthly_sweep.json, never from memory."""
    m = load_json(MONTHLY) or {}; month = str(day)[:7]
    if m.get("month") == month: return False, f"SKIP: the monthly sweep already ran this month, on {m.get('day')}."
    return True, f"RUN: first weekly plan of {month}" + (f"; the last sweep was on {m.get('day')}." if m.get("day") else "; no sweep is recorded yet.")

def mark_monthly(day):
    p = ROOT / MONTHLY; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"month": str(day)[:7], "day": str(day), "at": _now()}, indent=1) + "\n", encoding="utf-8")

def skip_problem(step, rule, day, reason):
    """Why this step may not be skipped now, or None."""
    if rule is None: return f"'{step}' can never be skipped."
    if rule[0] == "reuse":
        ok, why = reuse_daily(day)
        if ok: return None
        base = skip_problem(step, rule[1], day, reason)
        return f"{base[:-1]}, and today's daily scan cannot be reused: {why}." if base else None
    if rule[0] == "monthly":
        due, _ = monthly_due(day)
        if not due: return None
        return None if (reason or "").strip() else f"skipping '{step}' needs a reason: this is the first weekly plan of the month, when the monthly sweep is due (--reason \"...\")."
    if rule[0] == "config":
        if _enabled(rule[1], _DEFAULTS.get(rule[1], True)): return f"'{step}' cannot be skipped: {rule[1]} is on in config/company.json."
        return None
    if rule[0] == "triage":
        n = small_left(day)
        return f"'{step}' cannot be skipped: {count_noun(n, 'candidate')} are still tiered small. Call signal-triage first." if n else None
    if rule[0] == "send_request":
        n = send_requests(day)
        return f"'{step}' cannot be skipped: drafts/{day}/ holds {count_noun(n, 'send request')}, so the send-gatekeeper must review them." if n else None
    if rule[0] == "free" and not (reason or "").strip(): return f"skipping '{step}' needs a reason: --reason \"...\"."
    return None


def load(day, mode):
    d = load_json(f"{DIR}/{day}.{mode}.json")
    return d

def find(day, mode=None):
    """The run to read: the named mode, or the most recently opened one for the day. None when no tracker is open."""
    if mode: return load(day, mode)
    best = None
    for m in MODES:
        p = _path(day, m)
        if p.is_file() and (best is None or p.stat().st_mtime >= best[0]): best = (p.stat().st_mtime, m)
    return load(day, best[1]) if best else None

def save(run):
    p = _path(run["day"], run["mode"]); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(run, indent=1) + "\n", encoding="utf-8")

def _ids(mode): return [s[0] for s in MODES[mode]]
def _rule(mode, step): return next(s[2] for s in MODES[mode] if s[0] == step)
def _label(mode, step): return next(s[1] for s in MODES[mode] if s[0] == step)

def settled(run, step): return (run["steps"].get(step) or {}).get("status") in ("done", "skipped")

def next_step(run):
    for s in _ids(run["mode"]):
        if not settled(run, s): return s
    return None

def blocking(run, step):
    """The earliest step before `step` that is neither done nor skipped, or None."""
    for s in _ids(run["mode"]):
        if s == step: return None
        if not settled(run, s): return s
    return None

def refusal(run, step, verb):
    b = blocking(run, step); nxt = next_step(run)
    return (f"STOP: cannot {verb} '{step}': the step before it, '{b}' ({_label(run['mode'], b)}), is not done. Nothing was changed.\n"
            f"  Next step: '{nxt}' ({_label(run['mode'], nxt)}). Do it, then: python3 scripts/run_tracker.py done {nxt}\n"
            f"  If it does not apply today: python3 scripts/run_tracker.py skip {nxt} --reason \"...\" (some steps can only be skipped when the code can see why).")

def gate(step, day=None):
    """For a script that acts outward (the scribe): a plain problem when a tracker is open for the day and the steps before `step` are not settled.
    None when there is no tracker for the day (a run done by hand, or a script run on its own), or everything before it is settled."""
    run = find((day or today().isoformat()))
    if not run or step not in _ids(run["mode"]): return None
    b = blocking(run, step)
    if b is None: return None
    return (f"STOP: the run tracker for {run['day']} ({run['mode']}) says step '{b}' ({_label(run['mode'], b)}) is not done, so '{step}' may not run yet and nothing was written.\n"
            f"  Next step: '{next_step(run)}'. Finish the steps before '{step}', recording each with: python3 scripts/run_tracker.py done <step>")


def cmd_start(args):
    mode = args[0] if args else None
    if mode not in MODES: sys.exit("usage: run_tracker.py start <daily|weekly|renewals> [--day <date>]")
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. The run did not start.")
    import pause
    if pause.line(): sys.exit("STOP: " + pause.line() + " The run did not start. Say /resume to start scans again.")
    day = flag(args, "--day") or today().isoformat()
    run = load(day, mode)
    if run:
        nxt = next_step(run)
        print(f"resuming the {mode} run of {day}: {sum(settled(run, s) for s in _ids(mode))} of {len(_ids(mode))} steps settled."
              + (f" Next: '{nxt}' ({_label(mode, nxt)})." if nxt else " Every step is settled; the run is finished."))
        return
    run = {"mode": mode, "day": day, "started_at": _now(), "steps": {}}; save(run)
    print(f"started the {mode} run of {day}: {len(_ids(mode))} steps. Next: '{_ids(mode)[0]}' ({_label(mode, _ids(mode)[0])}).")
    for l in unfinished_lines(day) + (missed_day_lines(day) if mode == "daily" else []):      # an earlier run that never finished, a missed day: said now, not forgotten
        if not l.startswith(f"The {mode} run of {day} "): print(f"note: {l}")
    if mode == "weekly": print("\n".join(weekly_hints(day)))

def weekly_hints(day):
    """What the weekly plan reuses and whether the monthly sweep is due, for the orchestrator to follow."""
    ok, why = reuse_daily(day); out = []
    if ok: out.append(f"REUSE: {why}. Do not run ingest or the analysts again: record 'data', 'watch' and 'analysts' with python3 scripts/run_tracker.py skip <step> (no reason needed).")
    else: out.append(f"FRESH: {why}; run every step.")
    out.append("Monthly sweep (step 1b): " + monthly_due(day)[1])
    return out

def _need_run(args):
    run = find(flag(args, "--day") or today().isoformat(), flag(args, "--mode"))
    if not run: sys.exit("STOP: no run is open for today. Start one first: python3 scripts/run_tracker.py start <daily|weekly>")
    return run

def _need_step(run, args):
    step = args[0] if args and not args[0].startswith("--") else None
    if step not in _ids(run["mode"]): sys.exit(f"STOP: '{step}' is not a step of the {run['mode']} run. Steps: {', '.join(_ids(run['mode']))}.")
    return step

def cmd_begin(args):
    run = _need_run(args); step = _need_step(run, args)
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Stop the run and say so.")
    import pause
    if pause.line(): sys.exit("STOP: " + pause.line() + " Stop the run and say so.")
    if blocking(run, step): sys.exit(refusal(run, step, "begin"))
    again = settled(run, step)
    if not again: run["steps"][step] = {"status": "started", "at": _now()}; save(run)
    print(f"ok: '{step}' may run" + (" (it was done before; running it again is allowed)." if again else "."))

def cmd_done(args):
    run = _need_run(args); step = _need_step(run, args)
    if blocking(run, step): sys.exit(refusal(run, step, "mark done"))
    st = (run["steps"].get(step) or {}).get("status")
    if st in ("done", "skipped"): print(f"'{step}' was already recorded as {st}."); return
    if _rule(run["mode"], step) and _rule(run["mode"], step)[0] == "triage" and small_left(run["day"]):
        sys.exit(f"STOP: '{step}' is not done: {count_noun(small_left(run['day']), 'candidate')} {'is' if small_left(run['day']) == 1 else 'are'} still tiered small. signal-triage confirms or escalates each one first. Nothing was changed.")
    run["steps"][step] = {"status": "done", "at": _now()}; save(run)
    if run["mode"] == "weekly" and step == "sentinel": mark_monthly(run["day"])      # step 1b: the marker the next weekly plan reads
    nxt = next_step(run); print(f"recorded: '{step}' done." + (f" Next: '{nxt}' ({_label(run['mode'], nxt)})." if nxt else " Every step is settled; the run is finished."))

def cmd_skip(args):
    run = _need_run(args); step = _need_step(run, args)
    if blocking(run, step): sys.exit(refusal(run, step, "skip"))
    reason = flag(args, "--reason")
    why = skip_problem(step, _rule(run["mode"], step), run["day"], reason)
    if why: sys.exit(f"STOP: {why} Nothing was changed.")
    r0 = _rule(run["mode"], step); auto = None
    if r0 and r0[0] == "reuse" and reuse_daily(run["day"])[0]: auto = reuse_daily(run["day"])[1]
    elif r0 and r0[0] == "monthly" and not monthly_due(run["day"])[0]: auto = monthly_due(run["day"])[1][6:]
    run["steps"][step] = {"status": "skipped", "at": _now(), "reason": (reason or "").strip() or auto or "the setting is off, or nothing to do"}
    if auto and r0[0] == "reuse": run["steps"][step]["reused_from"] = f"{run['day']}.daily"
    save(run)
    nxt = next_step(run); print(f"recorded: '{step}' skipped ({run['steps'][step]['reason']})." + (f" Next: '{nxt}' ({_label(run['mode'], nxt)})." if nxt else " Every step is settled; the run is finished."))

def lines(run):
    out = [f"{run['mode']} run of {run['day']}:"]
    nxt = next_step(run)
    for s in _ids(run["mode"]):
        st = (run["steps"].get(s) or {}).get("status")
        mark = {"done": "done   ", "skipped": "skipped", "started": "STARTED, not recorded as done"}.get(st, "waiting")
        out.append(f"  [{mark if st != 'started' else 'started'}] {s}: {_label(run['mode'], s)}" + (f" ({run['steps'][s]['reason']})" if st == "skipped" else "") + ("   <- next" if s == nxt else ""))
    out.append("The run is finished." if not nxt else f"Next: '{nxt}'.")
    return out

IN_PROGRESS_MINUTES = 60      # a step recorded this recently: the run is still going, not stopped (a long agent step takes 20+ minutes)

def last_activity(run):
    """The newest time anything was recorded on this run (its start or any step), or None."""
    got = []
    for t in [run.get("started_at")] + [(v or {}).get("at") for v in (run.get("steps") or {}).values()]:
        try: got.append(datetime.fromisoformat(t))
        except (TypeError, ValueError): pass
    return max(got) if got else None

def minutes_since(run):
    t = last_activity(run)
    return None if t is None else int((datetime.now(timezone.utc) - t).total_seconds() // 60)

def in_progress(run, day=None):
    """True when the run is for the run date, is not finished, and a step was recorded in the last IN_PROGRESS_MINUTES."""
    m = minutes_since(run)
    return next_step(run) is not None and run.get("day") == (day or today().isoformat()) and m is not None and 0 <= m < IN_PROGRESS_MINUTES

def summary_line(run, day=None):
    """One plain line for the morning view: finished, in progress, or stopped before which step."""
    n = len(_ids(run["mode"])); k = sum(settled(run, s) for s in _ids(run["mode"])); nxt = next_step(run)
    if nxt is None: return f"The {run['mode']} run of {run['day']} finished: all {n} steps are recorded."
    if in_progress(run, day):
        return (f"The {run['mode']} run of {run['day']} is in progress: {k} of {n} steps recorded, now at '{nxt}' ({_label(run['mode'], nxt)}); "
                f"the last step was recorded {minutes_since(run)} min ago.")
    return f"The {run['mode']} run of {run['day']} stopped before '{nxt}' ({_label(run['mode'], nxt)}): {k} of {n} steps recorded."

def all_runs():
    """Every tracker file as (day, mode, run), oldest day first. A damaged file comes back as run None."""
    d = ROOT / DIR; out = []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        parts = p.name.split(".")
        if len(parts) != 3 or parts[1] not in MODES: continue
        try: run = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, OSError): run = None
        out.append((parts[0], parts[1], run if isinstance(run, dict) and isinstance(run.get("steps"), dict) else None))
    return out

def unfinished_lines(day):
    """The run of the run date when it is not finished (in progress or stopped), and the newest earlier run that never finished, whatever its
    date, unless a later run of the same mode finished after it. Plain lines for /today, the board, the weekly page and deliver.py."""
    out = []; runs = all_runs()
    for d_, m, run in runs:
        if d_ == day and run is None: out.append(f"The {m} run tracker for {d_} is damaged (state/run_tracker/{d_}.{m}.json): whether that run finished is not known.")
    cur = find(day)
    if cur and next_step(cur):
        out.append(summary_line(cur, day) + ("" if in_progress(cur, day) else f" Resume it: python3 scripts/run_tracker.py start {cur['mode']}"))
    older = [(d_, m, r) for d_, m, r in runs if d_ < day and r and next_step(r)]
    if older:
        d_, m, r = older[-1]
        if not any(d2 > d_ and m2 == m and r2 and next_step(r2) is None for d2, m2, r2 in runs):
            out.append(summary_line(r, day) + " It never finished: what it did not reach was not done for that day.")
    return out

def previous_working_day(day):
    from datetime import date, timedelta
    d = date.fromisoformat(day) - timedelta(days=1)
    while d.weekday() >= 5: d -= timedelta(days=1)      # Saturday and Sunday are not working days
    return d.isoformat()

def missed_day_lines(day):
    """A working day with no daily run, said the next day. Only once daily runs are tracked at all (an earlier daily tracker exists)."""
    prev = previous_working_day(day); dailies = [d_ for d_, m, _ in all_runs() if m == "daily"]
    if prev in dailies or not any(d_ < prev for d_ in dailies): return []
    return [f"No daily run was recorded on {prev}, the previous working day: nothing from that day was reviewed. Today's run reads the data as it is now, "
            "so anything that changed and recovered in between is not seen."]

# Plain words for the CSM, one per step: "Step 7 of 21: reviewing risk on 9 accounts" (run_tracker.py say <step>).
SAY = {"data": "reading your data and building the candidates", "watch": "checking what changed since the last run", "presettle": "settling the clear-cut cases by rule",
       "triage": "sorting the small cases", "adoption": "reviewing adoption", "transcripts": "reading new customer text", "risk": "reviewing risk",
       "expansion": "reviewing expansion", "rank": "ranking the actions and working out each status", "quiet": "watching quiet Green accounts",
       "review": "reviewing whole accounts", "briefing": "writing the morning briefing", "draft": "drafting messages", "verify": "checking every draft against the evidence",
       "gatekeeper": "reviewing send requests", "validate": "checking the outputs", "costs": "recording what the run used", "scribe": "filing the digest and parking writes",
       "commit": "saving the run output", "publish": "publishing the weekly page", "summary": "writing the summary",
       "brief": "fetching the weekly competitive brief", "sentinel": "the monthly market check", "brand": "checking the brand set-up",
       "match": "matching the brief to your accounts", "analysts": "reviewing adoption, risk and expansion", "plan": "writing the weekly plan",
       "page": "building the weekly page", "deliver": "listing what is ready"}

def say_line(mode, step, accounts=None):
    ids = _ids(mode)
    return f"Step {ids.index(step) + 1} of {len(ids)}: {SAY.get(step, _label(mode, step))}" + (f" on {accounts} accounts" if accounts not in (None, "") else "")

def cmd_say(args):
    """Print the one status line the CSM sees before a step. Changes nothing."""
    mode = flag(args, "--mode")
    if not mode:
        run = find(flag(args, "--day") or today().isoformat()); mode = run["mode"] if run else "daily"
    if mode not in MODES: sys.exit(f"STOP: no run mode '{mode}'. Modes: {', '.join(MODES)}.")
    step = args[0] if args and not args[0].startswith("--") else None
    if step not in _ids(mode): sys.exit(f"STOP: '{step}' is not a step of the {mode} run. Steps: {', '.join(_ids(mode))}.")
    n = flag(args, "--accounts")
    if n is not None and not str(n).isdigit(): sys.exit("STOP: --accounts takes a whole number.")
    print(say_line(mode, step, n))

def cmd_status(args):
    run = _need_run(args); print("\n".join(lines(run)))

def cmd_monthly(args):
    due, line = monthly_due(flag(args, "--day") or today().isoformat()); print(line)

def cmd_reuse(args):
    day = flag(args, "--day") or today().isoformat(); print("\n".join(weekly_hints(day)))

def cmd_next(args):
    run = _need_run(args); nxt = next_step(run)
    print(f"Next: '{nxt}' ({_label(run['mode'], nxt)})." if nxt else "Every step is settled; the run is finished.")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"): sys.exit(__doc__)
    fn = {"start": cmd_start, "begin": cmd_begin, "done": cmd_done, "skip": cmd_skip, "status": cmd_status, "next": cmd_next, "say": cmd_say, "monthly": cmd_monthly, "reuse": cmd_reuse}.get(a[0])
    if not fn: sys.exit(__doc__)
    fn(a[1:])

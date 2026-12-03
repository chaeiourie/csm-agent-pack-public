#!/usr/bin/env python3
"""A first day, from nothing to the analysts' candidates, as one checklist. No model.

Usage: python3 scripts/start.py [folder | one.csv]

Given ONE CSV file instead of a folder, it runs the weekly path (scripts/weekly.py): accounts from that file, what can and
cannot be assessed, and this week's brief match. See README.md, "Weekly: one CSV". The file (or folder) can be anywhere: a full
path, ~/..., or a path with spaces. Once set-up is applied, a file from outside is also copied into the exports folder.

With no folder it uses the fictional exports in data/inbox (built by scripts/generate_dummy_data.py if the folder
is empty). With a folder of your own exports it first tries the stack already configured (a _stack file in the
folder, or config/adapters.json); if that does not fit, it works one out with scripts/setup_stack.py, whose column
guesses are never used until you confirm them (/connect step 5).
Then: profile, ingest, metrics, trends and account memory (when those scripts exist), and the candidate scripts for all
three analysts. It prints the history choice first (the disclosure until you choose). It prints what ran, what could
not be assessed with this data, and the agent steps that come next. It stops at the first step that fails, with
the reason. It contacts nobody and writes nothing outside this repository's run folders.
"""
import re, subprocess, sys
from pathlib import Path
import os
from common import candidates_kept, ROOT, company, today, read_jsonl, load_json, supersede_match, default_inbox, inbox_setting
from common import plural as count_noun
from profile_data import plain_field
import history_store as hs
import profile_data

ENV = {}      # extra environment for the steps (the demo keeps its shipped reviewed signals)

def step(label, args, out_lines):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / args[0]), *args[1:]], cwd=ROOT, capture_output=True, text=True, env={**os.environ, **ENV})
    text = (r.stdout + r.stderr).strip()
    if r.returncode:
        print("\n".join(out_lines + [f"  [stopped] {label}"] + [f"      {l}" for l in text.splitlines()[-3:]]))
        if "history store" in text and ("belongs to profile" in text or "different portfolio" in text or "folder not found" in text):
            # the stop is about the history folder, not the exports: name that fix, not /connect
            hint = ("The exports are fine: the history folder is the problem (often one chosen while exploring the demo, which now holds the demo's accounts). "
                    "Start your own: python3 scripts/history.py choose folder <a new full path> --start-empty, then run this again.")
        elif args[0] in ("ingest.py", "setup_stack.py"): hint = "Fix the export or the stack file with /connect (step 5), then run this again."
        else: hint = "Nothing after this step ran."
        sys.exit(f"STOP: {label} failed. {hint}")
    return text

DEMO_HISTORY = "History: none kept for the demo, and nothing to choose. You choose where your own history is kept after /setup."

def demo_profile(): return (company() or {}).get("profile") == "dummy"

def history_lines():
    """The history choice, first: the disclosure while nothing is chosen, else one line. The demo asks nothing (history.py refuses a folder there)."""
    if hs.mode() == "unset" and demo_profile(): return [DEMO_HISTORY]
    if hs.mode() == "unset": return [hs.DISCLOSURE.rstrip(), "No history is kept until you choose. Everything below works without it."]
    return [f"History: on, kept in {hs.mode()} ({hs.root()})" if hs.enabled() else "History: off"]

def history_summary():
    """The one history line at the end of the summary."""
    if hs.mode() == "unset" and not hs.enabled() and demo_profile(): return DEMO_HISTORY
    if hs.mode() == "unset" and not hs.enabled(): return "History: not kept yet (no place chosen). To keep history between runs: python3 scripts/history.py status"
    return f"History: on, kept in {hs.mode()} ({hs.root()})" if hs.enabled() else "History: off"

def given(a):
    """A path the CSM gave, from anywhere: '~' is their home folder, a relative path is read from this folder."""
    q = Path(os.path.expanduser(str(a).strip().strip('"').strip("'")))
    return q if q.is_absolute() else ROOT / q

def keep_copy(src, cfg):
    """Once set-up is applied, a customer file given from anywhere is also copied into the exports folder recorded at set-up, so every
    scan finds it (the CSM never has to copy it by hand). Never in the demo (data/inbox holds the demo's files there), never over a
    different file of the same name. Returns a line to print, or None."""
    if cfg.get("profile") == "dummy": return None
    box = default_inbox()
    if box in src.parents: return None
    dst = box / src.name
    if dst.exists():
        if dst.read_bytes() == src.read_bytes(): return None
        return f"Read from {src}. Not copied into {inbox_setting()}: a different file called {src.name} is already there (nothing was overwritten)."
    import shutil
    box.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)
    return f"Read from {src}; a copy is now in {inbox_setting()}/{src.name}, the folder every scan reads (git ignores it). Your file was not changed."

def main():
    unknown = [a for a in sys.argv[1:] if a.startswith("-")]
    if unknown:      # before anything is read, written or moved aside (-h/--help is answered earlier, in common.py)
        print(f"unknown option {unknown[0]}; nothing was run. Usage: python3 scripts/start.py [folder | one.csv]", file=sys.stderr); sys.exit(2)
    import setup_interview as _si
    half = _si.unfinished_apply()
    if half: sys.exit(half)
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was run.")
    import pause
    if pause.line(): sys.exit("STOP: " + pause.line() + " Nothing was run. Say /resume to start again.")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    cfg = company(); day = today().isoformat(); out = []
    if len(args) > 1 and any(q.exists() for q in (ROOT / " ".join(args), Path.cwd() / " ".join(args))): args = [" ".join(args)]      # a path with spaces, not quoted
    if args:
        if len(args) > 1 and not any(given(a).exists() for a in args[:1]) and given(" ".join(args)).exists(): args = [" ".join(args)]      # a path with spaces, given unquoted
        one = next((q for q in (given(args[0]), Path.cwd() / os.path.expanduser(args[0])) if q.is_file()), None)
        if one:      # one CSV of customer information: the weekly path (scripts/weekly.py)
            kept = keep_copy(one.resolve(), cfg)
            if kept: print(kept, flush=True)
            import quick_start; quick_start.PREPARED[:] = quick_start.prepare(one)      # WI-01: in the demo, move the demo's data aside first (the run date is then the real one)
            import weekly; sys.argv = ["weekly.py", str(one.resolve())]; return weekly.main()
        inbox = given(args[0]).resolve()
        if not inbox.is_dir(): sys.exit(f"STOP: {args[0]} is not a folder I can find. Give the folder that holds your exports (CSV, JSON or JSON-lines), or nothing to use the fictional data. A path with spaces goes in quotes.")
        if not any(p.is_file() for p in inbox.rglob("*")): sys.exit(f"STOP: {args[0]} is empty. Put your exports in it (one file per tool object) and run this again.")
        out.append(f"First day on your exports in {args[0]}")
    else:
        inbox = default_inbox(); demo = cfg.get("profile") == "dummy"; where = inbox_setting()      # the folder recorded at set-up (config/adapters.json inbox)
        has = inbox.is_dir() and any(p.suffix in (".csv", ".json", ".jsonl") for p in inbox.rglob("*"))
        if not has and not demo:   # set up for a real company: never build fictional customers into your inbox
            sys.exit(f"STOP: {where} (the exports folder recorded at set-up) has no exports yet. Put {cfg.get('company')}'s exports there (one file per tool object; /connect helps), or give their folder: python3 scripts/start.py <folder>")
        if not has:
            step("build the fictional exports", ["generate_dummy_data.py"], out); out.append(f"First day on the fictional data (profile {cfg.get('profile')}), freshly built in data/inbox")
        else: out.append(f"First day on the exports in {where} (profile {cfg.get('profile')})")
        if demo:
            prog = setup_progress()
            out.append(f"  Set-up for {prog[0]} is in progress ({prog[1]} of {prog[2]} questions answered): /setup carries on where you stopped. Until it is applied, "
                       f"this run uses the {cfg.get('company')} demo's fictional customers, not yours." if prog else
                       f"  This copy is still the {cfg.get('company')} demo. To set it up for your own company: /setup (about 30 minutes, resumable)")
            ENV["CSM_KEEP_FINAL"] = "1"      # the demo's shipped reviewed signals stay where the board reads them (a demo run never destroys them)
    out += history_lines()
    rel = str(inbox.relative_to(ROOT)) if inbox.is_relative_to(ROOT) else str(inbox)
    if portfolio_changed(inbox): supersede_match(day)      # a new portfolio: the earlier brief match (if any) was built for another one (never on a rerun of the same files)
    try: prof = profile_data.profile(inbox); fits = prof["sources"]["account"]["present"] and not prof["blockers"]
    except SystemExit: prof, fits = None, False
    recorded = (inbox / "_stack").read_text(encoding="utf-8").strip() if (inbox / "_stack").is_file() else None
    if fits: out.append(f"  [x] stack: {prof['stack']} fits these files")
    elif recorded and (ROOT / "config/stacks" / f"{recorded}.json").is_file():
        # a stack the CSM confirmed is never replaced in silence: say why it does not fit, and stop
        why = ("required columns missing: " + ", ".join(prof["blockers"])) if prof and prof["blockers"] else "no account export found with it"
        print("\n".join(out + [f"  [stopped] stack: the stack you confirmed, config/stacks/{recorded}.json, does not fit these files ({why})"]))
        sys.exit(f"STOP: nothing was replaced. Fix the stack with /connect (step 5), or work one out again: python3 scripts/setup_stack.py {rel} --name {recorded} --force")
    else:
        name = re.sub(r"[^a-z0-9]+", "-", inbox.name.lower()).strip("-") or "mine"
        text = step("work out the stack", ["setup_stack.py", rel, "--name", name], out)
        guesses = sum(1 for l in text.splitlines() if "guess" in l.lower())
        out.append(f"  [x] stack: no stack was recorded for this folder, so one was worked out: config/stacks/{name}.json" + (f"; {count_noun(guesses, 'column guess')} {'waits' if guesses == 1 else 'wait'} for you to confirm (/connect step 5) and {'is' if guesses == 1 else 'are'} not used until then" if guesses else ""))
        prof = profile_data.profile(inbox)
    step("profile", ["profile_data.py", rel], out)
    s = prof["summary"]; out.append(f"  [x] profile: {s.get('active', 0)} use cases run in full, {s.get('degraded', 0)} with limits, {s.get('inactive', 0)} not at all")
    itext = step("ingest", ["ingest.py", rel], out); m = re.search(r"ingested (\d+) accounts", itext)
    loud = [l for l in itext.splitlines() if l.startswith(("NOT JOINED", "possible duplicate accounts"))]      # never buried under a tick
    out.append(f"  [{'!' if loud else 'x'}] ingest: {m.group(1) if m else 'not available'} accounts" + (": read the lines below before trusting the results" if loud else ""))
    out += [f"      {l}" for l in loud]
    step("metrics", ["compute_metrics.py"], out); out.append(f"  [x] metrics as of {day}")
    for script, label, sig in (("compute_trends.py", "trends", None), ("trend_triggers.py", "trend candidates", f"signals/trend/{day}.candidates.jsonl"),
                               ("account_history.py", "account memory", None)):
        if not (ROOT / "scripts" / script).is_file(): out.append(f"  [-] {label}: scripts/{script} is not in this copy yet; skipped"); continue
        step(label, [script], out)
        out.append(f"  [x] {label}" + (f": {len(read_jsonl(sig))} ({sig})" if sig else f" as of {day}"))
    for kind, label, a in (("adoption", "adoption candidates", ["adoption_triggers.py", "--force"]), ("risk", "risk candidates", ["compute_risk.py", "candidates", "--force"]),
                           (None, "ticket labels", ["cluster_tickets.py", "prelabel"]), ("expansion", "expansion candidates", ["expansion_triggers.py", "--force"])):
        if kind and not ENV.get("CSM_KEEP_FINAL"):      # the demo path keeps its shipped final signals by itself; anywhere else reviewed decisions are never moved aside here
            why = candidates_kept(kind, day)
            if why:
                out.append(f"  [-] {label}: kept as they are ({why}); to start that review again on purpose: python3 scripts/{a[0]} {' '.join(a[1:-1])} --force".replace("  --force", " --force")); continue
        step(label, a, out)
        out.append(f"  [x] {label}" + (f": {len(read_jsonl(f'signals/{kind}/{day}.candidates.jsonl'))} (signals/{kind}/{day}.candidates.jsonl)" if kind else ""))
    # good news (held while a live problem is open, so after the risk candidates) and the quiet-risk watch on green accounts: neither changes a status
    for kind, label, script in (("wins", "win candidates", "win_triggers.py"), ("quiet", "quiet-risk watch candidates", "quiet_risk.py")):
        if not (ROOT / "scripts" / script).is_file(): continue
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, capture_output=True, text=True, env={**os.environ, **ENV})
        if r.returncode: out.append(f"  [-] {label}: not run ({((r.stdout + r.stderr).strip().splitlines() or ['no output'])[-1][:160]})"); continue      # an overlay: never stops the first day
        out.append(f"  [x] {label}: {len(read_jsonl(f'signals/{kind}/{day}.candidates.jsonl'))} (signals/{kind}/{day}.candidates.jsonl; context only, never a status change)")
    if (inbox / "brief/week.json").is_file():
        bm = step("brief match", ["brief_match.py"], out); out.append(f"  [x] brief match: state/brief/{day}.match.json ({bm.splitlines()[0] if bm else 'not available'})")
    if (ROOT / f"signals/risk/{day}.jsonl").is_file() and (ROOT / f"signals/adoption/{day}.jsonl").is_file():
        # reviewed signals already exist for this day (the demo's shipped ones, or an earlier review): score, rank, status table, then the page, in that order
        for label, a in (("risk score", ["compute_risk.py", "score"]), ("ranking", ["rank_actions.py"]), ("status table", ["health_status.py"]), ("board", ["build_board.py"])):
            step(label, a, out)
        out.append("  [x] first board with next steps: [site/board.html](file://" + str(ROOT / "site/board.html") + ") (scored, ranked, status table, then the page)")
    else: out.append("  [-] board: not built yet. The analysts review the candidates first (steps 1 to 3 below), then steps 4 and 5 and python3 scripts/build_board.py")
    caps = load_json("state/capabilities.json") or {"use_cases": []}
    off = [u for u in caps["use_cases"] if u["status"] == "inactive"]; lim = [u for u in caps["use_cases"] if u["status"] == "degraded"]
    out.append("Not assessed with this data (the agents say so rather than guess; the full list: python3 scripts/selfcheck.py):")
    out += profile_data.not_assessed_summary(caps) or ["  - nothing"]
    for sh in caps.get("shared_columns") or []: out.append(f"  - one column for two measures: {sh['column']!r} is used for the first only (confirm it under shared_columns_ok in the stack file if it means both)")
    for oa in caps.get("one_active_count") or []: out.append(f"  - one active count ({oa['column']!r}): its share is worked out against the licensed count; the live share is not assessed")
    if caps.get("ticket_state"): out.append(f"  - tickets: open or closed {caps['ticket_state']}")
    for k in caps.get("values_to_confirm") or []:
        if k != "case.status": out.append(f"  - {k.split('.', 1)[1]}: not assessed until you confirm how its values map (python3 scripts/setup_stack.py <folder> --name <stack> --force --confirm-values)")
    if (caps.get("telemetry_cadence") or {}).get("confirm"): out.append(f"  - to confirm: {caps['telemetry_cadence']['confirm']}")
    if lim: out.append(f"Assessed with limits: {count_noun(len(lim), 'check')} run on a fallback, each labelled in its output (state/capabilities.md lists them)")
    if not (inbox / "brief/week.json").is_file(): out.append("  - the weekly brief is not in the folder: brief matches are not assessed (python3 scripts/fetch_brief.py)")
    out += ["Next, in this order (/start does these for you):",
            f"  1. Call the adoption-monitor agent: it reviews signals/adoption/{day}.candidates.jsonl",
            "  2. Call the risk-sentinel agent: it reviews the risk candidates and runs python3 scripts/compute_risk.py score",
            "  3. Call the expansion-scout agent: it needs the risk band. It labels the uncertain tickets first, then runs python3 scripts/expansion_triggers.py --force and python3 scripts/presettle.py expansion (the one required rebuild)",
            "  4. python3 scripts/rank_actions.py",
            "  5. python3 scripts/health_status.py   (the status table), then python3 scripts/build_board.py (the page, with next steps)",
            "  6. Mark five accounts whose status you disagree with, in your own words: /feedback <account> is <state> because <your reason>",
            "     (python3 scripts/feedback_text.py). /why <account> explains any status first. These calls seed /tune-status."]
    print("\n".join(out))
    import deliver; print("\n" + "\n".join(deliver.lines(deliver.collect(day))))
    print(history_summary())

def setup_progress():
    """(company, answered, total) while set-up was chosen, answered in part and not applied; None otherwise (never fails a run)."""
    try:
        import setup_interview as si
        st = si.rj(si.STATUS, {}) or {}; d = si.load()
        if st.get("choice") == "setup" and not st.get("applied_at") and d.get("answers"):
            return (si.values(d).get("company") or "your company", sum(1 for q in si.QUESTIONS if q["id"] in d["answers"]), len(si.QUESTIONS))
    except Exception: return None
    return None

def portfolio_changed(inbox):
    """Whether the exports differ from the last /start run's (a fingerprint of every file but _derived/, kept in state/start_inbox.fingerprint)."""
    import hashlib
    h = hashlib.sha256(str(inbox.resolve()).encode())
    for p in sorted(q for q in inbox.rglob("*") if q.is_file() and "_derived" not in q.relative_to(inbox).parts):
        h.update(str(p.relative_to(inbox)).encode()); h.update(p.read_bytes())
    f = ROOT / "state/start_inbox.fingerprint"; old = f.read_text(encoding="utf-8").strip() if f.is_file() else None
    f.parent.mkdir(parents=True, exist_ok=True); f.write_text(h.hexdigest() + "\n", encoding="utf-8")
    return old != h.hexdigest()

if __name__ == "__main__":
    main()

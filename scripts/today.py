#!/usr/bin/env python3
"""The morning view: one page, in the order a CSM should look, of everything the last run left that needs a person. No model.

Usage: python3 scripts/today.py [--no-write]

It gathers what other scripts already produced (the digest's actions, the status, the drafts and their checks, held messages, the renewal
risk register, wins, possible injected instructions, what could not be assessed, and whether the run finished) and puts them in one order:
  1. Stop-the-line (kill switch, send pause, then scripts/run_status.py: a failed or interrupted ingest, an incomplete analyst review, a stopped
     scribe, the last unfinished run whatever its date (in progress or stopped), a missed working day, a stale brief; then no output for today)
  2. Since your last run (status moves, actions closed by you or by the data, parked items with their return date, earlier drafts with
     no decision, accounts that arrived or left)
  3. Waiting on you or due today (follow-ups due or overdue, parked items back today, follow-ups ahead)
  4. Accounts that need you (every Red and Yellow account with its top reason, worsening first, then risk band moves)
  5. Renewals in the next 30, 60 and 90 days, whatever the status, each with its open action or "no action" (scripts/renewals_ahead.py)
  6. The actions in today's digest, in rank order, each marked when you have already handled it ("handled today: n of m")
  7. Drafts and decks to look at (checked ones first; a draft that failed its check is listed as not ready)
  8. Held messages waiting for your decision
  9. Renewal risk register rows with no recent update
  10. Good news, possible injected instructions, and what could not be checked
  11. Where everything is (absolute paths)
It writes the same text to state/today/<date>.md (never under site/: it holds customer names). It counts and copies; it works out nothing,
changes no status, sends nothing and writes to no outside system. A source that is missing is said so, never skipped silently.
"""
import sys, textwrap
from pathlib import Path
from common import ROOT, company, today, load_json, read_jsonl
from common import plural as count_noun
import plain, draft_lib, injection, volume, loop_view, status_override
import renewals_ahead
TOP_NOTICES = 4       # the same injected line on this many accounts or more is folded into one line

def _abs(rel): return str(ROOT / rel)
def _exists(rel): return (ROOT / rel).exists()

def stop_lines(day, queue, health):
    out = []
    if _exists("state/KILL_SWITCH"): out.append("The kill switch is on (state/KILL_SWITCH). Nothing runs and nothing is written until a person removes it (this page is shown, not saved).")
    try:
        import pause
        if pause.line(): out.append(pause.line())
    except Exception: pass
    if _exists("state/SEND_PAUSE"):
        why = (ROOT / "state/SEND_PAUSE").read_text(encoding="utf-8").strip().splitlines()
        out.append("Sending is paused (state/SEND_PAUSE)" + (f": {why[0]}" if why else "") + ". A person clears it.")
    import run_status      # WI-03: a failed or interrupted ingest, an incomplete analyst review, a stopped scribe, the last unfinished run
    out += run_status.lead_lines(day)      # whatever its date, a missed working day and a stale brief, before anything else
    try:
        import run_tracker
        if not run_tracker.find(day): out.append(f"No tracked run was opened for {day}, so there is nothing to say about whether today's run finished (say /scan in this chat to start one).")
    except Exception as ex: out.append(f"The run tracker could not be read ({type(ex).__name__}).")
    if not queue: out.append("No ranked actions were found: nothing has been run yet, or the run did not reach ranking. Next: say /start (first time) or /scan in this chat.")
    elif queue.get("date") != day: out.append(f"The newest ranked actions are from {queue.get('date')}, not {day}: today's run has not reached ranking. What follows is that older output.")
    if health and health.get("date") != day: out.append(f"The newest account statuses are from {health.get('date')}, not {day}.")
    return out

ATTENTION_MAX = 15      # lines of Red and Yellow accounts before "and N more"

def attention_lines(queue, health):
    """Every Red and every Yellow account with its top reason (the status's own words), Red and worsening accounts first, at most
    ATTENTION_MAX lines and then "and N more"; then every account whose risk band moved today (R-BAND notices) that is not already listed.
    Band notices of a first scored run (the notice's first_run field, from the score file) are said once, as one line, not once per account."""
    out = []; listed = set()
    accts = (health or {}).get("accounts") or {}
    ovs = status_override.from_health(health) if health else {}      # the CSM's own calls, beside the computed status (scripts/status_override.py)
    need = [(aid, v) for aid, v in accts.items() if v.get("status") in ("red", "yellow")]
    need.sort(key=lambda kv: (not (kv[1].get("status") == "red" or kv[1].get("direction") == "worsening"), kv[1].get("status") != "red", kv[1].get("account_name", "")))
    more = need[ATTENTION_MAX:]; need = need[:ATTENTION_MAX]
    for aid, v in need:
        why = (v.get("why") or [""])[0]
        worse = " Worsening." if v.get("direction") == "worsening" else ""
        out.append(f"{v.get('account_name', aid)} ({str(v.get('segment', '')).replace('_', ' ')}): {v.get('label', str(v.get('status', '')).capitalize())}.{worse} {plain.summary(why)}".rstrip() + (f" Your call: {status_override.line(v['status'], ovs[aid])}" if aid in ovs else ""))
        listed.add(aid)
    if more:
        out.append(f"and {len(more)} more: ask me in chat for the full status list"); listed.update(aid for aid, _ in more)
    for aid, v in sorted(accts.items(), key=lambda kv: kv[1].get("account_name", "")):
        if aid in ovs and aid not in listed:      # a call on an account that is not Red or Yellow
            out.append(f"{v.get('account_name', aid)} ({str(v.get('segment', '')).replace('_', ' ')}): {status_override.line(v['status'], ovs[aid])}"); listed.add(aid)
    first = []
    for n in (queue or {}).get("notices") or []:
        if n.get("trigger_id") != "R-BAND": continue
        txt = plain.notice_text(n)
        if n.get("first_run"): first.append(n.get("account_name", n.get("account_id"))); continue
        if n.get("account_id") in listed: continue
        out.append(f"{n.get('account_name', n.get('account_id'))}: {txt}")
    if first: out.append(f"First run, so no risk band moved: {count_noun(len(first), 'account')} got their first band ({', '.join(first)}).")
    for aid, v in sorted(accts.items(), key=lambda kv: kv[1].get("account_name", "")):      # held because a source went stale or missing: never read as a move
        if v.get("stale_hold"): out.append(f"{v.get('account_name', aid)}: held at {v.get('label')} ({v['stale_hold'].get('note') or 'stale, direction unknown'}). {(v.get('why') or [''])[0]}".rstrip())
    na = sorted(((aid, v) for aid, v in accts.items() if v.get("status") == "not_assessed"),
                key=lambda kv: (not ((kv[1].get("derived_flag") or {}).get("flags")), kv[1].get("account_name", "")))
    if na:
        out.append(f"Not assessed ({count_noun(len(na), 'account')}): no status yet, so none of them is Green. The ones your file flags come first (derived from your file, not a risk assessment).")
        for aid, v in na[:NA_SHOWN]:
            d = v.get("derived_flag") or {}
            out.append(f"{v.get('account_name', aid)}: Not assessed ({', '.join(v.get('reasons') or []) or 'no reason recorded'})" + (f". {d['text']}" if d.get("text") else ""))
        if len(na) > NA_SHOWN: out.append(f"and {count_noun(len(na) - NA_SHOWN, 'more Not assessed account')}: see the board, or ask me in chat for the full status list")
    return out

NA_SHOWN = 10

def attention_empty(health):
    """What section 2 says when it lists nothing: 'No account is Red' only when a status was really worked out."""
    from common import nothing_ingested
    if nothing_ingested():
        demo = (company() or {}).get("profile") == "dummy"
        return ("Nothing ingested yet: no account has been read, so no account has a status (not Red, not Green). Next: "
                + ("say /start in this chat with your own customer list, or /scan to build the demo's fictional run." if demo else "say /start in this chat with your customer file."))
    if not health: return "No status has been worked out yet (say /scan in this chat), so nothing can be said about Red accounts."
    return "No account is Red or Yellow and no risk band moved."

def renewal_lines(queue, health):
    """Renewals in the next 30, 60 and 90 days, whatever the status (scripts/renewals_ahead.py; no model)."""
    try: return renewals_ahead.lines(queue, health)
    except Exception as ex: return [f"Renewals could not be listed ({type(ex).__name__}); ask me in chat to list the renewals."]

def review_disagreement_lines(day):
    """WI-14: two independent reviews of a status-changing decision or a white-glove draft disagreed (scripts/second_review.py)."""
    try:
        import second_review
        return [f"Two reviews disagree. {l}" for l in second_review.lines(day)]
    except Exception as ex: return [f"The second-review record could not be read ({type(ex).__name__}): ask me in chat to show the second reviews."]

def action_lines(queue, day=None):
    out = []; shown = plain.top_actions(queue, n=99)
    drafts = draft_lib.draft_summaries(str(day or today().isoformat()))      # each draft under its action, by account name and recipient (WI-31)
    try: done = loop_view.handled_today(queue, day or today().isoformat())
    except Exception: done = {}
    hit = [a for a in shown if a.get("action_id") in done]
    if hit: out.append(f"Handled today: {len(hit)} of {len(shown)} (marked below).")
    for a in shown:
        r = plain.renewal(a["account_id"]) if a.get("account_id") else None
        ren = f" Renewal: {plain.renewal_text(r)}." if r and plain.renewal_text(r) else ""
        extra = (f" Carried from {a['carried_from']}: open then, not in that day's digest." if a.get("carried_from") else "") + \
                (f" Outside the daily and weekly limits: {a['budget_exempt']}." if a.get("budget_exempt") else "")
        mark = f"[{done[a['action_id']]}] " if a.get("action_id") in done else ""
        earlier = f" Note: {a['csm_earlier']}." if a.get("csm_earlier") else ""
        out.append(f"#{a.get('rank')} {mark}{a.get('account_name')} ({a.get('severity')}): {plain.verb(a.get('play'), a)}. {plain.summary(a.get('summary', ''))}{ren}{extra}{earlier}"
                   + (f"\n{a['ranked_because']}." if a.get("ranked_because") else ""))      # the one final order: why it is here, with status, severity, segment and ARR (final_order.py)
        out += [f"    {s['kind']} to {s['recipient_name']}: {s['verdict_words']} {count_noun(len(s['must_check']), 'thing')} to check first. Open: {_abs(_ready(s))}" for s in drafts.get(a.get("action_id"), [])]
    queued = sum(1 for a in (queue or {}).get("actions", []) if a.get("state") == "open" and not a.get("in_digest"))
    if queued: out.append(f"and {queued} more open {'action is' if queued == 1 else 'actions are'} queued behind these (not in today's digest). To see the next 10, say 'show the next 10 actions'.")
    return out

def _ready(s):
    """The draft's one-screen page (scripts/ready_view.py) when it was built, else the draft file itself."""
    r = str(Path(s["path"]).parent / "ready" / s["ready_name"])
    return r if (ROOT / r).is_file() else s["path"]

def draft_lines(day):
    d = ROOT / f"drafts/{day}"; ready, notready = [], []
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        if p.name.endswith(".plan.md"): continue
        rel = f"drafts/{day}/{p.name}"
        if p.name.endswith(".prep.md"): ready.append(f"Prep sheet: {_abs(rel)}"); continue
        v = plain.verdict_text(rel); label = plain.draft_label(rel)
        who = ""
        s = draft_lib.draft_summary(p)
        if s: who = f" for {s['account_name']}, to {s['recipient_name']}"; rel = _ready(s)
        why = plain.hold_reason(rel)
        (ready if v == "checked" else notready).append(f"{label}{who}: {_abs(rel)}" + ("" if v == "checked" else f" (HELD, not for sending now: {why}. It is accurate, but timing is yours to judge; nothing is filed or sent)" if why else f" (not ready: {v})"))
    decks = []
    dk = ROOT / f"decks/{day}"
    for x in sorted(dk.glob("*.pptx")) if dk.is_dir() else []:
        if x.name.endswith(".csm.pptx"): continue
        aid = x.name.split("-")[0]
        for k in plain.decks_for(day, aid):
            if k["pptx"].endswith(x.name): decks.append(f"{k['label']}: {_abs(k['pptx'])}" + (" (held for you; no deck is sent)" if k["ready"] else " (not ready)"))
    return ready + notready + decks

def held_lines():
    import held      # the one held list (held.py): the board and held_help.py read the same one
    return held.lines()

def register_lines(day):
    """The register the board shows (risk_register.current: built from today's files, the same rows as the file the command writes), so /today and
    the board never disagree about whether there is one (UI-021); then each stale row with how to update it."""
    import risk_register
    try: r, note = risk_register.current(day)
    except Exception as ex: r, note = None, f"could not be read ({type(ex).__name__})"
    if r is None: return [risk_register.count_line(None, note)]
    stale = [x for x in r.get("rows") or [] if x.get("stale")]
    out = [risk_register.count_line(r)]
    for x in stale:
        why = (x.get("stale_reason") or "no recent update").capitalize(); name = x.get("account_name")
        out.append(f"{name}: {x.get('renewal_text') or 'renewal not available'}. {why}. Tell me in chat, for example: say \"{name} plan is <your plan>, owner me, due <date>\" and I record it for you.")
    return out

def good_news_lines(queue):
    return [f"{w.get('account_name', w.get('account_id'))}: {plain.win_news(w)}" for w in plain.wins_shown(queue)] if queue else []

def injection_lines(day):
    try:
        ns = injection.notices(day); key = lambda n: (n["kind"], n["quote"]); count = {}
        for n in ns: count[key(n)] = count.get(key(n), 0) + 1
        folded = [n for n in ns if count[key(n)] >= TOP_NOTICES]; single = [n for n in ns if count[key(n)] < TOP_NOTICES]
        out = [f"{n['account_name']}: {injection.line(n)}" for n in single] + volume.group_identical(
            [(n["account_name"], f"{n['kind']}, \"{n['quote']}\" (possible injected instruction, not followed; it changed no status)") for n in folded], TOP_NOTICES)
        risk = load_json(f"state/risk/{day}.json") or {}
        try:      # the CSM's own notes held at /log (WI-22): said here in chat words, so she can look at them and re-word one she meant
            import csm_notes; out += csm_notes.held_lines(day)
        except Exception as ex: out.append(f"Your held notes could not be read ({type(ex).__name__}); ask me to list your notes.")
        out += [f"{v['account_name']}: {count_noun(len(v['held_by_injection']), 'downgrade')} rested on a flagged line and were not applied; confirm with the customer." for v in (risk.get("accounts") or {}).values() if v.get("held_by_injection")]
        return out + [injection.DETECTION_NOTE] if out else out
    except Exception as ex: return [f"Possible injected instructions could not be read ({type(ex).__name__}); check the board."]

def not_assessed_lines(queue):
    out = list((queue or {}).get("not_assessed") or [])
    if (queue or {}).get("waiting"): out.append(str(queue["waiting"]))
    try:
        import health_status
        cov = health_status.coverage_info()
    except Exception: cov = None
    if cov:
        out.append(f"Coverage: {cov['text']} ({cov['full']} in full, {cov['limited']} with limits); every Green rests on these only.")
        out += [f"{r['text']}. {r['action']}" for r in cov["reasons"]]
    dc = load_json("state/data_checks.json") or {}      # the board's Data checks, said here too (UI-021): same file, same day
    if dc.get("date") == ((queue or {}).get("date") or today().isoformat()):
        out += [f"Data check: {c.get('text')} (fix in: {c.get('fix_in') or 'not available'})" for c in dc.get("checks") or []]
    caps = ROOT / "state/capabilities.md"
    out.append(f"Use cases not assessed because a field is missing: see {caps}" if caps.is_file() else "What can be assessed is not known yet: no data has been read. Say /start (or /scan) in this chat.")
    return out

def where_lines(day):
    items = (("Board", "site/board.html"), ("Weekly page", "site/weekly.html"), ("Digest", f"outbox/slack/{day}/digest.md"),
             ("Drafts folder", f"drafts/{day}"), ("Decks folder", f"decks/{day}"), ("Risk register", f"state/risk_register/{day}.json"))
    # a file:// link the CSM can click (the path is shown in the link text too)
    return [f"{k}: [{rel}](file://{_abs(rel)})" for k, rel in items if _exists(rel)]

def _safe(f, *a):
    try: return f(*a)
    except Exception as ex: return [f"This part could not be read ({type(ex).__name__}): see actions/history.jsonl and actions/runs/."]

def build(day=None):
    """[(heading, [lines], empty_text)], in the order of the morning. Pure reading."""
    day = day or today().isoformat()
    queue = load_json("actions/queue.json"); health = load_json(f"state/health/{day}.json")
    if health is None:      # the newest status on file, said so under "stop"
        from pathlib import Path
        files = sorted((ROOT / "state/health").glob("*.json")) if (ROOT / "state/health").is_dir() else []
        health = load_json(f"state/health/{files[-1].name}") if files else None
    sections = [
        ("Before anything else", stop_lines(day, queue, health), "Nothing is stopped: the run finished or no run is open, and no switch is on."),
        ("Since your last run", _safe(loop_view.since_lines, day, queue), "No earlier run on record, so nothing to compare with yet."),
        ("Waiting on you or due today", _safe(loop_view.waiting_lines, day), "Nothing is waiting: no follow-up is due and nothing parked comes back today."),
        ("Accounts that need you", attention_lines(queue, health) + review_disagreement_lines(day), attention_empty(health)),
        ("Renewals in the next 30, 60 and 90 days", renewal_lines(queue, health), "No renewal date on record falls in the next 90 days."),
        ("Today's actions, in order", action_lines(queue, day), "No open action is in today's digest."),
        ("Drafts and decks to look at", draft_lines(day), "No drafts or decks were filed for today."),
        ("Held messages waiting for your decision", held_lines(), "No held message is waiting."),
        ("Renewal risk register: rows with no recent update", register_lines(day), "Every enrolled row has a recent update, or no account is enrolled."),
        ("Good news", good_news_lines(queue), "No good news in today's digest."),
        ("Possible injected instructions (orders to an AI in your data; not followed; phrase list may miss some)", injection_lines(day), "None found. " + injection.DETECTION_NOTE),
        ("What could not be checked", not_assessed_lines(queue), "Nothing was reported as not assessed."),
        ("Where everything is", where_lines(day), "Nothing has been produced yet."),
    ]
    return day, sections

WIDTH = 100      # lines stay under about 110 characters so the view reads in a chat pane and on a phone (a path or command that cannot be broken goes on its own line)

def wrap(line, first="- ", rest="  "):
    parts = line.split("\n"); out = []
    for i, p in enumerate(parts):
        import linewrap      # a copyable command stays on one line
        out += linewrap.unkeep(textwrap.wrap(linewrap.keep(p), WIDTH, initial_indent=first if i == 0 else rest, subsequent_indent=rest, break_long_words=False, break_on_hyphens=False)) or [first.rstrip()]
    return out

def render(day, sections):
    cfg = company() or {}
    out = [f"# Stuey · This morning, {day}" + (" (fictional demo data)" if cfg.get("profile") == "dummy" else ""), ""]
    if cfg.get("profile") == "quick_start": out[1:1] = ["", "Your own customer list on the demo's set-up: wording, thresholds and competitors are still the demo's until /setup."]      # WI-01
    import run_date      # WI-05: say once where "today" comes from, so a pinned demo date never looks like a wrong count
    out[2:2] = wrap(run_date.line(), first="", rest="") + [""]
    try:      # how old this view is, first of all (scripts/schedule.py counts the days; WI-56)
        import schedule; out += wrap(schedule.last_scan_line(day), first="", rest="") + [""]
    except Exception as ex: out += [f"Last scan: could not be read ({type(ex).__name__}).", ""]
    for i, (h, lines, empty) in enumerate(sections, 1):
        out.append(f"## {i}. {h}")
        out += [w for l in lines for w in (wrap(l.strip(), first="  - ", rest="    ") if l.startswith("    ") else wrap(l))] if lines else wrap(empty)      # an indented line sits under the one before it (WI-31)
        out.append("")
    out.append("Nothing here was sent, and no status was changed to make this view.")
    return "\n".join(out) + "\n"

def main():
    day, sections = build(); text = render(day, sections)
    import common
    if "--no-write" not in sys.argv and not common.kill_switch_file().exists():      # the kill switch is on: show the page, write nothing (UAT EC F18)
        p = ROOT / f"state/today/{day}.md"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0

if __name__ == "__main__":
    if any(a in ("-h", "--help") for a in sys.argv[1:]): sys.exit(__doc__)
    sys.exit(main())

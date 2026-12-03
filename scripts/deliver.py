#!/usr/bin/env python3
"""The "Your week is ready" block: where everything this run made is, with absolute paths and counts only. No model.

Usage: python3 scripts/deliver.py [--no-write]

Prints a short plain block the CSM can click or paste from: the weekly page, the board, the digest, the drafts folder (how many
customer drafts, internal notes and prep sheets, and how many passed the evidence check), decks, and what was parked or rehearsed.
It also writes the same facts to state/delivery/<date>.json for a later front end. Only what was made is listed (nothing says "not produced").
It prints counts and paths only: never an account name, a figure or a line of a draft. It sends and writes nothing outward.
"Your week is ready" is said only when today's tracked run reached this step with every earlier step settled and nothing failed, went stale
or stopped (scripts/run_status.py). Otherwise the block opens with "Not ready yet" and the reasons, then lists what is there so far (WI-03).
"""
import html, json, sys
from pathlib import Path
from common import ROOT, company, today, load_json
import draft_lib, plain

NONE = "not produced this run"

def _p(rel): return str(ROOT / rel)
def _file(rel): return _p(rel) if (ROOT / rel).is_file() else None

def counts(day):
    """Counts for the day, read from the files the run left. Nothing is worked out beyond counting files and lines."""
    d = ROOT / f"drafts/{day}"; cust = notes = preps = passed = checkable = failed = 0
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        if p.name.endswith(".plan.md"): continue
        rel = f"drafts/{day}/{p.name}"
        if p.name.endswith(".prep.md"): preps += 1
        else:
            try: h, _ = draft_lib.parse_draft(p); internal = draft_lib.is_internal_note(h)
            except Exception: internal = False
            if internal: notes += 1
            else: cust += 1
        if p.name.endswith(".prep.md"): continue      # prep sheets are never sent to the evidence-verifier
        v = plain.verdict_text(rel); checkable += 1; passed += v == "checked"; failed += v == "failed check"
    dk = ROOT / f"decks/{day}"; decks = 0; by_kind = {k: 0 for k in plain.DECK_LABELS}; pdfs = ready = 0
    for x in sorted(dk.glob("*.pptx")) if dk.is_dir() else []:
        if x.name.endswith(".csm.pptx"): continue      # the CSM's copy is never counted as a deck to hand on
        decks += 1; spec = load_json(f"decks/{day}/{x.name[:-5]}.deck.json") or {}; k = spec.get("kind") or "engagement"
        by_kind[k if k in by_kind else "engagement"] += 1; pdfs += x.with_suffix(".pdf").is_file()
        ready += plain._deck_verdict(day, f"decks/{day}/{x.name[:-5]}.deck.json") == "checked"
    ob = ROOT / "outbox"
    alerts = sum(1 for f in (ob / "slack" / day).glob("*.md") if not f.name.startswith("digest")) if ob.is_dir() else 0      # digest.md and the weekly plan's digest.weekly.md are not alerts
    emails = len(list((ob / "email" / day).glob("*.md"))) if ob.is_dir() else 0; msgs = alerts + emails
    sh = ROOT / f"state/shadow/{day}.jsonl"; rehearsed = sum(1 for l in sh.read_text(encoding="utf-8").splitlines() if l.strip()) if sh.is_file() else 0
    return {"customer_drafts": cust, "internal_notes": notes, "prep_sheets": preps, "checked_total": checkable, "passed_check": passed, "failed_check": failed, "not_checked": checkable - passed - failed, "decks": decks, "decks_by_kind": by_kind, "decks_pdf": pdfs, "decks_checked": ready,
            "messages_parked": msgs, "slack_alerts": alerts, "email_drafts": emails, "writes_rehearsed": rehearsed}

def deck_kind_words(c):
    """"2 review, 1 meeting": only the kinds there are, in the CSM's words. Counting only."""
    return ", ".join(f"{n} {k.replace('_', '-')}" for k, n in (c.get("decks_by_kind") or {}).items() if n) or "none"

def check_words(c):
    """The evidence-check result over customer drafts and internal notes only; prep sheets are not checked."""
    t = c["checked_total"]
    if not t: return "no emails or notes to check; prep sheets are not checked"
    if c["passed_check"] == t: return f"{c['passed_check']} of {t} emails and notes passed the evidence check; prep sheets are not checked"
    bits = [f"{c['failed_check']} failed" if c["failed_check"] else "", f"{c['not_checked']} not checked yet" if c["not_checked"] else ""]
    return f"{c['passed_check']} of {t} emails and notes passed the evidence check ({', '.join(b for b in bits if b)}); prep sheets are not checked"

def parked_words(c, dummy=True):
    """Only what there is: parked messages, rehearsed writes (to the CSM's own tool, by name), or one line saying there was nothing."""
    nothing = "nothing sent" if dummy else "not sent"      # a parked message is by definition not sent
    tool = plain.tool_word("cs")
    parts = [f"{c[k]} {w}" for k, w in (("slack_alerts", "Slack alerts"), ("email_drafts", "email drafts")) if c.get(k)]
    out = []
    if parts: out.append(f"Parked, {nothing}: {', '.join(parts)}.")
    if c.get("writes_rehearsed"): out.append(f"Rehearsed, nothing written: {c['writes_rehearsed']} " + (f"writes to {tool}" if tool.startswith("your ") else f"{tool} writes") + ".")
    return " ".join(out) or f"Nothing was parked and no writes were rehearsed ({nothing})."

def sent_words():
    cfg = company() or {}
    return "nothing was sent" if cfg.get("profile") == "dummy" else "sending follows config/permissions.json; see the digest"

def not_ready(day):
    """Why this run's output is not a finished week, in plain lines; empty when it is. A fresh copy, a quick start or first board (no tracked
    run), a run that has not reached its last step, a failed or interrupted ingest, a missing analyst batch, a stopped scribe, stale data,
    a stale brief and an older run that never finished each stop "Your week is ready"."""
    from common import nothing_ingested
    import run_status, run_tracker
    out = []
    if nothing_ingested(): out.append("Nothing has been ingested yet: no account has been read.")
    out += run_status.lead_lines(day, runs=False)
    runs = {m: run_tracker.load(day, m) for m in run_tracker.MODES}      # each mode read by name, never "the newest file"
    runs = {m: r for m, r in runs.items() if isinstance(r, dict) and isinstance(r.get("steps"), dict)}
    at = {m: run_tracker.blocking(r, run_tracker._ids(m)[-1]) for m, r in runs.items()}      # None: settled up to its last step (the one deliver runs in)
    if not runs:
        out.append(f"No tracked run for {day}: the analysts, drafts and checks are not known to have run (a first board or a quick start is not a reviewed week).")
    elif all(at.values()):
        out += [f"The {m} run of {day} has not finished: it is at '{b}' ({run_tracker._label(m, b)})." for m, b in at.items()]
    out += [l for l in run_tracker.unfinished_lines(day) if not any(l.startswith(f"The {m} run of {day} ") for m in run_tracker.MODES)] + run_tracker.missed_day_lines(day)
    h = load_json(f"state/health/{day}.json")
    if h is None and not nothing_ingested(): out.append(f"No account status was worked out for {day} (python3 scripts/health_status.py): what is listed may be older.")
    return list(dict.fromkeys(out))

def collect(day):
    c = counts(day); d = ROOT / f"drafts/{day}"; dk = ROOT / f"decks/{day}"
    made = lambda ok, v: v if ok else None
    return {"schema": "csm.delivery/1", "date": day, "fictional": (company() or {}).get("profile") == "dummy", "counts": c,
            "weekly_page": _file("site/weekly.html"), "board": _file("site/board.html"), "digest": _file(f"outbox/slack/{day}/digest.md"), "weekly_digest": _file(f"outbox/slack/{day}/digest.weekly.md"),
            "drafts_folder": made(d.is_dir() and any(d.glob("*.md")), str(d)), "decks_folder": made(c["decks"], str(dk)),
            "outbox_folder": made(c["messages_parked"], _p(f"outbox/email/{day}")), "shadow_file": _file(f"state/shadow/{day}.jsonl"),
            "sent_note": sent_words(), "not_produced": NONE, "not_ready": not_ready(day)}

def lines(d):
    """Only what this run produced, with absolute paths; nothing lists a thing that does not exist. The weekly page is listed when site/weekly.html exists."""
    c = d["counts"]; out = []
    for label, key in (("Weekly page:", "weekly_page"), ("Board:", "board"), ("Digest:", "digest"), ("Weekly digest:", "weekly_digest")):
        if d.get(key): out.append(f"  {label:<13} {d[key]}")
    if d["drafts_folder"]:
        out.append(f"  Drafts:       {d['drafts_folder']}")
        out.append(f"                {c['customer_drafts']} customer drafts, {c['internal_notes']} internal notes, {c['prep_sheets']} prep sheets")
        out.append(f"                {check_words(c)}")
    if d["decks_folder"]:
        out.append(f"  Decks:        {d['decks_folder']} ({c['decks']} deck{'s' if c['decks'] != 1 else ''}: {deck_kind_words(c)})")
        out.append(f"                {c['decks_checked']} of {c['decks']} passed the evidence check; {c['decks_pdf']} with a PDF. Held for you: no deck is sent.")
    if d["outbox_folder"] or d["shadow_file"]:
        out.append(f"  Parked:       {parked_words(c, d['fictional'])}")
        out.append("                " + "; ".join(x for x in (f"outbox {d['outbox_folder']}" if d["outbox_folder"] else "", f"rehearsal {d['shadow_file']}" if d["shadow_file"] else "") if x))
    why = d.get("not_ready") or []
    head = [f"Not ready yet (run date {d['date']}): {why[0]}"] + [f"  Also: {w}" for w in why[1:]] if why else []
    if not out: return head + [f"Nothing produced yet for run date {d['date']}. The weekly page, board and digest are made by python3 scripts/weekly_page.py, scripts/build_board.py and scripts/scribe.py."]
    if why: return head + ["What is there so far (not a finished week):"] + out
    return [f"Your week is ready (run date {d['date']})"] + out

def strip_html(day):
    """The "Delivery" strip at the bottom of the weekly page and the board: counts only, no names, no paths."""
    d = collect(day); c = d["counts"]; e = html.escape
    items = [f"{c['customer_drafts']} customer drafts", f"{c['internal_notes']} internal notes", f"{c['prep_sheets']} prep sheets", f"{c['passed_check']} of {c['checked_total']} passed the evidence check",
             f"{c['decks']} decks" + (f" ({deck_kind_words(c)}; {c['decks_checked']} passed the evidence check)" if c["decks"] else ""), parked_words(c, d["fictional"]).rstrip(".")]
    return ('<section class="delivery" aria-labelledby="h-del" data-delivery><h2 id="h-del" style="font-size:20px;margin:0 0 10px">Delivery</h2>'
            f'<p class="muted" style="font-size:14px">As of {e(day)}: ' + "; ".join(e(i) for i in items) + '. The full list of paths is printed at the end of each run (python3 scripts/deliver.py).</p></section>')

def main():
    day = today().isoformat(); d = collect(day)
    if "--no-write" not in sys.argv:
        dest = ROOT / f"state/delivery/{day}.json"; dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
    print("\n".join(lines(d)))
    return 0

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    sys.exit(main())

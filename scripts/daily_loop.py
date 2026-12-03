#!/usr/bin/env python3
"""What the CSM decided yesterday still counts today: the memory between one run and the next. No model.

The CSM's decisions on ranked actions are rows in actions/history.jsonl (written only by scripts/feedback.py). The latest
row per account and trigger is the one that counts; a "withdrawn" row takes the one before it back. Ranking
(scripts/rank_actions.py) asks this module, for each of today's actions, whether the CSM already closed it:

  done, sent_unchanged, sent_edited   closed until the signal clears and fires again, or its severity rises
  dismissed                           closed for ranking.dismiss_days (default 14) days, or until the date the CSM gave
  snoozed                             closed until the date the CSM gave (snooze_until)
  wrong                               closed until the evidence changes (a record that was not there when the CSM said wrong)
                                      or the severity rises; when it comes back the action says "you said wrong on <date>: <reason>"
A decision on a lead action also covers the actions the account review folded into it that day.
A rise in severity always reopens an action, whatever the decision: nothing more urgent stays closed.

Each ranking run leaves a small record of what it ranked (actions/runs/<date>.json), so "the signal cleared" can be read from
the runs before today, a digest number from an earlier day can be found again, and /today can say what changed since the last run.
Decisions and run records are read under today's id of each account (scripts/account_links.py): a renamed or re-keyed account keeps
its decisions and parked dates once the link is known (the same name under a new id, or the CSM's "<A> and <B> are the same customer").
Usage: python3 scripts/daily_loop.py [--help]     prints the decisions that count today, one line each
"""
import json, re, sys
from datetime import date, timedelta
from common import ROOT, today, load_json, read_jsonl

HISTORY = "actions/history.jsonl"
RUNS = "actions/runs"
SEV = ["info", "low", "medium", "high"]
DONE_LIKE = ("done", "sent_unchanged", "sent_edited")
DECISIONS = DONE_LIKE + ("dismissed", "wrong", "snoozed", "withdrawn")
WORDS = {"done": "marked it done", "sent_unchanged": "sent its draft unchanged", "sent_edited": "sent its draft with edits", "dismissed": "dismissed it",
         "wrong": "said it was wrong", "snoozed": "parked it", "withdrawn": "took it back"}
DISMISS_DAYS = 14


def rec_date(r):
    return str(r.get("run_date") or r.get("date") or str(r.get("at") or "")[:10])


def short(d):
    """'2026-11-14' -> '14 Nov'. A value that is not a date is returned as it is."""
    try: x = date.fromisoformat(str(d)); return f"{x.day} {x.strftime('%b')}"
    except ValueError: return str(d)


def history():
    """The decision rows, each under today's id of its account: a renamed or re-keyed account keeps its decisions (scripts/account_links.py)."""
    rows = read_jsonl(HISTORY)
    try:
        import account_links
        return [account_links.rekey(r) for r in rows]
    except Exception: return rows


def latest(rows=None, upto=None):
    """{(account id, trigger id): the row that counts}. A row on a lead covers its folded actions (marked via_lead); a later row on the
    folded action itself replaces that. A withdrawn row takes back only the decision it names (the newest one on that key): the decision
    before it, if there is one, counts again. The rows are replayed per key, oldest first."""
    stack = {}
    for r in rows if rows is not None else history():
        if upto and rec_date(r) > upto: continue
        if not r.get("account_id") or not r.get("trigger_id"): continue
        keys = [((r["account_id"], r["trigger_id"]), r)] + [((r["account_id"], f["trigger_id"]), {**r, "trigger_id": f["trigger_id"], "action_id": f.get("action_id"), "via_lead": r.get("action_id")})
                                                               for f in r.get("folded") or [] if f.get("trigger_id")]
        for k, row in keys:
            st = stack.setdefault(k, [])
            if r.get("csm_decision") == "withdrawn":
                if st: st.pop()
            else: st.append(row)
    return {k: st[-1] for k, st in stack.items() if st}


def latest_by_action(rows=None):
    """{action id: the row that counts for that exact action}. A withdrawn row takes back only the newest decision; the one before counts again."""
    stack = {}
    for r in rows if rows is not None else history():
        a = r.get("action_id")
        if not a: continue
        st = stack.setdefault(a, [])
        if r.get("csm_decision") == "withdrawn":
            if st: st.pop()
        else: st.append(r)
    return {a: st[-1] for a, st in stack.items() if st}


def evidence_keys(evidence):
    """The records behind an action, without dates (a metric reading carries a new date every day; a new call or ticket is a new record)."""
    return sorted({f"{e.get('source')}|{e.get('record_id')}" for e in evidence or [] if isinstance(e, dict)})


# ---------------------------------------------------------------- run records

def run_dates(before=None):
    d = ROOT / RUNS
    out = sorted(p.stem for p in d.glob("*.json")) if d.is_dir() else []
    return [x for x in out if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x) and (before is None or x < before)]


def load_run(d):
    """One run record; each action under today's id of its account (scripts/account_links.py), so a re-keyed account's streak goes on."""
    r = load_json(f"{RUNS}/{d}.json") or {}
    try:
        import account_links
        if account_links.links() and r.get("actions"): r = {**r, "actions": [account_links.rekey(a) for a in r["actions"]]}
    except Exception: pass
    return r


def save_run(day, acts):
    """One small record of what this run ranked (every action, whatever its state). A rerun the same day replaces it."""
    rows = [{"action_id": a["action_id"], "account_id": a["account_id"], "account_name": a.get("account_name"), "segment": a.get("segment"),
             "trigger_id": a["trigger_id"], "play": a.get("play"), "severity": a.get("severity"), "rank": a.get("rank"), "state": a.get("state"),
             "in_digest": bool(a.get("in_digest")), "summary": a.get("summary"), "folded_into": a.get("folded_into"),
             "folded": [{"action_id": f.get("action_id"), "trigger_id": f.get("trigger_id")} for f in a.get("folded") or []],
             "evidence_keys": evidence_keys(a.get("evidence"))} for a in acts]
    p = ROOT / RUNS / f"{day}.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"date": day, "actions": rows}, indent=1) + "\n", encoding="utf-8")
    return p


def streak_starts(keys, day):
    """{key: the first run date of the unbroken stretch of runs, up to today, in which the key was ranked}. None when it was there in every
    run on record (the start is before the records), or when there is no earlier run at all (nothing can be said, so nothing reopens)."""
    dates = run_dates(before=day)
    seen = {d: {(a["account_id"], a["trigger_id"]) for a in load_run(d).get("actions") or []} for d in dates}
    out = {}
    for k in keys:
        start = day
        for d in reversed(dates):
            if k in seen[d]: start = d
            else: break
        else:
            start = None
        out[k] = start
    return out


def find_action(action_id):
    """The action row from today's queue, else from the run record of the day its id names."""
    q = load_json("actions/queue.json") or {}
    a = next((x for x in q.get("actions") or [] if x.get("action_id") == action_id), None)
    if a: return a
    m = re.search(r"(\d{4}-\d{2}-\d{2})$", str(action_id))
    if m: return next((x for x in load_run(m.group(1)).get("actions") or [] if x.get("action_id") == action_id), None)
    return None


def digest_number(n, d):
    """The action shown as #n in the digest of day d (from that day's run record): None when there is none."""
    return next((x for x in load_run(d).get("actions") or [] if x.get("in_digest") and str(x.get("rank")) == str(n)), None)


def drafts_for(action_id):
    """Draft files whose header names this action (drafts/<day>/*.md, action_ids)."""
    out = []
    for p in sorted((ROOT / "drafts").glob("*/*.md")) if (ROOT / "drafts").is_dir() else []:
        try:
            m = re.match(r"\s*```json\s*\n(.*?)\n```", p.read_text(encoding="utf-8"), re.S)
            h = json.loads(m.group(1)) if m else {}
        except (ValueError, OSError): continue
        if action_id in (h.get("action_ids") or []): out.append(p)
    return out


# ---------------------------------------------------------------- the decision against today's action

def verdicts(acts, now, rk=None, rows=None):
    """{action id: ("closed", reason) | ("open", note)} for today's actions that have a CSM decision. Pure reading."""
    day = now.isoformat() if hasattr(now, "isoformat") else str(now)
    dmax = int(((rk or {}).get("dismiss_days")) or DISMISS_DAYS)
    dec = latest(rows, upto=day)
    if not dec: return {}
    starts = streak_starts({(a["account_id"], a["trigger_id"]) for a in acts if (a["account_id"], a["trigger_id"]) in dec}, day)
    out = {}
    for a in acts:
        k = (a["account_id"], a["trigger_id"]); r = dec.get(k)
        if not r: continue
        d = rec_date(r); when = short(d); word = WORDS.get(r["csm_decision"], r["csm_decision"])
        why = str(r.get("note") or "").strip()
        lead = f" (on the lead action it was folded into)" if r.get("via_lead") else ""
        was = r.get("severity")
        if was in SEV and a.get("severity") in SEV and SEV.index(a["severity"]) > SEV.index(was):
            out[a["action_id"]] = ("open", f"you {word} on {when}{lead} at {was} severity; it is now {a['severity']}" + (f" (your note: {why[:120]})" if why else ""))
            continue
        c = r["csm_decision"]
        if c in DONE_LIKE:
            s = starts.get(k)
            if s is not None and s > d:
                out[a["action_id"]] = ("open", f"you {word} on {when}{lead}; the signal cleared and has fired again")
            else:
                out[a["action_id"]] = ("closed", f"you {word} on {when}{lead}: closed until the signal clears and fires again, or gets more severe")
        elif c in ("dismissed", "snoozed"):
            until = r.get("snooze_until") or ((date.fromisoformat(d) + timedelta(days=dmax)).isoformat() if c == "dismissed" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) else None)
            if until and day < until:
                out[a["action_id"]] = ("closed", f"you {word} on {when}{lead}: parked until {short(until)}")
            else:
                out[a["action_id"]] = ("open", f"you {word} on {when}{lead}" + (f"; it came back on {short(until)}" if until else ""))
        elif c == "wrong":
            had = set(r.get("evidence_keys") or []); now_keys = set(evidence_keys(a.get("evidence")))
            if had and not now_keys <= had:
                out[a["action_id"]] = ("open", f"you said wrong on {when}{lead}" + (f": {why[:160]}" if why else "") + "; new evidence has come in since")
            else:
                out[a["action_id"]] = ("closed", f"you said wrong on {when}{lead}" + (f" ({why[:120]})" if why else "") + ": closed until the evidence changes")
    return out


# ---------------------------------------------------------------- dates in the CSM's words (the script does the date maths, never the model)

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "a couple of": 2, "couple of": 2, "few": 3, "a few": 3}
MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"


def _month_first(m, day):
    y = day.year if m > day.month else day.year + 1
    return date(y, m, 1)


def _add_months(d, n):
    m = d.month - 1 + n; y = d.year + m // 12; m = m % 12 + 1
    import calendar
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def when(text, day):
    """(date, the words it was read from) for the first date phrase in the text, relative to the run date; (None, '') when there is none.
    Understands 2027-01-05, 5 Jan, Jan 5, January (the 1st of the next January), tomorrow, next week, next month, a weekday (the next one),
    in/for N days|weeks|months."""
    t = " " + text.lower() + " "
    m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", t)
    if m:
        try: return date.fromisoformat(m.group(1)), m.group(0).strip()
        except ValueError: return None, m.group(0).strip()
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + MON + r"(?:,?\s+(\d{4}))?\b", t) or None
    if m:
        dd, mon, yy = int(m.group(1)), MONTHS[m.group(2)[:3]], m.group(3)
        try:
            x = date(int(yy), mon, dd) if yy else date(day.year, mon, dd)
            if not yy and x <= day: x = date(day.year + 1, mon, dd)
            return x, m.group(0).strip()
        except ValueError: return None, m.group(0).strip()
    m = re.search(r"\b" + MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?\b", t)
    if m:
        mon, dd, yy = MONTHS[m.group(1)[:3]], int(m.group(2)), m.group(3)
        try:
            x = date(int(yy), mon, dd) if yy else date(day.year, mon, dd)
            if not yy and x <= day: x = date(day.year + 1, mon, dd)
            return x, m.group(0).strip()
        except ValueError: return None, m.group(0).strip()
    m = re.search(r"\b(?:in|for|after)\s+(\d+|a couple of|couple of|a few|few|an?|one|two|three|four|five|six|seven|eight|nine|ten)\s+(day|week|month)s?\b", t)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else NUM[m.group(1)]
        x = day + timedelta(days=n) if m.group(2) == "day" else day + timedelta(weeks=n) if m.group(2) == "week" else _add_months(day, n)
        return x, m.group(0).strip()
    if re.search(r"\btomorrow\b", t): return day + timedelta(days=1), "tomorrow"
    if re.search(r"\bnext week\b", t): return day + timedelta(days=7), "next week"
    if re.search(r"\bnext month\b", t): return _add_months(day.replace(day=1), 1), "next month"
    m = re.search(r"\b(" + "|".join(DAYS) + r")\b", t)
    if m:
        k = (DAYS.index(m.group(1)) - day.weekday()) % 7 or 7
        return day + timedelta(days=k), m.group(1)
    m = re.search(r"\b(?:until|till|til|in|by|after|to|on)\s+(january|february|march|april|may|june|july|august|september|october|november|december)\b", t)
    if m: return _month_first(MONTHS[m.group(1)[:3]], day), m.group(0).strip()
    return None, ""


def main():
    if any(a in ("-h", "--help") for a in sys.argv[1:]): print(__doc__.strip()); return 0
    unknown = [a for a in sys.argv[1:] if a.startswith("-")]
    if unknown: sys.exit(f"unknown option {unknown[0]!r}. Use --help.")
    day = today().isoformat(); dec = latest(upto=day)
    if not dec: print("No decision on record (actions/history.jsonl)."); return 0
    for (aid, tid), r in sorted(dec.items(), key=lambda kv: rec_date(kv[1])):
        extra = (f", parked until {short(r['snooze_until'])}" if r.get("snooze_until") else "") + (f", follow up {short((r.get('follow_up') or {}).get('due'))}" if r.get("follow_up") else "")
        print(f"{short(rec_date(r))} {r.get('account_name') or aid} {tid}: {WORDS.get(r['csm_decision'], r['csm_decision'])}" + (" (via its lead)" if r.get("via_lead") else "") + extra)
    return 0


if __name__ == "__main__":
    sys.exit(main())

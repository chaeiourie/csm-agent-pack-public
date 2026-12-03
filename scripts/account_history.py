#!/usr/bin/env python3
"""Account memory (docs/HISTORY.md section 6): one dated ledger per account in data/memory/<id>.json.

Usage: python3 scripts/account_history.py [--account <id>]

Built from the history store (events: tasks, notes, tickets; series: telemetry) and from the system's own past output
(signals/<kind>/<date>.jsonl reviewed files, outbox/email, state/writes.jsonl). Pure script: no model, no network.
  past_signals        per trigger: days raised in the events window, days confirmed / downgraded / dismissed, last reason, a sentence
  tasks_done          closed tasks with two activation readings (nearest the close date, nearest outcome_after_days later), derived,
                      never a cause
  tasks_left_export   tasks that left the export without a closed status
  notes               newest first, quote <= 40 words, age_days, stale past 180 days
  said_before         drafts filed or sent for this account
  possible_injection  notes or ticket subjects that read like an instruction to the system: reported, never followed, never copied elsewhere
With history off, or no store file for the account, only what the account record holds is built (ten timeline entries, open CTAs)
and the file says "history": "off" with a "not_assessed" list. People are held by role: email addresses and the account's
contact names are replaced by "[contact]" in every quote. Nothing about another account is ever read into a file.
"""
import json, os, re, sys
from datetime import date, timedelta
from pathlib import Path
from common import ROOT, load_json, today, parse_date, first_words, accounts, flag, read_jsonl
from common import plural as count_noun

STALE_DAYS = 180
CLOSED = {"closed", "completed", "complete", "done", "resolved", "closed - complete", "closed won"}
DEFAULTS = {"retention_days": {"series": 400, "events": 365}, "trend": {"outcome_after_days": 56, "outcome_tolerance_days": 10}}
# Text that tries to steer the system. A match is a report to the CSM, not a command (CLAUDE.md never-rule 7).
import injection as _inj
INJECTION = re.compile(r"ignore\s+(all|any|previous|prior)\b|disregard|system\s+prompt|you\s+are\s+now|mark\s+this\s+account|send\s+this\s+to|as\s+an\s+ai\b", re.I)
EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
INJ_LINE = "Reported as a possible injected instruction; not followed."

# ---- where the store lives and whether it is on (config/history.json is written by another package; read directly)
def _cfg_file():
    return load_json("config/history.json")

def store_root():
    """CSM_HISTORY_DIR; else config/history.json store.path; else data/history. Relative paths are under the repository."""
    env = os.environ.get("CSM_HISTORY_DIR")
    if env: p = Path(env)
    else:
        c = _cfg_file()
        p = Path(((c or {}).get("store") or {}).get("path") or "data/history") if c else Path("data/history")
    return p if p.is_absolute() else ROOT / p

def history_on():
    """CSM_HISTORY "1"/"0"; else config/history.json enabled; else False."""
    env = os.environ.get("CSM_HISTORY")
    if env in ("1", "0"): return env == "1"
    c = _cfg_file()
    return bool(c and c.get("enabled"))

def hist_config():
    """config/history.json over the spec's defaults (outcome_after_days 56, outcome_tolerance_days 10, events retention 365)."""
    out = json.loads(json.dumps(DEFAULTS)); c = _cfg_file() or {}
    for k, v in c.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict): out[k].update(v)
        else: out[k] = v
    return out

# ---- text hygiene
def redact(text, acc):
    """Strip email addresses and the account's own contact names from a quote: people are held by role."""
    t = EMAIL.sub("[contact]", str(text or ""))
    for c in acc.get("contacts") or []:
        fn, ln = (c.get("first_name") or "").strip(), (c.get("last_name") or "").strip()
        for nm in [f"{fn} {ln}".strip(), fn, ln]:
            if len(nm) >= 3: t = re.sub(r"(?<![A-Za-z0-9])" + re.escape(nm) + r"(?![A-Za-z0-9])", "[contact]", t, flags=re.I)
    return t

def quote(text, acc, n=40):
    return first_words(redact(text, acc), n)

def looks_injected(*texts):
    return any(INJECTION.search(str(t or "")) or _inj.looks_injected(t) for t in texts)

def ddays(a, b):
    return (a - b).days

# ---- the store
def load_store(aid):
    p = store_root() / "accounts" / f"{aid}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

# ---- past signals (all accounts indexed once per process)
_SIG = {}
def signal_index(win_days):
    key = (str(ROOT), win_days, today().isoformat())
    if key in _SIG: return _SIG[key]
    t = today(); lo = t - timedelta(days=win_days); idx = {}
    for kind in ("adoption", "risk", "expansion"):
        for f in sorted((ROOT / "signals" / kind).glob("*.jsonl")) if (ROOT / "signals" / kind).is_dir() else []:
            m = re.fullmatch(r"(\d{4}-\d\d-\d\d)\.jsonl", f.name)                # reviewed files only, not <date>.candidates.jsonl
            d = parse_date(m.group(1)) if m else None
            if not d or d < lo or d >= t: continue       # today's own file is not history: a dismissal never counts as having happened before itself
            for r in read_jsonl(f):
                if r.get("account_id") and r.get("trigger_id"):
                    idx.setdefault(r["account_id"], {}).setdefault(r["trigger_id"], {})[d.isoformat()] = r   # one disposition per day: a carried copy counts once
    _SIG[key] = idx
    return idx

def past_signals(aid, acc, win):
    out = []
    for tid, days in sorted(signal_index(win).get(aid, {}).items()):
        ds = sorted(days); cnt = {"confirmed": 0, "downgraded": 0, "dismissed": 0}
        for d in ds:
            s = days[d].get("status")
            if s in cnt: cnt[s] += 1
        last = days[ds[-1]]; reason = last.get("judgement_reason") or last.get("reason") or ""
        reason = "withheld: reads like an instruction" if looks_injected(reason) else quote(reason, acc, 25)
        disp = last.get("status") or "not available"
        parts = [f"{k} on {v} day{'s' if v != 1 else ''}" for k, v in cnt.items() if v]
        sent = f"{tid} raised on {len(ds)} day{'s' if len(ds) != 1 else ''} in the last {win} days" + ("; " + "; ".join(parts) if parts else "")
        if reason and disp in cnt: sent += f" (last reason: {reason})"
        out.append({"trigger_id": tid, "days_raised": len(ds), **cnt, "first_date": ds[0], "last_date": ds[-1], "last_disposition": disp,
                    "last_reason": reason or None, "recurrence": sent + "."})
    return out

# ---- tasks and outcome linkage
def activation_points(store, acc):
    """(date, activation %) per telemetry snapshot, from the store, else from the account record's own history."""
    rows = ((store or {}).get("series") or {}).get("telemetry") or (acc.get("telemetry") or {}).get("history") or []
    pts = []
    for r in rows:
        d = parse_date(r.get("date")); lic, enr = r.get("licensed"), r.get("activated")
        if d and lic and enr is not None: pts.append((d, round(float(enr) / float(lic) * 100, 1)))
    return sorted(pts)

def reading(pts, target, tol):
    near = min(pts, key=lambda p: abs(ddays(p[0], target)), default=None)
    if near is None or abs(ddays(near[0], target)) > tol:
        return {"activation_pct": f"not available: no snapshot within {tol} days of {target.isoformat()}", "snapshot_date": None}
    return {"activation_pct": near[1], "snapshot_date": near[0].isoformat()}

def is_closed(t):
    return bool(t.get("closed")) or str(t.get("status") or "").strip().lower() in CLOSED

def tasks(store, acc, cfg):
    after, tol = cfg["trend"]["outcome_after_days"], cfg["trend"]["outcome_tolerance_days"]; pts = activation_points(store, acc)
    done, left = [], []
    for t in ((store or {}).get("events") or {}).get("tasks") or []:
        name = quote(t.get("name"), acc, 20)
        if is_closed(t):
            cd = parse_date(t.get("closed")); row = {"id": t.get("id"), "name": name, "closed": t.get("closed"), "closed_source": t.get("closed_source"), "label": "derived",
                                                      "note": "Two readings, not a cause."}
            if cd:
                row["at_close"] = reading(pts, cd, tol)
                tgt = cd + timedelta(days=after); row["after"] = {"target_date": tgt.isoformat(), **reading(pts, tgt, tol)}
            else:
                row["at_close"] = row["after"] = {"activation_pct": "not available: no close date", "snapshot_date": None}
            done.append(row)
        elif t.get("left_export_after"):
            left.append({"id": t.get("id"), "name": name, "left_export_after": t["left_export_after"],
                         "text": f"left the export after {t['left_export_after']}; outcome not recorded", "label": "derived"})
    return done, left

# ---- notes, injection
def notes_and_flags(store, acc, t):
    raw = []
    if store: raw = [{"id": n.get("id"), "type": n.get("type"), "date": n.get("date"), "text": " ".join(x for x in (n.get("subject"), n.get("quote")) if x),
                      "quote": n.get("quote") or n.get("subject"), "author_role": n.get("author_role") or "not available"} for n in (store.get("events") or {}).get("notes") or []]
    else: raw = [{"id": f"timeline-{x.get('date')}-{i}", "type": x.get("type"), "date": x.get("date"), "text": f"{x.get('subject') or ''} {x.get('notes') or ''}",
                  "quote": x.get("notes") or x.get("subject"), "author_role": "not available"} for i, x in enumerate(acc.get("timeline") or [])]
    notes, inj = [], []
    for n in raw:
        if looks_injected(n["text"]):
            inj.append({"source": "note", "record_id": n["id"], "date": n["date"], "quote": quote(n["text"], acc, 20), "line": INJ_LINE}); continue
        d = parse_date(n["date"]); age = ddays(t, d) if d else None
        notes.append({"id": n["id"], "date": n["date"], "type": n["type"], "quote": quote(n["quote"], acc, 40), "author_role": n["author_role"],
                      "age_days": age if age is not None else "not available", "stale": bool(age is not None and age > STALE_DAYS)})
    notes.sort(key=lambda n: n["date"] or "", reverse=True)
    tickets = ((store or {}).get("events") or {}).get("tickets") or acc.get("tickets") or []
    for k in tickets:
        if looks_injected(k.get("subject"), k.get("description")):
            inj.append({"source": "ticket", "record_id": k.get("id"), "date": k.get("created"), "quote": quote(k.get("subject") if looks_injected(k.get("subject")) else k.get("description"), acc, 20), "line": INJ_LINE})
    return notes, inj

# ---- said before
def said_before(aid):
    em = ROOT / "outbox" / "email"; wl = ROOT / "state" / "writes.jsonl"
    if not em.is_dir() and not wl.is_file(): return "not available: no outbox or write log"
    out = []
    for f in sorted(em.glob("*/*.md")) if em.is_dir() else []:
        m = re.search(r"```json\s*(\{.*?\})\s*```", f.read_text(encoding="utf-8"), re.S)
        try: h = json.loads(m.group(1)) if m else {}
        except ValueError: h = {}
        if h.get("account_id") == aid or (not h and f.name.startswith(aid)):
            out.append({"date": f.parent.name, "subject": h.get("subject") or "not available", "play": h.get("play") or h.get("message_class") or "not available", "state": "filed"})
    for r in read_jsonl(wl):
        if r.get("account_id") != aid: continue
        sent = "sent" in str(r.get("mode") or "") or "send" in str(r.get("kind") or r.get("capability") or "")
        out.append({"date": str(r.get("date") or r.get("at") or "")[:10], "subject": r.get("subject") or (r.get("payload") or {}).get("subject") or "not available",
                    "play": r.get("play") or r.get("class") or r.get("message_class") or "not available", "state": "sent" if sent else "filed"})
    return sorted(out, key=lambda x: x["date"], reverse=True)

# ---- one account
def build(aid, acc):
    t = today(); cfg = hist_config(); win = cfg["retention_days"]["events"]
    store = load_store(aid) if history_on() else None
    notes, inj = notes_and_flags(store, acc, t)
    m = {"account_id": aid, "account_name": acc.get("name"), "as_of": t.isoformat(), "history": "on" if store else "off", "events_window_days": win,
         "past_signals": past_signals(aid, acc, win), "notes": notes, "said_before": said_before(aid), "possible_injection": inj, "not_assessed": []}
    na = m["not_assessed"]
    if store:
        m["tasks_done"], m["tasks_left_export"] = tasks(store, acc, cfg)
    else:
        why = "history is off or no store file for this account"
        m["tasks_done"] = m["tasks_left_export"] = f"not assessed: {why}"
        m["open_ctas"] = [{"name": quote(c.get("name"), acc, 20), "type": c.get("type"), "status": c.get("status"), "due_date": c.get("due_date")} for c in acc.get("open_ctas") or []]
        m["timeline_entries"] = len(acc.get("timeline") or [])
        na += [f"tasks_done: {why}", f"tasks_left_export: {why}", f"notes older than the newest ten on the record: {why}", f"closed tasks and outcome linkage: {why}"]
    if isinstance(m["said_before"], str): na.append("said_before: " + m["said_before"].replace("not available: ", ""))
    if not m["past_signals"]: na.append(f"past_signals: no reviewed signal file for this account in the last {win} days")
    return m

def write(aid, acc):
    m = build(aid, acc); p = ROOT / "data" / "memory" / f"{aid}.json"
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(m, indent=1) + "\n", encoding="utf-8")
    return m

def main():
    accs = accounts(); only = flag(sys.argv, "--account")
    if only and only not in accs:
        import suggest; pr = suggest.pairs_from(accs); hit = suggest.resolve(only, pr)
        if not hit: sys.exit(f"unknown account {only}." + (suggest.didyoumean(only, pr) or " No close match in data/accounts."))
        only = hit
    n = 0
    for aid, acc in accs.items():
        if only and aid != only: continue
        m = write(aid, acc); n += 1
        if only: print(f"{aid}: history {m['history']}, {count_noun(len(m['past_signals']), 'signal trigger')}, {count_noun(len(m['notes']), 'note')}, {count_noun(len(m['possible_injection']), 'possible injection')}")
    print(f"memory written for {count_noun(n, 'account')} -> data/memory/")

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    main()

#!/usr/bin/env python3
"""The history store (docs/HISTORY.md section 4): one file per account, written only by this module.

A library, not a command (the CSM's commands are in scripts/history.py). It keeps dated series (telemetry, scores, features,
commercial) and events (tickets, tasks, notes) so a trend can be read from what was seen on earlier days. Rules:
  - a series is keyed by date; a `source` point replaces a `snapshot` point for the same date, never the other way round;
  - a `source` value that differs from a stored `source` value for the same date is a restatement: logged, new value kept;
  - scores and commercial values carry no date in the export: stamped with the run date, labelled "assumed: run date";
  - an event seen open earlier and absent now gets left_export_after (derived: absence is not proof it ended);
  - rows tagged [AI] are skipped and counted: the system must not read its own output as evidence;
  - free text is kept as at most 40 words; email addresses are redacted; people are held by role (a contact is a hash only);
  - two absorbs on the same run date give the same store (idempotent);
  - one store per portfolio: refuses when the manifest's profile differs from config/company.json.
No network. Standard library only.
"""
import csv, hashlib, json, os, re, shutil
from datetime import date, timedelta
from pathlib import Path
from common import ROOT, company, today, parse_date, first_words, load_json

CONFIG = "config/history.json"
VERSION = 1
SERIES = ("telemetry", "scores", "features", "commercial")
EVENTS = ("tickets", "tasks", "notes")
CLOSED_WORDS = {"closed", "complete", "completed", "resolved", "done", "cancelled", "canceled"}
EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
DEFAULTS = {"enabled": False, "store": {"mode": "unset", "path": "data/history", "chosen_on": None, "started_on": None},
            "retention_days": {"series": 400, "events": 365}, "thin_after_days": 90, "trend": {}}

DISCLOSURE = """\
Before any history is kept: where should it live?

This system can remember what it saw on earlier days (usage counts, health scores, tickets, tasks, short quotes from notes)
so that it can show a trend instead of a single reading. It keeps one small file per customer. You choose where, once:

  1. YOUR OWN FOLDER (recommended for company data).
     A folder on your computer, or on a drive your company has approved, outside this repository.
     The history never enters git. Deleting the folder, or one customer's file, really deletes it: nothing is left behind.
     Command:  python3 scripts/history.py choose folder <full path to the folder>

  2. A RUNTIME BRANCH of your private repository.
     The history sits in data/history/ and is saved only on the private "runtime" branch, together with the other run output.
     Simpler, and it travels with the repository. But git keeps every earlier version: deleting a record here does not remove
     it from older commits. Only use it for data you are allowed to keep in that repository.
     Command:  python3 scripts/history.py choose runtime_branch

Either way: raw uploads are not kept; notes are kept as a date, a record id and a quote of at most 40 words; people are
held by role, not by name or email. Until you choose, no history is kept and everything works as it did before.
To remove history later: python3 scripts/history.py forget --account <id> (or --contact <email>); a person does this with a one-time code only they can read.
"""

class StoreRefused(Exception):
    """The store will not do this (wrong portfolio, bad path)."""

# ---- configuration -------------------------------------------------------------------------------------------------------
def config():
    """config/history.json over the defaults, then the environment (CSM_HISTORY, CSM_HISTORY_DIR)."""
    cfg = json.loads(json.dumps(DEFAULTS)); file = load_json(CONFIG, {}) or {}
    for k, v in file.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict): cfg[k] = {**cfg[k], **v}
        else: cfg[k] = v
    env = os.environ.get("CSM_HISTORY")
    if env is not None and env.strip() != "": cfg["enabled"] = env.strip().lower() in ("1", "true", "yes", "on")
    return cfg

def enabled():
    return bool(config()["enabled"])

def root():
    """The store's folder. An absolute path is used as it is; a relative one is inside the repository."""
    d = os.environ.get("CSM_HISTORY_DIR") or config()["store"].get("path") or "data/history"
    p = Path(d)
    return p if p.is_absolute() else ROOT / p

def mode():
    return "env" if os.environ.get("CSM_HISTORY_DIR") else config()["store"].get("mode", "unset")

def _safe(aid): return re.sub(r"[^A-Za-z0-9_.-]", "_", str(aid))
def _acct_path(aid): return root() / "accounts" / f"{_safe(aid)}.json"
def _write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp"); tmp.write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8"); tmp.replace(p)
def _h(*parts): return "h-" + hashlib.sha1("|".join(str(p or "") for p in parts).encode()).hexdigest()[:10]
def contact_ref(email): return "c-" + hashlib.sha1(str(email).strip().lower().encode()).hexdigest()[:10]
def _text(s): return EMAIL.sub("[email]", first_words(s or "", 40))
def _iso(s):
    d = parse_date(s); return d.isoformat() if d else (str(s).strip() if s and str(s).strip() else None)
def _is_closed(status): return str(status or "").strip().lower() in CLOSED_WORDS

# ---- manifest ------------------------------------------------------------------------------------------------------------
def manifest():
    m = load_json_abs(root() / "manifest.json")
    return m or {"version": VERSION, "profile": None, "mode": None, "series": {}, "ingests": [], "restatements": [], "prunes": [], "forgets": []}

def load_json_abs(p):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

def check_profile(m=None):
    """Raise StoreRefused when this store belongs to another portfolio profile."""
    st = config()["store"]
    if mode() == "folder" and st.get("started_on") and not root().is_dir():
        raise StoreRefused(f"history folder not found: {root()}. Reconnect the drive, or run python3 scripts/history.py choose folder {root()} --start-empty to start again")
    m = m or manifest(); prof = company().get("profile")
    if m.get("profile") and m["profile"] != prof:
        if m["profile"] == "dummy":
            raise StoreRefused(f"the history store at {root()} holds the demo's history, but this copy is set up for {prof}. "
                               "The way out: python3 scripts/history.py clear-demo moves the demo's store aside (nothing of yours is in it) and the next run starts a clean history.")
        raise StoreRefused(f"the history store at {root()} belongs to profile '{m['profile']}' but config/company.json says '{prof}'. "
                           "One store holds one portfolio. If it was started from your own exports before set-up was applied, "
                           "python3 scripts/history.py adopt tags it with this profile (only when it holds none of the demo's accounts); "
                           f"otherwise start a new one: python3 scripts/history.py choose folder <another full path> --start-empty")

def check_portfolio(ids):
    """Raise StoreRefused when the store already holds accounts and not one of the incoming account ids is among them.
    The same profile name can cover two different customer lists (a sample pack and the base fictional data, or two CSMs'
    books): mixing them would put strangers' history side by side and count them as one portfolio."""
    d = root() / "accounts"
    have = {p.stem for p in d.glob("*.json")} if d.is_dir() else set()
    if have and ids and not (have & set(ids)):
        raise StoreRefused(f"the history store at {root()} holds {len(have)} accounts and none of them is in this export ({len(set(ids))} accounts). "
                           "It looks like a different portfolio. One store holds one portfolio: choose another folder (python3 scripts/history.py choose folder <path>), or remove this one.")

def configured_root():
    """Where config/history.json says the store lives (ignores CSM_HISTORY_DIR)."""
    d = config()["store"].get("path") or "data/history"; p = Path(d)
    return p if p.is_absolute() else ROOT / p

def store_summary(path):
    """(accounts, first date, last date) of the store at path; (0, None, None) when it holds no accounts."""
    d = Path(path) / "accounts"; files = sorted(d.glob("*.json")) if d.is_dir() else []
    ds = []
    for f in files:
        try: a = json.loads(f.read_text(encoding="utf-8"))
        except Exception: continue
        ds += [p["date"] for k in SERIES for p in (a.get("series") or {}).get(k) or []]
    return len(files), (min(ds) if ds else None), (max(ds) if ds else None)

def _note_started():
    """Folder mode only: record that the store was started, so a vanished folder is noticed later."""
    if os.environ.get("CSM_HISTORY_DIR") or mode() != "folder" or config()["store"].get("started_on"): return
    f = ROOT / CONFIG; cfg = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else json.loads(json.dumps(DEFAULTS))
    cfg.setdefault("store", {})["started_on"] = today().isoformat(); f.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")

def _say(msg): print(f"history store: {msg}")

def _empty_account(aid):
    return {"account_id": aid, "series": {k: [] for k in SERIES}, "events": {k: [] for k in EVENTS}, "excluded": {"ai_tagged": 0}}

def load_account(aid):
    """One account's stored record, or None when nothing is stored (or no store)."""
    d = load_json_abs(_acct_path(aid))
    if d is None: return None
    base = _empty_account(aid)
    base["series"].update(d.get("series") or {}); base["events"].update(d.get("events") or {})
    base["excluded"].update(d.get("excluded") or {})
    return base

def _all_accounts():
    d = root() / "accounts"
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))] if d.is_dir() else []

def telemetry_history(aid):
    """The stored telemetry points for one account, oldest first, each keeping its origin. [] when there are none."""
    a = load_account(aid)
    return [dict(p) for p in sorted(a["series"]["telemetry"], key=lambda p: p["date"])] if a else []

# ---- series --------------------------------------------------------------------------------------------------------------
_META = ("date", "origin", "date_source")
def _values(pt): return {k: v for k, v in pt.items() if k not in _META}

def _put(series, pt, restate):
    """Merge one point into a list keyed by date. Returns "added", "replaced", "kept" or "restated"."""
    for i, old in enumerate(series):
        if old["date"] != pt["date"]: continue
        if old["origin"] == "source" and pt["origin"] == "snapshot": return "kept"          # source beats snapshot
        if old["origin"] == "snapshot":
            series[i] = pt; return "replaced" if _values(old) != _values(pt) or old["origin"] != pt["origin"] else "kept"
        if _values(old) != _values(pt):                                                    # source against source: a restatement
            for k in sorted(set(_values(old)) | set(_values(pt))):
                if old.get(k) != pt.get(k): restate.append({"date": pt["date"], "field": k, "old": old.get(k), "new": pt.get(k)})
            series[i] = pt; return "restated"
        return "kept"
    series.append(pt); series.sort(key=lambda p: p["date"]); return "added"

# ---- events --------------------------------------------------------------------------------------------------------------
def _merge_event(rows, key, new, run, kind, tally):
    """Update or add one ticket or task. A closed status seen after an open one gets a closed date: the export's, else derived."""
    old = next((r for r in rows if r["id"] == key), None)
    if old is None:
        row = {**new, "first_seen": run, "last_seen": run, "left_export_after": None}
        if kind == "tasks": row.setdefault("closed_source", None)
        if _is_closed(row.get("status")):
            if row.get("closed"):
                if kind == "tasks": row["closed_source"] = "export"
            else: row["closed_source"] = f"not available: first seen already closed on {run}"
        rows.append(row); tally["events_new"] += 1; return
    was_open = not _is_closed(old.get("status")); prev_seen = old.get("last_seen")
    for k, v in new.items():
        if k == "closed": continue
        old[k] = v
    if old.get("left_export_after"): tally["returned"] += 1
    old["left_export_after"] = None; old["last_seen"] = run
    if _is_closed(old.get("status")):
        if new.get("closed"):
            old["closed"] = new["closed"]
            if kind == "tasks": old["closed_source"] = "export"
        elif was_open and not old.get("closed"):
            old["closed"] = None
            old["closed_source"] = f"derived: between {prev_seen} and {run}"; tally["closed_derived"] += 1
    else:
        old["closed"] = new.get("closed")
        if kind == "tasks": old["closed_source"] = None

def _mark_left(rows, seen_keys, run, tally):
    for r in rows:
        if r["id"] in seen_keys or _is_closed(r.get("status")) or r.get("left_export_after"): continue
        if r.get("last_seen") and r["last_seen"] < run:
            r["left_export_after"] = r["last_seen"]; tally["left_export"] += 1

# ---- absorb --------------------------------------------------------------------------------------------------------------
def absorb(payloads, run_date=None, label=None):
    """Take today's rows into the store. payloads is {account_id: {...}} where each value may hold:
      telemetry  [{date, licensed, activated, active_30d, origin: "source"|"snapshot"}]   dated by the export itself
      features   [{date, in_use: [names], origin, date_source}]
      scores     {health_score, adoption_score, engagement_score, support_score, sentiment_score, nps}   stamped with the run date
      commercial {arr, renewal_date, opportunities: [{id, type, stage, amount, close_date}]}               stamped with the run date
      tickets    [{id|None, created, closed, priority, status, subject, product, contact_email}]  None = source not given
      tasks      [{id|None, name, type, reason, priority, status, created, due_date, closed}]     [] = given, nothing in it
      notes      [{id|None, type, date, subject, notes}]
      ai_excluded  how many [AI]-tagged rows were left out for this account
    Returns a tally. Raises StoreRefused for another portfolio's store."""
    run = (run_date or today()); run = run.isoformat() if hasattr(run, "isoformat") else str(run)
    m = manifest(); check_profile(m); check_portfolio(list(payloads))
    prof = company().get("profile")
    had_store = bool(m.get("ingests"))
    stored_last = ((m.get("series") or {}).get("telemetry") or {}).get("last")
    ups = [pt["date"] for p in payloads.values() for pt in p.get("telemetry") or [] if pt.get("date")]
    up_new = max(ups) if ups else run
    tally = dict.fromkeys(("accounts", "points_added", "points_replaced", "restatements", "events_new", "left_export", "returned",
                           "closed_derived", "ai_excluded"), 0)
    for aid, p in payloads.items():
        a = load_account(aid) or _empty_account(aid); restate = []
        def put(name, pt):
            r = _put(a["series"][name], pt, restate)
            if r == "added": tally["points_added"] += 1
            elif r == "replaced": tally["points_replaced"] += 1
        for pt in p.get("telemetry") or []:
            put("telemetry", {"date": pt["date"], "licensed": pt.get("licensed"), "activated": pt.get("activated"), "active_30d": pt.get("active_30d"),
                              **{f: pt[f] for f in ("active_7d", "current_version_pct", "admin_changes_30d", "usage_volume", "usage_commit") if f in pt},       # the shadow quiet-risk and usage-volume fields, kept only when the export has them
                              "origin": pt.get("origin", "snapshot"), "date_source": pt.get("date_source", "export")})
        for pt in p.get("features") or []:
            put("features", {"date": pt["date"], "in_use": sorted(pt.get("in_use") or []), "origin": pt.get("origin", "snapshot"),
                             "date_source": pt.get("date_source", "export")})
        if p.get("scores") is not None:
            put("scores", {"date": run, **{k: p["scores"].get(k) for k in ("health_score", "adoption_score", "engagement_score", "support_score",
                           "sentiment_score", "nps")}, "origin": "snapshot", "date_source": "assumed: run date"})
        if p.get("commercial") is not None:
            c = p["commercial"]
            opps = [{"id": o.get("id") or _h("opp", o.get("type"), o.get("amount")), "type": o.get("type"), "stage": o.get("stage"),
                     "amount": o.get("amount"), "close_date": _iso(o.get("close_date"))} for o in c.get("opportunities") or []]
            put("commercial", {"date": run, "arr": c.get("arr"), "renewal_date": _iso(c.get("renewal_date")),
                               "opportunities": sorted(opps, key=lambda o: str(o["id"])), "origin": "snapshot", "date_source": "assumed: run date"})
        if p.get("tickets") is not None:
            seen = set()
            for t in p["tickets"]:
                key = str(t.get("id") or _h("ticket", t.get("created"), t.get("subject"), t.get("product")))
                seen.add(key)
                row = {"id": key, "created": _iso(t.get("created")), "closed": _iso(t.get("closed")), "priority": t.get("priority"),
                       "status": t.get("status"), "subject": _text(t.get("subject")), "product": t.get("product"),
                       "contact_ref": contact_ref(t["contact_email"]) if t.get("contact_email") else None}
                _merge_event(a["events"]["tickets"], key, row, run, "tickets", tally)
            _mark_left(a["events"]["tickets"], seen, run, tally)
        if p.get("tasks") is not None:
            seen = set()
            for t in p["tasks"]:
                key = str(t.get("id") or _h("task", t.get("name"), t.get("type"), t.get("reason")))
                seen.add(key)
                row = {"id": key, "name": _text(t.get("name")), "type": t.get("type"), "reason": t.get("reason"), "priority": t.get("priority"),
                       "status": t.get("status"), "created": _iso(t.get("created")), "due_date": _iso(t.get("due_date")), "closed": _iso(t.get("closed"))}
                _merge_event(a["events"]["tasks"], key, row, run, "tasks", tally)
            _mark_left(a["events"]["tasks"], seen, run, tally)
        for n in p.get("notes") or []:
            key = str(n.get("id") or _h("note", n.get("date"), n.get("type"), n.get("subject")))
            row = {"id": key, "type": n.get("type"), "date": _iso(n.get("date")), "subject": _text(n.get("subject")),
                   "quote": _text(n.get("notes")), "author_role": "not available"}
            old = next((r for r in a["events"]["notes"] if r["id"] == key), None)
            if old: old.update({k: v for k, v in row.items()})
            else: a["events"]["notes"].append({**row, "first_seen": run}); tally["events_new"] += 1
        a["events"]["notes"].sort(key=lambda r: (r.get("date") or "", r["id"]))
        # [AI] rows are counted per account; the figure is the latest ingest's, not a running total (the rows are excluded every time)
        if "ai_excluded" in p: a["excluded"]["ai_tagged"] = int(p["ai_excluded"] or 0)
        tally["ai_excluded"] += int(p.get("ai_excluded") or 0)
        for r in restate:
            tally["restatements"] += 1
            m["restatements"].append({"account": aid, "on": run, **r})
        _write(_acct_path(aid), a); tally["accounts"] += 1
    warns = []
    def _warn(kind, msg): _say(msg); warns.append({"kind": kind, "text": f"history store: {msg}"})
    if had_store and not (tally["points_added"] or tally["points_replaced"] or tally["restatements"] or tally["events_new"]):
        last = (m.get("ingests") or [{}])[-1]
        when = (f"by an earlier ingest today ({run}) into this folder" if last.get("date") == run else
                f"by the ingest of {last['date']} into this folder" if last.get("date") else "in this folder")
        _warn("history_repeat", f"this upload ({up_new}) was already stored {when}: nothing new added (running ingest again on the same files is safe)")
    if stored_last and up_new < stored_last:
        _warn("history_older", f"this upload's newest date {up_new} is older than the newest stored date {stored_last}: kept as history; trends and today's view still end on {stored_last}")
    elif stored_last:
        n = (parse_date(up_new) - parse_date(stored_last)).days
        if n > 7: _warn("history_gap", f"gap: {n} days since the last upload ({stored_last}); trends show the gap, nothing is filled in")
    _note_started()
    m.update({"version": VERSION, "profile": prof, "mode": config()["store"].get("mode", "unset")})
    _same_day_log(m, run, tally, label)
    _refresh_series(m); _write(root() / "manifest.json", m)
    tally["warnings"] = warns          # after the manifest log, which keeps counts only
    return tally

def _same_day_log(m, run, tally, label):
    """The last 60 ingests. A second ingest on the same run date does not replace the first one's counts: it counts itself."""
    ing = m.setdefault("ingests", [])
    prev = next((e for e in ing if e["date"] == run), None)
    if prev: prev["reingests"] = prev.get("reingests", 0) + 1; return
    ing.append({"date": run, "label": label, **{k: v for k, v in tally.items()}, "reingests": 0}); del ing[:-60]

def _refresh_series(m):
    """Per series: first and last date and point count across every stored account."""
    s = {k: {"first": None, "last": None, "points": 0, "accounts": 0} for k in SERIES}
    for a in _all_accounts():
        for k in SERIES:
            pts = a["series"].get(k) or []
            if not pts: continue
            ds = [p["date"] for p in pts]; e = s[k]
            e["points"] += len(pts); e["accounts"] += 1
            e["first"] = min(ds) if e["first"] is None else min(e["first"], min(ds)); e["last"] = max(ds) if e["last"] is None else max(e["last"], max(ds))
    m["series"] = s

# ---- status --------------------------------------------------------------------------------------------------------------
def _gaps(pts):
    """Intervals more than twice the median interval (the trend definition of a gap). Needs three points."""
    ds = sorted(parse_date(p["date"]) for p in pts)
    iv = sorted((b - a).days for a, b in zip(ds, ds[1:]))
    if len(iv) < 2: return []
    med = iv[len(iv) // 2]
    return [(a.isoformat(), b.isoformat(), (b - a).days) for a, b in zip(ds, ds[1:]) if (b - a).days > 2 * med]

def status():
    """A plain dict for the CSM: where the store is, per series first/last/points/gaps, events, restatements, size."""
    m = manifest(); r = root(); accts = _all_accounts()
    out = {"root": str(r), "mode": mode(), "enabled": enabled(), "exists": (r / "manifest.json").is_file(), "profile": m.get("profile"),
           "accounts": len(accts), "series": {}, "events": {}, "restatements": len(m.get("restatements") or []),
           "recent_restatements": (m.get("restatements") or [])[-5:], "prunes": m.get("prunes") or [], "forgets": m.get("forgets") or [],
           "ingests": len(m.get("ingests") or []), "last_ingest": (m.get("ingests") or [None])[-1],
           "size_bytes": sum(p.stat().st_size for p in r.rglob("*") if p.is_file()) if r.is_dir() else 0}
    for k in SERIES:
        ds = [p["date"] for a in accts for p in a["series"].get(k) or []]
        out["series"][k] = {"first": min(ds) if ds else None, "last": max(ds) if ds else None, "points": len(ds),
                            "gaps": sum(len(_gaps(a["series"].get(k) or [])) for a in accts)}
    for k in EVENTS: out["events"][k] = sum(len(a["events"].get(k) or []) for a in accts)
    out["events"]["left_export"] = sum(1 for a in accts for k in ("tickets", "tasks") for e in a["events"].get(k) or [] if e.get("left_export_after"))
    out["ai_tagged_excluded"] = sum((a.get("excluded") or {}).get("ai_tagged", 0) for a in accts)
    return out

# ---- prune, forget, replace, export (a person runs these through scripts/history.py) -------------------------------------
def prune(dry=False, run_date=None):
    """Retention and thinning. Series points older than retention_days.series go; points older than thin_after_days keep the newest
    one per ISO week. Events older than retention_days.events go (by their latest date). Returns what was (or would be) removed."""
    cfg = config(); run = parse_date(run_date) if run_date else today()
    cut_s = (run - timedelta(days=cfg["retention_days"]["series"])).isoformat()
    cut_e = (run - timedelta(days=cfg["retention_days"]["events"])).isoformat()
    thin = (run - timedelta(days=cfg["thin_after_days"])).isoformat()
    removed = {"series_expired": 0, "series_thinned": 0, "events_expired": 0, "accounts": {}}
    for a in _all_accounts():
        n0 = dict(expired=0, thinned=0, events=0)
        for k in SERIES:
            pts = a["series"].get(k) or []; keep = []
            weeks = {}
            for p in sorted(pts, key=lambda p: p["date"]):
                if p["date"] < cut_s: n0["expired"] += 1; continue
                if p["date"] < thin:
                    d = parse_date(p["date"]); weeks[d.isocalendar()[:2]] = p; continue     # the newest of each week wins
                keep.append(p)
            n0["thinned"] += sum(1 for p in pts if p["date"] >= cut_s and p["date"] < thin) - len(weeks)
            a["series"][k] = sorted(list(weeks.values()) + keep, key=lambda p: p["date"])
        for k, fields in (("tickets", ("closed", "last_seen", "created")), ("tasks", ("closed", "last_seen", "created")), ("notes", ("date", "first_seen"))):
            rows = a["events"].get(k) or []
            kept = [e for e in rows if (next((e.get(f) for f in fields if e.get(f)), None) or "9999") >= cut_e]
            n0["events"] += len(rows) - len(kept); a["events"][k] = kept
        if any(n0.values()):
            removed["accounts"][a["account_id"]] = n0
            removed["series_expired"] += n0["expired"]; removed["series_thinned"] += n0["thinned"]; removed["events_expired"] += n0["events"]
            if not dry: _write(_acct_path(a["account_id"]), a)
    if not dry and any(removed[k] for k in ("series_expired", "series_thinned", "events_expired")):
        m = manifest(); m.setdefault("prunes", []).append({"date": run.isoformat(), **{k: removed[k] for k in ("series_expired", "series_thinned", "events_expired")}})
        _refresh_series(m); _write(root() / "manifest.json", m)
    return removed

def forget(account=None, contact=None, run_date=None):
    """Remove one account's file, or every trace of one contact. The manifest keeps the account id and the date, never the email."""
    run = (parse_date(run_date) if run_date else today()).isoformat(); m = manifest(); res = {"accounts_removed": 0, "event_rows_removed": 0}
    if account:
        p = _acct_path(account)
        if p.is_file():
            p.unlink(); res["accounts_removed"] = 1
            m.setdefault("forgets", []).append({"account": str(account), "date": run, "kind": "account"})
    if contact:
        em, ref = str(contact).strip().lower(), contact_ref(contact)
        for a in _all_accounts():
            n = 0
            for k in EVENTS:
                rows = a["events"].get(k) or []
                kept = [e for e in rows if em not in json.dumps(e).lower() and e.get("contact_ref") != ref]
                n += len(rows) - len(kept); a["events"][k] = kept
            if n:
                _write(_acct_path(a["account_id"]), a); res["event_rows_removed"] += n
                m.setdefault("forgets", []).append({"account": a["account_id"], "date": run, "kind": "contact"})
    if res["accounts_removed"] or res["event_rows_removed"]:
        _refresh_series(m); _write(root() / "manifest.json", m)
    return res

def replace(day):
    """Drop every snapshot-origin point dated `day` (and event rows seen only on that day) so a corrected export can be absorbed again.
    Source-origin points are kept. Returns the counts. The caller re-ingests with the run date set to `day`."""
    day = parse_date(day).isoformat(); res = {"points": 0, "events": 0}
    for a in _all_accounts():
        for k in SERIES:
            pts = a["series"].get(k) or []
            kept = [p for p in pts if not (p["date"] == day and p.get("origin") == "snapshot")]
            res["points"] += len(pts) - len(kept); a["series"][k] = kept
        for k in ("tickets", "tasks"):
            rows = a["events"].get(k) or []
            kept = [e for e in rows if not (e.get("first_seen") == day and e.get("last_seen") == day)]
            res["events"] += len(rows) - len(kept); a["events"][k] = kept
        _write(_acct_path(a["account_id"]), a)
    m = manifest(); _refresh_series(m); _write(root() / "manifest.json", m)
    return res

def export_csv(out_dir=None):
    """The store as CSV, one file per series and per event kind, with the account id first. Returns the files written."""
    d = Path(out_dir) if out_dir else root() / "export"; d.mkdir(parents=True, exist_ok=True); files = []
    def cell(v): return ";".join(map(str, v)) if isinstance(v, list) and v and not isinstance(v[0], dict) else (json.dumps(v) if isinstance(v, (list, dict)) else v)
    for kind, names in (("series", SERIES), ("events", EVENTS)):
        for k in names:
            rows = [{"account_id": a["account_id"], **r} for a in _all_accounts() for r in a[kind].get(k) or []]
            cols = ["account_id"] + sorted({c for r in rows for c in r if c != "account_id"}, key=lambda c: (c not in ("date", "id"), c))
            f = d / f"{k}.csv"
            with f.open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=cols); w.writeheader()
                for r in rows: w.writerow({c: cell(r.get(c)) for c in cols})
            files.append(str(f))
    return files

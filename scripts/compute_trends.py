#!/usr/bin/env python3
"""Trends per account, computed once, in code (docs/HISTORY.md section 5).

Agents never read a raw series, count snapshots or subtract dates. They read data/trends/<id>.json: for each series
the points, the span, the change, the direction, the gaps and two dated pieces of evidence, all labelled derived.

Where the series come from:
  history on and the account has a store file -> the store (<root>/accounts/<id>.json, layout in HISTORY.md section 4)
  otherwise                                   -> the account record itself (telemetry.history, tickets, timeline,
                                                 gainsight, features, opportunities); "history": "off"
A gap is never filled in. A series that is too short is "not assessed: <reason with the numbers>" and has no direction.
The trend adds a direction to the account status; it never moves the red / yellow / green band.

Usage: python3 scripts/compute_trends.py [--account <id>] [--accounts DIR] [--out DIR]
"""
import json, os, statistics, sys
from collections import Counter
from datetime import timedelta
from pathlib import Path
from common import ROOT, load_json, today, parse_date, num, first_words, vocab, company, quiet_periods, in_quiet, usage_settings

# The defaults are the "trend" block written in HISTORY.md section 4; config/history.json overlays them.
TREND_DEFAULTS = {"shadow": True, "min_points": 4, "min_span_days": 28, "window_days": 91, "flat_within": 2.0,
                  "sustained_fall_min_steps": 3, "sustained_fall_min_points": 5.0, "recovery_min_points": 5.0,
                  "ticket_buckets": 3, "ticket_bucket_days": 30, "touch_gaps": 3, "outcome_after_days": 56, "outcome_tolerance_days": 10}
STAGES = ["qualification", "discovery", "proposal", "negotiation", "closed won"]   # a stage not listed here is ignored
TOUCH_TYPES = {"call", "meeting", "email", "update"}
V = vocab()

SERIES = ["activation_pct", "active_30d_pct", "licensed", "health_score", "nps", "features_in_use", "tickets_opened", "touch_gap_days", "deal"]
DIRECTION_SERIES = ("activation_pct", "active_30d_pct", "tickets_opened", "usage_volume")   # the account's overall direction comes from these only (usage volume: only a usage-volume export has it)
QUIET = quiet_periods(company() or {})      # declared quiet periods (config adoption.quiet_periods): their readings are not compared

def store_root():
    """The store directory: CSM_HISTORY_DIR, else config/history.json store.path (absolute or relative to the repository), else data/history."""
    e = os.environ.get("CSM_HISTORY_DIR")
    if e: return Path(e)
    p = ((load_json("config/history.json") or {}).get("store") or {}).get("path") or "data/history"
    return Path(p) if Path(p).is_absolute() else ROOT / p

def history_on():
    """CSM_HISTORY 1 or 0 if set, else config/history.json enabled, else false."""
    e = os.environ.get("CSM_HISTORY")
    if e in ("1", "0"): return e == "1"
    return bool((load_json("config/history.json") or {}).get("enabled"))

def trend_config():
    return {**TREND_DEFAULTS, **((load_json("config/history.json") or {}).get("trend") or {})}

def longdate(d):
    """21 August 2026, from a date or an ISO string."""
    d = d if hasattr(d, "toordinal") else parse_date(d)
    return f"{d.day} {d.strftime('%B')} {d.year}"

def pct(a, b):
    return round(100 * a / b, 1) if a is not None and b else None

def fnum(x):
    """Whole numbers print as whole numbers."""
    return int(x) if isinstance(x, float) and x == int(x) else x

def plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"

# ---- raw material: the store or the account record, in one shape -------------------------------------------------
def raw_from_store(sf):
    s, ev = sf.get("series") or {}, sf.get("events") or {}
    def rows(key): return [r for r in s.get(key) or [] if parse_date(r.get("date"))]
    raw = {"tel": [{"date": parse_date(r["date"]), "licensed": num(r.get("licensed")), "activated": num(r.get("activated")), "active": num(r.get("active_30d")),
                    "usage": num(r.get("usage_volume")), "origin": r.get("origin") or "source"} for r in rows("telemetry")],
           "scores": [{"date": parse_date(r["date"]), "health": num(r.get("health_score")), "nps": num(r.get("nps")), "origin": r.get("origin") or "snapshot"} for r in rows("scores")],
           "feats": [{"date": parse_date(r["date"]), "in_use": list(r.get("in_use") or []), "origin": r.get("origin") or "snapshot"} for r in rows("features")],
           "comm": [{"date": parse_date(r["date"]), "opps": r.get("opportunities") or [], "origin": r.get("origin") or "snapshot"} for r in rows("commercial")]}
    tix = ev.get("tickets") or []
    raw["tickets"] = [{"id": t.get("id"), "created": parse_date(t.get("created")), "first_seen": parse_date(t.get("first_seen")),
                       "closed": bool(t.get("closed")) or str(t.get("status") or "").lower() == "closed"} for t in tix]
    raw["touches"] = [{"date": parse_date(n.get("date")), "type": n.get("type"), "id": n.get("id")} for n in ev.get("notes") or []
                      if parse_date(n.get("date")) and str(n.get("type") or "").lower() in TOUCH_TYPES]
    raw["tickets_known"] = True
    return raw

def raw_from_record(a, now):
    """The account record on its own: the export's telemetry history, its tickets and timeline, and single readings for the rest."""
    hist = (a.get("telemetry") or {}).get("history") or []
    g, aid = a.get("gainsight"), a["account_id"]
    raw = {"tel": [{"date": parse_date(h["date"]), "licensed": num(h.get("licensed")), "activated": num(h.get("activated")), "active": num(h.get("active_30d")),
                    "usage": num(h.get("usage_volume")), "origin": h.get("origin") or "source"} for h in hist if parse_date(h.get("date"))],
           # Gainsight holds one reading, with no date of its own: one point stamped with the run date.
           "scores": [{"date": now, "health": num(g.get("health_score")), "nps": num(g.get("nps")), "origin": "snapshot"}] if g else [],
           "feats": [{"date": now, "in_use": [f["feature"] for f in a["features"] if f.get("in_use")], "origin": "snapshot"}] if a.get("features") is not None else [],
           "comm": [{"date": now, "opps": [{"id": o.get("id"), "type": o.get("type"), "stage": o.get("stage"), "close_date": o.get("close_date")} for o in a.get("opportunities") or []],
                     "origin": "snapshot"}] if a.get("opportunities") is not None else []}
    raw["tickets_known"] = a.get("tickets") is not None
    raw["tickets"] = [{"id": t.get("id"), "created": parse_date(t.get("created")), "first_seen": None,
                       "closed": bool(t.get("closed")) or str(t.get("status") or "").lower() == "closed"} for t in a.get("tickets") or []]
    raw["touches"] = [{"date": parse_date(t.get("date")), "type": t.get("type"), "id": t.get("id")} for t in a.get("timeline") or []
                      if parse_date(t.get("date")) and str(t.get("type") or "").lower() in TOUCH_TYPES]
    return raw

# ---- one numeric series ---------------------------------------------------------------------------------------------
def thin(v, k=13):
    """At most k values, evenly spread, first and last always kept."""
    n = len(v)
    if n <= k: return list(v)
    return [v[i] for i in sorted({round(j * (n - 1) / (k - 1)) for j in range(k)})]

def ev(source, rid, p):
    return {"source": source, "record_id": rid, "date": p["date"].isoformat(), "quote": p["quote"]}

def monthly_readings(win, every=False):
    """The readings a review deck may chart, in date order: the latest reading in each calendar month of the window (every=True: each reading is its own period,
    for a series that is already one count per period). Selection only, nothing is averaged or filled in; a month with no reading is absent."""
    keep = {}
    for p in win: keep[(p["date"].year, p["date"].month) if not every else p["date"]] = p
    return [{"month": p["date"].strftime("%Y-%m"), "date": p["date"].isoformat(), "value": p["value"], "quote": p["quote"]} for _, p in sorted(keep.items())]

def numeric(name, unit, pts, cfg, now, source, rid, min_points=None, gaps=True, flat=None, drop30=False, window=None, avg=False, every=False):
    """pts: dicts with date, value, quote, origin (any order). Returns the series entry; only the newest window_days are used."""
    w, mp, ms = window or cfg["window_days"], min_points or cfg["min_points"], cfg["min_span_days"]
    alld = sorted({p["date"] for p in pts if p["date"] <= now})
    cad = statistics.median([(b - a).days for a, b in zip(alld, alld[1:])]) if len(alld) > 1 else None
    w_basis = None
    if cad and cad * (mp - 1) > w * 0.9:
        # a monthly export can never hold the minimum readings inside the window in days: the window follows the cadence instead (the same
        # number of readings, the same span rule), so a monthly company is assessed like a weekly one. No threshold changes.
        w = min(2 * w, max(w, (now - alld[-mp]).days if len(alld) >= mp else int(cad * (mp - 1) + cad / 2))); w_basis = f"follows the export's cadence (a reading about every {int(cad)} days): the last {mp} readings"
    quiet = [p for p in pts if QUIET and in_quiet(p["date"], periods=QUIET)]
    pts = [p for p in pts if p not in quiet]      # a reading inside a declared quiet period is never a baseline, a low or a high: like is compared with like
    by_day = {p["date"]: p for p in sorted(pts, key=lambda p: p["date"]) if p["date"] <= now}   # one point per date, the later row wins
    win = [p for d, p in sorted(by_day.items()) if (now - d).days <= w]
    n, span = len(win), ((win[-1]["date"] - win[0]["date"]).days if win else 0)
    out = {"status": "assessed", "label": "derived", "unit": unit, "points": n, "span_days": span, "window_days": w, **({"window_basis": w_basis} if w_basis else {})}
    nq = sum(1 for p in quiet if p["date"] <= now and (now - p["date"]).days <= w)
    if nq: out["quiet_period"] = f"quiet period: not compared ({plural(nq, 'reading')} inside {', '.join(sorted({in_quiet(p['date'], periods=QUIET) for p in quiet}))} left out)"
    if n < mp or span < ms:
        out["status"] = f"not assessed: {plural(n, 'point')} over {span} days in the last {w} days; needs at least {mp} points spanning {ms} days"
        return out
    v = [p["value"] for p in win]
    flat = cfg["flat_within"] if flat is None else flat
    chg = round(v[-1] - v[0], 1)
    falls = rises = 0
    for i in range(n - 1, 0, -1):
        if v[i] < v[i - 1]: falls += 1
        else: break
    for i in range(n - 1, 0, -1):
        if v[i] > v[i - 1]: rises += 1
        else: break
    hi, lo = max(v), min(v)
    peak = [p for p in win if p["value"] == hi][-1]; trough = [p for p in win if p["value"] == lo][-1]   # a tie goes to the newest
    pt = lambda p, q=False: {"date": p["date"].isoformat(), "value": p["value"], **({"quote": p["quote"]} if q else {})}
    ivs = [(win[i + 1]["date"] - win[i]["date"]).days for i in range(n - 1)]
    med = statistics.median(ivs)
    dchg, basis = chg, None
    if n >= 6 and (avg or (cad is not None and cad <= 2)):
        # daily (noisy) readings: the direction compares the average of the first third of the window with the last third, never two single
        # readings (a flat series with daily noise is not 'falling'); the flat line is the same
        k = n // 3; a0, a1 = sum(v[:k]) / k, sum(v[-k:]) / k
        dchg = round(a1 - a0, 1); basis = f"average of the first {k} readings ({round(a0, 1)}) against the last {k} ({round(a1, 1)})"
    out.update(first=pt(win[0]), last=pt(win[-1]), change=chg, direction="flat" if abs(dchg) <= flat else ("falling" if dchg < 0 else "rising"),
               **({"direction_basis": basis} if basis else {}),
               consecutive_falls=falls, consecutive_rises=rises, peak=pt(peak, True), trough=pt(trough, True),
               gaps=[{"from": win[i]["date"].isoformat(), "to": win[i + 1]["date"].isoformat(), "days": ivs[i]} for i in range(n - 1) if gaps and ivs[i] > 2 * med],
               origin={"source": 0, "snapshot": 0, **Counter(p["origin"] for p in win)}, spark=thin(v), monthly=monthly_readings(win, every), evidence=[ev(source, rid, win[0]), ev(source, rid, win[-1])],
               tail=[{"date": p["date"].isoformat(), "value": p["value"], "quote": p["quote"]} for p in win[-max(4, cfg["ticket_buckets"], cfg["touch_gaps"]):]])
    if peak["date"] > win[0]["date"] and lo == v[0] and hi - v[-1] > flat and chg > flat:
        # the series starts at its low and has since fallen from a higher peak: "rose from the low" is not the whole story (a holiday trough,
        # a seasonal start): the trend is for the CSM's understanding, never a figure for the customer
        out["customer_safe"] = False
        out["not_safe_because"] = (f"starts at its low ({v[0]} on {win[0]['date'].isoformat()}) and has fallen from its peak ({hi} on {peak['date'].isoformat()}) since: "
                                   "a rise from a trough is not like compared with like")
        out["fall_from_peak"] = round(v[-1] - hi, 1)
    if drop30:
        # The largest fall between any two points no more than 30 days apart (the context the A-04 alert needs), by pair.
        best = (0, None, None)
        for i in range(n):
            for j in range(i + 1, n):
                if (win[j]["date"] - win[i]["date"]).days <= 30 and win[j]["value"] - win[i]["value"] < best[0]:
                    best = (round(win[j]["value"] - win[i]["value"], 1), win[i]["date"].isoformat(), win[j]["date"].isoformat())
        out["largest_fall_30d"] = {"points": best[0], "from": best[1], "to": best[2]}
    if name == "licensed":
        out["steps"] = [{"from": {"date": win[i]["date"].isoformat(), "value": v[i], "quote": win[i]["quote"]}, "to": {"date": win[i + 1]["date"].isoformat(), "value": v[i + 1], "quote": win[i + 1]["quote"]},
                         "change": fnum(round(v[i + 1] - v[i], 1))} for i in range(n - 1) if v[i + 1] != v[i]]
    return out

def year_ago(pts, cfg, now):
    """The same window one year earlier, for checking a seasonal note against the record instead of taking it on trust.
    two analysts could not tell whether last year showed the same dip, and one misread it."""
    w = cfg["window_days"]; end = now - timedelta(days=365); start = end - timedelta(days=w)
    win = sorted((p for p in pts if start <= p["date"] <= end), key=lambda p: p["date"])
    span = f"{longdate(start)} to {longdate(end)}"
    if len(win) < 2: return {"status": f"not available: {plural(len(win), 'snapshot')} between {span}", "label": "derived"}
    f, l = win[0], win[-1]; low = min(win, key=lambda p: p["value"]); ch = round(l["value"] - f["value"], 1)
    verb = "fell" if ch <= -cfg["flat_within"] else "rose" if ch >= cfg["flat_within"] else "held"
    return {"status": "available", "label": "derived", "points": len(win), "first": {"date": f["date"].isoformat(), "value": f["value"]},
            "last": {"date": l["date"].isoformat(), "value": l["value"]}, "low": {"date": low["date"].isoformat(), "value": low["value"]}, "change": ch,
            "sentence": f"Same window a year earlier ({span}): {V.live_share} {verb} {abs(ch)} points, from {f['value']}% on {longdate(f['date'])} to {l['value']}% on {longdate(l['date'])}, "
                        f"low {low['value']}% on {longdate(low['date'])} ({plural(len(win), 'snapshot')})."}

def seat_series(raw, cfg, now, aid):
    tel = [t for t in raw["tel"] if t["activated"] is not None]
    enr = [{"date": t["date"], "value": pct(t["activated"], t["licensed"]), "origin": t["origin"],
            "quote": f"{V.live_word} {fnum(t['activated'])} of {fnum(t['licensed'])} licensed"} for t in tel if t["licensed"]]
    act = [{"date": t["date"], "value": pct(t["active"], t["activated"]), "origin": t["origin"],
            "quote": f"active in 30 days {fnum(t['active'])} of {fnum(t['activated'])} {V.live_word}"} for t in tel if t["active"] is not None and t["activated"]] or \
          [{"date": t["date"], "value": pct(t["active"], t["licensed"]), "origin": t["origin"],      # one active count: its share of licensed (derived)
            "quote": f"active in 30 days {fnum(t['active'])} of {fnum(t['licensed'])} licensed (derived: no separate live count)"}
           for t in raw["tel"] if t.get("activated") is None and t.get("active") is not None and t.get("licensed")]
    lic = [{"date": t["date"], "value": fnum(t["licensed"]), "origin": t["origin"], "quote": f"licensed {fnum(t['licensed'])} {V.units}"} for t in raw["tel"] if t["licensed"]]
    out = {"activation_pct": numeric("activation_pct", "points", enr, cfg, now, "telemetry", aid, drop30=True),
           "active_30d_pct": numeric("active_30d_pct", "points", act, cfg, now, "telemetry", aid, drop30=True),
           "licensed": numeric("licensed", V.units, lic, cfg, now, "telemetry", aid, flat=0)}
    out["activation_pct"]["same_window_last_year"] = year_ago(enr, cfg, now)
    skipped = len(raw["tel"]) - len(enr)
    if skipped: out["activation_pct"]["skipped_points"] = skipped   # rows without a licensed or activated count are not guessed at
    return out

def usage_series(raw, cfg, now, aid):
    """The usage volume (API calls, transactions ...) as the export gives it, one reading per date. Flat is the shipped flat line read as a
    percentage of the first reading (no new number). Only for an export that carries a usage volume, so other records are unchanged."""
    pts = [{"date": t["date"], "value": fnum(t["usage"]), "origin": t["origin"], "quote": f"{usage_settings().get('unit')} {fnum(t['usage'])}"} for t in raw["tel"] if t.get("usage") is not None]
    if not pts: return {}
    first = min(pts, key=lambda p: p["date"])["value"] or 0
    out = numeric("usage_volume", usage_settings().get("unit"), pts, cfg, now, "telemetry", aid, flat=abs(first) * cfg["flat_within"] / 100, avg=True)
    out["flat_basis"] = f"within {cfg['flat_within']}% of the first reading (the trend's flat line, read as a percentage)"
    return {"usage_volume": out}

def score_series(raw, cfg, now, aid):
    mk = lambda key, label: [{"date": s["date"], "value": fnum(s[key]), "origin": s["origin"], "quote": f"{label} {fnum(s[key])}"} for s in raw["scores"] if s[key] is not None]
    return {"health_score": numeric("health_score", "points", mk("health", "health score"), cfg, now, "gainsight", aid),
            "nps": numeric("nps", "points", mk("nps", "NPS"), cfg, now, "gainsight", aid)}

def feature_series(raw, cfg, now, aid):
    pts = [{"date": f["date"], "value": len(f["in_use"]), "origin": f["origin"], "quote": first_words(f"{len(f['in_use'])} features in use: {', '.join(sorted(f['in_use'])) or 'none'}")} for f in raw["feats"]]
    return {"features_in_use": numeric("features_in_use", "features", pts, cfg, now, "feature_usage", aid, flat=0)}

def ticket_series(raw, cfg, now, aid):
    """Non-overlapping buckets back from the as-of date; a bucket counts only when it lies fully inside what the export covers."""
    b, w = cfg["ticket_bucket_days"], cfg["window_days"]
    mp = cfg["ticket_buckets"]
    base = {"label": "derived", "unit": "tickets", "points": 0, "span_days": 0, "window_days": w, "bucket_days": b}
    def na(why): return {"tickets_opened": {"status": f"not assessed: {why}", **base}}
    if not raw["tickets_known"]: return na("no ticket export")
    tix = [t for t in raw["tickets"] if t["created"] and t["created"] <= now]
    open_only = bool(tix) and not any(t["closed"] for t in tix)
    if open_only:
        seen = [t["first_seen"] for t in tix if t["first_seen"]]
        if not seen: return na("the export holds open tickets only and carries no first-seen date, so what it covers is unknown")
        cover, how = min(seen), "the earliest first-seen date (open tickets only)"
    elif tix: cover, how = min(t["created"] for t in tix), "the earliest ticket created date"
    else: return na("no tickets in the export, so what it covers is unknown")
    pts = []
    for i in range(min(13, w // b)):
        end, start = now - timedelta(days=i * b), now - timedelta(days=(i + 1) * b - 1)
        if start < cover: break   # a bucket reaching back before the coverage is not counted
        c = sum(1 for t in tix if start <= t["created"] <= end)
        pts.append({"date": end, "value": c, "origin": "source", "quote": f"{plural(c, 'ticket')} created {start.isoformat()} to {end.isoformat()}"})
    # A move of one or two tickets between buckets is noise, not a direction: it must not tip the account's overall direction.
    out = numeric("tickets_opened", "tickets", pts, cfg, now, "tickets", aid, min_points=mp, gaps=False, flat=cfg.get("ticket_flat_within", 2), every=True)
    out.update(bucket_days=b, coverage_starts=cover.isoformat(), coverage_basis=how)
    if out["status"] != "assessed":
        out["status"] += f" (coverage starts {cover.isoformat()}, {how}; only buckets fully inside it count)"
    return {"tickets_opened": out}

def touch_series(raw, cfg, now, aid):
    """Gaps in days between the newest touches (Call, Meeting, Email, Update); same-day touches count as one occasion."""
    days = {}
    for t in sorted(raw["touches"], key=lambda t: t["date"]):
        if t["date"] <= now: days[t["date"]] = t
    ts = [t for _, t in sorted(days.items())][-14:]
    pts = [{"date": ts[i + 1]["date"], "value": (ts[i + 1]["date"] - ts[i]["date"]).days, "origin": "source",
            "quote": f"{(ts[i + 1]['date'] - ts[i]['date']).days} days between {ts[i]['type']} on {ts[i]['date'].isoformat()} ({ts[i]['id'] or 'no id'}) and {ts[i + 1]['type']} on {ts[i + 1]['date'].isoformat()} ({ts[i + 1]['id'] or 'no id'})"}
           for i in range(len(ts) - 1)]
    # Widening gaps mean few recent touches, so the usual 91-day window would hide exactly the case this series exists for:
    # the touch series looks back over the events retention instead.
    out = numeric("touch_gap_days", "days", pts[-cfg["touch_gaps"]:], cfg, now, "gainsight", aid, min_points=cfg["touch_gaps"], gaps=False, flat=0, window=cfg.get("touch_window_days", 365))
    out["touches_used"] = len(ts)
    return {"touch_gap_days": out}

def deal_series(raw, cfg, now, aid):
    """Per opportunity id: how often the close date moved later between snapshots, and whether the stage moved backward."""
    w = cfg["window_days"]
    snaps = [s for s in sorted(raw["comm"], key=lambda s: s["date"]) if s["date"] <= now and (now - s["date"]).days <= w]
    n, span = len(snaps), ((snaps[-1]["date"] - snaps[0]["date"]).days if snaps else 0)
    out = {"status": "assessed", "label": "derived", "unit": "opportunities", "points": n, "span_days": span, "window_days": w}
    dmin = cfg.get("deal_min_snapshots", 3)      # two pushes of a close date show in three snapshots; four would hide a slip for one more ingest
    if n < dmin or span < cfg["min_span_days"]:
        out["status"] = f"not assessed: {plural(n, 'snapshot')} over {span} days in the last {w} days; needs at least {dmin} snapshots spanning {cfg['min_span_days']} days"
        return {"deal": out}
    per = {}
    for s in snaps:
        for o in s["opps"]:
            if o.get("id"): per.setdefault(o["id"], []).append((s, o))
    opps = []
    for oid, rows in per.items():
        pushes = back = 0
        for (_, p), (_, c) in zip(rows, rows[1:]):
            d0, d1 = parse_date(p.get("close_date")), parse_date(c.get("close_date"))
            if d0 and d1 and d1 > d0: pushes += 1
            s0, s1 = str(p.get("stage") or "").lower(), str(c.get("stage") or "").lower()
            if s0 in STAGES and s1 in STAGES and STAGES.index(s1) < STAGES.index(s0): back += 1
        q = lambda s, o: {"source": "opportunities", "record_id": oid, "date": s["date"].isoformat(), "quote": first_words(f"{o.get('type')} opportunity {oid}, stage {o.get('stage')}, close date {o.get('close_date')}")}
        opps.append({"id": oid, "type": rows[-1][1].get("type"), "snapshots": len(rows), "close_date_first": rows[0][1].get("close_date"), "close_date_last": rows[-1][1].get("close_date"),
                     "stage_first": rows[0][1].get("stage"), "stage_last": rows[-1][1].get("stage"), "pushes": pushes, "stage_moves_backward": back, "evidence": [q(*rows[0]), q(*rows[-1])]})
    out.update(opportunities=opps, pushes_total=sum(o["pushes"] for o in opps), stage_moves_backward_total=sum(o["stage_moves_backward"] for o in opps),
               origin={"source": 0, "snapshot": 0, **Counter(s["origin"] for s in snaps)},
               evidence=[{"source": "opportunities", "record_id": aid, "date": s["date"].isoformat(), "quote": f"{plural(len(s['opps']), 'opportunity')} on record"} for s in (snaps[0], snaps[-1])])
    return {"deal": out}

# ---- the account's overall direction ------------------------------------------------------------------------------
def overall(series, cfg):
    """worsening / improving / steady / mixed / not assessed, from activation, active share and tickets opened only."""
    votes, why = {}, []
    for k in DIRECTION_SERIES:
        s = series.get(k) or {}
        if s.get("status") != "assessed": continue
        f, l, d = s["first"], s["last"], s["direction"]
        votes[k] = 0 if d == "flat" else (-1 if (d == "rising") == (k == "tickets_opened") else 1)
        if k == "usage_volume":
            verb = {"falling": "fell", "rising": "rose", "flat": "held"}[d]
            why.append(f"{s['unit']} {verb} from {f['value']:,} on {longdate(f['date'])} to {l['value']:,} on {longdate(l['date'])} ({plural(s['points'], 'reading')} over {s['span_days']} days"
                       + (f"; direction from the {s['direction_basis']}" if s.get("direction_basis") else "") + ")")
            continue
        span = f"({plural(s['points'], 'reading')} over {s['span_days']} days)"     # 'readings', so nobody takes it for percentage points
        if k == "tickets_opened":
            why.append(f"tickets opened per {s['bucket_days']} days {'rose' if d == 'rising' else 'fell' if d == 'falling' else 'held'} from {f['value']} to {l['value']} between {longdate(f['date'])} and {longdate(l['date'])} {span}")
        else:
            nm = V.live_share if k == "activation_pct" else "active share"
            verb = {"falling": f"fell {abs(s['change'])} points", "rising": f"rose {abs(s['change'])} points", "flat": f"moved {abs(s['change'])} points (within {cfg['flat_within']})"}[d]
            why.append(f"{nm} {verb} from {f['value']}% on {longdate(f['date'])} to {l['value']}% on {longdate(l['date'])} {span}")
    if not votes:
        reasons = "; ".join(f"{k}: {series[k]['status'].replace('not assessed: ', '')}" for k in DIRECTION_SERIES if k in series)
        return "not assessed", f"No series that sets the direction could be assessed ({reasons})."
    v = set(votes.values())
    d = "mixed" if -1 in v and 1 in v else "worsening" if -1 in v else "improving" if 1 in v else "steady"
    s = "; ".join(why)
    return d, s[0].upper() + s[1:] + "."

# ---- one account -----------------------------------------------------------------------------------------------------
def trends_for(a, cfg, now, on, root):
    global QUIET
    QUIET = quiet_periods(company() or {}, a)      # only the quiet periods that cover this account (a period may name accounts or a segment)
    aid = a["account_id"]
    sf = root / "accounts" / f"{aid}.json"
    note = None
    if on and sf.is_file(): raw, hist = raw_from_store(json.loads(sf.read_text(encoding="utf-8"))), "on"
    else:
        raw, hist = raw_from_record(a, now), "off"
        if on: note = "history is on but this account has no store file; the account record was used"
    series = {}
    for fn in (seat_series, score_series, feature_series, ticket_series, touch_series, deal_series, usage_series): series.update(fn(raw, cfg, now, aid))
    d, why = overall(series, cfg)
    out = {"account_id": aid, "as_of": now.isoformat(), "history": hist, "series": {k: series[k] for k in SERIES + [x for x in ("usage_volume",) if x in series]},
           "direction": d, "direction_why": why}
    if QUIET: out["quiet_periods"] = [f"{n} ({a[0]:02d}-{a[1]:02d} to {b[0]:02d}-{b[1]:02d})" for n, a, b in QUIET]
    if note: out["history_note"] = note
    return out

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    val = lambda f, d=None: argv[argv.index(f) + 1] if f in argv and argv.index(f) + 1 < len(argv) else d
    base = lambda p: Path(p) if Path(p).is_absolute() else ROOT / p
    acc_dir, out_dir, only = base(val("--accounts", "data/accounts")), base(val("--out", "data/trends")), val("--account")
    cfg, now, on, root = trend_config(), today(), history_on(), store_root()
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(acc_dir.glob("*.json"))
    if not files and not only: sys.exit(f"STOP: no account records in {acc_dir.relative_to(ROOT) if acc_dir.is_relative_to(ROOT) else acc_dir}. Run python3 scripts/ingest.py first.")
    if only:
        files = [f for f in files if f.stem == only]
        if not files: sys.exit(f"no account record for {only} in {acc_dir}")
    else:
        for old in out_dir.glob("*.json"): old.unlink()
    n = Counter(); with_history = 0
    for f in files:
        t = trends_for(json.loads(f.read_text(encoding="utf-8")), cfg, now, on, root)
        (out_dir / f.name).write_text(json.dumps(t, indent=1) + "\n", encoding="utf-8")
        n[t["direction"]] += 1; with_history += t.get("history") == "on"
    order = ("worsening", "improving", "steady", "mixed", "not assessed")
    # "history off" only when no account has a single reading; otherwise say how many accounts have readings
    hist_note = f"history readings for {with_history} of {len(files)} accounts" if with_history else "history off"
    print(f"trends for {len(files)} accounts as of {now} ({hist_note}): " + ", ".join(f"{k} {n[k]}" for k in order) + f" -> {out_dir}")

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    main()

#!/usr/bin/env python3
"""Shadow trend candidates (docs/HISTORY.md section 5): T-01 to T-09, from data/trends/<id>.json.

Shadow means context for the analysts, not scored: a trend candidate never moves the red / yellow / green band, and
rank_actions does not read these files. Every candidate is a valid signal (scripts/validate.py) with two or more dated
evidence entries, plus "for" (adoption, risk or expansion) and "shadow": true. The thresholds come from config/history.json
("trend") and config/company.json ("adoption"); the numbers and dates are copied from the trends file, never worked out here.

The T- ids are not use cases in config/data_contract.json, so there is no capability gate: a series that is "not assessed"
in the trends file cannot fire anything, and that is the gate.

Usage: python3 scripts/trend_triggers.py [--trends DIR] [--accounts DIR] [--metrics DIR] [--out FILE]
Default output: signals/trend/<today>.candidates.jsonl (an empty file when nothing fires)
"""
import json, sys
from collections import Counter
from pathlib import Path
from common import ROOT, company, today, parse_date, vocab
from compute_trends import trend_config, longdate

V = vocab()

def arg(flag, default):
    p = sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv and sys.argv.index(flag) + 1 < len(sys.argv) else default
    return Path(p) if Path(p).is_absolute() else ROOT / p

def pt(p):
    """A point as 'X% on 21 August 2026'."""
    return f"{p['value']}% on {longdate(p['date'])}"

def evidence_of(series_ev):
    return [dict(e) for e in series_ev]

def point_ev(source, aid, p):
    return {"source": source, "record_id": aid, "date": p["date"], "quote": p["quote"]}

def evaluate(t, a, m, cfg, ad, now):
    """Candidates for one account. t: its trends file, a: its record, m: its metrics (may be empty)."""
    aid, S, out = t["account_id"], t["series"], []
    ok = lambda k: (S.get(k) or {}).get("status") == "assessed"
    def add(tid, sev, for_, summary, evidence, key=None):
        out.append({"signal_id": f"trend-{tid}-{aid}-{key + '-' if key else ''}{now.isoformat()}", "account_id": aid, "account_name": a.get("name"), "segment": a["segment"],
                    "segment_source": a.get("segment_source"), "agent": "trend-script", "trigger_id": tid, "severity": sev, "summary": summary, "evidence": evidence,
                    "confidence": 1.0, "uncertainty": "", "needs_judgement": [], "data_freshness_ok": not m.get("telemetry_stale", False), "recommended_play": None,
                    "status": "candidate", "for": for_, "shadow": True})
    enr, act = S.get("activation_pct") or {}, S.get("active_30d_pct") or {}
    span = lambda s: f"{s['points']} readings over {s['span_days']} days"     # readings, so nobody takes them for percentage points

    if ok("activation_pct"):
        f, l = enr["first"], enr["last"]
        # T-01: sustained decline
        if enr["consecutive_falls"] >= cfg["sustained_fall_min_steps"] and enr["change"] <= -cfg["sustained_fall_min_points"]:
            lf = enr.get("largest_fall_30d") or {}
            note = (f" No single 30-day drop reached the {ad['drop_points_30d']}-point alert (largest {abs(lf['points'])} points)."
                    if lf and lf.get("points", 0) > -ad["drop_points_30d"] else
                    f" A 30-day drop of {abs(lf['points'])} points ({longdate(lf['from'])} to {longdate(lf['to'])}) reached the {ad['drop_points_30d']}-point alert.")
            add("T-01", "medium", "adoption", f"{V.Live_noun} fell at {enr['consecutive_falls']} snapshots in a row, by {abs(enr['change'])} points from {pt(f)} to {pt(l)} ({span(enr)}).{note}", evidence_of(enr["evidence"]))
        # T-02, two forms. (a) A recovery needs a fall first: a series that only climbs from a healthy first point is growth (T-08's business).
        # (b) A series whose first reading is already below the day-90 threshold and climbs from its low is good news too: the store's first reading
        # is often the low point (a static export uploaded day by day), so no fall is visible.
        tr = enr["trough"]
        rise = round(l["value"] - tr["value"], 1)
        # the climb itself must cover the series' minimum span (trend.min_span_days): a two-seat move in one week is noise, not a recovery
        climb_ok = (parse_date(l["date"]) - parse_date(tr["date"])).days >= cfg["min_span_days"] if parse_date(l["date"]) and parse_date(tr["date"]) else False
        if climb_ok and f["date"] < tr["date"] < l["date"] and round(f["value"] - tr["value"], 1) > cfg["flat_within"] and rise >= cfg["recovery_min_points"]:
            add("T-02", "info", "adoption", f"{V.Live_noun} recovered {rise} points from its low of {pt(tr)} to {pt(l)} ({span(enr)}).",
                [point_ev("telemetry", aid, tr), enr["evidence"][1]])
        elif climb_ok and f["value"] < ad["day90_min_pct"] and rise >= cfg["recovery_min_points"] and l["value"] > f["value"]:
            add("T-02", "info", "adoption", f"{V.Live_noun} climbed {rise} points from {pt(tr)} (below the {ad['day90_min_pct']}% expected by day 90) to {pt(l)} ({span(enr)}).",
                [point_ev("telemetry", aid, tr), enr["evidence"][1]])
        # T-03: a plateau under the day-90 target, on a contract older than 90 days
        days = m.get("days_since_contract_start")
        if days is None and parse_date(a.get("contract_start")): days = (now - parse_date(a["contract_start"])).days
        if enr["peak"]["value"] - enr["trough"]["value"] <= cfg["flat_within"] and l["value"] < ad["day90_min_pct"] and days is not None and days > 90:
            add("T-03", "low", "adoption", f"{V.Live_noun} stayed between {enr['trough']['value']}% and {enr['peak']['value']}% across {span(enr)} ({longdate(f['date'])} to {longdate(l['date'])}), "
                f"under the {ad['day90_min_pct']}% expected by day 90; the contract started {days} days before {longdate(now)}.", evidence_of(enr["evidence"]))
        # T-08: headroom closing
        # over 100% is not 'near' anything: it is over the licensed number, E-01's business, never headroom closing
        if enr["direction"] == "rising" and ad["full_pct"] - 5 <= l["value"] <= 100:
            add("T-08", "info", "expansion", f"{V.Live_noun} rose {enr['change']} points from {pt(f)} to {pt(l)}, " + (f"at or above the {ad['full_pct']}% full threshold" if l["value"] >= ad["full_pct"] else
                f"within 5 points of the {ad['full_pct']}% full threshold") + ": headroom is closing.", evidence_of(enr["evidence"]))
    # T-04: the health score does not show the usage fall
    hs = S.get("health_score") or {}
    if ok("health_score") and hs["direction"] in ("rising", "flat"):
        fall = [(nm, s) for nm, s in ((V.live_noun, enr), ("active share", act)) if s.get("status") == "assessed" and s["direction"] == "falling"]
        if fall:
            add("T-04", "medium", "risk", f"Health score is {hs['direction']} ({hs['first']['value']} on {longdate(hs['first']['date'])} to {hs['last']['value']} on {longdate(hs['last']['date'])}) while "
                + " and ".join(f"{nm} fell {abs(s['change'])} points from {pt(s['first'])} to {pt(s['last'])}" for nm, s in fall) + ".",
                evidence_of(hs["evidence"]) + [e for _, s in fall for e in evidence_of(s["evidence"])])
    # T-05: ticket buckets rising
    tk = S.get("tickets_opened") or {}
    if ok("tickets_opened") and tk["consecutive_rises"] >= cfg["ticket_buckets"] - 1:
        tl = tk["tail"][-cfg["ticket_buckets"]:]
        add("T-05", "medium", "risk", f"Tickets opened rose across the last {cfg['ticket_buckets']} {tk['bucket_days']}-day buckets: " + ", ".join(f"{x['value']} (to {longdate(x['date'])})" for x in tl) + ".",
            [point_ev("tickets", aid, tl[0]), point_ev("tickets", aid, tl[-1])])
    # T-06: touch gaps widening
    tg = S.get("touch_gap_days") or {}
    if ok("touch_gap_days") and tg["consecutive_rises"] >= cfg["touch_gaps"] - 1:
        tl = tg["tail"][-cfg["touch_gaps"]:]
        add("T-06", "low", "risk", f"The gaps between logged touches widened across the last {cfg['touch_gaps']} gaps: " + ", ".join(f"{x['value']} days (ending {longdate(x['date'])})" for x in tl) + ".",
            [point_ev("gainsight", aid, tl[0]), point_ev("gainsight", aid, tl[-1])])
    # T-07: one candidate per licence step
    lic = S.get("licensed") or {}
    for st in (lic.get("steps") or []) if ok("licensed") else []:
        down = st["change"] < 0
        add("T-07", "medium" if down else "low", "risk" if down else "expansion",
            f"Licensed {V.units} {'fell' if down else 'rose'} by {abs(st['change'])}, from {st['from']['value']} on {longdate(st['from']['date'])} to {st['to']['value']} on {longdate(st['to']['date'])}.",
            [point_ev("telemetry", aid, st["from"]), point_ev("telemetry", aid, st["to"])], key=st["to"]["date"])
    # T-09: a deal slipping
    dl = S.get("deal") or {}
    for o in (dl.get("opportunities") or []) if ok("deal") else []:
        if o["pushes"] >= 2 or o["stage_moves_backward"] >= 1:
            parts = ([f"its close date moved later {o['pushes']} times, from {o['close_date_first']} to {o['close_date_last']}"] if o["pushes"] >= 2 else []) + \
                    ([f"its stage moved backward {o['stage_moves_backward']} time(s) (first {o['stage_first']}, now {o['stage_last']})"] if o["stage_moves_backward"] else [])
            add("T-09", "medium", "risk", f"{o['type'] or 'Opportunity'} {o['id']}: " + " and ".join(parts) + f" between {longdate(o['evidence'][0]['date'])} and {longdate(o['evidence'][1]['date'])}.", o["evidence"], key=o["id"])
    return out

def main():
    tdir, adir, mdir = arg("--trends", "data/trends"), arg("--accounts", "data/accounts"), arg("--metrics", "data/metrics")
    cfg, now = trend_config(), today()
    ad = company()["adoption"]
    if not list(tdir.glob("*.json")): sys.exit(f"STOP: no trend files in {tdir.relative_to(ROOT) if tdir.is_relative_to(ROOT) else tdir}. Run python3 scripts/compute_trends.py first.")
    sigs = []
    for f in sorted(tdir.glob("*.json")):
        if not (adir / f.name).is_file(): continue   # no account record, no segment: nothing is written for it
        mf = mdir / f.name
        sigs += evaluate(json.loads(f.read_text(encoding="utf-8")), json.loads((adir / f.name).read_text(encoding="utf-8")), json.loads(mf.read_text(encoding="utf-8")) if mf.is_file() else {}, cfg, ad, now)
    out = arg("--out", f"signals/trend/{now.isoformat()}.candidates.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(s) + "\n" for s in sigs), encoding="utf-8")
    by = Counter(s["trigger_id"] for s in sigs)
    print(f"{len(sigs)} shadow trend candidates -> {out}: {dict(sorted(by.items()))}")
    return sigs

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    main()

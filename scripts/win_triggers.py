#!/usr/bin/env python3
"""Win candidates (docs/WINS.md section 2): W-01 to W-06, good news as a signal.

A win is a script-computed signal with two dated points (W-04 and W-05: the dated record). It never moves red / yellow / green
and it never claims a cause. Inputs: data/trends/<id>.json, data/metrics/<id>.json, data/memory/<id>.json (when present), the
account record, and today's risk signals (signals/risk/<today>.jsonl, else .candidates.jsonl) to know whether a medium or higher
risk is open for W-04. Without a risk file W-04 is "not assessed" and nothing fires for it.

The figures and dates are copied from the trends file. The only sums made here are the activated-count comparison (W-01, W-06)
and the W-05 difference between two readings. W-01 and W-06 reuse the T-02 and T-08 rules of trend_triggers, so a win and its
supporting trend candidate always agree. Thresholds: config/history.json ("trend", "wins") and config/company.json.

Usage: python3 scripts/win_triggers.py [--trends DIR] [--accounts DIR] [--metrics DIR] [--memory DIR] [--risk DIR] [--out FILE]
Default output: signals/wins/<today>.candidates.jsonl (an empty file when nothing fires)
"""
import json, re, sys
from datetime import datetime
from collections import Counter
from pathlib import Path
from common import label_evidence, ROOT, company, today, parse_date, load_json, vocab, usage_settings
from common import plural as count_noun
from compute_trends import trend_config, longdate, store_root, history_on, raw_from_store, raw_from_record
import trend_triggers

V = vocab()

WIN_DEFAULTS = {"per_day": 3, "promoter_min": 9, "cooldown_days": 30, "advocacy_cooldown_days": 180, "advocacy_max_per_run": 3, "task_recent_days": 180, "support_min_first_bucket": 4,
                "task_words": ["activate", "activate", "onboard", "deploy", "rollout", "roll out", "token", "certificate", "adoption", "training", "migrat", "customer portal", "patch"]}
PLAYS = {"W-01": "momentum-recognise", "W-02": "deployment-milestone", "W-03": "support-win", "W-04": "advocacy-ask", "W-05": "success-story", "W-06": "headroom-plan"}
OPEN_SEV = ("medium", "high")
SEAT_WINS = ("W-01", "W-02", "W-06")      # built from the seat counts: not news when the telemetry has stopped
STALE_DROPPED = []                          # (account id, trigger id) of seat wins left out because data/metrics says telemetry_stale

def arg(flag, default):
    p = sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv and sys.argv.index(flag) + 1 < len(sys.argv) else default
    return Path(p) if Path(p).is_absolute() else ROOT / p

def wins_config():
    return {**WIN_DEFAULTS, **((load_json("config/history.json") or {}).get("wins") or {})}

def count_of(ev):
    """(activated, licensed) from a trend evidence quote 'activated 1171 of 1300 licensed'; None when the quote has no counts."""
    m = re.search(re.escape(V.live_word) + r" ([\d,]+) of ([\d,]+) licensed", str(ev.get("quote", "")))
    return (int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))) if m else None

GONE = ("inactive", "left", "former", "departed", "removed", "leaver")

def contact_check(a, caps):
    """(ok, note) for W-04: somebody must be there to ask. The contact source is present when the capabilities file says so (else when the
    record lists any contact); then at least one contact whose status is not inactive / left is needed. No source: W-04 stays, with a note."""
    src = ((caps or {}).get("sources") or {}).get("contact")
    present = bool(src.get("present")) if isinstance(src, dict) else bool(a.get("contacts"))
    if not present: return True, "no contact source: confirm who would be asked"
    return any(str(c.get("status") or "").strip().lower() not in GONE for c in a.get("contacts") or []), ""

def tel_counts(a, now):
    """{iso date: (activated, licensed)} from the store's telemetry (else the account record's history): the counts behind a W-05 reading."""
    sf = store_root() / "accounts" / f"{a['account_id']}.json"
    raw = raw_from_store(json.loads(sf.read_text(encoding="utf-8"))) if history_on() and sf.is_file() else raw_from_record(a, now)
    return {r["date"].isoformat(): (r["activated"], r["licensed"]) for r in raw["tel"] if r["activated"] is not None and r["licensed"]}

NPS_DATE_FIELDS = ("nps_date", "nps_survey_date")      # a response date in the Gainsight export; without one the evidence date is only the export date
NO_RESPONSE_DATE = "(response date not in the export)"

MONTHS = "%d %B %Y"
LONG = re.compile(r"\d{1,2} [A-Za-z]+ \d{4}$")

def as_date(txt):
    return datetime.strptime(txt, MONTHS).date() if LONG.match(str(txt)) else parse_date(txt)

def shortdate(txt, with_year=True):
    """'14 November 2026' (or an ISO date) as '14 Nov 2026' ('14 Nov' without the year)."""
    d = as_date(txt)
    return f"{d.day} {d.strftime('%b')}" + (f" {d.year}" if with_year else "")

def span_short(a, b):
    """'12 Oct to 14 Nov 2026'; the year is repeated only when the two dates are in different years."""
    return f"{shortdate(a, as_date(a).year != as_date(b).year)} to {shortdate(b)}"

def headline_of(tid, summary, evidence=None):
    """One short clause with the figures and dates in short form, copied from the summary (no new arithmetic), e.g.
    'activation 64.5% to 81.0% (12 Oct to 14 Nov 2026)', 'tickets 6, 4, 2 a month to 14 Nov 2026', 'NPS 10 (undated)',
    "task 'Re-activate seats' closed 18 Sep 2026; activation 64.8% then 77.0%". Falls back to the summary's first sentence."""
    summary = str(summary or ""); evidence = evidence or []
    first = re.split(r"(?<=\.) ", summary)[0].rstrip(".")
    try:
        if tid in ("W-01", "W-02", "W-06"):
            m = re.findall(r"(\d+(?:\.\d+)?)% on (\d{1,2} [A-Za-z]+ \d{4})", summary)
            if len(m) >= 2: return f"{V.live_share} {m[0][0]}% to {m[1][0]}% ({span_short(m[0][1], m[1][1])})"
        elif tid == "W-03":
            m = re.findall(r"(\d+) \(to (\d{1,2} [A-Za-z]+ \d{4})\)", summary); d = re.search(r"(\d+)-day", summary)
            if m: return f"tickets {', '.join(v for v, _ in m)} " + ("a month" if d and d.group(1) == "30" else f"per {d.group(1)} days" if d else "per period") + f" to {shortdate(m[-1][1])}"
        elif tid == "W-04":
            n = re.search(r"NPS (?:is )?(\d+)", summary)
            if n: return f"NPS {n.group(1)} (" + ("undated" if NO_RESPONSE_DATE in summary or not evidence else shortdate(evidence[-1]["date"])) + ")"
        elif tid == "W-05":
            m = re.search(r'Task "(.+?)" \(.+?\) closed on (\d{1,2} [A-Za-z]+ \d{4})\. ' + re.escape(V.Live_share) + r' was (\d+(?:\.\d+)?)% on .+? and (\d+(?:\.\d+)?)% on ', summary)
            if m: return f"task '{m.group(1)}' closed {shortdate(m.group(2))}; {V.live_share} {m.group(3)}% then {m.group(4)}%"
    except (ValueError, TypeError, KeyError, AttributeError): pass
    return first

def pt(p):
    return f"{p['value']}% on {longdate(p['date'])}"

def open_risks(rows, aid):
    return [r for r in rows if r.get("account_id") == aid and r.get("severity") in OPEN_SEV and r.get("status") != "dismissed"]

def evaluate(t, a, m, mem, risk_rows, cfg, ad, wc, nps_max, now, caps=None, tel=None):
    """Win candidates for one account. t: its trends file, a: its record, m: its metrics (may be empty), mem: its memory file (may be None)."""
    aid, S, out = t["account_id"], t["series"], []
    ok = lambda k: (S.get(k) or {}).get("status") == "assessed"
    def add(tid, summary, evidence, key=None, uncertainty=""):
        out.append({"signal_id": f"win-{tid}-{aid}-{key + '-' if key else ''}{now.isoformat()}", "dedupe_key": f"{aid}:{tid}" + (f":{key}" if key else ""),
                    "account_id": aid, "account_name": a.get("name"), "segment": a["segment"], "segment_source": a.get("segment_source"),
                    "agent": "win-script", "kind": "win", "trigger_id": tid, "severity": "info", "summary": summary, "evidence": evidence, "confidence": 1.0,
                    "uncertainty": uncertainty, "needs_judgement": [], "data_freshness_ok": not m.get("telemetry_stale", False),
                    "recommended_play": PLAYS[tid], "status": "candidate", "headline": headline_of(tid, summary, evidence)})
    enr = S.get("activation_pct") or {}
    trend_sigs = {s["trigger_id"]: s for s in trend_triggers.evaluate(t, a, m, cfg, ad, now)}
    if ok("activation_pct"):
        f, l = enr["first"], enr["last"]
        cf, cl = count_of(enr["evidence"][0]), count_of(enr["evidence"][1])
        grew = bool(cf and cl and cl[0] > cf[0] and cl[1] >= cf[1])     # W-02 and W-06: activated count up AND licensed count not down (a licence cut is E-01 or a contraction check, not a win)
        cnt = f" {V.Live_word} {V.units} went from {cf[0]} to {cl[0]} ({cf[1]} licensed on {longdate(f['date'])}, {cl[1]} on {longdate(l['date'])})." if cf and cl else ""
        # W-01: T-02 (either form) and the activated count rose. One start point: the low (the trough is the first reading in the climb form), so the
        # seat counts and the dates describe the stretch the sentence names. The readings count and span of the whole window are dropped.
        if "T-02" in trend_sigs:
            e0, e1 = trend_sigs["T-02"]["evidence"][0], trend_sigs["T-02"]["evidence"][1]
            c0, c1 = count_of(e0), count_of(e1)
            if c0 and c1 and c1[0] > c0[0]:      # a licence cut can lift the percentage with fewer seats activated: not a win
                have = {x["date"] for x in trend_sigs["T-02"]["evidence"]}
                text = re.sub(r" \(\d+ readings? over \d+ days\)\.$", ".", trend_sigs["T-02"]["summary"])
                add("W-01", text + f" {V.Live_word} {V.units} went from {c0[0]} to {c1[0]} ({c0[1]} licensed on {longdate(e0['date'])}, {c1[1]} on {longdate(e1['date'])}).",
                    list(trend_sigs["T-02"]["evidence"]) + [e for e in enr["evidence"] if e["date"] not in have])
        # W-02: first reading below full, last at or above (but not over 100%: that is an over-licence matter, E-01)
        if f["value"] < ad["full_pct"] <= l["value"] <= 100 and grew:
            add("W-02", f"{V.Live_share} went from {pt(f)} to {pt(l)}, crossing the {ad['full_pct']}% mark inside the window.{cnt}", list(enr["evidence"]))
        # W-06: T-08 and the activated count rose
        if "T-08" in trend_sigs and grew:
            add("W-06", trend_sigs["T-08"]["summary"] + cnt, list(enr["evidence"]))
    # W-03: tickets opened fell across the last ticket_buckets buckets, the last at most half the first, the first at least wins.support_min_first_bucket
    tk, nb = S.get("tickets_opened") or {}, cfg["ticket_buckets"]
    if ok("tickets_opened") and len(tk.get("tail") or []) >= nb:
        tl = tk["tail"][-nb:]; v = [x["value"] for x in tl]
        if all(v[i + 1] < v[i] for i in range(nb - 1)) and v[-1] * 2 <= v[0] and v[0] >= wc["support_min_first_bucket"]:      # 3, 2, 1 is noise: the trend series calls it flat
            add("W-03", f"Tickets opened fell across the last {nb} {tk['bucket_days']}-day buckets: " + ", ".join(f"{x['value']} (to {longdate(x['date'])})" for x in tl) + ".",
                [trend_triggers.point_ev("tickets", aid, tl[0]), trend_triggers.point_ev("tickets", aid, tl[-1])])
    # W-04: promoter, no medium-or-higher risk open, no detractor reading in the window
    ns = S.get("nps") or {}
    nps = m.get("nps")
    if nps is None and ok("nps"): nps = ns["last"]["value"]
    resp = next((parse_date(((a.get("gainsight") or {}).get(k))) for k in NPS_DATE_FIELDS if parse_date((a.get("gainsight") or {}).get(k))), None)
    enr_now = m.get("activation_pct") if isinstance(m.get("activation_pct"), (int, float)) else (enr["last"]["value"] if ok("activation_pct") else None)
    if nps is not None and nps >= wc["promoter_min"] and risk_rows is not None and not open_risks(risk_rows, aid) \
            and not (ok("nps") and ns["trough"]["value"] < wc["promoter_min"]) and t.get("direction") != "worsening" \
            and not (enr_now is not None and enr_now < ad["day90_min_pct"]) and contact_check(a, caps)[0]:
        if ok("nps"):
            ev = [{"source": "gainsight", "record_id": aid, "date": e["date"], "quote": e["quote"]} for e in ns["evidence"]]
            if resp: ev[-1]["date"] = resp.isoformat()
            note = (f" The {ns['points']} NPS readings in the exports of the last {ns['window_days']} days were all at or above {wc['promoter_min']}"      # export dates are not response dates: no series window is named
                    + ("." if resp else "; response dates are not in the export."))
        else:
            ev = [{"source": "gainsight", "record_id": aid, "date": resp.isoformat() if resp else (m.get("as_of") or now.isoformat()), "quote": f"NPS {nps} in the Gainsight record"}]
            note = " The NPS series is not assessed (too few readings), so the dated record is the as-of date of the Gainsight export."
        lead = f"Latest NPS is {nps}" if resp else f"Latest reading: NPS {nps} {NO_RESPONSE_DATE}"      # the export date is the record date only, never the response date
        add("W-04", f"{lead}, at or above the promoter line of {wc['promoter_min']}; no risk signal of medium or higher is open.{note}", ev,
            uncertainty=" ".join(x for x in ("" if ok("nps") else "NPS history not assessed: only the latest reading was checked.", contact_check(a, caps)[1]) if x))
        out[-1]["_rank"] = (nps, enr_now if enr_now is not None else -1, (a.get("arr") or {}).get("amount") or -1)      # strongest first when W-04 is capped; removed before writing
    # W-05: a closed task whose two readings show activation up
    td = (mem or {}).get("tasks_done")
    words = [str(w).lower() for w in wc["task_words"]]
    norm = lambda x: re.sub(r"[-_]+", " ", str(x or "").lower())
    qual = []
    for r in (td if isinstance(td, list) else []) if t.get("direction") != "worsening" else []:     # a success story must not contradict today's picture
        cd0 = parse_date(r.get("closed"))
        if not cd0 or cd0 > now or (now - cd0).days > wc["task_recent_days"]: continue
        if not any(w in norm(" ".join(str(r.get(k) or "") for k in ("name", "type", "reason"))) for w in words): continue
        qual.append((cd0, str(r.get("id")), r))
    qual.sort(key=lambda x: (x[0], x[1]), reverse=True)      # one W-05 per account: the most recent qualifying task that shows the rise
    for _, _, r in qual:
        b, c = (r.get("at_close") or {}).get("activation_pct"), (r.get("after") or {}).get("activation_pct")
        if not isinstance(b, (int, float)) or not isinstance(c, (int, float)): continue
        diff = round(c - b, 1)
        bd, cd = r["at_close"].get("snapshot_date"), r["after"].get("snapshot_date")
        k0, k1 = (tel or {}).get(str(bd)), (tel or {}).get(str(cd))      # the store's counts at both readings: a licence cut lifts the percentage with no seat activated
        if diff >= cfg["recovery_min_points"] and k0 and k1 and k1[0] > k0[0] and k1[1] >= k0[1]:
            add("W-05", f"Task \"{r['name']}\" ({r['id']}) closed on {longdate(r['closed'])}. {V.Live_share} was {b}% on {longdate(bd)} and {c}% on {longdate(cd)}, up {diff} points. Two readings, not a cause.",
                [{"source": "task", "record_id": r["id"], "date": r["closed"], "quote": f"task {r['name']} closed {r['closed']}"},
                 {"source": "telemetry", "record_id": aid, "date": bd, "quote": f"{V.live_share} {b}% at the task close reading"},
                 {"source": "telemetry", "record_id": aid, "date": cd, "quote": f"{V.live_share} {c}% at the later reading"}], key=str(r["id"]))
            break
    usage_wins(add, a, m, ad, now)
    if m.get("telemetry_stale"):
        STALE_DROPPED.extend((aid, x["trigger_id"]) for x in out if x["trigger_id"] in SEAT_WINS)
        out = [x for x in out if x["trigger_id"] not in SEAT_WINS]
    return out

def usage_wins(add, a, m, ad, now):
    """Wins on usage volume (from data/metrics; the windows were added up by compute_metrics.py). W-02: usage crossed the full line
    (adoption.full_pct) of the monthly commit inside the window, not over 100% (over commit is E-01). W-01: usage rose by at least
    usage.rise_pct_30d; that line has no shipped value, so without it W-01 on usage is not assessed (start.py and adoption_triggers.py say so)."""
    us = usage_settings(); u = us["unit"]; aid = a["account_id"]
    if m.get("usage_30d") is None or m.get("usage_prev_30d") is None or m.get("telemetry_stale"): return
    ev = [{"source": "telemetry", "record_id": aid, "date": m.get("usage_prev_as_of"), "quote": f"{u} {m['usage_prev_30d']:,} in the earlier window"},
          {"source": "telemetry", "record_id": aid, "date": m.get("usage_as_of"), "quote": f"{u} {m['usage_30d']:,} in the latest window"}]
    p0, p1, full = m.get("usage_prev_vs_commit_pct"), m.get("usage_vs_commit_pct"), us["full_pct"]
    if p0 is not None and p1 is not None and full is not None and p0 < full <= p1 <= 100:
        add("W-02", f"{u[:1].upper() + u[1:]} reached {p1}% of the monthly commit, from {p0}% ({m.get('usage_window')}), crossing the {full}% mark.", ev, key="usage")
    ch = m.get("usage_change_pct_30d")
    if us["rise_pct"] is not None and ch is not None and ch >= us["rise_pct"]:
        add("W-01", f"{u[:1].upper() + u[1:]} rose {ch}% ({m['usage_prev_30d']:,} to {m['usage_30d']:,}): {m.get('usage_window')}.", ev, key="usage")

def cool_days(wc, tid):
    return wc["advocacy_cooldown_days"] if tid == "W-04" else wc["cooldown_days"]

def cooled(sigs, wdir, wc, now):
    """Drop a win already confirmed for the same account and trigger inside the cooldown (reviewed files only);
    W-04 uses wins.advocacy_cooldown_days (default 180) so a promoter is not asked again and again."""
    seen = set()
    for f in (wdir.glob("*.jsonl") if wdir.is_dir() else []):
        if ".candidates." in f.name: continue
        d = parse_date(f.stem)
        if not d or d >= now: continue
        age = (now - d).days
        for line in f.read_text(encoding="utf-8").splitlines():
            try: r = json.loads(line)
            except ValueError: continue
            if r.get("status") in ("confirmed", "downgraded") and r.get("trigger_id") in PLAYS and age < cool_days(wc, r["trigger_id"]): seen.add((r.get("account_id"), r["trigger_id"]))
    return [s for s in sigs if (s["account_id"], s["trigger_id"]) not in seen], sum(1 for s in sigs if (s["account_id"], s["trigger_id"]) in seen)

def cap_advocacy(sigs, wc):
    """At most wins.advocacy_max_per_run W-04 candidates: higher latest NPS, then higher activation, then higher ARR, then account id.
    Returns (kept, number left out). The rest are not lost: they stay eligible on a later day once the strongest are confirmed and cool down."""
    w4 = sorted((s for s in sigs if s["trigger_id"] == "W-04"), key=lambda s: tuple(-x for x in s["_rank"]) + (s["account_id"],))
    drop = {s["signal_id"] for s in w4[wc["advocacy_max_per_run"]:]}
    return [s for s in sigs if s["signal_id"] not in drop], len(drop)

def main():
    tdir, adir, mdir = arg("--trends", "data/trends"), arg("--accounts", "data/accounts"), arg("--metrics", "data/metrics")
    memdir, rdir = arg("--memory", "data/memory"), arg("--risk", "signals/risk")
    caps = load_json("state/capabilities.json")
    cfg, wc, now, ad = trend_config(), wins_config(), today(), company()["adoption"]
    nps_max = (company().get("risk") or {}).get("nps_detractor_max", 6)
    if not tdir.is_dir(): sys.exit(f"STOP: no trend files in {tdir}. Run python3 scripts/compute_trends.py first.")
    rf = next((p for p in (rdir / f"{now.isoformat()}.jsonl", rdir / f"{now.isoformat()}.candidates.jsonl") if p.is_file()), None)
    risk_rows = [json.loads(l) for l in rf.read_text(encoding="utf-8").splitlines() if l.strip()] if rf else None
    sigs = []
    for f in sorted(tdir.glob("*.json")):
        if not (adir / f.name).is_file(): continue
        mf, mm = mdir / f.name, memdir / f.name
        sigs += evaluate(json.loads(f.read_text(encoding="utf-8")), json.loads((adir / f.name).read_text(encoding="utf-8")), json.loads(mf.read_text(encoding="utf-8")) if mf.is_file() else {},
                         json.loads(mm.read_text(encoding="utf-8")) if mm.is_file() else None, risk_rows, cfg, ad, wc, nps_max, now, caps,
                         tel_counts(json.loads((adir / f.name).read_text(encoding="utf-8")), now))
    out = arg("--out", f"signals/wins/{now.isoformat()}.candidates.jsonl")
    sigs, held = cooled(sigs, out.parent, wc, now)
    sigs, capped = cap_advocacy(sigs, wc)
    for x in sigs: x.pop("_rank", None)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(s) + "\n" for s in label_evidence(sigs)), encoding="utf-8")
    by = Counter(s["trigger_id"] for s in sigs)
    print(f"{len(sigs)} win candidates -> {out}: {dict(sorted(by.items()))}"
          + (f"; {held} skipped inside the cooldown ({wc['cooldown_days']} days, {wc['advocacy_cooldown_days']} for W-04)" if held else "")
          + (f"; {len(STALE_DROPPED)} {V.unit} wins not assessed: telemetry stale" if STALE_DROPPED else "")
          + (f"; {count_noun(capped, 'promoter')} (W-04) left out by the cap of {wc['advocacy_max_per_run']} per run, still eligible on a later day" if capped else "")
          + ("" if rf else "; W-04 not assessed: no risk signals file for today"))
    return sigs

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    main()

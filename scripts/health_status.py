#!/usr/bin/env python3
"""The account status: red, yellow, green, green with an expansion opportunity, and not assessed (grey).

It reads what the run already produced and adds no judgement of its own:
  the risk band (state/risk/<today>.json, from compute_risk.py score)
  the reviewed expansion signals (signals/expansion/<today>.jsonl) and the gate file
  open P1 tickets (data/metrics) and open high-severity adoption signals

  red                 the risk band is orange or red
  yellow              the risk band is yellow; or it is green but a higher band is pending a second run,
                      a P1 ticket is open, or a high-severity adoption signal is open
  (also red: an open R-04, a champion or sponsor who has left, with the renewal inside health.champion_red_days (default 60), whatever the score. Outside that
  window the account keeps its status on its numbers and carries a green-churn flag: champion_watch, the ARR at stake and its share of the portfolio's ARR)
  green + expansion   green with none of the above, and the reviewed expansion signals reach the
                      expansion threshold, at least one of them resting on something the customer did
                      or said (over licence, a ticket pattern, a growth remark); a brief item alone never does
  green               everything else, but only when risk was really assessed: a risk band exists from today's scored run
  not assessed        what would otherwise be green or green + expansion when the risk band was not computed (no scored run), the
                      account's lifecycle stage says it has churned, or the usage data it rests on is stale with no earlier state to
                      hold. A missing risk band never produces Green. Red and yellow found from P1 tickets or adoption still show:
                      they are findings, not absence. Each such row carries "derived_flag": what the file itself says (the health score
                      against quiet.health_green_line in config/history.json, days to renewal against risk.renewal_inside_days, the
                      lifecycle stage), labelled derived; it never sets the state.

A stale or missing source never moves an account towards Green. Each run records per account which status sources it had
("sources": usage and tickets, each ok, stale or absent). When today's state is greener than the last assessed state and a source
that was ok then is stale or absent now, the last assessed state is held, labelled "stale, direction unknown" (reason code "stale",
row key "stale_hold"). The history keeps the held state, so the board never counts it as a move.

Coverage: each row carries "coverage" ({ran, total, full, limited, text}, text like "6 of 58 checks available with this data"), read from
state/capabilities.json (the use cases that ran in full or with limits). coverage_info() also splits what did not run into "not in
your export", "not enough history yet" and "feature not built", each with one plain action.

With nothing ingested (data/accounts empty) it stops with "STOP: nothing ingested" and exits non-zero.

Each status carries reason codes (risk, risk-pending, support, adoption, expansion) so a long yellow list can be sorted:
an expiring certificate (adoption) is not the same day's work as a customer weighing a competitor (risk).

Risk outranks opportunity: an account that is yellow or red keeps its expansion evidence on record
("parked") but is never shown as an opportunity. Thresholds and points: config/company.json "health".

A trend adds a direction beside the state and never moves it (docs/HISTORY.md principles 5 and 9): each row gains "direction"
(worsening, improving, steady, mixed, not assessed) and "direction_why", copied from data/trends/<id>.json. No trend file is
"not assessed" with the reason "no trend file". The state, the reasons and every count are computed without it.

Each row also lists "wins": the trigger ids of today's confirmed wins (signals/wins/<today>.jsonl). Like the direction, it sits
beside the state and never moves it (docs/WINS.md rule 2).

Each row also has "watch" (docs/GREEN_CHURN.md): {points, families, indicators, play, reviewed, since, days_on_watch, change} for a green or green + expansion account whose
confirmed quiet-risk indicators (signals/quiet/<today>.jsonl; before review, the candidates, marked reviewed false) reach quiet.min_points from
quiet.min_families families and whose account is at least quiet.min_account_days old; else null. It sits beside the state and never moves it.
`since` is the first date of the current unbroken watch run in history.json, `days_on_watch` is worked out here, and `change` is new, "up from <w>", "down from <w>" or same
against the previous recorded day. history.json entries carry the watch ({points, indicators}) too. CSM-facing text calls the figure "watch weight"; the JSON key stays `points`.

Usage: python3 scripts/health_status.py [--md]      writes state/health/<today>.json and prints the table
Each run also records every account's state in state/health/history.json (date, status, reasons, score, points), one
entry per account per run day: a second run on the same day replaces that day's entry. The board reads it for movement.
"""
import status_words as sw
import json, re, sys
from datetime import date
from common import ROOT, company, today, load_json, accounts, read_jsonl, final_signals, parse_date
from common import plural as count_noun

QUIET_DEFAULT = {"min_points": 6, "min_families": 2, "min_account_days": 120, "per_day": 3, "cooldown_days": 45, "family_cap": 4}
MULTI_THREAD_IDS = ("Q-02", "Q-09")      # senior silence or an early renewal with no buyer in sight: the AE reaches the buyer; anything else is a value check-in

NO_RISK = "no open risk and no expansion evidence"      # only when the risk review ran for today and left nothing open for the account
ORDER = ["red", "yellow", "green_expansion", "green", "not_assessed"]
DEFAULT_LABEL = {"red": "Red", "yellow": "Yellow", "green_expansion": "Green + expansion", "green": "Green", "not_assessed": "Not assessed"}
GREENS = ("green", "green_expansion")
TOWARD_GREEN = {"red": 0, "yellow": 1, "green_expansion": 2, "green": 2}      # an assessed state's place on the way to Green; not_assessed has none
STALE_WORDS = "stale, direction unknown"
CHURNED_WORDS = ("churned", "cancelled", "canceled", "lost", "terminated", "closed lost", "former customer", "offboarded")
LABEL = dict(DEFAULT_LABEL)      # the words shown; an organisation renames them in config/status_profile.json (health.labels)

def labels(cfg):
    return {**DEFAULT_LABEL, **(cfg.get("health", {}).get("labels") or {})}

def decide(f, yellow_min, red_min, exp_min, count_adoption=True, count_p1=True, needs_customer=True):
    """The state from one account's stored features and a set of lines. The same rule status_for applies; used to try other lines."""
    if f.get("champion_red") or (f["risk_score"] is not None and f["risk_score"] >= red_min): return "red"
    if (f["risk_score"] is not None and f["risk_score"] >= yellow_min) or f.get("pending") or (count_p1 and f.get("p1_open")) or (count_adoption and f.get("high_adoption")): return "yellow"
    if f["risk_score"] is None or f.get("churned") or f.get("stale"): return "not_assessed"      # Green needs a risk band from a scored run
    if f["expansion_points"] >= exp_min and (f.get("customer_evidence") or not needs_customer) and not f.get("expansion_blocked"): return "green_expansion"
    return "green"

def expansion_points(sigs, hx):
    """Best signal per trigger, weighted by severity and review status. Returns (points, parts, has_customer_evidence, has_opener)."""
    best = {}
    for s in sigs:
        base = hx["points"].get(s["trigger_id"])
        if base is None or s.get("status") not in hx["status_factor"]: continue
        pts = base * hx["severity_factor"].get(s.get("severity"), 0) * hx["status_factor"][s["status"]]
        if pts > best.get(s["trigger_id"], (0, None))[0]: best[s["trigger_id"]] = (pts, s)
    opener = any(s.get("brief_openers") for _, s in best.values())
    cust = any(t in hx["customer_evidence_triggers"] for t in best)
    total = sum(p for p, _ in best.values()) + (hx["brief_opener_bonus"] if opener and cust else 0)
    parts = [{"trigger_id": t, "points": round(p, 1), "signal_id": s["signal_id"], "play": s.get("recommended_play")} for t, (p, s) in sorted(best.items())]
    return round(total, 1), parts, cust, opener

NOT_RISK_ROWS = ("R-BAND", "X-NOTE", "X-INJECTION", "X-NEW")

def open_risk_rows(rows, r):
    """The reviewed risk signals of one account that are still open (confirmed or downgraded; not the band line, not a note-review or injection row),
    each with the points the score gave it: [{trigger_id, severity, status, points, scores}]. The band is worked out elsewhere; this only lists."""
    pts = {sid: p["points"] for p in (r or {}).get("contributions") or [] for sid in p.get("signals") or []}
    out = []
    for s in rows or []:
        if s.get("status") not in ("confirmed", "downgraded") or s.get("trigger_id") in NOT_RISK_ROWS or str(s.get("trigger_id", "")).startswith(("W-", "Q-", "T-")): continue
        out.append({"trigger_id": s["trigger_id"], "severity": s.get("severity"), "status": s.get("status"), "signal_id": s.get("signal_id"),
                    "points": pts.get(s.get("signal_id"), 0.0), "scores": s.get("scores") is not False})
    return sorted(out, key=lambda x: (x["trigger_id"], x["signal_id"] or ""))

def open_risk_line(op, band, r):
    """What is open and why the band is still what it is, in one line."""
    def one(x):
        why = "" if x["scores"] and x["points"] else (", not scored: context, not a measured risk" if not x["scores"] else ", scored 0 after its context class")
        return f"{x['trigger_id']} {x['severity']}" + (f" ({x['points']} points)" if x["points"] else "") + why
    return f"risk band {band} (score {r['score'] if r else 'not available'}); open risk signal(s): " + ", ".join(one(x) for x in op) + "; the band is below the yellow line"

GATE_RISK_DEFAULT = ("R-03", "R-10")      # an open budget or exit signal gates expansion for the account, whatever its band (WI-11)

def gate_risk_ids(cfg):
    return tuple(((cfg.get("expansion") or {}).get("gate") or {}).get("open_risk_triggers", GATE_RISK_DEFAULT))

WINDOW_TRIGGERS = ("R-01", "R-03", "R-10")      # the open signals that gate expansion or hold adoption messages

def risk_rows_window(day, rk, triggers=WINDOW_TRIGGERS):
    """Today's reviewed risk rows plus the earlier ones of `triggers` that are still inside their decay window (R-03 90 days, R-10 120 days), the way
    compute_risk.run_score counts them, so an exit signal from three days ago still gates expansion and holds adoption messages. A repeat of a
    row today (same dedupe_key) is the row of today."""
    out = list(final_signals("risk", day)[0]); keys = {s.get("dedupe_key") for s in out}; now = date.fromisoformat(day)
    for p in sorted((ROOT / "signals/risk").glob("*.jsonl")) if (ROOT / "signals/risk").is_dir() else []:
        if p.name.count(".") > 1 or p.stem >= day: continue
        try: rows = read_jsonl(p)
        except (ValueError, OSError): continue
        for s in rows:
            t = (rk.get("triggers") or {}).get(s.get("trigger_id")); dk = s.get("dedupe_key")
            if s.get("trigger_id") not in triggers or not t or not t.get("decay_days") or dk in keys: continue
            ds = [d for d in (parse_date((e or {}).get("date")) for e in s.get("evidence") or []) if d]
            if ds and (now - max(ds)).days >= t["decay_days"]: continue
            out.append(s); keys.add(dk)
    return out

def blocking_open(op, cfg):
    """The open risk rows (open_risk_rows) that hold expansion back on their own: an open R-03 or R-10 the score counts, even when its points leave the band Green."""
    ids = gate_risk_ids(cfg)
    return [x for x in op if x["trigger_id"] in ids and x["scores"]]

def status_for(aid, risk, m, adoption, exp, gated, cfg, risk_rows=None, gate_rows=None):
    h = cfg["health"]; hx = h["expansion"]; r = (risk or {}).get(aid); why = []; codes = []
    op = open_risk_rows(risk_rows, r)
    pts, parts, cust, opener = expansion_points(exp, hx)
    band = r["band"] if r else None
    high = []
    dtr = m.get("days_to_renewal"); red_days = h.get("champion_red_days", 60)
    champ_red = bool(h["yellow_also"].get("champion_left", True) and red_days and dtr is not None and 0 <= dtr <= red_days and any(x["trigger_id"] == "R-04" for x in op))
    if band in h["red_bands"]: state = "red"; why.append(f"risk band {band} (score {r['score']})"); codes.append("risk")
    elif champ_red: state = "red"; why.append(f"the champion or sponsor has left (R-04 open) and the renewal is {dtr} days away (inside {red_days}): red whatever the score"); codes.append("champion")
    else:
        if band in h["yellow_bands"]: why.append(f"risk band {band} (score {r['score']})"); codes.append("risk")
        if r and h["yellow_also"]["pending_band"] and r.get("pending_band") and r["pending_band"] != band: why.append(f"band {r['pending_band']} pending a second run (score {r['score']})"); codes.append("risk-pending")
        if h["yellow_also"]["open_p1"] and m.get("p1_open"): why.append(sw.open_p1_text(aid, m['p1_open'])); codes.append("support")
        high = sorted({s["trigger_id"] for s in adoption if s["account_id"] == aid and s["severity"] == "high" and s.get("status") != "dismissed"})
        if h["yellow_also"]["open_high_adoption"] and high: why.append(f"open high-severity adoption signal(s) {', '.join(high)}"); codes.append("adoption")
        state = "yellow" if why else "green"
    parked = None
    churned, stale = is_churned(m, cfg), bool(m.get("telemetry_stale"))
    dflag = None
    pre = state      # the state before any downgrade to not_assessed: the hold (run) compares this one with the last assessed state
    if state == "green" and (r is None or churned or stale):      # a missing risk band, a churned account or stale usage never produces Green
        state = "not_assessed"
        if r is None: why.append("risk band not computed: risk was not assessed for this account in this run (the risk review has not scored it), so it is not shown as Green"); codes.append("not-assessed")
        if churned: why.append(f"lifecycle stage {m.get('lifecycle_stage')!r} in your file: a churned account is not given a Green status"); codes.append("churned")
        if stale: why.append(f"usage data is stale (last reading {m.get('telemetry_as_of') or 'not available'}, {m.get('telemetry_age_days', 'not available')} days old): {STALE_WORDS}, so it is not shown as Green"); codes.append("stale")
        dflag = derived_flag(m, cfg)
        if dflag: why.append(dflag["text"])
        if parts or gated: parked = {"points": pts, "triggers": sorted({p["trigger_id"] for p in parts} | set((gated or {}).get("would_have_fired", []))), "note": "expansion evidence parked: risk not assessed yet"}
    blockers = blocking_open(open_risk_rows(gate_rows, r) if gate_rows is not None else op, cfg)      # earlier signals inside their decay window gate too
    if state == "green":
        if r is None: why.append("risk band not computed: status rests on tickets and adoption only")
        elif op: why.append(open_risk_line(op, band, r))
        if blockers and pts >= hx["min_points"] and (cust or not hx["needs_customer_evidence"]):
            why.append(f"expansion held: open {', '.join(sorted({x['trigger_id'] for x in blockers}))} on this account gates expansion whatever the band ({pts} expansion points parked)")
            parked = {"points": pts, "triggers": sorted({p["trigger_id"] for p in parts}), "note": "expansion evidence parked: open budget or exit signal, resolve it first"}
        elif pts >= hx["min_points"] and (cust or not hx["needs_customer_evidence"]):
            state = "green_expansion"; why.append(f"expansion points {pts} (threshold {hx['min_points']}): " + ", ".join(f"{p['trigger_id']} {p['points']}" for p in parts) + (f", brief opener +{hx['brief_opener_bonus']}" if opener and cust else ""))
        elif parts: why.append(f"expansion points {pts}, below the threshold of {hx['min_points']}" + ("" if cust else " and nothing the customer did or said behind them"))
        elif r is None: why.append("risk not assessed and no expansion evidence")
        elif op: why.append("no expansion evidence")
        else: why.append(NO_RISK)
    elif (parts or gated) and state != "not_assessed":
        parked = {"points": pts, "triggers": sorted({p["trigger_id"] for p in parts} | set((gated or {}).get("would_have_fired", []))), "note": "expansion evidence parked: resolve the risk first"}
    if state == "green" and gated and gated.get("renewal_parked"):
        parked = {"points": pts, "triggers": sorted({p["trigger_id"] for p in parts} | set(gated.get("would_have_fired", []))), "note": "expansion evidence parked: renewal inside 90 days, not yet in motion"}
    if state == "green_expansion": codes.append("expansion")
    feats = {"risk_score": r["score"] if r else None, "pending": bool(r and r.get("pending_band") and r["pending_band"] != band), "p1_open": bool(m.get("p1_open")),
             "high_adoption": bool(high) if band not in h["red_bands"] else False, "champion_red": champ_red, "expansion_points": pts, "customer_evidence": cust,
             "churned": churned, "stale": stale, "expansion_blocked": bool(blockers)}
    return {"status": state, "label": labels(cfg)[state], "reasons": codes, "features": feats, "why": why, "risk_band": band, "risk_score": r["score"] if r else None,
            "expansion_points": pts, "expansion_parts": parts, "brief_opener": opener, "parked_expansion": parked, "open_risk": op, "derived_flag": dflag,
            "pre_status": "green_expansion" if pre == "green" and state == "green_expansion" else pre}

def _words(cfg, key, default):
    """A word list from config/company.json health.<key>, else the default (the shipped values)."""
    v = ((cfg or {}).get("health") or {}).get(key)
    return tuple(sw.norm(x) for x in v) if isinstance(v, (list, tuple)) and v else default

def _plain(v): return re.sub(r"\s+", " ", re.sub(r"[^a-z ]+", " ", sw.norm(v))).strip()

def is_churned(m, cfg=None):
    """True when the whole lifecycle stage on record is one of the churned words or phrases (health.churned_words, default CHURNED_WORDS):
    "Churned" or "Closed Lost" is churned, "Churn risk" is not. No stage is not churned."""
    v = _plain((m or {}).get("lifecycle_stage"))
    return bool(v) and v in {_plain(w) for w in _words(cfg if cfg is not None else company(), "churned_words", CHURNED_WORDS)}

LOW_HEALTH_WORDS = ("red", "poor", "at risk", "critical", "bad")      # default for health.low_health_words

def derived_flag(m, cfg):
    """What the customer file itself says, for an account whose risk was not assessed: the health score, the days to renewal and the lifecycle stage,
    each copied from data/metrics, and a flag where a line from config is crossed: the health score below quiet.health_green_line (config/history.json)
    or a red word, the renewal inside risk.renewal_inside_days (config/company.json). Labelled derived; it never sets the state. None when the file has none of them."""
    from common import num
    m = m or {}; hs, dtr, stage = m.get("health_score"), m.get("days_to_renewal"), m.get("lifecycle_stage")
    if hs in (None, "") and dtr is None and not stage: return None
    gl = ((load_json("config/history.json", {}) or {}).get("quiet") or {}).get("health_green_line")
    inside = (cfg.get("risk") or {}).get("renewal_inside_days")
    flags, facts = [], []
    if hs not in (None, ""):
        v = num(hs)
        if v is not None and isinstance(gl, (int, float)) and v < gl: flags.append(f"health score {hs}, below the green line of {gl} (quiet.health_green_line)")
        elif v is None and sw.norm(hs) in _words(cfg, "low_health_words", LOW_HEALTH_WORDS): flags.append(f"health {hs!r} in your file")
        else: facts.append(f"health score {hs}")
    if isinstance(dtr, (int, float)):
        if dtr < 0: flags.append(f"the renewal date on record passed {-dtr} days ago")
        elif isinstance(inside, (int, float)) and dtr <= inside: flags.append(f"renewal in {dtr} days (inside {inside})")
        else: facts.append(f"renewal in {dtr} days")
    if stage: (flags if is_churned(m, cfg) else facts).append(f"lifecycle stage {stage}")
    text = "derived from your file, not a risk assessment: " + ("look first: " + "; ".join(flags) if flags else "nothing flagged") + ("; " + "; ".join(facts) if facts else "")
    return {"label": "derived", "flags": flags, "facts": facts, "health_score": hs, "days_to_renewal": dtr, "lifecycle_stage": stage, "text": text}

def source_states(m, risk_scored=True):
    """The status's own sources for one account, each ok, stale or absent: usage (telemetry) and tickets, read from data/metrics, and the
    risk band (ok when today's scored run has one for the account)."""
    m = m or {}; na = m.get("not_available") or {}
    usage = "stale" if m.get("telemetry_stale") else ("ok" if m.get("telemetry_as_of") else "absent")
    return {"usage": usage, "tickets": "absent" if "tickets_90d" in na else "ok", "risk": "ok" if risk_scored else "absent"}

SOURCE_WORDS = {"usage": "usage data", "tickets": "the ticket export", "risk": "the risk score"}

def stale_hold(aid, state, src, day, cfg=None):
    """The last assessed state to hold when today's state (before any downgrade to not_assessed) is greener and a source that was ok then is
    stale or absent now; None otherwise. {status, reasons, since, lost, expired}. A run that was itself held keeps holding while the lost source
    is still not ok. A run recorded before sources were kept counts a stale source as lost, and a missing risk score when that run had one.
    health.stale_hold_max_days (default None: never expires): once the hold is older than that, it is returned with expired True."""
    if state not in TOWARD_GREEN: return None
    prev = [r for r in history_runs(aid) if r["date"] < day and r.get("status") in TOWARD_GREEN]
    if not prev: return None
    last = prev[-1]
    if TOWARD_GREEN[state] <= TOWARD_GREEN[last["status"]]: return None
    held = last.get("stale_hold") if isinstance(last.get("stale_hold"), dict) else None
    if held: lost, since = [k for k in held.get("lost") or [] if src.get(k) != "ok"], held.get("since") or last["date"]
    else:
        base = dict(last.get("sources")) if isinstance(last.get("sources"), dict) else {}
        if "risk" not in base and last.get("score") is not None: base["risk"] = "ok"
        lost = [k for k, v in src.items() if v != "ok" and (base.get(k) == "ok" if k in base else v == "stale")]; since = last["date"]
    if not lost: return None
    mx = (((cfg if cfg is not None else company()) or {}).get("health") or {}).get("stale_hold_max_days")
    expired = isinstance(mx, (int, float)) and not isinstance(mx, bool) and (date.fromisoformat(day) - date.fromisoformat(since)).days > mx
    return {"status": last["status"], "reasons": [c for c in last.get("reasons") or [] if c != "stale"], "since": since, "lost": lost, "expired": bool(expired), "max_days": mx}

def apply_hold(s, hold, src, cfg):
    """Today's row held at the last assessed state, said plainly; today's partial reading is kept after it."""
    lab = labels(cfg)[hold["status"]]
    lost = ", ".join(f"{SOURCE_WORDS.get(k, k)} ({src.get(k)})" for k in hold["lost"])
    if hold.get("expired"):      # the hold is older than health.stale_hold_max_days: no longer held, and still never Green
        line = (f"held at {lab} since {hold['since']}, expired (older than {hold['max_days']} days, health.stale_hold_max_days): {lost} today, "
                f"so it is Not assessed ({STALE_WORDS}); a stale or missing source never moves an account towards Green")
        return {**s, "status": "not_assessed", "label": labels(cfg)["not_assessed"], "reasons": ["stale"] + [c for c in s["reasons"] if c != "stale"],
                "why": [line] + [f"today's reading without it: {w}" for w in s["why"]], "stale_hold": None,
                "expired_hold": {"since": hold["since"], "held": hold["status"], "lost": hold["lost"], "max_days": hold["max_days"]}}
    line = (f"held at {lab} from {hold['since']}: {lost} today, so the direction is unknown ({STALE_WORDS}); "
            "a stale or missing source never moves an account towards Green")
    return {**s, "status": hold["status"], "label": lab, "reasons": ["stale"] + hold["reasons"], "why": [line] + [f"today's reading without it: {w}" for w in s["why"]],
            "stale_hold": {"since": hold["since"], "lost": hold["lost"], "note": STALE_WORDS, "today_without_it": s["status"]}, "parked_expansion": s.get("parked_expansion")}

def shown_label(v):
    """The status word as shown: a Green or Green + expansion carries its coverage beside it ("Green · 6 of 58 checks available with this data"); a held row says it is stale."""
    lab = v.get("label") or LABEL.get(v.get("status"), v.get("status"))
    if v.get("stale_hold"): return f"{lab} ({STALE_WORDS})"
    if v.get("status") in GREENS and (v.get("coverage") or {}).get("text"): return f"{lab} · {v['coverage']['text']}"
    return lab

def coverage_info():
    """What ran and what did not, from state/capabilities.json and data/trends: {ran, total, full, limited, text, reasons}. reasons: up to three
    {kind, count, text, action}: not in your export, not enough history yet, feature not built. None when the capabilities file is missing."""
    caps = load_json("state/capabilities.json")
    if not isinstance(caps, dict) or not caps.get("use_cases"): return None
    ucs = caps["use_cases"]; full = sum(u.get("status") == "active" for u in ucs); lim = sum(u.get("status") == "degraded" for u in ucs)
    out = {"ran": full + lim, "total": len(ucs), "full": full, "limited": lim, "text": f"{full + lim} of {len(ucs)} checks available with this data", "reasons": []}
    gap = [u for u in ucs if u.get("status") == "inactive" and not u.get("not_built")]
    unbuilt = [u for u in ucs if u.get("status") == "inactive" and u.get("not_built")]
    if gap:
        need = {}
        for u in gap:
            for f in u.get("missing_required") or []: need[f] = need.get(f, 0) + 1
        try:
            from profile_data import plain_field
        except Exception: plain_field = str
        top = [plain_field(k) for k, _ in sorted(need.items(), key=lambda x: (-x[1], x[0]))[:2]]
        out["reasons"].append({"kind": "not_in_export", "count": len(gap), "text": f"{count_noun(len(gap), 'check')} not run: not in your export",
                               "action": "Add the missing columns or exports with /connect" + (f" (the most useful: {' and '.join(top)})" if top else "") + "."})
    short, nodata, files = 0, 0, sorted((ROOT / "data/trends").glob("*.json")) if (ROOT / "data/trends").is_dir() else []
    for p in files:
        try: ser = (json.loads(p.read_text(encoding="utf-8")) or {}).get("series") or {}
        except (ValueError, OSError): continue
        waits = [x for x in ser.values() if isinstance(x, dict) and str(x.get("status", "")).startswith("not assessed")]
        if any((x.get("points") or 0) > 0 for x in waits): short += 1
        elif waits: nodata += 1
    if short or not files:
        out["reasons"].append({"kind": "not_enough_history", "count": short, "text": (f"{count_noun(short, 'account')} with trends not assessed: not enough history yet" if files else "trends not assessed: not enough history yet (no trend has been built)"),
                               "action": "Keep adding a file each week with history kept (ask in chat whether history is kept); a trend starts once enough readings build up."})
    if unbuilt:
        out["reasons"].append({"kind": "not_built", "count": len(unbuilt), "text": f"{count_noun(len(unbuilt), 'check')} not run: feature not built yet",
                               "action": "Nothing to add: no export switches these on in this version."})
    return out

def annotate_champion_watch(out):
    """Green churn from a departed champion: an account that stays Green or Green + expansion on its numbers but has an open R-04 and a renewal outside the red window.
    Each gets champion_watch = {arr, currency, share_pct, days_to_renewal, rank}: the ARR at stake, that ARR as a percent of the portfolio's ARR in the same currency
    (worked out here, never by hand), and its place in the list ordered by that share. An account with no ARR on record is listed last with 'not available'."""
    accs = accounts(); tot = {}
    for aid in out:
        amt = ((accs.get(aid) or {}).get("arr") or {}).get("amount"); ccy = ((accs.get(aid) or {}).get("arr") or {}).get("currency")
        if amt is not None: tot[ccy] = tot.get(ccy, 0) + amt
    rows = []
    for aid, v in out.items():
        if v["status"] in ("green", "green_expansion") and any(x["trigger_id"] == "R-04" for x in v.get("open_risk") or []):
            ar = (accs.get(aid) or {}).get("arr") or {}; amt, ccy = ar.get("amount"), ar.get("currency")
            m = load_json(f"data/metrics/{aid}.json", {})
            share = round(100.0 * amt / tot[ccy], 1) if amt is not None and tot.get(ccy) else None
            rows.append((aid, {"arr": amt, "currency": ccy, "share_pct": share, "days_to_renewal": m.get("days_to_renewal"),
                               "note": "arr, share and renewal days are from the record; share is of the portfolio's ARR in the same currency" if share is not None else "ARR not available for this account: not weighed"}))
    rows.sort(key=lambda x: (-(x[1]["share_pct"] if x[1]["share_pct"] is not None else -1), x[0]))
    for i, (aid, w) in enumerate(rows, 1): out[aid]["champion_watch"] = {**w, "rank": i}
    for aid, v in out.items(): v.setdefault("champion_watch", None)

DIRECTIONS = ["worsening", "improving", "steady", "mixed", "not assessed"]

def trend_info(aid):
    """(direction, why) copied from data/trends/<id>.json; ("not assessed", "no trend file") when it is missing or unreadable."""
    try: tr = load_json(f"data/trends/{aid}.json")
    except (ValueError, OSError): tr = None
    if not isinstance(tr, dict): return "not assessed", "no trend file"
    d = tr.get("direction")
    return (d if d in DIRECTIONS else "not assessed"), str(tr.get("direction_why") or "no direction recorded in the trend file")

def quiet_config():
    q = (load_json("config/history.json", {}) or {}).get("quiet") or {}
    return {k: q.get(k, v) for k, v in QUIET_DEFAULT.items()}

def quiet_rows(day):
    """(rows, reviewed): the confirmed rows of signals/quiet/<day>.jsonl when it exists, else the candidates (reviewed False); ([], False) when neither is there."""
    for name, rev in ((f"{day}.jsonl", True), (f"{day}.candidates.jsonl", False)):
        p = ROOT / "signals/quiet" / name
        if p.is_file():
            try: rows = read_jsonl(p)
            except (ValueError, OSError): return [], False
            return [r for r in rows if isinstance(r, dict) and (r.get("status") == "confirmed" if rev else r.get("status", "candidate") == "candidate")], rev
    return [], False

def lead_play(ids): return "multi-thread" if any(i in MULTI_THREAD_IDS for i in ids) else "green-check-in"

def watch_for(aid, state, rows, reviewed, qc):
    """The watch overlay for one account, or None. Never reads or changes the state beyond requiring green or green + expansion."""
    if state not in ("green", "green_expansion"): return None
    ind = {}
    for r in rows:
        if r.get("account_id") != aid or r.get("kind", "watch") != "watch" or not r.get("trigger_id"): continue
        ind.setdefault(r["trigger_id"], {"trigger_id": r["trigger_id"], "family": r.get("family"), "points": r.get("points") or 0, "summary": r.get("summary"), "evidence": r.get("evidence") or [],
                                                                  **{k: r[k] for k in ("also_open", "judgement_reason", "doubt") if r.get(k)}})
    if not ind: return None
    m = load_json(f"data/metrics/quiet/{aid}.json", {}) or {}
    age = m.get("account_age_days")
    if not isinstance(age, (int, float)) or age < qc["min_account_days"]: return None      # an unknown age is "not assessed", never a watch
    if m.get("eligible_by_age") is False: return None
    fams = sorted({v["family"] for v in ind.values() if v["family"]})
    per = {}
    for v in ind.values(): per[v["family"]] = per.get(v["family"], 0) + v["points"]
    cap = qc.get("family_cap")                  # quiet.family_cap: one family counts at most this many points
    pts = sum(min(p, cap) if isinstance(cap, (int, float)) and cap > 0 else p for p in per.values())
    if pts < qc["min_points"] or len(fams) < qc["min_families"]: return None
    ids = sorted(ind)
    return {"points": pts, "families": fams, "indicators": [ind[i] for i in ids], "play": lead_play(ids), "reviewed": reviewed}

def history_runs(aid):
    """The recorded runs of one account from state/health/history.json, oldest first; [] when there is no history or it cannot be read."""
    p = ROOT / HISTORY
    try: h = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except (ValueError, OSError): return []
    r = (h.get(aid) or {}).get("runs") if isinstance(h, dict) else None
    return [x for x in r if isinstance(x, dict) and x.get("date")] if isinstance(r, list) else []

def annotate_watch(out, day):
    """Adds `since`, `days_on_watch` and `change` to each account's watch, from the recorded runs before `day` (a rerun on the same day gives the same answer).
    since: the first date of the current unbroken run of recorded days on watch, ending today. days_on_watch: worked out here. change: new, up from <w>, down from <w>, same,
    against the previous recorded day (new when that day was not on watch or nothing is recorded). Nothing here changes a state."""
    for aid, v in out.items():
        w = v.get("watch")
        if not w: continue
        prev = sorted((r for r in history_runs(aid) if r["date"] < day), key=lambda r: r["date"])
        since = day
        for r in reversed(prev):
            if not isinstance(r.get("watch"), dict): break
            since = r["date"]
        last = prev[-1].get("watch") if prev else None
        pw = last.get("points") if isinstance(last, dict) else None
        if not isinstance(pw, (int, float)): ch = "new"
        elif w["points"] > pw: ch = f"up from {pw:g}"
        elif w["points"] < pw: ch = f"down from {pw:g}"
        else: ch = "same"
        w["since"] = since; w["days_on_watch"] = (date.fromisoformat(day) - date.fromisoformat(since)).days; w["change"] = ch

def run():
    cfg, day = company(), today().isoformat()
    risk = (load_json(f"state/risk/{day}.json") or {}).get("accounts")
    adoption, _ = final_signals("adoption", day, or_candidates=True)
    p = ROOT / f"signals/expansion/{day}.jsonl"
    exp = read_jsonl(p) if p.is_file() else []
    risk_rows = final_signals("risk", day)[0]; gate_rows = risk_rows_window(day, cfg["risk"])
    gated = {g["account_id"]: g for g in (load_json(f"signals/expansion/{day}.gated.json") or [])}
    out = {}
    wins = {}                # confirmed wins only (docs/WINS.md rule 2): listed beside the state, never read by it
    for w in read_jsonl(f"signals/wins/{day}.jsonl") if (ROOT / f"signals/wins/{day}.jsonl").is_file() else []:
        if w.get("status") == "confirmed": wins.setdefault(w["account_id"], set()).add(w["trigger_id"])
    qc = quiet_config(); qrows, qrev = quiet_rows(day)
    cov = coverage_info(); cov_row = {k: cov[k] for k in ("ran", "total", "full", "limited", "text")} if cov else None
    for aid, a in accounts().items():
        m = load_json(f"data/metrics/{aid}.json", {})
        s = status_for(aid, risk, m, adoption, [x for x in exp if x["account_id"] == aid], gated.get(aid), cfg,
                       [x for x in risk_rows if x.get("account_id") == aid], [x for x in gate_rows if x.get("account_id") == aid])
        src = source_states(m, bool((risk or {}).get(aid))); hold = stale_hold(aid, s.get("pre_status", s["status"]), src, day, cfg)      # before any downgrade to grey
        if hold: s = apply_hold(s, hold, src, cfg)
        d, dw = trend_info(aid)
        out[aid] = {"account_name": a["name"], "segment": a["segment"], **s, "direction": d, "direction_why": dw, "wins": sorted(wins.get(aid, [])),
                   "watch": watch_for(aid, s["status"], qrows, qrev, qc), "sources": src, "stale_hold": s.get("stale_hold"), "coverage": cov_row}
    annotate_champion_watch(out)
    annotate_watch(out, day)
    notes = ([] if risk is not None else ["risk band not computed today: the risk-sentinel has not reviewed today's candidates (run /scan); red cannot show until it does"]) + ([] if p.is_file() else ["expansion signals not reviewed today: no account can show an expansion opportunity"])
    return day, out, notes

HISTORY = "state/health/history.json"

def record_history(day, out, keep=90):
    """Append today's state per account to the history; never two entries for one account on one day."""
    p = ROOT / HISTORY; hist = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    for aid, v in out.items():
        runs = [r for r in hist.get(aid, {}).get("runs", []) if r["date"] != day]
        runs.append({"date": day, "status": v["status"], "reasons": v["reasons"], "score": v["risk_score"], "points": v["expansion_points"],
                     **({"sources": v["sources"]} if v.get("sources") else {}), **({"stale_hold": v["stale_hold"]} if v.get("stale_hold") else {}),
                     **({"watch": {"points": v["watch"]["points"], "indicators": [i["trigger_id"] for i in v["watch"]["indicators"]]}} if v.get("watch") else {})})
        hist[aid] = {"account_name": v["account_name"], "runs": sorted(runs, key=lambda r: r["date"])[-keep:]}
    p.write_text(json.dumps(hist, indent=1) + "\n", encoding="utf-8")

def main():
    from common import stop_if_nothing_ingested
    stop_if_nothing_ingested()
    day, out, notes = run()
    (ROOT / "state/health").mkdir(parents=True, exist_ok=True)
    counts = {k: sum(1 for v in out.values() if v["status"] == k) for k in ORDER}
    (ROOT / f"state/health/{day}.json").write_text(json.dumps({"date": day, "counts": counts, "notes": notes, "accounts": out}, indent=1) + "\n", encoding="utf-8")
    record_history(day, out)
    md = "--md" in sys.argv
    if md: print("| Status | Account | Segment | Direction | Why |\n|---|---|---|---|---|")
    for k in ORDER:
        for aid, v in sorted(out.items(), key=lambda kv: kv[1]["account_name"]):
            if v["status"] != k or (k == "green" and not md and "--all" not in sys.argv): continue
            extra = f" [{v['parked_expansion']['note']}: {', '.join(v['parked_expansion']['triggers'])}]" if v["parked_expansion"] else ""
            lab = shown_label(v)
            print(f"| {lab} | {v['account_name']} | {v['segment']} | {v['direction']} | {'; '.join(v['why'])}{extra} |" if md else f"{lab:<18} {v['account_name']} ({v['segment']}): {'; '.join(v['why'])}{extra}")
    LABEL.update(labels(company()))
    cw = sorted((v for v in out.values() if v.get("champion_watch")), key=lambda v: v["champion_watch"]["rank"])
    if cw: print("green churn, champion left (stays on its numbers; ordered by share of portfolio ARR): " + "; ".join(f"{v['account_name']}" + (f" {v['champion_watch']['share_pct']}%" if v["champion_watch"]["share_pct"] is not None else " (ARR not available)") for v in cw))
    wl = [v for v in out.values() if v.get("watch")]
    if wl: print(f"green, on watch (beside the state, never changing it): {count_noun(len(wl), 'account')}: " + ", ".join(v["account_name"] for v in sorted(wl, key=lambda v: v["account_name"])))
    held = [v for v in out.values() if v.get("stale_hold")]
    if held: print(f"held, {STALE_WORDS} (a stale or missing source never moves an account towards Green): " + ", ".join(f"{v['account_name']} at {v['label']}" for v in sorted(held, key=lambda v: v["account_name"])))
    cov = coverage_info()
    if cov:
        print(f"coverage: {cov['text']} ({cov['full']} in full, {cov['limited']} with limits); every Green rests on these only")
        for r in cov["reasons"]: print(f"  {r['text']}. {r['action']}")
    dc = {k: sum(1 for v in out.values() if v["direction"] == k) for k in DIRECTIONS}
    print(("\n" if md else "") + "direction (beside the state, never changing it): " + ", ".join(f"{k} {dc[k]}" for k in DIRECTIONS))
    print("status counts: " + ", ".join(f"{LABEL[k]} {counts[k]}" for k in ORDER) + f" -> state/health/{day}.json")
    for n in notes: print(f"note: {n}")
    try:
        import final_order; final_order.refresh()      # ranked_because names the status: refresh it now that the status is known
    except Exception: pass

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    main()

#!/usr/bin/env python3
"""Every number an agent might want, computed once, in code.

Agents never do arithmetic or date maths. They read data/metrics/<id>.json.
A metric that cannot be computed is null with a reason in "not_available".

Usage: python3 scripts/compute_metrics.py [--accounts data/accounts] [--out data/metrics]
"""
import json, sys
from datetime import timedelta
from pathlib import Path
from common import ROOT, company, today, parse_date, num, expiring_deps, vocab, telemetry_max_age, usage_settings, cadence_of, quiet_periods, in_quiet
from common import plural as count_noun

def arg(flag, default):
    return ROOT / (sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default)

def pct(a, b):
    return round(100 * a / b, 1) if a is not None and b else None

INFERRED = {"cadence": None}      # the cadence the whole usage export's dates show (set in main): used for the max age until the CSM sets one

def max_age_for(cfg):
    return telemetry_max_age(cfg, INFERRED["cadence"])

def _month_end(d):
    import calendar
    return d.day == calendar.monthrange(d.year, d.month)[1]

def usage_metrics(a, cfg, now, export_end, m, na):
    """Usage volume (API calls, events, GB ...) in 30-day windows, added up here and nowhere else. Daily rows: the 30 days to the export's
    latest date against the 30 days before (a day with no row is a day with no usage). Weekly or monthly rows: the last 4 weekly or the last
    monthly reading against the ones before; a unit that stopped sending rows counts as nothing in the current window. The commit is per month."""
    hist = (a.get("telemetry") or {}).get("history") or []
    pts = sorted(((parse_date(h["date"]), num(h.get("usage_volume"))) for h in hist if h.get("usage_volume") not in (None, "") and parse_date(h.get("date"))), key=lambda x: x[0])
    if not any("usage_volume" in h for h in hist) and (export_end is None or a.get("telemetry") is None):
        return      # no usage-volume column: nothing is added, so a seat-count record's metrics are what they were
    us = usage_settings(cfg); m["usage_unit"] = us["unit"]
    commit = next((num(h.get("usage_commit")) for h in reversed(hist) if num(h.get("usage_commit")) is not None), None); csrc = "usage export"
    if commit is None and num((a.get("on_record") or {}).get("usage_commit")) is not None: commit, csrc = num(a["on_record"]["usage_commit"]), "derived: the commit on the account record"
    m["usage_commit"], m["usage_commit_source"] = commit, (csrc if commit is not None else None)
    if commit is None: na["usage_vs_commit_pct"] = "no commit or plan allowance in any export"
    end = export_end or (pts[-1][0] if pts else None)
    if end is None or not pts:      # the export carries usage, but not for this account: nothing used in any window
        max_age, _ = max_age_for(cfg)
        # never a fresh zero: no row matched this account (often a name the usage export spells differently), so usage is not available, not nothing
        # never a fresh zero: no row matched this account. It may never have been used, or the usage export spells its name differently, so the
        # volume and the share of the commit are not available (a 0 would hide an over-commit); usage_ever stays False for the onboarding check
        m.update(usage_30d=None, usage_prev_30d=None, usage_change_pct_30d=None, usage_ever=False, usage_as_of=end.isoformat() if end else None,
                 usage_window="no reading for this account in the usage export", usage_stale=bool(end and (now - end).days > max_age), usage_unmatched=True,
                 usage_vs_commit_pct=None)
        why = "not available: no usage rows for this account (never used, or the usage export spells its name differently)"
        for k in ("usage_30d", "usage_change_pct_30d", "usage_vs_commit_pct"): na[k] = why
        return
    dates = sorted({d for d, _ in pts}); cad = cadence_of([(b - c).days for c, b in zip(dates, dates[1:])]) or "daily"
    max_age, _ = max_age_for(cfg)
    ever = any((v or 0) > 0 for _, v in pts); last_used = max((d for d, v in pts if (v or 0) > 0), default=None)
    m.update(usage_as_of=end.isoformat(), usage_last_date=dates[-1].isoformat(), usage_cadence=cad, usage_ever=ever,
             usage_stale=(now - end).days > max_age)      # the feed as a whole; one account's own readings stopping is usage_dark_since below
    gap = (end - dates[-1]).days
    if ever and gap > max_age:      # readings stopped well before the export's end: usage stopped, or this account's feed broke; never a fresh zero or a 100% fall
        m.update(usage_dark_since=dates[-1].isoformat(), usage_dark_days=gap, usage_last_used=last_used.isoformat() if last_used else None)
    elif cad == "daily" and gap > 0:
        m["usage_window_missing_days"] = gap      # the latest window has days with no reading at its end
    if cad == "daily" or len(dates) == 1:
        cur = sum(v or 0 for d, v in pts if 0 <= (end - d).days < 30); prev = sum(v or 0 for d, v in pts if 30 <= (end - d).days < 60)
        has_prev = any((end - d).days >= 30 for d in dates) if len(dates) > 1 else False
        prev_end = end - timedelta(days=30)
        m["usage_window"] = f"the 30 days to {end.isoformat()} against the 30 days before"
    else:
        k = 4 if cad == "weekly" else 1; step = 7 if cad == "weekly" else 31
        by = {}
        for d, v in pts: by[d] = by.get(d, 0) + (v or 0)
        ds = sorted(by); part = None
        if k == 1 and len(ds) >= 3 and not _month_end(ds[-1]) and all(_month_end(d) for d in ds[:-1]):
            # monthly readings dated by each month's end, the last one a month still under way (dated the run date): a part month is not
            # compared with a whole one, so the comparison is the last two complete months, and it says so
            part = ds[-1]; ds = ds[:-1]; end = ds[-1]
        dark = (end - ds[-1]).days > step // 2      # this account's rows stopped before the export's latest date
        cur = 0 if dark else sum(by[d] for d in ds[-k:]); prev = sum(by[d] for d in (ds[-k:] if dark else ds[-2 * k:-k]))
        has_prev = len(ds) >= (k if dark else 2 * k)
        prev_end = ds[-1] if dark else (ds[-k - 1] if len(ds) > k else None)
        m["usage_window"] = (f"the last {k} weekly readings to {end.isoformat()} against the {k} before" if k > 1 else
                             (f"the month of {end.strftime('%B %Y')} against {ds[-2].strftime('%B %Y')}" if len(ds) >= 2 and all(_month_end(d) for d in ds[-2:]) and not dark
                              else f"the month to {end.isoformat()} against the month before")) + \
                            ("; no reading since " + ds[-1].isoformat() if dark else "") + \
                            (f"; the reading for {part.strftime('%B %Y')} is a part month (to {part.isoformat()}) and is not compared" if part else "")
    qp = quiet_periods(cfg, a)
    if qp and has_prev:
        lo = (end - timedelta(days=60)) if (cad == "daily" or len(dates) == 1) else None
        span = [d for d, _ in pts if (lo is None or d > lo) and d <= end] if lo else [d for d in (ds[-2 * (4 if cad == "weekly" else 1):] if cad != "daily" else [])]
        q = sorted({in_quiet(d, periods=qp) for d in span} - {None})
        if q:
            has_prev = False; na["usage_change_pct_30d"] = f"quiet period: not compared (a reading in the two windows is inside {', '.join(q)}, adoption.quiet_periods)"; m["quiet_period"] = q[0]
    if not has_prev and not m.get("quiet_period"):      # never word a comparison that does not exist (one export, or too little history)
        m["usage_window"] = (f"the reading of {end.isoformat()}" if len(dates) == 1 else m["usage_window"].split(" against ")[0]) + \
                            "; the comparison with the period before is not available"
    m["usage_prev_as_of"] = prev_end.isoformat() if has_prev and prev_end else None
    m["usage_30d"] = round(cur, 2) if cur != int(cur) else int(cur)
    m["usage_prev_30d"] = (round(prev, 2) if prev != int(prev) else int(prev)) if has_prev else None
    m["usage_change_pct_30d"] = round(100 * (cur - prev) / prev, 1) if has_prev and prev else None
    if not has_prev: na.setdefault("usage_change_pct_30d", "no earlier usage window to compare with")
    elif not prev: na["usage_change_pct_30d"] = "no usage in the earlier window"
    m["usage_vs_commit_pct"] = round(100 * cur / commit, 1) if commit else None
    m["usage_prev_vs_commit_pct"] = round(100 * prev / commit, 1) if commit and has_prev else None
    if m.get("usage_dark_since"):
        m["usage_change_pct_30d"] = None; m["usage_window"] = f"no reading since {m['usage_dark_since']} ({m['usage_dark_days']} days before the export's latest date, {end.isoformat()})"
        na["usage_change_pct_30d"] = f"not compared: no reading since {m['usage_dark_since']}; usage stopped or this account's feed broke"

RENEWAL_MATCH_DAYS = 31      # WI-04: a date on record within a month of the end of the term (or of an anniversary) is that date

def add_months(d, n):
    """The same day n months later (the month's last day when it has no such day)."""
    import calendar
    y, mo = divmod(d.month - 1 + n, 12); y += d.year; mo += 1
    return d.replace(year=y, month=mo, day=min(d.day, calendar.monthrange(y, mo)[1]))

def renewal_opportunity(a):
    """The close date of the account's open Renewal opportunity (the latest one), or None."""
    out = []
    for o in a.get("opportunities") or []:
        if "renew" not in str(o.get("type") or "").lower(): continue
        if str(o.get("stage") or "").lower().startswith("closed"): continue
        d = parse_date(o.get("close_date"))
        if d: out.append(d)
    return max(out) if out else None

def metrics_for(a, cfg, now, export_end=None, seat_end=None):
    ad, m, na = cfg["adoption"], {"account_id": a["account_id"], "as_of": now.isoformat()}, {}
    max_age, age_basis = max_age_for(cfg)
    start = parse_date(a.get("contract_start"))
    m["days_since_contract_start"] = (now - start).days if start else None
    m["contract_start_source"] = a.get("contract_start_source")
    m["days_is_minimum"] = str(a.get("contract_start_source") or "").startswith("minimum")
    if not start: na["days_since_contract_start"] = "no contract start date and no telemetry to estimate it from"
    ren = parse_date((a.get("renewal") or {}).get("date"))
    m["days_to_renewal"] = (ren - now).days if ren else None
    # Multi-year deals: the date on record may be an anniversary, not the end of the term (WI-04). The kind is worked out from dates, never
    # from the contract year alone, and is never relabelled silently: renewal_kind and renewal_note say what was found and what to confirm.
    rn = a.get("renewal") or {}
    term, year = rn.get("term_months"), rn.get("contract_year")
    m["term_months"] = term
    opp = renewal_opportunity(a)
    m["renewal_opportunity_close"] = opp.isoformat() if opp else None
    near = lambda x, y: x is not None and y is not None and abs((x - y).days) <= RENEWAL_MATCH_DAYS
    m["term_end"], m["next_anniversary"], m["days_to_next_anniversary"], m["renewal_note"] = None, None, None, None
    if term and term > 12:
        term_end = add_months(start, int(term)) if start else None
        anns = [add_months(start, 12 * k) for k in range(1, -(-int(term) // 12))] if start else []
        if term_end: m["term_end"], m["term_end_source"] = term_end.isoformat(), "derived: contract start + term"
        if year is None and start: year, m["contract_year_source"] = (now - start).days // 365 + 1, "derived: contract start and term"
        m["contract_year"] = year
        nxt = next((x for x in anns if x > now), None)
        if nxt and not near(nxt, ren): m["next_anniversary"], m["days_to_next_anniversary"] = nxt.isoformat(), (nxt - now).days
        if ren and opp and near(opp, ren):
            kind = "renewal"
            if term_end and not near(term_end, ren):
                m["renewal_note"] = (f"the date on record ({ren.isoformat()}) is not contract start + term ({term_end.isoformat()}), but an open Renewal opportunity closes on it, "
                                     "so it is treated as the renewal: confirm the term with the AE")
        elif ren and near(term_end, ren): kind = "renewal"
        elif ren and any(near(x, ren) for x in anns):
            kind = "anniversary"
            m["renewal_note"] = (f"the date on record ({ren.isoformat()}) is a contract anniversary: contract start + term gives the end of the term as {term_end.isoformat()}, "
                                 "and no open Renewal opportunity closes on the date on record: confirm with the AE")
        else:
            kind = "unsure"
            m["renewal_note"] = ("the date on record " + (f"({ren.isoformat()}) " if ren else "") +
                                 (f"matches neither the end of the term ({term_end.isoformat()}) nor a contract anniversary" if term_end else "cannot be checked: multi-year term but no contract start date") +
                                 ": renewal or anniversary, confirm with the AE")
            na["is_final_term_year"] = "multi-year term and the date on record cannot be placed as the end of the term or an anniversary; treated as a renewal until the AE confirms"
        m["renewal_kind"] = kind
        m["is_final_term_year"] = {"renewal": True, "anniversary": False, "unsure": None}[kind]
    else:
        m["contract_year"], m["is_final_term_year"], m["renewal_kind"] = year, True, "renewal"
        if ren and opp and not near(opp, ren):
            m["renewal_note"] = f"the open Renewal opportunity closes {opp.isoformat()}, not on the date on record ({ren.isoformat()}): confirm the date with the AE"
        if not term: na["term_months"] = "contract term not in the export; the date on record is treated as a real renewal"

    # --- seats
    hist = (a.get("telemetry") or {}).get("history") or []
    licensed_src = "telemetry"
    if hist:
        last = hist[-1]; last_date = parse_date(last["date"])
        licensed = last.get("licensed")
        if not licensed and a.get("products_owned"):
            licensed = next((p["quantity"] for p in a["products_owned"] if p["product"] == cfg["core_product"]), None); licensed_src = "derived: subscription quantity"
        if not licensed and num((a.get("on_record") or {}).get("licensed")):
            licensed, licensed_src = num(a["on_record"]["licensed"]), "derived: the licensed count on the account record"
        m.update(telemetry_as_of=last["date"], telemetry_age_days=(now - last_date).days, telemetry_stale=(now - last_date).days > max_age,
                 licensed=licensed, licensed_source=licensed_src if licensed else None, activated=last.get("activated"),
                 activation_pct=pct(last.get("activated"), licensed), active_30d=last.get("active_30d"),
                 active_30d_pct=pct(last.get("active_30d"), last.get("activated")) if last.get("active_30d") is not None else None)
        # this account's own seat/device readings stopped while the rest of the export is current: its feed went quiet (news), not "old data"
        if seat_end is not None and m["telemetry_stale"] and (now - seat_end).days <= max_age and (seat_end - last_date).days > max_age and (last.get("licensed") or last.get("activated")):
            m.update(seat_feed_dark=True, seat_feed_dark_since=last["date"], seat_feed_dark_days=(seat_end - last_date).days, seat_feed_peer_date=seat_end.isoformat())
        if last.get("active_30d") is None: na["active_30d_pct"] = f"export has no active-{vocab(cfg).unit} count"
        if max_age != ad["telemetry_max_age_days"]: m["telemetry_max_age_days"], m["telemetry_max_age_basis"] = max_age, age_basis
        # one active count and no live count: the active share is read against the LICENSED count (labelled), never against itself (which
        # would make every account 100% active); the live share is not assessed
        of_lic = last.get("activated") is None and last.get("active_30d") is not None and bool(licensed)
        if of_lic:
            m["active_30d_pct"] = pct(last.get("active_30d"), licensed)
            m["active_30d_basis"] = "derived: active of licensed (the export has one active count and no separate live count)"
            na["activation_pct"] = "not assessed: the export has one active count and no separate live count (its share is read against licensed instead)"
        if (a.get("telemetry") or {}).get("date_source"): m["telemetry_date_source"] = a["telemetry"]["date_source"]
        # The snapshot nearest to 30 days before the latest one, if one exists 21-45 days back.
        prior = [h for h in hist if 21 <= (last_date - parse_date(h["date"])).days <= 45]
        qp = quiet_periods(cfg, a); q_last = in_quiet(last_date, periods=qp) if qp else None
        if qp:      # a declared quiet period (a seasonal lull): a reading inside one is not compared, either side of the 30 days
            prior = [h for h in prior if not in_quiet(h["date"], periods=qp)]
        if q_last:
            m["activation_pct_30d_ago"] = m["activation_change_points_30d"] = None
            na["activation_change_points_30d"] = f"quiet period: not compared (the latest reading is inside {q_last}, adoption.quiet_periods)"; m["quiet_period"] = q_last; m["latest_in_quiet"] = q_last
        elif prior and licensed and m.get("activation_pct") is not None and pct(prior[0].get("activated"), prior[0].get("licensed") or licensed) is not None:
            p = min(prior, key=lambda h: abs((last_date - parse_date(h["date"])).days - 30))
            m["activation_pct_30d_ago"] = pct(p.get("activated"), p.get("licensed") or licensed); m["compared_with_snapshot"] = p["date"]
            m["activation_change_points_30d"] = round(m["activation_pct"] - m["activation_pct_30d_ago"], 1)
        else:
            m["activation_pct_30d_ago"] = m["activation_change_points_30d"] = None; na["activation_change_points_30d"] = "no snapshot 21-45 days before the latest" + (" outside a quiet period" if qp else "")
        # the same comparison for the ACTIVE share (active in 30 days of live): a fall in active use with live counts unchanged is news too.
        # Only written when the export carries an active count, so other records are what they were.
        if m.get("active_30d_pct") is not None and not q_last:
            base = (lambda h: h.get("licensed") or licensed) if of_lic else (lambda h: h.get("activated"))
            pa = [h for h in prior if h.get("active_30d") is not None and base(h)]
            if pa:
                p = min(pa, key=lambda h: abs((last_date - parse_date(h["date"])).days - 30))
                m["active_30d_pct_30d_ago"] = pct(p.get("active_30d"), base(p)); m["active_compared_with_snapshot"] = p["date"]
                m["active_change_points_30d"] = round(m["active_30d_pct"] - m["active_30d_pct_30d_ago"], 1)
        m["snapshots"] = len(hist)
    else:
        for k in ("activation_pct", "active_30d_pct", "activation_change_points_30d", "licensed", "activated"): m[k] = None
        na["activation_pct"] = "no telemetry for this account"

    usage_metrics(a, cfg, now, export_end, m, na)
    if m.get("usage_as_of") and all(h.get("activated") is None and h.get("active_30d") is None for h in hist):
        # usage volume only: freshness is the export's, not this account's last row (an account that went dark is news, not stale data)
        m.update(telemetry_as_of=m["usage_as_of"], telemetry_age_days=(now - parse_date(m["usage_as_of"])).days, telemetry_stale=m["usage_stale"])

    # --- features and products
    feats = a.get("features")
    if feats is not None:
        m["features_in_use"] = sorted(f["feature"] for f in feats if f["in_use"])
        m["core_features_not_in_use"] = sorted(f for f in ad["core_features"] if f not in m["features_in_use"])
        owned = [p["product"] for p in a.get("products_owned") or []]
        used = {f["product"] for f in feats if f["in_use"]}
        m["products_owned_not_used"] = sorted(p for p in owned if p not in used and any(f["product"] == p for f in feats)) if a.get("products_owned") is not None else None
    else:
        m["features_in_use"] = m["core_features_not_in_use"] = m["products_owned_not_used"] = None; na["features_in_use"] = "no feature usage export"

    # --- tickets
    tix = a.get("tickets")
    if tix is not None:
        recent = [t for t in tix if parse_date(t["created"]) and (now - parse_date(t["created"])).days <= 90]
        is_open = lambda t: (t.get("status") or "").lower() != "closed" and not t.get("closed")
        p1 = lambda t: (t.get("priority") or "").upper() in ("P1", "SEV1", "SEV-1", "CRITICAL", "URGENT")
        m["p1_open"] = sum(1 for t in tix if is_open(t) and p1(t))
        m["tickets_90d"] = len(recent); m["tickets_open"] = sum(1 for t in tix if is_open(t))
        state_na = a.get("tickets_open_state")      # no status or closed column: open or closed is not known, never "open"
        m["p1_90d"] = sum(1 for t in recent if (t.get("priority") or "").upper() in ("P1", "SEV1", "SEV-1", "CRITICAL", "URGENT"))
        ages = [(now - parse_date(t["created"])).days for t in tix if is_open(t) and parse_date(t["created"])]
        m["oldest_open_ticket_days"] = max(ages) if ages else None
        if state_na:
            m["p1_open"] = m["tickets_open"] = m["oldest_open_ticket_days"] = None; m["tickets_open_state"] = state_na
            for k in ("p1_open", "tickets_open", "oldest_open_ticket_days"): na[k] = f"open or closed {state_na}"
        win = [t for t in tix if parse_date(t["created"]) and (now - parse_date(t["created"])).days <= ad["howto_window_days"]]
        counts = {}
        for t in win:
            subj = (t.get("subject") or "").strip().lower()
            if subj.startswith("how"): counts[subj] = counts.get(subj, 0) + 1
        m["repeated_howto_subjects"] = [{"subject": s, "count": n} for s, n in sorted(counts.items(), key=lambda x: -x[1]) if n >= ad["howto_repeat_min"]]
    else:
        na["tickets_90d"] = "no ticket export"

    # --- Gainsight-held dates and counts
    g = a.get("gainsight")
    if g is not None:
        for d in expiring_deps(cfg):
            dte = parse_date(g.get(d["field"])); m[d["key"]] = (dte - now).days if dte else None
        m["trained_admins"] = int(num(g["trained_admins"])) if num(g.get("trained_admins")) is not None else None
        touch = parse_date(g.get("last_touch")); m["days_since_last_touch"] = (now - touch).days if touch else None
        m["nps"] = int(num(g["nps"])) if num(g.get("nps")) is not None else None
        m["lifecycle_stage"] = g.get("lifecycle_stage"); m["health_score"] = g.get("health_score"); m["seasonality_note"] = g.get("seasonality")
    else:
        na["gainsight"] = "no Gainsight export"

    # Two sources, two last-contact dates (Gainsight's last touch, a contact's last_activity in Salesforce): when the contact record is newer,
    # use the newer date and say so, so a silence is never counted from the older source alone (WI-18, Granite Fern).
    if m.get("days_since_last_touch") is not None and not m.get("last_touch_source"):
        gt = parse_date((a.get("gainsight") or {}).get("last_touch"))
        newer = [d for d in (parse_date(c.get("last_activity")) for c in a.get("contacts") or []) if d and gt and gt < d <= now]
        if newer:
            d = max(newer); m["days_since_last_touch"] = (now - d).days
            m["last_touch_source"] = f"derived: newest contacts.last_activity ({d.isoformat()}), newer than Gainsight's last touch {gt.isoformat()}"
            m["last_touch_gainsight"] = gt.isoformat()

    # R-05 fallback the capability profile promises: with no CS-platform last touch, the newest contact last_activity, then the newest timeline date (labelled)
    if m.get("days_since_last_touch") is None:
        cands = [(d, "contacts.last_activity") for d in (parse_date(c.get("last_activity")) for c in a.get("contacts") or []) if d] + \
                [(d, "timeline date") for d in (parse_date(t.get("date")) for t in a.get("timeline") or []) if d]
        cands = [x for x in cands if x[0] <= now]
        if cands:
            d, src = max(cands, key=lambda x: x[0]); m["days_since_last_touch"] = (now - d).days; m["last_touch_source"] = f"derived: newest {src} ({d.isoformat()})"

    # --- success plan
    sp = a.get("success_plan")
    if sp is not None:
        m["success_plan_objectives"] = len(sp)
        m["success_plan_overdue"] = [o.get("objective") for o in sp if parse_date(o.get("due_date")) and parse_date(o["due_date"]) < now
                                     and (o.get("status") or "").lower() not in ("achieved", "complete", "completed", "closed")]
    else:
        na["success_plan"] = "no success-plan export (this does not mean there is no plan)"
    m["not_available"] = na
    return m

def renewal_check(out, names):
    """WI-04 data check: every renewal date that needs the AE's confirmation (an anniversary, an unplaceable date, or a term conflict). Lines."""
    rows = []
    for f in sorted(out.glob("*.json")):
        m = json.loads(f.read_text(encoding="utf-8"))
        if m.get("renewal_note"): rows.append(f"  {names.get(f.stem, f.stem)}: {m.get('renewal_kind')}: {m['renewal_note']}")
    return ([f"renewal date check: {count_noun(len(rows), 'account')} to confirm with the AE"] + rows) if rows else ["renewal date check: every renewal date on record fits the contract dates"]

def cta_contradictions(a, m, cfg):
    """WI-50: open CTAs in the CS platform whose reason says low adoption while this account's own measured adoption is at or above the line
    (adoption.active_min_pct for the active share, adoption.day90_min_pct for the live share). Each is a data-check line, never a signal:
    {account_id, account_name, cta, reason, observed, text}."""
    ad = cfg.get("adoption") or {}; lo_act, lo_live = ad.get("active_min_pct"), ad.get("day90_min_pct")
    act, live = m.get("active_30d_pct"), m.get("activation_pct")
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    out = []
    for c in a.get("open_ctas") or []:
        reason = str(c.get("reason") or "").lower()
        if "adoption" not in reason or not any(w in reason for w in ("low", "poor", "drop", "declin")): continue
        if num(act) and num(lo_act): fine = act >= lo_act
        elif num(live) and num(lo_live): fine = live >= lo_live
        else: continue
        if not fine: continue
        seen = f"active share {act}%" if num(act) and num(lo_act) else f"live share {live}%"
        out.append({"account_id": a["account_id"], "account_name": a.get("name"), "cta": c.get("name"), "reason": c.get("reason"), "observed": seen,
                    "text": f"{a.get('name')}: the CS platform's open CTA \"{c.get('name')}\" gives the reason \"{c.get('reason')}\", but the measured {seen} is not low. Check which is right: the CTA rule or the export."})
    return out

def main():
    acc_dir, out = arg("--accounts", "data/accounts"), arg("--out", "data/metrics")
    if "--renewal-check" in sys.argv:      # read-only: the stored metrics, nothing recomputed
        names = {f.stem: (json.loads(f.read_text(encoding="utf-8")).get("name") or f.stem) for f in acc_dir.glob("*.json")}
        print("\n".join(renewal_check(out, names))); return
    cfg, now = company(), today()
    import common; common.stop_if_nothing_ingested(acc_dir)      # nothing ingested: stop, never write clean zeros
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.json"): old.unlink()
    files = sorted(acc_dir.glob("*.json"))
    recs = {f: json.loads(f.read_text(encoding="utf-8")) for f in files}
    tdates = sorted({d for a in recs.values() for h in ((a.get("telemetry") or {}).get("history") or []) if (d := parse_date(h.get("date"))) and d <= now})
    INFERRED["cadence"] = cadence_of([(b - c).days for c, b in zip(tdates, tdates[1:])])
    ends = [parse_date(h["date"]) for a in recs.values() for h in ((a.get("telemetry") or {}).get("history") or []) if h.get("usage_volume") not in (None, "") and parse_date(h.get("date"))]
    export_end = max((d for d in ends if d <= now), default=None)      # the usage export's latest date: every account's window ends there
    sends = [parse_date(h["date"]) for a in recs.values() for h in ((a.get("telemetry") or {}).get("history") or []) if (h.get("licensed") or h.get("activated")) and parse_date(h.get("date"))]
    seat_end = max((d for d in sends if d <= now), default=None)      # the newest seat or device reading in the export: an account whose own readings stopped well before it went quiet
    import progress
    for f in progress.track(files, "compute metrics"):
        m = metrics_for(recs[f], cfg, now, export_end, seat_end)
        (out / f.name).write_text(json.dumps(m, indent=1) + "\n", encoding="utf-8")
    mism = [x for f in files for x in cta_contradictions(recs[f], json.loads((out / f.name).read_text(encoding="utf-8")), cfg)]
    dcp = ROOT / "state/data_checks.json"
    if out == ROOT / "data/metrics" and dcp.is_file():
        try: dc = json.loads(dcp.read_text(encoding="utf-8"))
        except ValueError: dc = {}
        if isinstance(dc, dict) and dc.get("date") == now.isoformat():
            dc["checks"] = [c for c in dc.get("checks") or [] if c.get("kind") != "cta_contradicts_metrics"] + [{"kind": "cta_contradicts_metrics", "text": x["text"], "fix_in": "CS platform"} for x in mism]
            dcp.write_text(json.dumps(dc, indent=1) + "\n", encoding="utf-8")
    print(f"metrics for {len(files)} accounts as of {now} -> {out}")   # first stdout line: callers read it
    for x in mism: print(f"data check: {x['text']}")
    lines = renewal_check(out, {f.stem: recs[f].get("name") or f.stem for f in files})
    if len(lines) > 1: print("\n".join(lines))      # WI-04: listed on every run, never relabelled silently

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    main()

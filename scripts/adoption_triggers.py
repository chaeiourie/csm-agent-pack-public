#!/usr/bin/env python3
"""Deterministic first pass for the adoption-monitor agent.

Tests every adoption trigger that today's data can support and writes the ones
that fire as candidate signals. This layer does the arithmetic and the
threshold tests; the agent then reads each candidate, looks for a known reason
(seasonality, phased rollout, a note from the CSM) and decides the final
severity and wording. A candidate that needs that judgement says so in
"needs_judgement".

Usage: python3 scripts/adoption_triggers.py [--accounts DIR] [--metrics DIR] [--caps FILE] [--out FILE] [--force]
Default output: signals/adoption/<today>.candidates.jsonl
"""
import json, sys
from common import label_evidence, ROOT, company, today, load_json, guard_candidates, expiring_deps, vocab, usage_settings, parse_date, active_in, active_short, require, read_json_or_stop
from profile_data import plain_field
ACTIVE_IN, ACTIVE_SHORT = active_in(), active_short()      # 'in the last 30 days', or the week / month a weekly or monthly export's active count covers

def arg(flag, default):
    return ROOT / (sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default)

def evaluate(a, m, status, cfg, now):
    ad, out, V = cfg["adoption"], [], vocab(cfg)
    usable = lambda i: status.get(i, {}).get("status") in ("active", "degraded")
    day, pct = m.get("days_since_contract_start"), m.get("activation_pct")
    dayword = f"At least day {day}" if m.get("days_is_minimum") else f"Day {day}"
    def real_fall(points):
        """A fall in points counts only when it is also at least adoption.drop_min_units (default 3) units on this account's licensed count: one or two seats on a tiny account is noise, not news."""
        lic = m.get("licensed")
        if lic is None or points is None: return True
        return abs(points) / 100.0 * lic >= ad.get("drop_min_units", 3)
    dropped = m.get("activation_change_points_30d") is not None and m["activation_change_points_30d"] <= -ad["drop_points_30d"] and real_fall(m["activation_change_points_30d"])
    def tel_quote():
        """What the export says, only the counts it has: never 'n/a of' or 'None%' inside a sentence."""
        if m.get("activated") is not None and pct is not None: return f"{V.live_word} {fmt(m['activated'])} of {fmt(m.get('licensed'))} licensed ({pct}%)"
        if m.get("active_30d") is not None and m.get("licensed") is not None and m.get("active_30d_pct") is not None:
            return f"active {ACTIVE_SHORT} {fmt(m['active_30d'])} of {fmt(m['licensed'])} licensed ({m['active_30d_pct']}%)"
        if m.get("licensed") is not None: return f"{fmt(m['licensed'])} licensed; {V.live_word} count not available"
        return f"{V.unit} counts not available"
    tel_ev = lambda extra="": {"source": "telemetry", "record_id": a["account_id"], "date": m.get("telemetry_as_of"), "quote": tel_quote() + extra}
    gs_ev = lambda field, text: {"source": "gainsight", "record_id": (a.get("gainsight") or {}).get("gsid") or a["account_id"], "date": now.isoformat(), "quote": text, "field": field,
                                 **({"system": SYSTEMS["gs_company"]} if SYSTEMS.get("gs_company") else {})}
    onboarding = day is not None and day <= ad.get("onboarding_max_days", 100)      # the account-age rule A-13 uses: past it, a milestone trigger is not news
    hist = (a.get("telemetry") or {}).get("history") or []
    was_live = any((h.get("activated") or 0) > 0 for h in hist[:-1]) or bool(m.get("usage_ever"))

    def add(tid, severity, summary, evidence, play, judgement=None, confidence=1.0, key=None):
        uc = status.get(tid, {})
        notes = []
        if uc.get("status") == "degraded" and (uc.get("using_derived") or uc.get("on_fallback")): notes.append(f"Running on a fallback: {uc.get('fallback') or ', '.join(uc['using_derived'].values())}")
        if tid in ("A-01", "A-02", "A-03") and m.get("contract_start_source") != "export": notes.append(f"Day count is estimated ({m.get('contract_start_source')}).")
        if m.get("licensed_source") and m["licensed_source"] != "telemetry" and "licensed" in json.dumps(evidence): notes.append(f"Licensed count is {m['licensed_source']}.")
        if notes: confidence = min(confidence, 0.75)
        out.append({"signal_id": f"adoption-{tid}-{a['account_id']}-{now.isoformat()}" + (f"-{key}" if key else ""), "account_id": a["account_id"], "account_name": a["name"],
                    "segment": a["segment"], "segment_source": a.get("segment_source"), "agent": "adoption-monitor", "trigger_id": tid, "severity": severity,
                    "summary": summary, "evidence": evidence, "confidence": confidence, "uncertainty": " ".join(notes),
                    "needs_judgement": judgement or [], "data_freshness_ok": not m.get("telemetry_stale", False), "recommended_play": play, "status": "candidate"})

    if m.get("seat_feed_dark") and usable("A-04"):      # this account's own readings stopped while the rest of the export carries newer ones
        add("A-04", "high", f"No {V.unit} reading since {m['seat_feed_dark_since']}: {m['seat_feed_dark_days']} days before the export's newest reading ({m['seat_feed_peer_date']}). "
            f"{V.Live_share} may have stopped, or this account's feed broke; check which.",
            [{"source": "telemetry", "record_id": a["account_id"], "date": m["seat_feed_dark_since"], "quote": f"last {V.unit} reading {m['seat_feed_dark_since']}; other accounts report up to {m['seat_feed_peer_date']}"}],
            "usage-drop-check", ["known_reason_check", "feed_gap_check"], key="feed")
        out[-1]["data_freshness_ok"] = False
    if m.get("telemetry_stale"):
        lim = m.get("telemetry_max_age_days") or ad["telemetry_max_age_days"]
        add("A-00", "info", f"Telemetry is {m['telemetry_age_days']} days old (as of {m['telemetry_as_of']}), older than {lim} days; {V.unit} triggers not assessed."
            + ("" if ad.get("telemetry_cadence") else " If the usage export only refreshes monthly, set its cadence (adoption.telemetry_cadence) at set-up."), [tel_ev()], None)
    else:
        # A-01 and A-02 are onboarding milestones: only inside onboarding (adoption.onboarding_max_days), and A-01 never for an account that was live before
        if usable("A-01") and day is not None and day >= 30 and onboarding and m.get("activated") == 0 and not was_live:
            add("A-01", "high", f"{dayword} since contract start and no {V.unit} is {V.live_word}.", [tel_ev()], "onboarding-stall")
        elif usable("A-01") and day is not None and day >= 30 and onboarding and m.get("activated") is None and m.get("usage_ever") is False and m.get("usage_as_of"):
            add("A-01", "high", f"{dayword} since contract start and no {US['unit']} recorded.", [{"source": "telemetry", "record_id": a["account_id"], "date": m["usage_as_of"],
                "quote": f"{US['unit']} in {m.get('usage_window')}: 0"}], "onboarding-stall", ["name_match_check"] if m.get("usage_unmatched") else None, key="usage")
            if m.get("usage_unmatched"): out[-1]["uncertainty"] = "No usage row for this account at all: it may never have been used, or the usage export spells its name differently. Check the name first."
        elif m.get("latest_in_quiet"):
            pass      # the latest reading is inside a quiet period that covers this account: a low level then is expected, not news (A-02, A-03 not read)
        elif pct is not None and day is not None and not (m.get("activated") == 0 and was_live):
            if usable("A-02") and day >= 60 and onboarding and pct < ad["day60_min_pct"]:
                add("A-02", "high", f"{dayword}: {V.live_share} is {pct}%, under the {ad['day60_min_pct']}% expected by day 60.", [tel_ev()], "provisioning-troubleshooting", ["known_reason_check"])
            elif usable("A-03") and day >= 90 and pct < ad["day90_min_pct"] and not dropped:   # a recent drop is reported as A-04, not twice
                add("A-03", "medium", f"{dayword}: {V.live_share} is {pct}%, under the {ad['day90_min_pct']}% expected " + ("by day 90." if onboarding else "from day 90 on."),
                    [tel_ev()], "activation-plan", ["known_reason_check"])
        ch = m.get("activation_change_points_30d")
        if usable("A-04") and ch is not None and ch <= -ad["drop_points_30d"] and real_fall(ch):
            add("A-04", "high", f"{V.Live_share} fell {abs(ch)} points in about 30 days ({m['activation_pct_30d_ago']}% to {pct}%).",
                [tel_ev(f"; {m['activation_pct_30d_ago']}% on {m['compared_with_snapshot']}")], "usage-drop-check",
                ["known_reason_check"] + (["seasonality_note_present"] if m.get("seasonality_note") else []))
        ach = m.get("active_change_points_30d")
        if usable("A-04") and ach is not None and ach <= -ad["drop_points_30d"] and real_fall(ach) and not (ch is not None and ch <= -ad["drop_points_30d"] and real_fall(ch)):
            # active use fell while the live count held: the same 30-day fall line as the live share (adoption.drop_points_30d), on the active share
            add("A-04", "high", f"Active use fell {abs(ach)} points in about 30 days: {m['active_30d_pct_30d_ago']}% to {m['active_30d_pct']}% of "
                + (f"licensed {V.units}" if m.get("active_30d_basis") else f"{V.live_word} {V.units}") + f" active {ACTIVE_SHORT}.",
                [tel_ev(f"; active share {m['active_30d_pct_30d_ago']}% on {m['active_compared_with_snapshot']}")], "usage-drop-check",
                ["known_reason_check"] + (["seasonality_note_present"] if m.get("seasonality_note") else []), key="active")
            out[-1]["threshold"] = f"fell {abs(ach)} points (observed), against a fall line of {ad['drop_points_30d']} points (adoption.drop_points_30d, the same 30-day fall line as for the live share)"; out[-1]["observed"] = f"{abs(ach)} points"
        act = m.get("active_30d_pct")
        of_lic = bool(m.get("active_30d_basis"))      # one active count: its share of the LICENSED count (derived), the live share not assessed
        if usable("A-05") and act is not None and not m.get("latest_in_quiet") and (m.get("activated") or of_lic) and act < ad["active_min_pct"]:
            base = f"{fmt(m['licensed'])} licensed" if of_lic else f"{fmt(m['activated'])} {V.live_word}"
            add("A-05", "medium", f"Only {act}% of " + (f"licensed {V.units}" if of_lic else f"{V.live_word} {V.units}") + f" were active {ACTIVE_IN}."
                + (" Derived: the export has one active count and no separate live count, so the share is of licensed." if of_lic else ""),
                [{"source": "telemetry", "record_id": a["account_id"], "date": m["telemetry_as_of"], "quote": f"active {ACTIVE_SHORT} {fmt(m['active_30d'])} of {base} ({act}%)"}],
                "stale-units", ["seasonality_note_present"] if m.get("seasonality_note") else [])
            if of_lic: out[-1]["uncertainty"] = (out[-1]["uncertainty"] + " " if out[-1]["uncertainty"] else "") + m["active_30d_basis"] + "."
        ucp = m.get("usage_change_pct_30d")
        if usable("A-04") and m.get("usage_dark_since"):      # usage went dark: there were readings, then none for longer than the stale limit
            add("A-04", "high", f"No {US['unit']} reading since {m['usage_dark_since']}: {m['usage_dark_days']} days before the usage export's latest date. Usage stopped, or this account's feed broke; check which.",
                [{"source": "telemetry", "record_id": a["account_id"], "date": m["usage_dark_since"], "quote": f"last {US['unit']} reading {m['usage_dark_since']}" + (f"; last non-zero {m['usage_last_used']}" if m.get("usage_last_used") else "")}],
                "usage-drop-check", ["known_reason_check", "feed_gap_check"], key="usage")
            out[-1]["data_freshness_ok"] = False
        elif usable("A-04") and ucp is not None and US["drop_pct"] is not None and ucp <= -US["drop_pct"]:
            add("A-04", "high", f"{US['unit'][:1].upper() + US['unit'][1:]} fell {abs(ucp)}% ({fmt_n(m['usage_prev_30d'])} to {fmt_n(m['usage_30d'])}): {m['usage_window']}.",
                [{"source": "telemetry", "record_id": a["account_id"], "date": m.get("usage_prev_as_of"), "quote": f"{US['unit']} {fmt_n(m['usage_prev_30d'])} in the earlier window"},
                 {"source": "telemetry", "record_id": a["account_id"], "date": m.get("usage_as_of"), "quote": f"{US['unit']} {fmt_n(m['usage_30d'])} in the latest window"}],
                "usage-drop-check", ["known_reason_check"] + (["seasonality_note_present"] if m.get("seasonality_note") else []), key="usage")
            out[-1]["threshold"] = f"{US['drop_pct']}% fall ({US['drop_source']})"
            if m.get("usage_window_missing_days"):      # the latest window ends in days with no reading: part of the fall may be a gap in the feed
                out[-1]["data_freshness_ok"] = False; out[-1]["severity"] = "medium"
                out[-1]["uncertainty"] = (out[-1]["uncertainty"] + " " if out[-1]["uncertainty"] else "") + f"The latest window has {m['usage_window_missing_days']} day(s) with no reading at its end; part of the fall may be a gap in the feed."
        if usable("A-09") and pct is not None and pct >= ad["full_pct"] and not (m.get("usage_change_pct_30d") is not None and US["drop_pct"] is not None and m["usage_change_pct_30d"] <= -US["drop_pct"]):
            add("A-09", "info", f"{V.Live_share} is {pct}% of licensed: fully deployed. Passed to expansion-scout.", [tel_ev()], None)

    if usable("A-06") and m.get("products_owned_not_used") and (day is None or day >= 90):
        for p in m["products_owned_not_used"]:
            add("A-06", "high", f"{p} is owned but shows no usage.", [{"source": "feature_usage", "record_id": a["account_id"], "date": now.isoformat(), "quote": f"{p}: no feature in use, 0 events in 30 days"}], "activate-product")
    if usable("A-07") and m.get("success_plan_overdue"):
        add("A-07", "medium", f"Success-plan outcome past due: {'; '.join(m['success_plan_overdue'])}.", [gs_ev("success_plan", "; ".join(m["success_plan_overdue"]))], "success-plan-review")
    if usable("A-08") and a["segment"] == "white_glove" and m.get("success_plan_objectives") == 0:
        add("A-08", "medium", "White-glove account with no success plan on file.", [gs_ev("success_plan", "0 objectives in the success-plan export")], "build-success-plan",
            ["segment_assumed"] if a.get("segment_source") != "export" else [])
    if usable("A-10"):
        for r in m.get("repeated_howto_subjects") or []:
            add("A-10", "medium", f"{r['count']} how-to tickets on the same topic in {ad['howto_window_days']} days: \"{r['subject']}\". A training need, not a fault.",
                [{"source": "tickets", "record_id": a["account_id"], "date": now.isoformat(), "quote": f"{r['count']} tickets with subject \"{r['subject']}\""}], "education-pack")
    if usable("A-11") and m.get("core_features_not_in_use") and day is not None and day >= 90 and m.get("activated"):
        add("A-11", "low", f"Core features not in use after day 90: {', '.join(m['core_features_not_in_use'])}.",
            [{"source": "feature_usage", "record_id": a["account_id"], "date": now.isoformat(), "quote": f"not in use: {', '.join(m['core_features_not_in_use'])}"}], "feature-adoption")
    if usable("A-13") and m.get("lifecycle_stage") == "Onboarding" and day is not None and day > ad["onboarding_max_days"]:
        add("A-13", "medium", f"Still in onboarding at day {day}.", [gs_ev("lifecycle_stage", f"Lifecycle stage Onboarding at day {day}")], "onboarding-stall")
    deps = expiring_deps(cfg)
    for dep in deps:
        tid, key, label, play = dep["id"], dep["key"], dep["name"], dep.get("playbook")
        dte = m.get(key)
        if usable(tid) and dte is not None and dte <= ad["token_warning_days"]:
            when = f"expired {abs(dte)} days ago" if dte < 0 else f"expires in {dte} days"
            # a credential may be marked severity_before_expiry (a lesser kind, such as an integration token): that severity until it has expired, high after
            sev = "high" if dte < 0 else dep.get("severity_before_expiry", "high")
            add(tid, sev, f"{label} {when}.", [gs_ev(key, f"{label} {when}")], play)
    if usable("A-17") and m.get("trained_admins") == 0 and day is not None and day >= ad["trained_admin_after_day"]:
        add("A-17", "low", f"No trained administrator on record at day {day}.", [gs_ev("trained_admins", "Trained admins: 0")], "training-invite")
    return out

SYSTEMS, US = {}, {}

def fmt_n(x):
    """A usage figure as the export gave it, with thousands separators."""
    if x is None: return "n/a"
    return f"{int(x):,}" if float(x).is_integer() else f"{x:,}"

def fmt(x):
    return "n/a" if x is None else f"{int(x)}"

def main():
    acc_dir, met_dir = arg("--accounts", "data/accounts"), arg("--metrics", "data/metrics")
    caps_path = arg("--caps", "state/capabilities.json"); require(caps_path, "python3 scripts/ingest.py")
    caps = read_json_or_stop(caps_path, "run python3 scripts/ingest.py again to rebuild it")
    cfg, now = company(), today()
    status = {u["id"]: u for u in caps["use_cases"]}
    # evidence keeps its source key; when the data came from another tool (a BI extract, another CS platform) it also names that tool
    SYSTEMS.update({k: v.get("system") for k, v in (caps.get("sources") or {}).items() if v.get("present") and v.get("system") and "gainsight" not in v["system"].lower()})
    US.update(usage_settings(cfg))
    signals = []
    for f in sorted(acc_dir.glob("*.json")):
        signals += evaluate(json.loads(f.read_text(encoding="utf-8")), json.loads((met_dir / f.name).read_text(encoding="utf-8")), status, cfg, now)
    out = arg("--out", f"signals/adoption/{now.isoformat()}.candidates.jsonl")
    guard_candidates(out, "--force" in sys.argv, protect=True)      # a reviewed adoption file is never moved aside without --force (same guard as compute_risk.py)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(s) + "\n" for s in label_evidence(signals, caps)), encoding="utf-8")
    ms = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(met_dir.glob("*.json"))]
    stale = [m for m in ms if m.get("telemetry_stale")]
    if stale:
        newest = max(stale, key=lambda m: m.get("telemetry_as_of") or "")
        print(f"telemetry is {newest['telemetry_age_days']} days old (as of {newest['telemetry_as_of']}): {vocab().unit} triggers are not assessed until a newer export arrives")
    not_assessed = [f"{u['id']} ({'trigger not built yet' if u.get('not_built') else u.get('why') or ', '.join(plain_field(x) for x in u['missing_required'])})" for u in caps["use_cases"] if u["agent"] == "adoption-monitor" and u["status"] == "inactive"]
    if any(m.get("usage_30d") is not None for m in ms) and US.get("rise_pct") is None:
        not_assessed.append("usage growth win (W-01 on usage): no threshold confirmed (usage.rise_pct_30d, a set-up question)")
    qm = [m for m in ms if m.get("quiet_period")]
    if qm: not_assessed.append(f"quiet period: not compared for {len(qm)} account(s) ({', '.join(sorted({str(m['quiet_period']) for m in qm}))}, adoption.quiet_periods): no fall or rise is read inside it")
    by = {}
    for s in signals: by[s["trigger_id"]] = by.get(s["trigger_id"], 0) + 1
    print(f"{len(signals)} candidates -> {out}: {dict(sorted(by.items()))}")
    print(f"not assessed: {'; '.join(not_assessed) or 'none'}")
    return signals

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    main()

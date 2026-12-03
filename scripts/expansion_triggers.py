#!/usr/bin/env python3
"""Deterministic first pass for the expansion-scout agent.

Applies the expansion gate, then tests every expansion trigger today's data supports and
writes the ones that fire as candidates. Counting, thresholds, the gate and the ROI sum
happen here; the agent labels tickets beforehand and judges the candidates afterwards.

Gate: an account whose risk band is orange or red, or that has an open P1 ticket, or an open
high-severity adoption signal, gets no expansion candidate. It is listed in
signals/expansion/<today>.gated.json with the reason and what would otherwise have fired.

Usage: python3 scripts/expansion_triggers.py [--force]
Order: label the uncertain tickets first. A ticket without a final label (agent or script) is counted by its keyword guess, which can leave
an account under the ticket-count line; the script prints a WARNING with the count. Label, then rerun with --force.
Reads signals/expansion/<today>.ticket_labels.json if present (run cluster_tickets.py prelabel
and review the labels first); otherwise falls back to keyword labels and says so.
"""
import json, sys
from common import tickets_of, licence_words, label_evidence, ROOT, company, today, load_json, caps, usable, accounts, write_jsonl, final_signals, first_words, brief, guard_candidates, renewal_inside_no_motion, expansion_triggers as exp_triggers, vocab, usage_settings
from common import plural as count_noun
from profile_data import plain_field
import keyword_hits, brief_match, cluster_tickets, roi

NOT_BUILT = ["E-08", "E-09", "E-10", "E-11"]

def buyer(a, play, ex):
    for want in ex["buyer_titles"].get(play, []):
        for c in a.get("contacts") or []:
            if (c.get("status") or "Active") == "Active" and want.lower() in f"{c.get('title')} {c.get('role')}".lower():
                return {"name": f"{c.get('first_name')} {c.get('last_name')}", "title": c.get("title"), "email": c.get("email")}
    return "no matching contact on file"

def evaluate(a, m, status, cfg, now, cl, hits, week):
    ex, out, aid, day, V = cfg["expansion"], [], a["account_id"], now.isoformat(), vocab(cfg)
    owned = None if a.get("products_owned") is None else {p["product"] for p in a["products_owned"]}

    def add(tid, severity, summary, evidence, play, judgement=None, confidence=1.0, uncertainty="", key=None, **extra):
        uc = status.get(tid, {})
        if uc.get("status") == "degraded" and (uc.get("on_fallback") or uc.get("using_derived")):
            uncertainty = (uncertainty + f" Running on a fallback: {uc.get('fallback')}").strip(); confidence = min(confidence, 0.75)
        out.append({"signal_id": f"expansion-{tid}-{aid}-{day}" + (f"-{key}" if key else ""), "account_id": aid, "account_name": a["name"], "segment": a["segment"],
                    "agent": "expansion-scout", "trigger_id": tid, "severity": severity, "summary": summary, "evidence": evidence, "confidence": confidence,
                    "uncertainty": uncertainty, "needs_judgement": judgement or [], "data_freshness_ok": not m.get("telemetry_stale", False),
                    "recommended_play": play, "raise_with": buyer(a, play, ex) if play else None, "channel_model": a.get("channel_model"),
                    "partner_name": a.get("partner_name"), "suggested_owner": "csm", "status": "candidate", **extra})

    pct = m.get("activation_pct")
    if usable(status, "E-01") and pct is not None and not m.get("telemetry_stale") and pct > ex["over_licence_pct"]:
        add("E-01", "medium", f"{V.Live_word} {V.units} are at {pct}% of licensed: over {licence_words(cfg, 'units')[0]}.",
            [{"source": "telemetry", "record_id": aid, "date": m.get("telemetry_as_of"), "quote": f"{V.live_word} {int(m['activated'])} of {int(m['licensed'])} licensed ({pct}%)"}],
            "licence-true-up", ["known_reason_check"], uncertainty=f"{('An ' if licence_words(cfg, 'units')[2][0] in 'aeiou' else 'A ') + licence_words(cfg, 'units')[2]} is a commercial conversation: the AE owns it" +
            ("" if a.get("channel_model") == "direct" else f", and the channel is {a.get('channel_model')}: align with {a.get('partner_name') or 'the partner'} first") + ".")
    act = m.get("active_30d_pct")
    if usable(status, "E-01") and pct is None and m.get("active_30d_basis") and act is not None and m.get("licensed") and not m.get("telemetry_stale") and act > ex["over_licence_pct"]:
        # one active count and no live count: more in active use than licensed is over the licensed number on the active count (the same line)
        add("E-01", "medium", f"Active {V.units} are at {act}% of licensed: over {licence_words(cfg)[0]}. Measured on the active count, the only usage count the export has.",
            [{"source": "telemetry", "record_id": aid, "date": m.get("telemetry_as_of"), "quote": f"active {int(m['active_30d'])} of {int(m['licensed'])} licensed ({act}%)"}],
            "licence-true-up", ["known_reason_check"], key="active", uncertainty=f"Derived: {m['active_30d_basis']}. " + f"{('An ' if licence_words(cfg)[2][0] in 'aeiou' else 'A ') + licence_words(cfg)[2]} is a commercial conversation: the AE owns it" +
            ("" if a.get("channel_model") == "direct" else f", and the channel is {a.get('channel_model')}: align with {a.get('partner_name') or 'the partner'} first") + ".")
    uvc, us = m.get("usage_vs_commit_pct"), usage_settings(cfg)
    if usable(status, "E-01") and uvc is not None and not m.get("telemetry_stale") and us["over_pct"] is not None and uvc > us["over_pct"]:
        u = us["unit"]; n_ = lambda x: f"{int(x):,}" if float(x).is_integer() else f"{x:,}"
        add("E-01", "medium", f"{u[:1].upper() + u[1:]}: {uvc}% of the monthly {licence_words(cfg, 'volume')[0]} ({n_(m['usage_30d'])} against {n_(m['usage_commit'])}), over {licence_words(cfg, 'volume')[0]}; {m.get('usage_window')}.",
            [{"source": "telemetry", "record_id": aid, "date": m.get("usage_as_of"), "quote": f"{u} {n_(m['usage_30d'])} in the latest window; {licence_words(cfg, 'volume')[0]} {n_(m['usage_commit'])} ({uvc}%)"}],
            "licence-true-up", ["known_reason_check"], key="usage",
            uncertainty=(f"The {licence_words(cfg, 'volume')[0]} is " + (m.get("usage_commit_source") or "from the usage export") + ". ") + f"A plan or {licence_words(cfg, 'volume')[0]} change is a commercial conversation: the AE owns it" +
            ("" if a.get("channel_model") == "direct" else f", and the channel is {a.get('channel_model')}: align with {a.get('partner_name') or 'the partner'} first") + ".")
    for tid, rule in exp_triggers(cfg):
        c = cl.get(aid, {}).get(rule["category"])
        if not usable(status, tid) or not c or c["count"] < rule["min_tickets_90d"]: continue
        if owned is not None and rule["product"] in owned: continue          # never pitch what they own
        flags = (["one_incident_check"] if c["one_incident"] else []) + (["one_author_check"] if c["one_author"] else [])
        guessed = any(s not in ("agent", "script") for s in c["label_sources"])      # "script": settled by presettle.py, one category only
        ev = [{"source": "tickets", "record_id": t["id"], "date": t["created"], "quote": first_words(t["subject"], 40)} for t in c["tickets"][:8]]
        if rule["category"] in ("security_compliance", "safety_compliance"):       # the compliance keyword group belongs to this ticket category (the demo calls it safety_compliance)
            ev += [{"source": h["source"], "record_id": h["record_id"], "date": h["date"], "locator": f"line {h['line']}", "quote": h["quote"]}
                   for h in hits if h["group"] == "compliance" and h["source"] == "transcript" and h["speaker"] == "customer"][:2]
        notes = []
        if c["one_incident"]: notes.append(f"{c['most_in_one_week']} of the {c['count']} tickets fall inside one week: this may be one incident, not a pattern.")
        if c["one_author"]: notes.append("One person raised most of these tickets.")
        if guessed: notes.append("Ticket labels are keyword guesses the agent has not reviewed.")
        if owned is None: notes.append(f"Products owned are not in the export: confirm {rule['product']} is not already owned.")
        add(tid, "info" if c["one_incident"] else "medium",
            f"{c['count']} {tickets_of((cfg.get('ticket_category_names') or {}).get(rule['category'], rule['category'].replace('_', ' ')))} in {cluster_tickets.WINDOW} days and no {rule['product']} on the account.",
            ev, rule["play"], flags, 0.75 if (guessed or owned is None or len({e['source'] for e in ev}) == 1) else 1.0, " ".join(notes),
            cluster={k: c[k] for k in ("count", "span_days", "most_in_one_week", "one_incident", "one_author", "ticket_ids")},
            roi=roi.case(aid, rule["play"], cfg, cl), product=rule["product"])
    if usable(status, "E-05"):
        hs = [h for h in hits if h["group"] == "new_entity" and h["source"] == "transcript" and h["speaker"] == "customer"]
        if hs:
            add("E-05", "medium", f"Customer mentioned a new entity or growth ({', '.join(sorted({k for h in hs for k in h['keywords']}))}) in {hs[0]['record_id']}.",
                [{"source": h["source"], "record_id": h["record_id"], "date": h["date"], "locator": f"line {h['line']}", "speaker": h["speaker"], "quote": h["quote"], "hit_id": h["hit_id"]} for h in hs[:3]],
                "new-entity", ["new_entity_check"], 0.75, "One source. Read the lines around the hit: is it the customer's own growth?",
                raised_by=next(({"name": f"{c.get('first_name')} {c.get('last_name')}", "title": c.get("title"), "role": c.get("role")} for c in a.get("contacts") or []
                                if f"{c.get('first_name')} {c.get('last_name')}" == hs[0].get("speaker_name")), None))
    grow = {}
    for bm in brief_match.matches(a, cfg, week) if week else []:
        if bm["trigger_id"] == "E-06" and usable(status, "E-06"): grow.setdefault(bm["vendor"], []).append(bm)
    for vendor, bms in grow.items():
        touched = sorted({m for bm in bms for m in bm["card"].get("modules") or []} & owned) if owned is not None else []
        add("E-06", "low", f"This week's brief has {len(bms)} growth item(s) from {vendor} that touch " + (f"{', '.join(touched)}, which the account owns." if touched else "a product the account owns."),
            [{"source": "brief", "record_id": bm["card"]["id"], "date": bm.get("published") or day, "quote": first_words(bm["card"]["title"], 40)} for bm in bms[:3]], None, ["brief_relevance"],
            uncertainty="A brief item is news about the market, not something this customer said or did. Check the item touches what they use.",
            brief_card=bms[0]["card"]["id"], brief_cards=[bm["card"]["id"] for bm in bms], vendor=vendor)
    if usable(status, "E-07") and owned is not None:
        addons = sorted(owned & set(cfg["products"]["addons"])); offer = (a.get("gainsight") or {}).get("offer")
        if len(addons) >= 2 and offer not in cfg["products"]["bundles"]:
            add("E-07", "info", f"Owns {', '.join(addons)} separately from {cfg['products']['core']}; a bundle plan may fit.",
                [{"source": "salesforce", "record_id": aid, "date": day, "quote": f"products owned: {', '.join(sorted(owned))}; offer on record: {offer}"}], "plan-consolidation",
                uncertainty="Plan consolidation is a commercial conversation: the AE owns it.")
    if week:      # brief items that open the conversation a signal points to: preparation only, never evidence about the customer
        for c in out:
            if c["trigger_id"] == "E-06": continue
            ops = brief_match.openers(a, c.get("product"), cfg, week)
            if ops:
                c["brief_openers"] = ops
                c["uncertainty"] = (c["uncertainty"] + f" Brief opener: {len(ops)} item(s) this week on {', '.join(sorted({o['vendor'] for o in ops}))}, which the account lists. Use it to open the conversation; it is not evidence about this customer.").strip()
    return out

RENEWAL_GATE, RENEWAL_REASON = "renewal_inside_no_motion", "renewal inside 90 days, not yet in motion"

def gate_reasons(aid, m, risk, adoption, ex, acct=None, rk=None, risk_rows=None):
    g, why = ex["gate"], []
    band = (risk or {}).get(aid, {}).get("band")
    if band in g["bands"]: why.append(f"risk band {band}")
    if risk_rows:      # WI-11: an open budget (R-03) or exit (R-10) signal gates expansion for the account whatever its band
        import health_status
        op = health_status.open_risk_rows([x for x in risk_rows if x.get("account_id") == aid], (risk or {}).get(aid))
        blk = health_status.blocking_open(op, {"expansion": ex})
        if blk: why.append(f"open {', '.join(sorted({x['trigger_id'] for x in blk}))} (budget or exit signal): resolve it before any expansion")
    if g["open_p1"] and m.get("p1_open"): why.append(f"{m['p1_open']} open P1 ticket(s)")
    high = sorted({s["trigger_id"] for s in adoption if s["account_id"] == aid and s["severity"] == "high" and s.get("status") != "dismissed"})
    if g["open_high_adoption"] and high: why.append(f"open high-severity adoption signal(s) {', '.join(high)}")
    if g.get(RENEWAL_GATE) and acct is not None and rk is not None and renewal_inside_no_motion(acct, m, {"risk": rk}):
        why.append(f"{RENEWAL_REASON}: renewal {'today' if m['days_to_renewal'] == 0 else 'in ' + str(m['days_to_renewal']) + ' days'} with no renewal opportunity (play renewal-t120, inside 90 days)")
    return why

def main():
    cfg, now = company(), today(); prof = caps(); status = {u["id"]: u for u in prof["use_cases"]}; day = now.isoformat()
    accs = accounts(); cases = keyword_hits.cases_by_account(); pats = keyword_hits.patterns(cfg)
    cl = cluster_tickets.clusters(now, cfg)
    risk = (load_json(f"state/risk/{day}.json") or {}).get("accounts")
    adoption, adoption_src = final_signals("adoption", day, or_candidates=True)
    week = brief()
    import health_status
    risk_rows = health_status.risk_rows_window(day, cfg["risk"])      # today and earlier signals still inside their decay window
    signals, gated = [], []
    for aid, a in accs.items():
        m = load_json(f"data/metrics/{aid}.json", {})
        found = evaluate(a, m, status, cfg, now, cl, keyword_hits.hits_for(a, cfg, cases, pats), week)
        why = gate_reasons(aid, m, risk, adoption, cfg["expansion"], a, cfg["risk"], risk_rows)
        if why:
            if found or any(w.startswith(RENEWAL_REASON) for w in why): gated.append({"account_id": aid, "account_name": a["name"], "segment": a["segment"], "reasons": why,
                                    "would_have_fired": sorted({s["trigger_id"] for s in found}), "instead": "resolve risk first",
                                    "renewal_parked": any(w.startswith(RENEWAL_REASON) for w in why)})
            continue
        if risk is None:
            for s in found: s["uncertainty"] = (s["uncertainty"] + " Risk band not computed today: the gate checked open P1s and adoption signals only.").strip(); s["confidence"] = min(s["confidence"], 0.75)
        signals += found
    unl = cluster_tickets.unlabelled(now)
    if unl: print(f"WARNING: {count_noun(unl, 'ticket')} not yet labelled: candidates may be incomplete; label them, then rerun with --force")
    guard_candidates(f"signals/expansion/{day}.candidates.jsonl", "--force" in sys.argv)
    write_jsonl(f"signals/expansion/{day}.candidates.jsonl", label_evidence(signals))
    (ROOT / f"signals/expansion/{day}.gated.json").write_text(json.dumps(gated, indent=1) + "\n", encoding="utf-8")
    by = {}
    for s in signals: by[s["trigger_id"]] = by.get(s["trigger_id"], 0) + 1
    print(f"{len(signals)} candidates -> signals/expansion/{day}.candidates.jsonl: {dict(sorted(by.items()))}")
    for g in gated: print(f"gated: {g['account_name']} ({'; '.join(g['reasons'])}); would have fired {', '.join(g['would_have_fired'])}")
    na = [f"{u['id']} ({u.get('why') or ', '.join(plain_field(x) for x in u['missing_required'])})" for u in prof["use_cases"] if u["agent"] == "expansion-scout" and u["status"] == "inactive" and not u.get("not_built")]
    na += [f"E-04 (what the plan covers is not in any export, so {vocab().unit} types beyond the plan cannot be tested)"] if usable(status, "E-04") else []
    na += [f"{t} (trigger not built yet)" for t in NOT_BUILT]
    if week is None: na.append("E-06 (no weekly brief in the inbox)")
    if risk is None: na.append("gate on risk band (state/risk/<today>.json missing: run the risk-sentinel first)")
    print(f"not assessed: {'; '.join(na) or 'none'}")
    if adoption_src != "final": print(f"note: adoption signals read from {adoption_src}")

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    main()

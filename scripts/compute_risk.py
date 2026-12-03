#!/usr/bin/env python3
"""The deterministic layer under the risk-sentinel agent.

  python3 scripts/compute_risk.py candidates
      Tests every risk trigger today's data supports and writes
      signals/risk/<today>.candidates.jsonl. Keyword-based candidates (R-01 to R-03,
      R-10, R-11) carry needs_judgement ["context_class"]: the agent reads the lines
      around the hit and classifies them. Structured triggers are tested here in full.

  python3 scripts/compute_risk.py score [--account <id>]
      Reads the agent's reviewed file signals/risk/<today>.jsonl, scores each account
      (points x context factor x linear decay; linked signals and repeats of one
      trigger score once; capped at 100), applies the bands with two-run confirmation,
      appends one R-BAND signal per account whose band changed, and writes
      state/risk/<today>.json and state/risk/history.json.

The agent never computes a score, a band or a day count. It reads them from here.
"""
import json, re, sys
import status_words as sw
from common import label_evidence, ROOT, company, today, load_json, caps, usable, accounts, metrics, read_jsonl, write_jsonl, final_signals, parse_date, first_words, flag, brief, guard_candidates, vocab
from common import plural as count_noun

V = vocab()
import keyword_hits, brief_match, plain, profile_data, injection

KEYWORD_TRIGGERS = {"R-01", "R-02", "R-03", "R-10", "R-11"}
CUSTOMER_TRIGGERS = {"R-01", "R-02", "R-03", "R-10"}      # what a customer said: the only company a brief item scores in
NOT_BUILT = ["R-14", "R-15", "R-16", "R-17", "R-18"]
LEFT = re.compile(r"bounce|no longer|left the company|has left|departed|new employer", re.I)

NOTE_QUOTE_WORDS = 40

# WI-11: an explicit exit request is never left below a band by a score. The wording that makes an R-10 explicit (a notice period, a data export, a contract copy)
# is config/company.json risk.exit_floor.terms; these are the defaults for a company file written before the floor existed.
EXIT_FLOOR_DEFAULT = {"band": "orange",
    # exit-shaped on their own: a notice period, a termination, saying they will not renew, moving or exporting everything
    "terms": ["notice period", "termination", "terminate", "if we leave", "if we were to leave", "data portability", "not renew", "won't renew", "wont renew", "will not renew",
              "export everything", "export all of our", "export all our", "move off", "migrate away", "migrate off", "move away from", "so we can move", "cancel the contract",
              "cancel our contract", "cancel our subscription"],
    # a contract copy or a data export is exit-shaped only beside a word of leaving ("a copy of the contract for renewal paperwork" is paperwork)
    "with_context": ["contract copy", "copy of our contract", "copy of the contract", "current contract", "export our", "data export", "export of our", "full export", "copy of our data"],
    "context": ["leave", "leaving", "move", "moving", "switch", "migrate", "terminat", "notice", "replace", "elsewhere", "another vendor", "other vendor", "alternative", "walk away"]}

def slug_id(text):
    """A signal id with no spaces or other odd characters (a record id can come from a file name such as '2026-11-18 Harbourvale Bank')."""
    return re.sub(r"-{2,}", "-", re.sub(r"[^A-Za-z0-9._:-]+", "-", str(text))).strip("-")

def note_quote(text):
    """A note over the quote limit: its first sentences that fit, else its first words. The record id in the row points to the rest."""
    out = ""
    for sent in re.findall(r"[^.!?]+[.!?]*\s*", text):
        if len((out + sent).split()) > NOTE_QUOTE_WORDS: break
        out += sent
    return out.strip() or first_words(text, NOTE_QUOTE_WORDS)

def touch_ev(a, m, touch):
    """The evidence row for a last-touch figure: the CS platform's own date, or, when it has none, the derived date and where it came from.
    The row is dated the run day: it records what was observed today (N days of silence), and the score's decay counts from the observation.
    Dated with the last touch itself, a silence longer than the decay window (30 days) always scored 0, and the limit is 45 days."""
    day = today().isoformat()
    if m.get("last_touch_source"):
        d = re.search(r"\((\d{4}-\d{2}-\d{2})\)", m["last_touch_source"])
        return {"source": "account", "record_id": a["account_id"], "date": day, "quote": f"last touch {touch} days ago, on {d.group(1) if d else 'a date not available'} ({m['last_touch_source']})"}
    lt = (a.get("gainsight") or {}).get("last_touch") or "a date not available"
    return {"source": "account", "record_id": (a.get("gainsight") or {}).get("gsid") or a["account_id"], "date": day, "quote": f"last touch {touch} days ago, on {lt}"}

def severity_for(points, rk):
    return next(s["severity"] for s in rk["severity_by_points"] if points >= s["min"])

def candidates_for(a, m, status, cfg, now, hits, adoption, adoption_src, week, cases=None):
    rk, out, aid, notes = cfg["risk"], [], a["account_id"], []
    day = now.isoformat()

    def add(tid, summary, evidence, rec, judgement=None, confidence=1.0, uncertainty="", severity=None, **extra):
        t = rk["triggers"].get(tid, {})
        uc = status.get(tid, {})
        if uc.get("status") == "degraded" and (uc.get("on_fallback") or uc.get("using_derived")):
            uncertainty = (uncertainty + " " + f"Running on a fallback: {uc.get('fallback')}").strip(); confidence = min(confidence, 0.75)
        out.append({"signal_id": slug_id(f"risk-{tid}-{aid}-{rec}-{day}"), "dedupe_key": f"{aid}:{tid}:{rec}", "account_id": aid, "account_name": a["name"],
                    "segment": a["segment"], "agent": "risk-sentinel", "trigger_id": tid, "severity": severity or severity_for(t.get("points", 0), rk),
                    "summary": summary, "evidence": evidence, "confidence": confidence, "uncertainty": uncertainty, "needs_judgement": judgement or [],
                    "data_freshness_ok": True, "recommended_play": t.get("play"), "suggested_owner": "csm", "status": "candidate", **extra})

    # --- keyword hits: one candidate per trigger per record, the hit lines as evidence
    grouped = {}
    for h in hits:
        if h["group"] in ("new_entity", "compliance"): continue          # expansion-scout's words
        if h["group"] == "corporate_change" and h["source"] == "timeline": continue
        grouped.setdefault((h["trigger_hint"], h["record_id"], h["group"]), []).append(h)
    comp_records = {rec for (tid, rec, g) in grouped if g == "competitor"}
    for (tid, rec, group), hs in sorted(grouped.items()):
        ev = [{"source": h["source"], "record_id": h["record_id"], "date": h["date"], "locator": f"line {h['line']}", "speaker": h["speaker"],
               "quote": h["quote"], "hit_id": h["hit_id"]} for h in hs[:3]]
        speakers = sorted({h["speaker"] for h in hs}); words = sorted({k for h in hs for k in h["keywords"]})
        if group == "injection":
            out.append({"signal_id": slug_id(f"risk-X-INJECTION-{aid}-{rec}-{day}"), "dedupe_key": f"{aid}:X-INJECTION:{rec}", "account_id": aid, "account_name": a["name"], "segment": a["segment"],
                        "agent": "risk-sentinel", "trigger_id": "X-INJECTION", "severity": "info",
                        "summary": f"Possible injected instruction in {hs[0]['source']} {rec}. Not followed.",
                        "evidence": [{**e, "quote": first_words(e["quote"], 20)} for e in ev[:1]], "confidence": 1.0, "uncertainty": "",
                        "needs_judgement": ["injection_check"], "data_freshness_ok": True, "recommended_play": None, "suggested_owner": "csm", "status": "candidate"})
            continue
        if tid not in rk["triggers"] or not usable(status, tid): continue
        if group == "champion_change":
            src = hs[0]["source"]; lab = keyword_hits.NOTE_SOURCES.get(src) or {"tickets": "reported in a support ticket", "timeline": "reported in a timeline entry", "transcript": "said in a call"}.get(src, src)
            ev = [{**e, "label": lab} for e in ev]
            add("R-04", f"Champion or sponsor change ({', '.join(words)}) in {src} {rec}: \"{first_words(hs[0]['quote'], 14)}\" ({lab}). Taken as high when the text says they left; downgrade only with a stated doubt.",
                ev, f"{rec}-text", ["context_class"], 0.75, f"One source: {src}. The contact list may still show the person as active; the text is the only evidence.", speakers=speakers, keywords=words, source_label=lab)
            continue
        if group == "platform_capability":
            if rec in comp_records: continue      # the competitor candidate for the same record carries the context
            add("R-01", f"Customer asked about a platform capability ({', '.join(words)}) in {hs[0]['source']} {rec}. A question about the platform's own features is education, not churn.",
                ev, f"{rec}-platform", ["context_class"], 0.75, "Script hint only; the agent decides the class.", severity="info",
                context_class_hint="platform_capability_question", speakers=speakers, keywords=words, recommended_play_if_dismissed="education-pack")
            continue
        hint = "mentioned_by_us" if speakers == ["us"] else ("name_clash" if group == "competitor" and all(h.get("name_clash") for h in hs) else None)
        two_sources = len({h["source"] for h in hs}) > 1
        if hs[0]["source"] in keyword_hits.NOTE_SOURCES:
            # The CSM (or, for a CRM note, a colleague) is reporting what they heard or saw. It is evidence, labelled as their report: never a customer quote, never settled by rule.
            # Weaker evidence is carried by the 0.75 confidence cap and the label, not by severity: the trigger keeps its normal severity,
            # and the analyst may still downgrade the row when the note is ambiguous.
            lab = keyword_hits.NOTE_SOURCES[hs[0]["source"]]; ev = [{**e, "label": lab} for e in ev]
            who = "the CSM's note" if hs[0]["source"] == "csm_note" else "the CRM note"
            add(tid, f"{rk['triggers'][tid]['name']}: {who} {rec} says \"{first_words(hs[0]['quote'], 14)}\" ({lab}). Context not yet classified.",
                ev, rec, ["context_class"], 0.75, f"One source: {who}, written by our side. A keyword alone is never a risk; the context class decides.",
                speakers=speakers, keywords=words, source_label=lab)
            continue
        add(tid, f"Keyword hit for {rk['triggers'][tid]['name'].lower()} ({', '.join(words)}) in {hs[0]['source']} {rec}, said by {' and '.join(speakers)}. Context not yet classified.",
            ev, rec, ["context_class"], 1.0 if two_sources else 0.75, "One source. A keyword alone is never a risk; the context class decides." + (" The speaker tag is not one of our own staff markers, so the speaker is taken to be the customer side (a guess, not marked in the record)." if any(h.get("speaker_guessed") for h in hs) else ""),
            context_class_hint=hint, speakers=speakers, keywords=words)
    # --- X-NOTE: a CSM note the keyword scan raised nothing for. Keywords are a cheap first filter; a short note that matches none must still be read.
    # One unscored, standard-tier row per note; the analyst re-files it under the trigger it shows (from_candidate) or dismisses it. Never settled by rule.
    if any(usable(status, t) for t in ("R-01", "R-02", "R-03", "R-10")):
        seen = {e.get("record_id") for c in out for e in c["evidence"] if e.get("source") == "csm_note"}
        for source, rec, date, lines, _ in keyword_hits.documents(a, cases or {}):
            if source != "csm_note" or rec in seen: continue
            seen.add(rec)
            text = " ".join(x for x in lines if x != "Weekly CSV note").strip()
            if not text: continue
            quote = text if len(text.split()) <= NOTE_QUOTE_WORDS else note_quote(text)
            comps = [c.get("name") if isinstance(c, dict) else c for c in a.get("competitors_present") or []]
            ctx = {"competitors": comps, "renewal_date": (a.get("renewal") or {}).get("date")}
            lab = keyword_hits.CSM_NOTE_LABEL
            out.append({"signal_id": slug_id(f"risk-X-NOTE-{aid}-{rec}-{day}"), "dedupe_key": f"{aid}:X-NOTE:{rec}", "account_id": aid, "account_name": a["name"], "segment": a["segment"],
                        "agent": "risk-sentinel", "trigger_id": "X-NOTE", "severity": "info",
                        "summary": f"The CSM's note {rec} matched no keyword. Read it with the account's context (competitors field: {', '.join(comps) or 'none listed'}; renewal date: {ctx['renewal_date'] or 'not available'}).",
                        "evidence": [{"source": "csm_note", "record_id": rec, "date": date or day, "locator": "whole note", "speaker": "csm_note", "quote": quote, "label": lab}],
                        "confidence": 0.75, "uncertainty": "Not a keyword hit: nothing in the note matched a word list, so the script has no hint. A reader decides whether it shows a risk.",
                        "needs_judgement": ["note_review"], "data_freshness_ok": True, "recommended_play": None, "suggested_owner": "csm", "status": "candidate",
                        "scores": False, "source_label": lab, "account_context": ctx})
    if not a.get("calls") and (usable(status, "R-01") or usable(status, "R-02") or usable(status, "R-03")):
        notes.append("NO_TRANSCRIPT")

    # --- R-04 champion or sponsor left: from the contact's status, and from text (ticket, timeline, transcript, CSM or CRM note) that says so
    if usable(status, "R-04"):
        for c in a.get("contacts") or []:
            if sw.role_is_champion(c) and not sw.contact_active(c):
                ev = [{"source": "salesforce", "record_id": c.get("email"), "date": c.get("last_activity") or day, "quote": f"{c.get('role')} contact status: {c.get('status')}; last activity {c.get('last_activity')}"}]
                for t in a.get("timeline") or []:
                    if LEFT.search(f"{t.get('subject')} {t.get('notes')}"):
                        ev.append({"source": "gainsight_timeline", "record_id": f"timeline-{t.get('date')}", "date": t.get("date"), "quote": first_words(t.get("subject"), 40)}); break
                add("R-04", f"The {str(c.get('role') or 'champion').lower()} contact is marked {c.get('status')}.", ev, (c.get("email") or "contact").split("@")[0], confidence=1.0 if len(ev) > 1 else 0.75,
                    uncertainty="" if len(ev) > 1 else "Contact status only; no second source.")
    # --- R-05 gone quiet
    if usable(status, "R-05"):
        touch, act = m.get("days_since_last_touch"), m.get("active_30d_pct")
        season = ["seasonality_note_present"] if m.get("seasonality_note") else []
        newer = sorted((c.get("last_activity") or "" for c in a.get("contacts") or []), reverse=True)
        lt = (a.get("gainsight") or {}).get("last_touch") or ""
        clash = f"Sources disagree: the last touch in {plain.tool_word('cs')} is {lt} but a contact shows activity on {newer[0]}. Both are shown and the more recent date is used for the days of silence. Check which is right." if newer and newer[0] > lt and lt else ""
        if a["segment"] == "white_glove" and touch is not None and touch >= rk["no_contact_days_white_glove"]:
            add("R-05", f"No contact logged for {plain.days(touch)} (white-glove limit {rk['no_contact_days_white_glove']}).",
                [touch_ev(a, m, touch)], "quiet", season + (["source_conflict"] if clash else []), uncertainty=clash or ("Derived from " + m["last_touch_source"].replace("derived: ", "") + f": {plain.tool_word('cs')} has no last touch for this account." if m.get("last_touch_source") else ""))
        elif a["segment"] == "scale" and act is not None and m.get("activated") and act < rk["scale_silent_active_pct"]:
            add("R-05", f"Usage has gone quiet: {act}% of {V.live_word} {V.units} active in 30 days" + (f", and no contact logged for {touch} days." if touch is not None else "."),
                [{"source": "telemetry", "record_id": aid, "date": m.get("telemetry_as_of"), "quote": f"active in 30 days {int(m['active_30d'])} of {int(m['activated'])} {V.live_word} ({act}%)"}] +
                ([{"source": "gainsight", "record_id": (a.get("gainsight") or {}).get("gsid"), "date": lt, "quote": f"last touch {touch} days ago"}] if touch is not None and lt and not m.get("last_touch_source") else
                 [touch_ev(a, m, touch)] if touch is not None else []),      # no last-touch column: the derived touch carries its own date
                "quiet", season + (["source_conflict"] if clash else []), uncertainty=clash)
    # --- R-06 open high-severity adoption signals: flat, however many
    if usable(status, "R-06"):
        high = [s for s in adoption if s["account_id"] == aid and s["severity"] == "high" and s.get("status") != "dismissed"]
        if high:
            ids = sorted({str(s.get("trigger_id") or "") for s in high} - {""})
            add("R-06", f"{plain.plural(len(high), 'open high-severity adoption signal')}" + (f": {', '.join(ids)}" if ids else "") + ". Scored once, flat.",
                [{"source": "signals/adoption", "record_id": s["signal_id"], "date": day, "quote": first_words(s["summary"], 40)} for s in high[:3]], "adoption",
                uncertainty="" if adoption_src == "final" else f"Adoption signals read from {adoption_src}.", confidence=1.0 if adoption_src == "final" else 0.75,
                related=[s["signal_id"] for s in high])
    # --- R-07 support pain
    if usable(status, "R-07") and "p1_90d" in m:
        why = []
        known = sw.open_state_known(a.get("tickets")) and not a.get("tickets_open_state")      # no status or closed column in the ticket export: "open" cannot be said
        note = sw.open_state_note(a) or "open or closed: not available, the ticket export has no status or closed column"
        if m["p1_90d"] >= rk["p1_count_90d"]: why.append(f"{m['p1_90d']} P1 tickets in 90 days")
        if known and rk.get("open_p1_counts") and m.get("p1_open"): why.append(f"{m['p1_open']} P1 ticket(s) still open")
        if known and (m.get("oldest_open_ticket_days") or 0) > rk["ticket_open_days"]: why.append(f"a ticket open for {m['oldest_open_ticket_days']} days")
        if why:
            tix = [t for t in a.get("tickets") or [] if sw.is_p1(t.get("priority")) or (known and sw.ticket_is_open(t))]
            def tq(t):
                t = {**t, "subject": t.get("subject") or f"ticket {t.get('id')}, no subject in the export"}   # body-only exports: say so, never print "None"
                st = t.get("status") or ("open or closed: not available" if not known else "status not available")
                if known: return first_words(f"{t.get('priority')} {t.get('status')}: {t.get('subject')}", 40)
                return first_words(f"{t.get('priority') or 'priority not available'} ({st}): {t.get('subject')}", 40)
            add("R-07", f"Support pain: {'; '.join(why)}." + ("" if known else f" {note[0].upper() + note[1:]}."),
                [{"source": "tickets", "record_id": t.get("id"), "date": t.get("created"), "quote": tq(t)} for t in tix[:4]]
                or [{"source": "tickets", "record_id": aid, "date": day, "quote": "; ".join(why)}], "support",
                uncertainty="" if known else f"{note[0].upper() + note[1:]}.")
    # --- R-08 NPS detractor
    if usable(status, "R-08") and m.get("nps") is not None and m["nps"] <= rk["nps_detractor_max"]:
        add("R-08", f"Latest NPS response is {m['nps']} (detractor range).", [{"source": "gainsight", "record_id": (a.get("gainsight") or {}).get("gsid"), "date": day, "quote": f"NPS {m['nps']}"}], "nps",
            uncertainty="NPS only, and the export gives no response date: the evidence date is the day the export was read. Call sentiment is for the agent to read on white-glove accounts.", confidence=0.75)
    # --- R-09 final renewal close and no renewal motion
    dtr = m.get("days_to_renewal")
    if usable(status, "R-09") and dtr is not None and 0 <= dtr <= max(rk["renewal_window_days"], *rk["renewal_gates_days"]) \
            and (a.get("opportunities") is None or status["R-09"].get("on_fallback")) and m.get("is_final_term_year") is not False:
        # No renewal record in the file: the existing renewal gates raise the candidate in a degraded form. It never claims a missing motion, so it stays unscored
        # (a score would count a missing motion nobody has shown); its severity is what the normal R-09 rule gives: inside the
        # renewal window it is the trigger's points severity, in the wider gates beyond the window the normal rule raises nothing, so low.
        gate = min(g for g in rk["renewal_gates_days"] if dtr <= g)
        add("R-09", f"Renewal on {a['renewal']['date']} is {plain.days(dtr)} away (inside the T-{gate} gate). No renewal record in this file: confirm the renewal conversation has started.",
            [{"source": "account", "record_id": aid, "date": day, "quote": f"renewal date {a['renewal']['date']} ({a['renewal']['source']}); no opportunities in this file"}], "renewal",
            confidence=0.75, uncertainty="No renewal record in this file: confirm the renewal conversation has started. A missing renewal motion cannot be claimed from a file that has no opportunities.",
            severity=severity_for(rk["triggers"]["R-09"]["points"], rk) if dtr <= rk["renewal_window_days"] else "low", scores=False, renewal_gate_days=gate)
    elif usable(status, "R-09") and dtr is not None and 0 <= dtr <= rk["renewal_window_days"]:
        if m.get("is_final_term_year") is False:
            notes.append(f"{a['name']}: the date {a['renewal']['date']} ({dtr} days away) is an anniversary" + (f" in year {int(m['contract_year'])}" if m.get('contract_year') is not None else "") + f" of a {int(m['term_months'])}-month term, not a renewal" + (f" (the term ends {m['term_end']})" if m.get('term_end') else "") + ". No R-09; an annual value review (play qbr) is due instead. Confirm with the AE")
        else:
            has_opp = any("renew" in (o.get("type") or "").lower() for o in a["opportunities"])
            talked = any("renewal" in f"{t.get('subject')}".lower() for t in a.get("timeline") or [])
            if not has_opp and not talked:
                unsure = m.get("is_final_term_year") is None
                add("R-09", f"Renewal on {a['renewal']['date']} is {plain.days(dtr)} away and no renewal opportunity or renewal conversation is on record.",
                    [{"source": "salesforce", "record_id": aid, "date": day, "quote": f"renewal date {a['renewal']['date']}; 0 renewal opportunities; 0 timeline entries about renewal"}], "renewal",
                    confidence=0.75 if unsure else 1.0, uncertainty="Multi-year term and the date on record is neither the end of the term nor an anniversary: confirm with the AE whether it is the renewal." if unsure else "")
    # A renewal date that has already passed: either the renewal closed and the record was not updated, or it lapsed. Either way the
    # CSM must check; the figures that depend on the date (gates, urgency) are wrong until it is fixed. Unscored. (Edge case D18.)
    if usable(status, "R-09") and dtr is not None and dtr < 0:
        add("R-09", f"The renewal date on record, {a['renewal']['date']}, passed {plain.days(-dtr)} ago. Confirm whether the renewal closed and update the date in the CRM; until then renewal timing for this account is not reliable.",
            [{"source": "account", "record_id": aid, "date": day, "quote": f"renewal date {a['renewal']['date']} ({a['renewal']['source']})"}], "renewal-date-passed",
            confidence=0.75, uncertainty="The date may simply not have been rolled forward after a renewal.", severity="medium", scores=False)
    # --- R-12 and R-13 from the weekly brief: one signal per vendor, however many of its items match
    grouped_b = {}
    for bm in brief_match.matches(a, cfg, week) if week else []:
        if bm["trigger_id"] in ("R-12", "R-13") and usable(status, bm["trigger_id"]): grouped_b.setdefault((bm["trigger_id"], bm["vendor"]), []).append(bm)
    for (tid, vendor), bms in grouped_b.items():
        first = bms[0]["card"]; tests = sorted({t for bm in bms for t in bm["card"].get("tests") or []}); exposed = bms[0]["exposed_products"]
        ev = [{"source": "brief", "record_id": bm["card"]["id"], "date": bm.get("published") or day, "quote": first_words(bm["card"]["title"], 40)} for bm in bms[:3]]
        common = dict(brief_card=first["id"], brief_cards=[bm["card"]["id"] for bm in bms], vendor=vendor, exposed_products=exposed)
        if tid == "R-12" and not exposed:
            # The account lists the vendor but owns nothing it competes with: market context for the CSM, not a risk. Never scored.
            add(tid, f"Market context only: this week's brief has {len(bms)} item(s) on {vendor}, which the account lists, but the account owns no product {vendor} competes with.",
                ev, first["id"], severity="info", scores=False, uncertainty="Not scored: a brief item is news about the market, not something this customer said or did.", **common)
        else:
            add(tid, f"This week's brief has {len(bms)} item(s) on {vendor} (test: {', '.join(tests)}); the account lists {vendor}" +
                (f", which competes with {', '.join(exposed)}, a product it owns." if exposed else "."), ev, first["id"], ["brief_relevance"],
                uncertainty="A brief item is news about the market, not something this customer said. Read the item titles: is this about a capability that competes with what they own, or general vendor news?", **common)
    # A brief item on a vendor this account lists whose text reads like an instruction to an assistant: reported once per item, never followed
    # (CLAUDE.md Never 7). The brief's text is not copied; the evidence quotes only the phrase that matched.
    if week:
        for c in brief_match.about(a, cfg, week):
            if not c.get("injection_flags"): continue
            out.append({"signal_id": slug_id(f"risk-X-INJECTION-{aid}-{c['id']}-{day}"), "dedupe_key": f"{aid}:X-INJECTION:{c['id']}", "account_id": aid, "account_name": a["name"],
                        "segment": a["segment"], "agent": "risk-sentinel", "trigger_id": "X-INJECTION", "severity": "info",
                        "summary": f"Possible injected instruction in brief item {c['id']} ({c.get('vendor')}). Not followed; its text is not shown.",
                        "evidence": [{"source": "brief", "record_id": c["id"], "date": week.get("published") or day, "quote": first_words("; ".join(c["injection_flags"]), 20)}],
                        "confidence": 1.0, "uncertainty": "", "needs_judgement": ["injection_check"], "data_freshness_ok": True, "recommended_play": None,
                        "suggested_owner": "csm", "status": "candidate"})
    # Every card the match marks relevant to this account reaches the analyst: scored above when its test fits, otherwise as market context only.
    if week and usable(status, "R-12"):
        raised = {bm["card"]["id"] for bm in brief_match.matches(a, cfg, week)}
        owned = {p["product"] for p in a.get("products_owned") or []}; ctx = {}
        for r in brief_match.relevance(week, {aid: a}, cfg):
            if r["kind"] == "card" and r["relevant"] and r["id"] not in raised:
                ctx.setdefault(brief_match.canonical(r["vendor"], cfg), []).append(r)
        for vendor, rs in sorted(ctx.items()):
            comp = brief_match.competitor(vendor, cfg) or {}; exposed = sorted(owned & set(comp.get("competes_with", []))); first = rs[0]
            why = rs[0]["accounts"][0]["detail"]
            add("R-12", f"Market context only: this week's brief has {len(rs)} item(s) on {vendor} that relate to this account ({why}), with no test that fits a risk or a growth signal.",
                [{"source": "brief", "record_id": r["id"], "date": week.get("published") or day, "quote": first_words(r["title"], 40)} for r in rs[:3]], first["id"],
                severity="info", scores=False, uncertainty="Not scored: a brief item is news about the market, not something this customer said or did.",
                brief_card=first["id"], brief_cards=[r["id"] for r in rs], vendor=vendor, exposed_products=exposed)
    # A brief item on a vendor the customer named supports that signal as preparation, whatever the item's tests. It adds no points.
    if week:
        about = brief_match.about(a, cfg, week)
        for c in out:
            if c["trigger_id"] not in ("R-01", "R-02") or not c.get("keywords"): continue
            named = {brief_match.canonical(k, cfg) for k in c["keywords"]}
            sup = [brief_match.slim(b) for b in about if b["vendor_canonical"] in named]
            if sup:
                c["brief_support"] = sup
                c["uncertainty"] = (c["uncertainty"] + f" This week's brief has {len(sup)} item(s) on a vendor named here ({', '.join(sorted({b['vendor'] for b in sup}))}): preparation for the CSM, no points.").strip()
    return out, notes

def run_candidates():
    cfg, now = company(), today(); prof = caps(); status = {u["id"]: u for u in prof["use_cases"]}
    accs = accounts(); cases = keyword_hits.cases_by_account(); pats = keyword_hits.patterns(cfg)
    adoption, adoption_src = final_signals("adoption", now.isoformat(), or_candidates=True)
    week = brief()
    signals, notes = [], []
    for aid, a in accs.items():
        s, n = candidates_for(a, load_json(f"data/metrics/{aid}.json", {}), status, cfg, now, keyword_hits.hits_for(a, cfg, cases, pats), adoption, adoption_src, week, cases)
        signals += s; notes += n
    out = f"signals/risk/{now.isoformat()}.candidates.jsonl"; guard_candidates(out, "--force" in sys.argv, protect=True); write_jsonl(out, label_evidence(signals, prof))      # evidence names the CSM's own tool where the stack names one
    by = {}
    for s in signals: by[s["trigger_id"]] = by.get(s["trigger_id"], 0) + 1
    print(f"{len(signals)} candidates -> {out}: {dict(sorted(by.items()))}")
    na = [f"{u['id']} ({u.get('why') or ', '.join(profile_data.plain_field(x) for x in u['missing_required'])})" for u in prof["use_cases"] if u["agent"] == "risk-sentinel" and u["status"] == "inactive" and not u.get("not_built")]
    na += [f"{t} (trigger not built yet)" for t in NOT_BUILT]
    if week is None: na.append("R-12, R-13 (no weekly brief in the inbox)")
    print(f"not assessed: {'; '.join(na) or 'none'}")
    quiet = notes.count("NO_TRANSCRIPT")
    n_cases = sum(len(v) for k, v in cases.items() if k in accs); n_lost = sum(len(v) for k, v in cases.items() if k not in accs)
    with_t = sum(1 for k, v in cases.items() if k in accs and v)
    if keyword_hits.inbox_rows("case") is None: print("tickets: not read (no ticket export in the inbox): ticket text was not scanned")
    else: print(f"tickets read for the keyword scan: {count_noun(n_cases, 'ticket row')} on {with_t} of {len(accs)} accounts" + (f"; {count_noun(n_lost, 'row')} matched no account and were NOT scanned (check the account id or name column)" if n_lost else ""))
    if quiet: print(f"note: {quiet} of {len(accs)} accounts have no transcript on file; for them R-01 to R-03 rest on " + ("ticket and timeline text only" if n_cases else "timeline and note text only (no ticket text was read)"))
    for n in notes:
        if n != "NO_TRANSCRIPT": print(f"note: {n}")
    return signals

# ---------------------------------------------------------------- scoring
def factor_of(s, rk):
    """How much of a trigger's points one reviewed signal carries."""
    # "scores": false is the script's mark on a row it raised as context only. A row re-filed from an X-NOTE candidate is a new row for the trigger
    # the note shows: it scores as that trigger, whatever flag it copied from the note row (validate.py rejects the copy; this is the second guard).
    if s.get("status") not in ("confirmed", "downgraded") or (s.get("scores") is False and not (s.get("from_candidate") and s.get("trigger_id") != "X-NOTE")): return 0.0
    tid = s["trigger_id"]
    if tid in KEYWORD_TRIGGERS:
        if s.get("speakers") == ["us"]: return 0.0                       # said only by us: never a customer signal
        cls = s.get("context_class")
        if cls == "name_clash" and cls not in rk["context_class_factor"]: return 0.0      # a config written before this class existed: still nothing
        if cls in rk["context_class_factor"]:
            return 1.0 if cls == "coexisting" and tid in rk["coexisting_scores_for"] else rk["context_class_factor"][cls]
        return 0.5                                                          # unclassified keyword hit: counted as unclear
    return 1.0 if s["status"] == "confirmed" else 0.5

def score_account(sigs, rk, now, dtr=None):
    """sigs: reviewed risk signals for one account, today's and earlier ones still decaying."""
    best = {}                                            # trigger -> (points, signal)
    ru = rk.get("renewal_urgency") or {}; urgent = bool(ru) and dtr is not None and 0 <= dtr <= ru["within_days"]
    for s in sigs:
        t = rk["triggers"].get(s["trigger_id"])
        if not t: continue
        pts = t["points"] * factor_of(s, rk)
        if t["decay_days"]:
            dates = [d for d in (parse_date(e.get("date")) for e in s["evidence"]) if d]
            age = (now - max(dates)).days if dates else 0
            pts *= max(0.0, 1 - max(age, 0) / t["decay_days"])
        if urgent and s["trigger_id"] in ru["triggers"]: pts *= ru["factor"]      # the same words weigh more when the renewal is close
        if pts > 0 and pts > best.get(s["trigger_id"], (0, None))[0]: best[s["trigger_id"]] = (round(pts, 1), s)
    held = None
    if rk.get("brief_needs_customer_evidence") and "R-12" in best and not (set(best) & CUSTOMER_TRIGGERS):
        # A brief item is market news. It adds points only beside something this customer said or did about their tools or their contract.
        held = best.pop("R-12")
    parent = {t: t for t in best}                        # link triggers whose signals name each other in "related"
    def find(x):
        while parent[x] != x: x = parent[x]
        return x
    by_id = {s["signal_id"]: t for t, (_, s) in best.items()}
    for t, (_, s) in best.items():
        for r in s.get("related") or []:
            if r in by_id: parent[find(t)] = find(by_id[r])
    clusters = {}
    for t in best: clusters.setdefault(find(t), []).append(t)
    def pts_of(ts):
        top = max(best[t][0] for t in ts)
        # a brief item linked to what the customer said corroborates it: half the brief item's points on top of the group
        if "R-12" in ts and set(ts) & CUSTOMER_TRIGGERS: top += round(best["R-12"][0] * rk.get("brief_corroboration_factor", 0), 1)
        return round(top, 1)
    parts = [{"triggers": sorted(ts), "points": pts_of(ts), "signals": [best[t][1]["signal_id"] for t in sorted(ts)],
              "scored_once": len(ts) > 1, **({"brief_corroborates": True} if "R-12" in ts and set(ts) & CUSTOMER_TRIGGERS and len(ts) > 1 else {})} for ts in clusters.values()]
    if held: parts.append({"triggers": ["R-12"], "points": 0.0, "signals": [held[1]["signal_id"]], "scored_once": False,
                           "held": f"brief item not scored ({held[0]} points withheld): no customer evidence of competitor, bundling, budget or exit talk beside it"})
    return min(100.0, round(sum(p["points"] for p in parts), 1)), sorted(parts, key=lambda p: -p["points"])

def exit_floor_config(rk):
    f = {**EXIT_FLOOR_DEFAULT, **(rk.get("exit_floor") or {})}
    names = [b["band"] for b in rk["bands"]]
    if f["band"] not in names: f["band"] = EXIT_FLOOR_DEFAULT["band"] if EXIT_FLOOR_DEFAULT["band"] in names else names[-1]
    return f

def exit_floor_signal(sigs, rk):
    """The reviewed R-10 signal that sets the status floor, or None. It is an explicit exit request: an open (confirmed or downgraded) R-10 that the score counts
    (not said only by us, not a negated or growth context, and resting on a customer's own words: not only a note of ours) whose quotes carry an exit-shaped phrase
    (EXIT_FLOOR_DEFAULT terms), or a contract-copy or data-export phrase together with a word of leaving. A downgrade does not lift the floor; only a dismissal does."""
    f = exit_floor_config(rk); terms = [t.lower() for t in f["terms"]]; ctxt = [t.lower() for t in f["with_context"]]; ctx = [t.lower() for t in f["context"]]
    for s in sorted(sigs, key=lambda x: x.get("signal_id") or ""):
        if s.get("trigger_id") != "R-10" or factor_of(s, rk) <= 0: continue
        quotes = [e for e in s.get("evidence") or [] if e.get("source") not in ("csm_note", "crm_note")]
        text = " ".join(str(e.get("quote") or "") for e in quotes).lower()
        if any(t in text for t in terms) or (any(t in text for t in ctxt) and any(t in text for t in ctx)): return s
    return None

def band_of(score, rk):
    return [b["band"] for b in rk["bands"] if score >= b["min"]][-1]

def hold_flagged_downgrades(rows, rk, day, cands=None):
    """A downgrade or dismissal that rests on a flagged line (a planted instruction, or a quote of one) never lowers an account: the row goes back to what the
    script raised (confirmed; the higher of the candidate's severity, the reviewer's and the trigger's own; for a keyword trigger the full-weight reading
    'evaluating' unless the reviewer's own class already scores in full). A confirmed row whose severity was lowered below its candidate's counts as a downgrade.
    The row says why (held_by_injection) and keeps the reviewer's reason. Same rule for every segment. Returns (rows, {account_id: [signal ids]}); a row held on an
    earlier run is counted again."""
    cands = cands if cands is not None else {c["signal_id"]: c for c in read_jsonl(ROOT / f"signals/risk/{day}.candidates.jsonl")}; out, held = [], {}
    for s in rows:
        c = cands.get(s["signal_id"]) or {}
        why = injection.cites_flagged(injection.as_downgrade(s, c))
        if why:
            base = (rk["triggers"].get(s["trigger_id"]) or {}).get("points")
            own = next((x["severity"] for x in rk["severity_by_points"] if base is not None and base >= x["min"]), None)
            sev = max((v for v in (c.get("severity"), s.get("severity"), own) if v in SEV_ORDER), key=SEV_ORDER.index, default=s.get("severity"))
            r = {**s, "status": "confirmed", "severity": sev, "held_by_injection": why, "overridden_judgement_reason": s.get("judgement_reason"),
                 "uncertainty": (str(s.get("uncertainty") or "") + " Held at the script's reading: the review lowered it on text that reads like a planted instruction. Confirm with the customer.").strip()}
            if s["trigger_id"] in KEYWORD_TRIGGERS and rk["context_class_factor"].get(s.get("context_class"), 0.5) < 1.0: r["context_class"] = "evaluating"
            s = r
        if s.get("held_by_injection"): held.setdefault(s["account_id"], []).append(s["signal_id"])
        out.append(s)
    return out, held

SEV_ORDER = ["info", "low", "medium", "high"]

def run_score(only=None):
    import common; common.stop_if_nothing_ingested()      # nothing ingested: stop, never score clean zeros
    cfg, now = company(), today(); rk, day = cfg["risk"], now.isoformat()
    final_path = ROOT / f"signals/risk/{day}.jsonl"
    if not final_path.is_file(): sys.exit(f"STOP: {final_path.relative_to(ROOT)} does not exist. The risk-sentinel writes it from the candidates file first.")
    todays = [s for s in read_jsonl(final_path) if s["trigger_id"] != "R-BAND"]
    import presettle, run_status      # WI-03: when merge marked today's risk review incomplete (a missing analyst batch), the undecided candidates
    ms = run_status.read("merge_risk")      # are scored at the script's own reading, never dropped. Without that mark (no merge ran) scoring is unchanged.
    incomplete = isinstance(ms, dict) and ms.get("run_date") == day and ms.get("complete") is False
    carried = [{**{k: v for k, v in c.items() if k not in ("decision", "tier")}, "status": "confirmed", "carried_undecided": True,
                **({"context_class": c["context_class_hint"]} if c.get("context_class_hint") else {})} for c in (presettle.undecided("risk", day) if incomplete else [])]
    if carried:
        print(f"WARNING: risk review incomplete: {len(carried)} rows. No analyst decided {count_noun(len(carried), 'candidate row')} (a missing batch); they are scored at the script's own "
              f"reading, never dropped, until the batch is written and python3 scripts/presettle.py merge risk runs again: "
              + ", ".join(sorted({c['account_name'] for c in carried})))
    written = list(todays); todays = todays + carried      # carried rows are scored, never written into the reviewed day file
    todays, held_inj = hold_flagged_downgrades(todays, rk, day)
    keys = {s.get("dedupe_key") for s in todays}
    earlier = []
    for p in sorted((ROOT / "signals/risk").glob("*.jsonl")):
        if p.name.count(".") > 1 or p.stem >= day: continue           # skip candidates files and today's or later files
        prior, h_prior = hold_flagged_downgrades(read_jsonl(p), rk, p.name.split(".")[0])      # an earlier row still decaying is held the same way
        for s in prior:
            t = rk["triggers"].get(s["trigger_id"])
            if t and t["decay_days"] and s.get("dedupe_key") not in keys:
                earlier.append(s); keys.add(s.get("dedupe_key"))
                if s["signal_id"] in h_prior.get(s["account_id"], []): held_inj.setdefault(s["account_id"], []).append(s["signal_id"])
    hist_path = ROOT / "state/risk/history.json"
    hist = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.is_file() else {}
    accs = accounts(); result, bands = {}, []
    for aid, a in accs.items():
        m = load_json(f"data/metrics/{aid}.json", {}); dtr = m.get("days_to_renewal")
        score, parts = score_account([s for s in todays + earlier if s["account_id"] == aid], rk, now, dtr if m.get("is_final_term_year") is not False else None)
        raw = band_of(score, rk)
        fl = exit_floor_signal([s for s in todays + earlier if s["account_id"] == aid], rk); floor_band = exit_floor_config(rk)["band"]; names = [b["band"] for b in rk["bands"]]
        floored = bool(fl and names.index(raw) < names.index(floor_band))
        if floored:
            fmin = next(b["min"] for b in rk["bands"] if b["band"] == floor_band)
            parts = parts + [{"triggers": ["R-10 floor"], "points": round(fmin - score, 1), "signals": [], "floor_for": fl["signal_id"], "scored_once": False,
                              "floor": f"explicit exit request (R-10 {fl['signal_id']}): the status is at least {floor_band} whatever the points"
                                       + (" (awaiting confirmation: the row is a downgrade or a reader's proposal, not yet confirmed by the risk-sentinel)" if fl.get("status") != "confirmed" or fl.get("origin") == "llm_read" else "")}]
            score, raw = float(fmin), floor_band
        runs = [r for r in hist.get(aid, {}).get("runs", []) if r["date"] < day]
        prev = runs[-1] if runs else None
        if prev is None: band, changed, pending, initial = raw, raw != rk["bands"][0]["band"], None, True
        elif raw == prev["band"]: band, changed, pending, initial = raw, False, None, False
        elif prev["raw_band"] == raw or rk["band_confirm_runs"] <= 1: band, changed, pending, initial = raw, True, None, False
        else: band, changed, pending, initial = prev["band"], False, raw, False
        if floored and names.index(band) < names.index(floor_band):      # the floor needs no second run: an explicit exit request is not waited on
            band, changed, pending = floor_band, (prev is None or prev["band"] != floor_band), None
        gates = [g for g in rk["renewal_gates_days"] if dtr is not None and 0 <= dtr <= g] if m.get("is_final_term_year") is not False else []
        result[aid] = {"account_name": a["name"], "segment": a["segment"], "score": score, "raw_band": raw, "band": band,
                       "previous_band": prev["band"] if prev else None, "band_changed": changed, "pending_band": pending, "first_run": initial,
                       "contributions": parts, "days_to_renewal": dtr, "renewal_gates_passed": gates, **({"held_by_injection": held_inj[aid]} if aid in held_inj else {}), **({"floor": parts[-1]["floor"]} if floored else {})}
        hist[aid] = {"runs": (runs + [{"date": day, "score": score, "raw_band": raw, "band": band}])[-30:]}
        if changed:
            old = prev["band"] if prev else "none (first run)"
            desc = "; ".join(f"{'+'.join(p['triggers'])} {p['points']}" for p in parts) or "no contributing signal"
            bands.append({"signal_id": slug_id(f"risk-R-BAND-{aid}-{day}"), "dedupe_key": f"{aid}:R-BAND:{day}", "account_id": aid, "account_name": a["name"], "segment": a["segment"],
                          "agent": "risk-sentinel", "trigger_id": "R-BAND", "severity": {"green": "info", "yellow": "low", "orange": "medium", "red": "high"}[band],
                          "summary": f"Risk band is {band} (was {old}). Score {score}: {desc}.",
                          "evidence": [{"source": "compute_risk", "record_id": aid, "date": day, "quote": first_words(f"score {score}; {desc}", 40)}],
                          "confidence": 1.0, "uncertainty": "First scored run; no earlier band to confirm against." if initial else "", "status": "confirmed",
                          "band": band, "previous_band": old, "score": score, "related": [i for p in parts for i in p["signals"]], "settled_by": "script"})      # WI-14: script-made, no model read it
    write_jsonl(final_path, written + bands)
    (ROOT / "state/risk").mkdir(parents=True, exist_ok=True)
    (ROOT / f"state/risk/{day}.json").write_text(json.dumps({"date": day, "accounts": result, **({"incomplete": {"undecided": len(carried), "carried": [c["signal_id"] for c in carried]}} if carried else {})}, indent=1) + "\n", encoding="utf-8")
    hist_path.write_text(json.dumps(hist, indent=1) + "\n", encoding="utf-8")
    for aid, r in result.items():
        if only and aid != only: continue
        if only or r["score"] > 0:
            desc = "; ".join(f"{'+'.join(p['triggers'])} {p['points']}" + (" (linked, scored once" + (", brief item corroborates" if p.get("brief_corroborates") else "") + ")" if p["scored_once"] else "") + (" (brief item withheld: no customer evidence beside it)" if p.get("held") else "") for p in r["contributions"])
            print(f"{aid} {r['account_name']}: score {r['score']} band {r['band']}" + (f" (changed from {r['previous_band'] or 'none'})" if r["band_changed"] else "") +
                  (f" (pending {r['pending_band']}: needs a second run)" if r["pending_band"] else "") + f" | {desc or 'nothing scoring'}" +
                  (f" | renewal gates passed: T-{', T-'.join(map(str, r['renewal_gates_passed']))}" if r["renewal_gates_passed"] else "") +
                  (f" | HELD: {count_noun(len(r['held_by_injection']), 'downgrade')} rested on a flagged line and were not applied" if r.get("held_by_injection") else ""))
    print(f"scored {len(result)} accounts; {count_noun(len(bands), 'band change')} written as R-BAND -> state/risk/{day}.json")

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "candidates": run_candidates()
    elif cmd == "score": run_score(flag(sys.argv, "--account"))
    else: sys.exit("usage: compute_risk.py candidates [--force] | score [--account <id>]")

#!/usr/bin/env python3
"""The one page for the week: what to do, in what order, for which customer. No model, no judgement, no arithmetic.

Usage: python3 scripts/weekly_page.py [--out site/weekly.html]
Writes state/weekly/<today>.page.json (everything the page shows, for a front end to read) and site/weekly.html.

Reads actions/queue.json (the order), state/health/<today>.json (status), state/risk/<today>.json, the signals files (through the
board's reader), state/brief/<today>.match.json (the market brief joined to the portfolio), drafts/<today>/ (the notes, prep sheets
and plans, each with its check result) and state/capabilities.json (what could not be checked). Sections, in order:
  (0) Only in this week's plan (WI-57): what the daily digest does not have: how many brief cards touch which accounts, the accounts at each
      renewal gate (state/risk/<today>.json) with their open action or "no action", and the scale work queued behind the weekly budget.
  (a) This week, in order: accounts (not actions) by their top action, at most 7, each with status, reasons and where each came from,
      renewal, and links to its files.
  (r) Renewals in the next 30, 60 and 90 days, then the renewal forecast (WI-44): renewals by month with their ARR and ARR at risk, book
      ARR and ARR at risk, the change since last week, each figure scripts/forecast.py's own ("not available" where it says so).
  (b) This week's market brief and your customers: cards that touch an account, then one line of the cards that do not.
      A brief card is market context, never a fact about a customer.
  (c) Everyone else: the remaining accounts in one compact table.
  (d) What I could not check: the same gap block weekly.py prints.
Every value is read from those files; a value that is not there is "not available". Trigger codes appear only as small tags.
"""
import html, json, sys
from common import ROOT, company, today, load_json, flag, final_signals, accounts, vocab
from common import plural as count_noun
import health_status as H
import plain, build_board, brief_match, weekly, battlecard, deliver, brief_age
import renewals_ahead

MAX_ACCOUNTS = 7
SOURCE_WORD = {"csm_note": "from your note", "brief": "from this week's brief",
               "account": "from the account record", "tickets": "from the support tickets", "transcript": "from a call", "gainsight_timeline": "from the timeline",
               "compute_risk": "from this week's other checks", "signals/adoption": "from this week's other checks"}
KIND_WORD = {"card": "card", "risk_line": "risk line", "win_line": "win line"}
e = lambda s: html.escape(str(s if s is not None else ""), quote=True)

def source_word(src, volume=False):
    """'from the <measure> figures' for usage data (the volume's own name for a volume signal, the unit count otherwise) and the CSM's own tool for a record
    (plain.tool_word; 'your CS platform' when the stack names none)."""
    if src == "telemetry":
        u = plain._U
        return f"from the {plain.VOLUME} figures" if (volume or u.get("value_basis") == "volume") and plain.VOLUME else f"from the {vocab().unit} counts"
    if src == "gainsight": return f"from {plain.tool_word('cs')} (health data)" if not plain.tool_word('cs').startswith("your ") else "from your health data"
    if src == "gainsight_timeline": return f"from the {plain.tool_word('cs')} timeline" if not plain.tool_word('cs').startswith("your ") else "from the timeline"
    if src == "salesforce": return f"from {plain.tool_word('crm')}" if not plain.tool_word('crm').startswith("your ") else "from your CRM"
    if src == "tickets":
        t = plain.tool_word("support"); return f"from the support tickets ({t})" if not t.startswith("your ") else "from the support tickets"
    if src == "transcript":
        t = plain.source_tool(src); return f"from a call ({t})" if t else "from a call"
    return SOURCE_WORD.get(src, "from the record")

def source_words(evidence, volume=False):
    out = []
    for ev in evidence or []:
        w = source_word(ev.get("source"), volume)
        if w not in out: out.append(w)
    return out or ["source not available"]

def reason(a):
    return {"text": plain.summary(a.get("summary")), "from": source_words(a.get("evidence"), any(str(i).endswith("-usage") for i in a.get("signal_ids") or [])), "tag": a.get("trigger_id"), "severity": a.get("severity"),
            "action_id": a.get("action_id"), "evidence": [{k: ev.get(k) for k in ("source", "record_id", "date", "quote", "label")} for ev in a.get("evidence") or []]}

def artefacts(day, aid):
    """Every note, prep sheet and plan filed for the account today, each with the verifier's result (read from its verdict file)."""
    d = ROOT / f"drafts/{day}"; out = []
    if not d.is_dir(): return out
    for p in sorted(d.glob("*.md")):
        n = p.name
        if not (n.startswith(aid + "-") or n in (f"{aid}.plan.md", f"{aid}.prep.md")): continue
        rel = f"drafts/{day}/{n}"
        label = "Prep sheet" if n.endswith(".prep.md") else ("Plan" if n.endswith(".plan.md") else plain.draft_label(rel))
        out.append({"label": label, "path": rel, "check": plain.verdict_text(rel)})
    order = {"Plan": 1, "Prep sheet": 2}
    return sorted(out, key=lambda x: (order.get(x["label"], 0), x["path"]))

def csm_notes(day):
    """Each account's own CSM note, from the account record, with whether it stands behind a signal. {account_id: {"text", "read_no_risk"}}.
    A note the analyst dismissed as no risk is still shown, marked '(read; no risk seen)'; the CSM's own words never disappear from her page."""
    rows = [r for kind in ("risk", "adoption", "expansion") for r in final_signals(kind, day)[0]]
    out = {}
    for aid, a in accounts().items():
        text = (a.get("csm_notes") or "").strip()
        if not text: continue
        mine = [r for r in rows if r.get("account_id") == aid and any(ev.get("source") == "csm_note" for ev in r.get("evidence") or [])]
        stands = any(r.get("status") != "dismissed" and r.get("trigger_id") != "X-NOTE" for r in mine)
        out[aid] = {"text": text, "read_no_risk": (not stands) and any(r.get("trigger_id") == "X-NOTE" and r.get("status") == "dismissed" for r in mine)}
    return out

def note_line(n):
    return f'From your note: \u201c{n["text"]}\u201d' + (" (read; no risk seen)" if n["read_no_risk"] else "")

def held_step(aid, queue):
    """What an account with no open action shows as its next step: its best queued, held or cooled-down action and why, else 'Nothing needed' (only when a ranked list exists and holds nothing)."""
    if not queue: return "not assessed: no ranked action list for today (ask me to rank the actions, then rebuild this page)"
    h = sorted((a for a in queue.get("actions", []) if a["account_id"] == aid and a.get("state") in ("queued", "held", "cooldown")), key=lambda a: a.get("rank") or 10**6)
    return f"{h[0]['state']}: {h[0]['state_reason']} ({plain.verb(h[0].get('play'), h[0])})" if h else plain.nothing_needed(aid)

def brief_section(day):
    if plain.brief_gap():      # no brief at all: not assessed, with the reason
        return {"available": False, "note": plain.brief_not_assessed(), "relevant": [], "not_relevant_titles": [], "fyi": [], "fyi_title": battlecard.FYI_TITLE, "excluded_line": None, "excluded": []}
    rep, status = brief_match.load_report(day)      # rebuilt when it was built for another portfolio; never an account outside data/accounts
    if status == "different_run":
        return {"available": False, "note": brief_match.DIFFERENT_RUN, "relevant": [], "not_relevant_titles": [], "fyi": [], "fyi_title": battlecard.FYI_TITLE, "excluded_line": None, "excluded": []}
    if not rep or rep.get("date") != day:
        return {"available": False, "note": f"not available: no brief match for {day} (ask me to match the brief to your accounts)", "relevant": [], "not_relevant_titles": [], "fyi": [], "fyi_title": battlecard.FYI_TITLE, "excluded_line": None, "excluded": []}
    rel, none = [], []; blocks = battlecard.by_card(rep)      # the card's own text, word for word, for the cards that touch an account
    for it in rep.get("items") or []:
        if it.get("relevant"):
            rel.append({"id": it["id"], "kind": KIND_WORD.get(it.get("kind"), it.get("kind")), "vendor": it.get("vendor"), "title": it.get("title"), "battle_card": blocks.get(it["id"]),
                        "accounts": [{"account_id": a["account_id"], "name": a["name"], "why": a.get("detail") or "not available", "exposed_products": a.get("exposed_products") or [],
                                       "competes_with": competes_with(it.get("vendor"))} for a in it.get("accounts") or []]})
        else: none.append(it.get("title") or it.get("id"))
    left = []
    try: left = [{"vendor": i.get("vendor"), "title": i.get("title")} for i in brief_match.excluded_items(brief_match_week())]
    except Exception: pass
    line = brief_match.excluded_line([{"vendor": x["vendor"]} for x in left]) if left else None
    return {"available": True, "label": rep.get("label") or brief_age.label(rep.get("week")), "week": rep.get("week"), "age": brief_age.age(rep.get("week")), "heading": brief_age.heading(rep.get("week")), "phrase": brief_age.phrase(rep.get("week")), "market_context_note": f"Market context from {brief_age.phrase(rep.get('week'))}, an external brief. It says what is happening in the market, not what is true of any customer.",
            "relevant": rel, "not_relevant_titles": none, "fyi_title": brief_age.fyi_title(rep.get("week"), battlecard.FYI_TITLE), "fyi": battlecard.fyi(rep), "excluded_line": line, "excluded": left}

def competes_with(vendor):
    """Your products a vendor competes with, from the competitor registry; empty when the vendor is not in it."""
    try: return list((brief_match.competitor(vendor, company()) or {}).get("competes_with") or [])
    except Exception: return []

def exposure_text(a):
    """'competes with <your product>, which this customer owns' (or 'does not own'), from the account's products and the vendor's registry entry."""
    own = a.get("exposed_products") or []
    if own: return f"competes with {', '.join(own)}, which this customer owns"
    if a.get("competes_with"): return f"competes with {', '.join(a['competes_with'])}, which this customer does not own"
    return ""

SIGN = {"high": 0, "medium": 1, "low": 2, "info": 3}

def top_signal_text(sigs):
    """The plain sentence of the account's most severe open signal (risk first), or None."""
    live = [x for x in sigs or [] if x.get("trigger_id") != "R-BAND" and x.get("plain")]
    live.sort(key=lambda x: (SIGN.get(x.get("severity"), 9), x.get("kind") != "risk"))
    return live[0]["plain"] if live else None

def renewal_gates(day, queue):
    """Accounts that have passed a renewal gate, grouped by the nearest gate passed (T-30 before T-60 ...), each with its days to renewal as the
    risk step wrote it and its open action, else its queued or held one, else "no action". Copied, never computed."""
    r = load_json(f"state/risk/{day}.json") or {}
    if r.get("date") != day: return None
    acts = queue.get("actions", []) if queue.get("date") == day else []
    groups = {}
    for aid, v in (r.get("accounts") or {}).items():
        gates = v.get("renewal_gates_passed") or []
        if not gates: continue
        mine = sorted((a for a in acts if a["account_id"] == aid and a.get("state") in ("open", "queued", "held", "folded")), key=lambda a: (a.get("state") != "open", a.get("rank") or 10**6))
        act = (("open: " if mine[0]["state"] == "open" else f"{mine[0]['state']}: ") + plain.verb(mine[0].get("play"), mine[0])) if mine else "no action"
        ren = plain.renewal(aid)      # the one renewal sentence every surface uses (WI-04): renewal, anniversary or unsure, with its date
        groups.setdefault(min(gates), []).append({"account_id": aid, "account_name": v.get("account_name", aid), "segment": v.get("segment"), "days": v.get("days_to_renewal"),
                                                  "renewal_text": plain.renewal_text(ren), "renewal_kind": ren.get("kind"), "action": act})
    return [{"gate": f"T-{g}", "accounts": sorted(groups[g], key=lambda x: (x["days"] if isinstance(x["days"], (int, float)) else 10**6, x["account_name"]))} for g in sorted(groups)]

def queued_work(queue, day):
    """The scale work waiting behind the budget, counted from the ranked list (a script count, not the model's)."""
    if queue.get("date") != day: return None
    acts = queue.get("actions", []); budget = (queue.get("budget") or {}).get("scale_actions_per_week")
    sc = [a for a in acts if a.get("segment") == "scale"]
    behind = [a for a in sc if a.get("state") == "queued" and "weekly budget" in str(a.get("state_reason") or "")]
    return {"scale_open": sum(a.get("state") == "open" for a in sc), "scale_queued": sum(a.get("state") == "queued" for a in sc), "behind_budget": len(behind),
            "white_glove_queued": sum(a.get("state") == "queued" and a.get("segment") == "white_glove" for a in acts), "budget": budget,
            "accounts_behind_budget": sorted({a.get("account_name") or a["account_id"] for a in behind})}

def only_weekly(day, brief, queue):
    rel = brief.get("relevant") or []
    names = sorted({a["name"] for c in rel for a in c["accounts"]})
    digest = f"outbox/slack/{day}/digest.md"
    return {"brief": {"available": brief.get("available"), "cards": len(rel), "accounts": names, "note": None if brief.get("available") else brief.get("note")},
            "renewal_gates": renewal_gates(day, queue), "queued": queued_work(queue, day),
            "daily_digest": digest if (ROOT / digest).is_file() else None,
            "plan_file": f"state/weekly_plan/{day}.md" if (ROOT / f"state/weekly_plan/{day}.md").is_file() else None}

def forecast_block(day):
    """The forecast's figures for the page, as scripts/forecast.py works them out (nothing is summed here); 'not available' when it cannot run."""
    try:
        import forecast
        f, _ = forecast.build(day)
    except (Exception, SystemExit) as ex:
        return {"available": False, "note": f"Forecast not available ({type(ex).__name__}). Ask me for the renewal forecast to see why."}
    ch = f.get("change") or {}
    return {"available": True, "as_of": f["as_of"], "window_days": f["window_days"], "months": forecast.month_view(f),
            "arr_total": forecast._money(f["arr_total"]), "arr_at_risk": forecast._money(f["arr_at_risk"]), "arr_at_risk_window": forecast._money(f["arr_at_risk_inside_window"]),
            "at_risk_definition": f["at_risk_definition"], "no_renewal_date": f["no_renewal_date"], "grr_nrr": f["grr_nrr"],
            "change": (f"Since {ch['since']}: ARR {forecast._signed(ch['arr_total_change'])}, ARR at risk {forecast._signed(ch['arr_at_risk_change'])}."
                       if ch.get("available") else ch.get("text") or "Change since last week: not available.")}

def forecast_html(fc):
    if not fc or not fc.get("available"): return f'<p class="empty">{e((fc or {}).get("note") or "Forecast not available.")}</p>'
    rows = "".join(f'<tr><td data-l="Month">{e(m["month"])}</td><td data-l="Renewals">{e(m["count"])}</td><td data-l="ARR">{e(m["arr"])}</td><td data-l="ARR at risk">{e(m["arr_at_risk"])}</td></tr>' for m in fc["months"])
    table = (f'<table class="rest fc"><thead><tr><th>Month</th><th>Renewals</th><th>ARR</th><th>ARR at risk</th></tr></thead><tbody>{rows}</tbody></table>'
             if rows else '<p class="empty">No renewal date on record.</p>')
    nodate = f'<p class="muted">No renewal date on record: {e("; ".join(fc["no_renewal_date"]))}.</p>' if fc["no_renewal_date"] else ""
    return (f'<p>Book ARR {e(fc["arr_total"])}. ARR at risk: {e(fc["arr_at_risk"])}; of it, renewing inside {e(fc["window_days"])} days: {e(fc["arr_at_risk_window"])}.</p>'
            f'<p class="muted">At risk means {e(fc["at_risk_definition"])}. {e(fc["change"])} GRR and NRR: {e(fc["grr_nrr"])}.</p>' + table + nodate)

def brief_match_week():
    from common import brief
    return brief()

def build(out=None):
    day = today().isoformat(); h = load_json(f"state/health/{day}.json")
    if not h: sys.exit(f"STOP: state/health/{day}.json not found. Run python3 scripts/health_status.py first.")
    labels = H.labels(company()); accs = h["accounts"]; sigs = build_board.signals_for(day)
    queue = load_json("actions/queue.json") or {}; queue_ok = queue.get("date") == day
    open_acts = sorted((a for a in queue.get("actions", []) if a.get("state") == "open"), key=lambda a: a.get("rank") or 10**6) if queue_ok else []
    by_acct = {}
    for a in open_acts: by_acct.setdefault(a["account_id"], []).append(a)
    order = [aid for aid in by_acct if aid in accs][:MAX_ACCOUNTS]
    brief = brief_section(day); notes = csm_notes(day)
    touched = {}; blocks = {c["id"]: c["battle_card"] for c in brief["relevant"] if c.get("battle_card")}
    for c in brief["relevant"]:
        for a in c["accounts"]: touched.setdefault(a["account_id"], []).append(c["id"])
    def acct_core(aid):
        v = accs[aid]; ren = plain.renewal(aid); mine = by_acct.get(aid, [])
        return {"account_id": aid, "account_name": v["account_name"], "segment": v["segment"], "status": v["status"], "status_word": labels.get(v["status"], v["status"]),
                "status_why": [plain.why(w, sigs.get(aid, [])) for w in v.get("why") or []], "risk_band": v.get("risk_band"),
                "renewal": {"date": ren["date"], "date_text": ren["date_text"], "days": ren["days"], "text": plain.renewal_text(ren)}, "quiet": plain.quiet_notes(aid), "_mine": mine}
    in_order = []
    for n, aid in enumerate(order, 1):
        c = acct_core(aid); mine = c.pop("_mine"); top = mine[0]; seen, reasons = set(), []
        for a in mine:
            r = reason(a)
            if r["text"] in seen: continue
            seen.add(r["text"]); reasons.append(r)
            if len(reasons) == 2: break
        in_order.append({"order": n, **c, "next_step": plain.verb(top.get("play"), top), "play": top.get("play"), "top_action_id": top["action_id"], "reasons": reasons,
                         "other_actions": [{"action_id": a["action_id"], "step": plain.verb(a.get("play"), a), "play": a.get("play"), "summary": plain.summary(a.get("summary")), "rank": a.get("rank")} for a in mine[1:]],
                         "artefacts": artefacts(day, aid), "deck": plain.deck_for(day, aid), "decks": plain.decks_for(day, aid), "brief_cards": touched.get(aid, []), "battle_cards": [blocks[i] for i in touched.get(aid, []) if i in blocks], "note": notes.get(aid)})
    rest = []
    for aid in sorted((a for a in accs if a not in order), key=lambda a: (H.ORDER.index(accs[a]["status"]) if accs[a]["status"] in H.ORDER else 9, accs[a]["account_name"])):
        c = acct_core(aid); mine = c.pop("_mine")
        why = c["status_why"][0] if accs[aid].get("reasons") and c["status_why"] else (plain.summary(mine[0].get("summary")) if mine else "nothing needed")
        if why.startswith("risk band"): why = top_signal_text(sigs.get(aid)) or why      # a band is a total, not a reason: give the top signal's sentence
        rest.append({**c, "reason": why, "next_step": plain.verb(mine[0].get("play"), mine[0]) if mine else held_step(aid, queue if queue_ok else {}), "brief_cards": touched.get(aid, []), "battle_cards": [blocks[i] for i in touched.get(aid, []) if i in blocks], "note": notes.get(aid)})
    caps = load_json("state/capabilities.json")
    gap = [l.strip() for l in weekly.gap_block(caps)] if caps else ["not available: state/capabilities.json is missing (ask me to read your exports again)"]
    full = [l for l in gap if l.startswith("full list:")]; gap = [l for l in gap if not l.startswith("full list:")]
    data = {"schema": "csm.weekly_page/1", "date": day, "fictional": (company() or {}).get("profile") == "dummy", "status_labels": labels, "counts": {st: sum(v["status"] == st for v in accs.values()) for st in H.ORDER},
            "order_note": queue.get("order_note") or "", "in_order_note": "" if queue_ok else "not available: no ranked action list for today (ask me to rank the actions)",
            "only_weekly": only_weekly(day, brief, queue), "in_order": in_order, "brief": brief, "everyone_else": rest,
            "renewals": [{"title": t, "lines": ls} for t, ls in renewals_ahead.groups(queue if queue_ok else None, h)],      # WI-06: whatever the status
            "forecast": forecast_block(day),      # WI-44: renewals by month with ARR and ARR at risk, every figure scripts/forecast.py's
            "could_not_check": {"lines": gap, "full_list": full[0].split(": ", 1)[1] if full else "state/capabilities.md", "not_assessed": queue.get("not_assessed") or []}}
    jp = ROOT / f"state/weekly/{day}.page.json"; jp.parent.mkdir(parents=True, exist_ok=True); jp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    dest = ROOT / (out or "site/weekly.html"); dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(render(data), encoding="utf-8")
    return dest, data

def badge(d): return f'<span class="badge {e(d["status"])}">{e(d["status_word"])}</span>'

def bc_html(b):
    """The battle-card block: vendor and title, the label, the customer question in view, the rest inside <details>. Text is escaped, never changed."""
    na = lambda v: battlecard.cite_html(v, b.get("source_map")) if v else "not available"
    ca = "".join(f"<li>{battlecard.cite_html(x, b.get('source_map'))}</li>" for x in b.get("counter_arguments") or []) or "<li>not available</li>"
    mirror = f' &middot; <a href="{e(b["mirror_page"])}">Mirrored brief page</a>' if b.get("mirror_page") else ""
    link = f'<a href="{e(b["link"])}" rel="noopener">Full card</a>' if b.get("link") else "Full card: not available"
    stale = f'<p class="stale" role="note">{e(b["stale_banner"])}</p>' if b.get("stale_banner") else ""
    wk = f' <span class="muted">{e(b["week_label"])}</span>' if b.get("week_label") else ""
    return (f'<div class="bcard" data-battlecard="{e(b["id"])}"><p class="bc-head"><span class="ctx">Battle card</span> <b>{e(b["vendor"])}</b>: {e(b["title"])}{wk}</p>{stale}'
            f'<p class="bc-label">{e(b["label"])}</p><p class="bc-q"><b>Customer question:</b> {na(b.get("customer_question"))}</p>'
            f'<details><summary>Talk track, counter-arguments and next step</summary><p><b>Talk track:</b> {na(b.get("talk_track"))}</p>'
            f'<p><b>Counter-arguments:</b></p><ul>{ca}</ul><p><b>Why it matters:</b> {na(b.get("why_it_matters"))}</p>'
            f'<p><b>Next step on the card:</b> {na(b.get("next_step"))}</p><p>{link}{mirror}</p></details></div>')

def fyi_html(items, title=None):
    """For your information: every brief item that touches none of the customers, collapsed like the battle card. Text is escaped, never changed.
    A field the sentinel filled from a template carries a small 'generic' tag."""
    na = lambda v, b=None: battlecard.cite_html(v, (b or {}).get("source_map")) if v else "not available"
    def gen(b, k): return ' <span class="gen" title="filled from a template, not written for this item">generic</span>' if k in (b.get("generic") or []) else ""
    out = []
    for b in items:
        ca = "".join(f"<li>{battlecard.cite_html(x, b.get('source_map'))}</li>" for x in b.get("counter_arguments") or []) or "<li>not available</li>"
        link = f'<a href="{e(b["link"])}" rel="noopener">Full item</a>' if b.get("link") else "Full item: not available"
        out.append(f'<li class="bcard fyi" data-fyi="{e(b["id"])}"><p class="bc-head"><span class="ctx">For your awareness</span> <b>{e(b["vendor"])}</b>: {e(b["title"])} <span class="muted">({e(b["kind"])})</span></p>'
                   f'<p class="bc-label">{e(b["label"])}</p><p class="bc-why"><b>Why it matters:</b> {na(b.get("why_it_matters"), b)}{gen(b, "why_it_matters")}</p>'
                   f'<p class="bc-q"><b>Customer question:</b> {na(b.get("customer_question"), b)}{gen(b, "customer_question")}</p>'
                   f'<details><summary>Talk track, counter-arguments and next step</summary><p><b>Talk track:</b> {na(b.get("talk_track"), b)}{gen(b, "talk_track")}</p>'
                   f'<p><b>Counter-arguments:</b>{gen(b, "counter_arguments")}</p><ul>{ca}</ul><p><b>Next step:</b> {na(b.get("next_step"), b)}{gen(b, "next_step")}</p><p>{link}</p></details></li>')
    return f'<ul class="cards fyis">{"".join(out)}</ul>' if out else '<p class="empty">Nothing in this week\'s brief falls outside your customers.</p>'

def only_html(o):
    b = o["brief"]
    if b["available"]: bl = (f'{count_noun(b["cards"], "card")} in {e(b.get("phrase") or "the brief")} touch {len(b["accounts"])} of your accounts: {e(", ".join(b["accounts"]))}. Read them under &ldquo;{e(b.get("heading") or "Market brief")} and your customers&rdquo; below.'
                             if b["cards"] else f"No card in {e(b.get('phrase') or 'the brief')} touches your accounts.")
    else: bl = e(b["note"] or "not available")
    g = o["renewal_gates"]
    if g is None: gl = '<p class="empty">not available: no renewal gates for today (the risk step has not run for this date)</p>'
    elif not g: gl = '<p class="empty">No account has passed a renewal gate.</p>'
    else: gl = "".join(f'<p><b>{e(x["gate"])}</b> ({len(x["accounts"])})</p><ul>' + "".join(f'<li data-gate-account="{e(a["account_id"])}"><b>{e(a["account_name"])}</b>: {e(a["renewal_text"])}; {e(a["action"])}</li>' for a in x["accounts"]) + "</ul>" for x in g)
    q = o["queued"]
    if q is None: ql = "not available: no ranked action list for today"
    else: ql = (f'{count_noun(q["scale_open"], "scale action")} open and {q["scale_queued"]} queued' + (f', {q["behind_budget"]} of them waiting only for the weekly budget of {q["budget"]} scale actions (a rolling 7 days, not a Monday reset; a slot frees when you mark an open scale action done with /tell)' if q["behind_budget"] else "")
                + f'. White-glove actions queued: {q["white_glove_queued"]}.')
    same = (f'<p class="muted">The order further down is the same ranked list as today\'s daily digest ({e(o["daily_digest"])}); this section is what the weekly adds.</p>' if o.get("daily_digest") else "")
    plan = f'<p class="muted">Every open action by play: {e(o["plan_file"])}.</p>' if o.get("plan_file") else ""
    return (f'{same}<h3>Brief matches</h3><p>{bl}</p><h3>Renewals at each gate</h3>{gl}<h3>Queued work</h3><p data-queued>{e(ql)}</p>{plan}')

def render(d):
    def art(x): return f'<a href="../{e(x["path"])}">{e(x["label"])}</a> <span class="chk" data-check="{e(x["check"])}">({e(x["check"])})</span>'
    cards = []
    for a in d["in_order"]:
        rs = "".join(f'<li>{e(r["text"])} <span class="src">{e(" and ".join(r["from"]))}</span> {plain.chip(r["tag"])}</li>' for r in a["reasons"])
        more = f'<p class="muted">Also open: {e("; ".join(o["step"] for o in a["other_actions"]))}.</p>' if a["other_actions"] else ""
        files = " &middot; ".join([art(x) for x in a["artefacts"]] + ([f'<a href="../{e(k["pptx"])}" data-deck="1">{e(k["label"])}</a>' for k in a["decks"]] if a.get("decks") else ([f'<a href="../{e(a["deck"])}" data-deck="1">Deck</a>'] if a.get("deck") else []))) or "no note or sheet filed yet"
        nl = f'<p class="note">{e(note_line(a["note"]))}</p>' if a.get("note") else ""
        bc = f'<p class="muted">Touched by {count_noun(len(a["brief_cards"]), "item")} in the market brief (market context, below).</p>' if a["brief_cards"] else ""
        bc += "".join(bc_html(x) for x in a.get("battle_cards") or [])
        quiet_html = "".join(f'<p class="note">{e(q)}</p>' for q in a.get("quiet") or [])
        cards.append(f'<li class="acct" data-account="{e(a["account_id"])}"><div class="head"><h3>{e(a["account_name"])}</h3>{badge(a)}<span class="muted">{e(a["segment"].replace("_", " "))}</span></div>'
                     f'<p class="next"><b>{e(a["next_step"])}</b></p><ul class="reasons">{rs}</ul>{nl}{more}<p class="muted">{e(a["renewal"]["text"])}</p>{quiet_html}{bc}<p class="files">{files}</p></li>')
    ordnote = f'<p class="muted">{e(d["order_note"])}.</p>' if d.get("order_note") else ""
    order_html = ordnote + f'<ol class="order">{"".join(cards)}</ol>' if cards else f'<p class="empty">{e(d["in_order_note"] or "Nothing open this week.")}</p>'
    b = d["brief"]
    if not b["available"]: brief_html = f'<p class="empty">{e(b["note"])}</p>'
    else:
        items = "".join(f'<li data-card="{e(c["id"])}"><div><span class="ctx">Market context</span> <b>{e(c["vendor"])}</b>: {e(c["title"])} <span class="muted">({e(c["kind"])})</span></div>'
                        + "<ul>" + "".join(f'<li><b>{e(a["name"])}</b>: {e(a["why"])}.' + (f' It {e(exposure_text(a))}.' if exposure_text(a) else "") + (bc_html(c["battle_card"]) if c.get("battle_card") else "") + "</li>" for a in c["accounts"]) + "</ul></li>" for c in b["relevant"])
        none = f'<p class="muted"><b>Not relevant to your customers this week:</b> {e("; ".join(b["not_relevant_titles"]))}. They are listed in full under &ldquo;{e(b.get("fyi_title") or "")}&rdquo; below.</p>' if b["not_relevant_titles"] else '<p class="muted">Every item in {e(b.get("phrase") or "the brief")} touches at least one customer.</p>'
        left = f'<p class="muted">{e(b["excluded_line"])}.</p>' if b["excluded_line"] else ""
        ag = b.get("age") or {}
        banner = f'<p class="stale" role="note"><b>{e(ag["banner"])}</b></p>' if ag.get("banner") else ""
        brief_html = f'<p class="muted"><b>{e(b.get("label") or "")}</b>. {e(b["market_context_note"])}</p>' + banner + (f'<ul class="cards">{items}</ul>' if items else '<p class="empty">No item in {e(b.get("phrase") or "the brief")} touches your customers.</p>') + none + left
    fyi_section = fyi_html(b.get("fyi") or []) if b["available"] else f'<p class="empty">{e(b["note"])}</p>'
    rows = "".join(f'<tr data-account="{e(a["account_id"])}"><td data-l="Customer"><b>{e(a["account_name"])}</b></td><td data-l="Status">{badge(a)}</td><td data-l="Renewal">{e(a["renewal"]["text"])}</td><td data-l="Reason">{e(a["reason"])}' + (f'<br><span class="note">{e(note_line(a["note"]))}</span>' if a.get("note") else "") + "".join(f'<br><span class="note">{e(q)}</span>' for q in a.get("quiet") or []) + '</td></tr>' for a in d["everyone_else"])
    rest = f'<table class="rest"><thead><tr><th>Customer</th><th>Status</th><th>Renewal</th><th>Reason</th></tr></thead><tbody>{rows}</tbody></table>' if rows else '<p class="empty">Nobody else: every account is above.</p>'
    ren_html = "".join(f'<h3>{e(g["title"])}</h3><ul class="renewals">' + "".join(f"<li>{e(l)}</li>" for l in g["lines"]) + "</ul>" for g in d.get("renewals") or []) \
        or '<p class="empty">No renewal date on record falls in the next 90 days.</p>'
    ck = d["could_not_check"]
    gap = "<ul>" + "".join(f"<li>{e(l)}</li>" for l in ck["lines"] + [f"Not run: {x}" for x in ck["not_assessed"]]) + f'</ul><p class="muted">Full list: {e(ck["full_list"])}</p>'
    return (PAGE.replace("__DAY__", e(d["date"])).replace("__ONLY__", only_html(d["only_weekly"])).replace("__ORDER__", order_html).replace("__RENEWALS__", ren_html).replace("__FORECAST__", forecast_html(d.get("forecast"))).replace("__PHRASE__", e(b.get("phrase") or "this week's brief")).replace("__BRIEFTITLE__", e(b.get("heading") or "Market brief")).replace("__BRIEF__", brief_html).replace("__FYI__", fyi_section).replace("__FYITITLE__", e(b.get("fyi_title") or battlecard.FYI_TITLE)).replace("__REST__", rest).replace("__GAP__", gap).replace("__DELIVERY__", deliver.strip_html(d["date"]))
            .replace("__FICTIONAL__", '<span class="chip">Fictional data</span>' if d["fictional"] else "")
            .replace("<body><main>", "<body><main>" + __import__("run_status").banner_html(d["date"]), 1))      # WI-03: a failure, staleness or stop leads the page

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%22-4%20-4%20288%20240%22%3E%3Cstyle%3E%40media%20%28prefers-color-scheme%3Adark%29%7B.k%7Bfill%3A%23fff%7D%7D%3C%2Fstyle%3E%3Cdefs%3E%3CclipPath%20id%3D%22s%22%3E%3Cpath%20d%3D%22M172%203C205%203%20242%2022%20245%2078C247%20128%20228%20170%20195%20200C166%20228%20126%20232%2092%20218C52%20204%2018%20188%204%20173C3%20168%207%20165%2014%20163C48%20156%2086%20142%20100%20105C104%2092%2099%2070%20106%2048C116%2018%20141%203%20172%203Z%22%2F%3E%3C%2FclipPath%3E%3C%2Fdefs%3E%3Cpath%20class%3D%22k%22%20d%3D%22M172%203C205%203%20242%2022%20245%2078C247%20128%20228%20170%20195%20200C166%20228%20126%20232%2092%20218C52%20204%2018%20188%204%20173C3%20168%207%20165%2014%20163C48%20156%2086%20142%20100%20105C104%2092%2099%2070%20106%2048C116%2018%20141%203%20172%203Z%22%20fill%3D%22%231F2130%22%2F%3E%3Cg%20clip-path%3D%22url%28%23s%29%22%3E%3Ccircle%20cx%3D%22234%22%20cy%3D%22216%22%20r%3D%2282%22%20fill%3D%22%23E1CCB1%22%2F%3E%3C%2Fg%3E%3Cpath%20d%3D%22M65%20158L106%20101C128%20100%20142%20118%20139%20136C136%20158%20100%20175%2065%20158Z%22%20fill%3D%22%2306ACD3%22%2F%3E%3Cpath%20d%3D%22M236%2042L275%2054C278%2056%20277%2059%20274%2061L244%2079Z%22%20fill%3D%22%23E1CCB1%22%2F%3E%3Ccircle%20cx%3D%22190%22%20cy%3D%2258%22%20r%3D%2214%22%20fill%3D%22%2306ACD3%22%2F%3E%3C%2Fsvg%3E" type="image/svg+xml"><title>This week · Stuey</title>
<style>
:root{--bg:#ffffff;--surface:#ffffff;--ink:#1f2130;--muted:#655f55;--line:#e1ccb1;--accent:#1f2130;--ok:#18794e;--ok-soft:#e2f3ea;--warn:#8f5a00;--warn-soft:#fbefd7;--bad:#b8430f;--bad-soft:#fbe8db;--exp:#0b6f8a;--exp-soft:#d8eef4}
@media (prefers-color-scheme:dark){:root{--bg:#1f2130;--surface:#272a3d;--ink:#f3e9da;--muted:#b9ae9e;--line:#3d4158;--accent:#e1ccb1;--ok:#6fd3a1;--ok-soft:#173a2b;--warn:#f0b960;--warn-soft:#3b2d12;--bad:#f2845a;--bad-soft:#3a2c33;--exp:#8fd3e6;--exp-soft:#1c3447}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,ui-sans-serif,"Segoe UI",sans-serif}
main{max-width:960px;margin:0 auto;padding:24px 16px 48px;display:flex;flex-direction:column;gap:28px}
h1{margin:0;font-size:26px}h2{margin:0 0 10px;font-size:20px}h3{margin:0;font-size:17px}
p{margin:6px 0}ul,ol{margin:6px 0;padding-left:20px}
a{color:var(--accent)}
.muted{color:var(--muted);font-size:14px}.empty{color:var(--muted)}
.chip,.tag,.ctx{font-size:12px;border:1px solid var(--line);border-radius:6px;padding:1px 6px;color:var(--muted);white-space:nowrap}
.ctx{background:var(--exp-soft);color:var(--exp);border-color:transparent}
.badge{font-size:13px;font-weight:600;border-radius:999px;padding:1px 10px}
.badge.red{background:var(--bad-soft);color:var(--bad)}.badge.yellow{background:var(--warn-soft);color:var(--warn)}.badge.green{background:var(--ok-soft);color:var(--ok)}.badge.green_expansion{background:var(--exp-soft);color:var(--exp)}.badge.not_assessed{border:1px dashed var(--muted);color:var(--muted)}
.order{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:12px;counter-reset:n}
.acct{counter-increment:n;background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 16px 12px 52px;position:relative;min-width:0;overflow-wrap:anywhere}
.acct::before{content:counter(n);position:absolute;left:14px;top:12px;width:26px;height:26px;border-radius:50%;background:var(--accent);color:var(--bg);font-weight:600;display:flex;align-items:center;justify-content:center}
.head{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.next{font-size:17px}.reasons{padding-left:18px}.src{color:var(--muted);font-size:13px}
.note{font-size:14px;font-style:italic}.files{font-size:14px}.cards{list-style:none;padding:0;display:flex;flex-direction:column;gap:10px}
.cards>li{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:10px 14px;overflow-wrap:anywhere}
.bcard{margin:8px 0;padding:8px 12px;border:1px solid var(--line);border-left:4px solid var(--exp);border-radius:8px;background:var(--bg);overflow-wrap:anywhere}
.bcard p{margin:4px 0}.bc-label{font-size:13px;color:var(--muted);font-style:italic}.bcard summary{cursor:pointer;color:var(--accent);padding:4px 0}.bcard ul{margin:4px 0}
.cite{font-size:11px;vertical-align:super;line-height:0}.cite a{text-decoration:none}
.gen{font-size:11px;border:1px solid var(--line);border-radius:6px;padding:0 5px;color:var(--muted);white-space:nowrap}
.fyis>li{list-style:none}
.rest{width:100%;border-collapse:collapse;background:var(--surface);border:1px solid var(--line);font-size:15px}
.rest td:nth-child(2){white-space:nowrap}.rest th,.rest td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
@media (max-width:640px){.rest thead{display:none}.rest,.rest tbody,.rest tr,.rest td{display:block;width:100%}.rest tr{padding:8px 4px;border-bottom:1px solid var(--line)}.rest td{border:0;padding:2px 10px}.rest td::before{content:attr(data-l) ": ";color:var(--muted);font-size:13px}}
/* Stuey look (30 Nov 2026), CSS only: navy header panel, rounded type, turquoise markers, soft panels. Delete this block to go back. */
h1,h2,h3{font-family:ui-rounded,"SF Pro Rounded",Nunito,system-ui,sans-serif;font-weight:800;letter-spacing:-.02em;line-height:1.2}
header{background:#1f2130;color:#f3e9da;border-radius:20px;padding:26px 28px;position:relative;overflow:hidden}
header::after{content:"";position:absolute;right:-90px;bottom:-130px;width:340px;height:340px;border-radius:50%;background:radial-gradient(circle,rgba(6,172,211,.28),transparent 65%);pointer-events:none}
header .chip{color:#e1ccb1;border-color:rgba(225,204,177,.45);background:transparent}header h1{color:#fff;font-size:clamp(26px,4.4vw,36px)}header .muted{color:#e1ccb1}header p{position:relative;z-index:1}
section>h2{padding-left:12px;border-left:4px solid #06acd3}
.acct,.cards>li,.rest{box-shadow:0 8px 28px rgba(31,33,48,.07)}.acct,.cards>li{border-radius:16px}.rest{border-radius:14px;border-collapse:separate;border-spacing:0;overflow:hidden}
.rest th{background:#f5eee2;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
.bcard{border-left-color:#06acd3;border-radius:12px}
.stale{border-left:4px solid var(--bad);background:var(--bad-soft);color:var(--ink);padding:6px 10px;border-radius:8px}
.badge.red::before{content:"";display:inline-block;width:7px;height:7px;margin-right:6px;background:#dc5318;transform:rotate(45deg)}
@media (prefers-color-scheme:dark){header{background:#171925;border:1px solid #3d4158}.acct,.cards>li,.rest{box-shadow:none}.rest th{background:#30344a}}
</style></head><body><main>
<header><h1>This week <span class="muted">as of __DAY__</span> __FICTIONAL__</h1><p class="muted">One page: who to look at first and why. Nothing here is sent to anyone.</p></header>
<section aria-labelledby="h-w" data-only-weekly><h2 id="h-w">Only in this week's plan</h2><p class="muted">Start here: what the daily digest does not have.</p>__ONLY__</section>
<section aria-labelledby="h-a"><h2 id="h-a">This week, in order</h2><p class="muted">Ordered by what needs doing first, not by status: a green account can rank high because its renewal is near.</p>__ORDER__</section>
<section aria-labelledby="h-r"><h2 id="h-r">Renewals in the next 30, 60 and 90 days</h2><p class="muted">Every renewal date on record in the next 90 days, whatever the status, with its open action or "no action".</p>__RENEWALS__</section>
<section aria-labelledby="h-f" data-forecast><h2 id="h-f">Renewal forecast: ARR by month</h2><p class="muted">Worked out by the forecast script from your account list and today's statuses; one CSM's book.</p>__FORECAST__</section>
<section aria-labelledby="h-b"><h2 id="h-b">__BRIEFTITLE__ and your customers</h2>__BRIEF__</section>
<section aria-labelledby="h-fyi"><h2 id="h-fyi">__FYITITLE__</h2><p class="muted">Items from __PHRASE__ that touch none of your customers. Read them for awareness; nothing here is about, or for, any customer.</p>__FYI__</section>
<section aria-labelledby="h-c"><h2 id="h-c">Everyone else</h2>__REST__</section>
<section aria-labelledby="h-d"><h2 id="h-d">What I could not check</h2>__GAP__</section>
__DELIVERY__
</main></body></html>
"""

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    dest, data = build(flag(sys.argv, "--out"))
    print(f"weekly page for {data['date']}: {count_noun(len(data['in_order']), 'account')} in order, {len(data['everyone_else'])} more -> state/weekly/{data['date']}.page.json, {dest.relative_to(ROOT) if dest.is_relative_to(ROOT) else dest}")

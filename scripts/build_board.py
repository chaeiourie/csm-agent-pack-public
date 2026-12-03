#!/usr/bin/env python3
"""The board the CSM opens every day: one self-contained page from today's run.

Usage: python3 scripts/build_board.py [--out site/board.html]

Also writes state/board/<today>.json: everything the page shows (top five, accounts, next steps, renewal context, movement,
glossary) so a front end can read it without parsing the page. The page is rendered from that same data.

Reads actions/queue.json for the top five and each account's next step, drafts/<today>/ for the links, and
Reads state/health/<today>.json (health_status.py), state/health/history.json (one entry per account per run day),
and today's reviewed risk, adoption and expansion signals. Shows the four states with counts; movement since the last
run and over the last seven days; yellow grouped by reason (risk, pending, support, adoption); for each account its
why line, signals with evidence, parked expansion and history; filters by state and reason and a search box.
Each account also shows its direction (worsening, improving, steady, mixed, not assessed) as a small labelled marker and an
inline SVG sparkline of activation_pct (the "spark" values of data/trends/<id>.json; "no trend yet" when not assessed), and a
Direction summary sits beside the counts. The direction never changes the state; with no data/trends/ the board still builds.
The state words come from the status profile when one exists. The page adds no judgement of its own.

A static page cannot write to the repository, so agree / disagree builds a list of
`/feedback <account> is <status> because <reason>` lines ("Copy for Claude") to paste to Claude on the same day: /feedback
shows "I will record: ..." (scripts/feedback_text.py --propose) and records it through scripts/status_feedback.py only once the
CSM says yes (--confirm). Nothing on the page is sent anywhere.
"""
import html, json, re, sys
from datetime import date, timedelta
from common import red_sentence, ROOT, company, today, load_json, read_jsonl, final_signals, flag, vocab
import health_status as H
import plain, battlecard, deliver, brief_match, draft_lib, injection, risk_register, status_override

REASONS = {"risk": "Risk", "risk-pending": "Pending", "support": "Support", "adoption": "Adoption", "champion": "Champion left", "expansion": "Expansion",
           "not-assessed": "Risk not scored", "churned": "Churned", "stale": "Stale, direction unknown"}
YELLOW_BY = ["risk", "risk-pending", "support", "adoption", "champion"]
TONE = {"red": "bad", "yellow": "warn", "green_expansion": "exp", "green": "ok", "not_assessed": "na", None: "none"}
e = lambda s: html.escape(str(s if s is not None else ""), quote=True)

def movement(hist, day):
    """(previous run day, changes since it, transitions in the seven days up to today). Status codes only; words are added at render time."""
    prev = max((r["date"] for v in hist.values() for r in v["runs"] if r["date"] < day), default=None)
    start = (date.fromisoformat(day) - timedelta(days=7)).isoformat()
    since, week = [], []
    for aid, v in hist.items():
        runs = v["runs"]; now = next((r for r in runs if r["date"] == day), None)
        if not now: continue
        assessed = [r for r in runs if r["status"] != "not_assessed"]      # Not assessed is no reading: a move is against the last assessed run (Yellow, Not assessed, Green is a move)
        before = [r for r in assessed if r["date"] < day]
        if prev and now["status"] != "not_assessed" and (not before or before[-1]["status"] != now["status"]):
            since.append({"account_id": aid, "from": before[-1]["status"] if before else None, "from_date": before[-1]["date"] if before else None, "to": now["status"]})
        for a, b in zip(assessed, assessed[1:]):
            if start < b["date"] <= day and a["status"] != b["status"]: week.append({"account_id": aid, "date": b["date"], "from": a["status"], "from_date": a["date"], "to": b["status"]})
    return prev, since, sorted(week, key=lambda m: (m["date"], m["account_id"]), reverse=True)

def signals_for(day):
    out = {}
    for kind in ("risk", "adoption", "expansion"):
        rows = final_signals(kind, day, or_candidates=(kind == "adoption"))[0]
        for s in rows:
            if s.get("status") == "dismissed" or s.get("trigger_id") == "X-NOTE": continue      # an unread note-review row is not yet a signal about the account
            ev = [{**{k: e_.get(k) for k in ("source", "record_id", "date", "quote", "speaker")}, "tool": plain.source_tool(e_.get("source"))} for e_ in s.get("evidence") or []]
            ren = plain.renewal(s["account_id"])
            out.setdefault(s["account_id"], []).append({"kind": kind, "trigger_id": s.get("trigger_id"), "severity": s.get("severity"), "status": s.get("status"), "summary": s.get("summary"),
                                                        "plain": plain.summary(s.get("summary")), "renewal": plain.renewal_text(ren), "evidence_dates": plain.evidence_dates(ev),
                                                        "play": s.get("recommended_play"), "evidence": ev})
    return out

DIR_TONE = {"worsening": "bad", "improving": "ok", "steady": "info", "mixed": "warn", "not assessed": "none"}
DIR_MARK = {"worsening": "↘", "improving": "↗", "steady": "→", "mixed": "↕", "not assessed": "–"}

def trend_of(aid):
    """(direction, why, sparkline svg or None) for one account from its trend file. Nothing is worked out beyond scaling the stored values to the box."""
    d, why = H.trend_info(aid)
    try: tr = load_json(f"data/trends/{aid}.json")
    except (ValueError, OSError): tr = None
    s = ((tr or {}).get("series") or {}).get("activation_pct") or {}
    vals = [v for v in s.get("spark") or [] if isinstance(v, (int, float))]
    if s.get("status") != "assessed" or len(vals) < 2: return d, why, None
    lo, hi, W, Ht = min(vals), max(vals), 80, 22
    if hi - lo < 10:      # a box at least ten points tall, so a steady account draws as a near-flat line and not as a zigzag of rounding noise
        mid = (hi + lo) / 2; lo, hi = mid - 5, mid + 5
    pts = " ".join(f"{i * W / (len(vals) - 1):.1f},{(Ht / 2 if hi == lo else 2 + (Ht - 4) * (hi - v) / (hi - lo)):.1f}" for i, v in enumerate(vals))
    f, l = s.get("first") or {}, s.get("last") or {}
    title = f"{vocab().Live_share} {f.get('value', 'not available')}% on {f.get('date', 'date not available')} to {l.get('value', 'not available')}% on {l.get('date', 'date not available')}"
    return d, why, (f'<svg class="spark" viewBox="0 0 {W} {Ht}" width="{W}" height="{Ht}" role="img" aria-label="{e(title)}"><title>{e(title)}</title>'
                    f'<polyline points="{pts}" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/></svg>')

def spark_values(aid):
    """The activation spark values exactly as stored in the trend file (nothing computed); [] when there is none."""
    try: tr = load_json(f"data/trends/{aid}.json")
    except (ValueError, OSError): tr = None
    return [v for v in (((tr or {}).get("series") or {}).get("activation_pct") or {}).get("spark") or [] if isinstance(v, (int, float))]

def dir_marker(d): return f'<span class="dir {DIR_TONE.get(d, "none")}"><span aria-hidden="true">{DIR_MARK.get(d, "–")}</span> Trend (context only): {e(d)}</span>'
def trend_line(d, svg): return '<span class="trend">' + dir_marker(d) + (svg or ('<span class="muted small">no trend yet</span>' if d == "not assessed" else '')) + '</span>'

WINMARK = '<span class="winmark" title="Good news today">win</span>'
def champion_line(w):
    """Green churn: the account is fine on its numbers but the champion or sponsor has left; the weight is the ARR at stake and its share of the portfolio's ARR."""
    return ("Green churn watch: the champion or sponsor has left" + (f"; {w['arr']:,.0f} {w['currency'] or ''} ARR, {w['share_pct']}% of the portfolio's ARR, derived (number {w['rank']} of the champion-left accounts)" if w.get("share_pct") is not None else "; ARR not available, so not weighed")
            + (f"; renewal in {w['days_to_renewal']} days" if w.get("days_to_renewal") is not None else ""))
WATCHMARK = '<span class="winmark watch" title="Green by the status rules, but several quiet signs from different areas of the relationship">Green, on watch</span>'
INJMARK = '<span class="injmark" title="Text in this account\'s records reads like an instruction to an AI. It was not followed and changed no status.">instruction in the data, not followed</span>'
HELDMARK = '<span class="winmark held" title="Good news, held until the problem on this account is resolved">win, held</span>'
def badge(state, labels): return f'<span class="badge {TONE.get(state, "none")}">{e(labels.get(state, "none (new)") if state else "none (new)")}</span>'

def glossary(labels):
    """One line per term, in the status profile's words. The rules are health_status.py's, stated in plain words."""
    return [(labels["red"], "= act first. " + red_sentence()),
            (labels["yellow"], "= risk band yellow or pending, an open top-priority (P1) ticket, or an open high-severity adoption problem."),
            (labels["green"], "= risk band green and no strong expansion evidence."),
            (labels["green_expansion"], "= risk band green and enough expansion evidence, with something the customer did or said behind it."),
            (labels.get("not_assessed", "Not assessed"), "= risk was not scored for this account in this run, the account has churned, or the usage data it rests on is stale. Never shown as Green; what your file says is listed beside it, labelled derived."),
            ("White glove", "= reviewed every run, bespoke work, nothing is ever sent."),
            ("Scale", "= acted on when a threshold is crossed, within a weekly budget and the send policy.")]

def delivery_strip(day):
    """The Delivery strip with the command sentence moved into a collapsed 'For the log' element."""
    h = deliver.strip_html(day); m = re.search(r"\.\s*(The full list of paths is printed at the end of each run \((python3 scripts/deliver\.py)\)\.)</p>", h)
    if not m: return h
    return h[:m.start()] + f'.</p><details class="log"><summary>For the log</summary><p class="muted" style="font-size:14px">{m.group(1)}</p></details>' + h[m.end():]

def build(out=None):
    day = today().isoformat(); h = load_json(f"state/health/{day}.json")
    if not h: sys.exit(f"STOP: state/health/{day}.json not found. Run python3 scripts/health_status.py first.")
    labels = H.labels(company()); hist = load_json(H.HISTORY, {}); accs = h["accounts"]
    prev, since, week = movement(hist, day); sigs = signals_for(day)
    tr = {aid: trend_of(aid) for aid in accs}
    rplan = load_json(f"state/review_plan/{day}.json") or {}
    def carried_note(aid):
        """Said on the account, so a skipped account is never mistaken for a reviewed one: the day of the full review its decisions come from, and how long nothing changed."""
        e = (rplan.get("accounts") or {}).get(aid)
        if not rplan.get("enabled") or not e or e.get("review"): return ""
        return f"Carried forward, not re-reviewed today: its signals come from the full review of {e.get('last_full_review') or 'not available'}. No record changed for {e.get('idle_days', 'not available')} day(s). The status, quiet-risk watch and risk register were still computed today."
    dcount = {k: sum(1 for a in accs if tr[a][0] == k) for k in H.DIRECTIONS}
    name = lambda aid: accs.get(aid, {}).get("account_name") or hist.get(aid, {}).get("account_name") or aid
    queue = load_json("actions/queue.json") or {}
    queue_ok = queue.get("date") == day
    acts = queue.get("actions", []) if queue_ok else []
    top_n = int((company().get("ranking") or {}).get("daily_digest") or 7)      # the digest's number, from the same config line
    top5 = []; ranked = plain.top_actions(queue if queue_ok else {}, top_n); firsts = []
    for a in ranked:
        if a["account_id"] not in [x["account_id"] for x in firsts]: firsts.append(a)
    for a in firsts:      # ACCOUNTS, each led by its top action; the account's other digest actions follow as short lines (together: the digest's top actions)
        ren = plain.renewal(a["account_id"]); f = plain.files_for(day, a["account_id"])
        top5.append({"rank": a["rank"], "account_id": a["account_id"], "account_name": a["account_name"], "step": plain.verb(a.get("play"), a), "play": a.get("play"),
                     "reason": plain.summary(a["summary"]), "tag": a["trigger_id"], "severity": a["severity"], "rank_reason": a.get("rank_reason"), "renewal_date": ren["date"], "renewal_date_text": ren["date_text"],
                     "days_to_renewal": ren["days"] if ren["days"] is not None else a.get("days_to_renewal"), "renewal": plain.renewal_text(ren),
                     "draft": f["draft"], "draft_label": plain.draft_label(f["draft"]) if f["draft"] else None, "verdict": plain.verdict_text(f["draft"]) if f["draft"] else None,
                     "prep": f["prep"], "plan": f["plan"], "deck": plain.deck_for(day, a["account_id"]), "decks": plain.decks_for(day, a["account_id"]), "action_id": a["action_id"],
                     "also": [{"rank": b["rank"], "step": plain.verb(b.get("play"), b), "reason": plain.summary(b["summary"]), "tag": b["trigger_id"], "action_id": b["action_id"]}
                              for b in ranked if b["account_id"] == a["account_id"] and b is not a]})
    def steps(aid):
        """(next step, also): an open listed win's step leads and the account's action step follows as 'also'; a held win never leads (the account has a live problem)."""
        mine = sorted((a for a in acts if a["account_id"] == aid and a.get("state") == "open"), key=lambda a: a.get("rank") or 10**6)
        act = plain.verb(mine[0].get("play"), mine[0]) if mine else None
        win = next((w for w in wins if w["account_id"] == aid), None)
        if win and win["state"] == "open": return win["step"], (act if act and act != win["step"] else "")
        held_ = sorted((a for a in acts if a["account_id"] == aid and a.get("state") in ("queued", "held", "cooldown")), key=lambda a: a.get("rank") or 10**6)
        none = (f"{held_[0]['state']}: {held_[0]['state_reason']} ({plain.verb(held_[0].get('play'), held_[0])})" if held_ else plain.nothing_needed(aid)) if queue_ok else "not assessed: no ranked action list for today (run python3 scripts/rank_actions.py, then rebuild this page)"      # no queue is a missing source, not "nothing to do"
        if win: return act or none, f"{win['step']} (held)"
        return act or none, ""
    next_step = lambda aid: steps(aid)[0]
    wins = [{"account_id": w["account_id"], "account_name": w["account_name"], "trigger_id": w["trigger_id"], "summary": plain.summary(w["summary"]), "play": w.get("play"),
             "step": plain.verb(w.get("play")), "playbook_found": w.get("playbook_found"), "state": w["state"], "held_reason": plain.win_release(w) if w["state"] == "held" else "",
             "headline": plain.win_headline(w), "to": plain.win_to(w), "also": plain.win_also(w), "held_until": plain.win_release(w) if w["state"] == "held" else "",
             "renewal": w.get("renewal"), "evidence": w.get("evidence") or [], "news": plain.win_news(w), "send_to": plain.win_send_to(w),
             "draft": plain.draft_for(day, w["account_id"], w.get("play")) if w.get("play") else None,
             "release_when": plain.win_release(w) if w["state"] == "held" else ""} for w in (plain.listed_wins(queue) if queue_ok else [])]
    win_state = {}
    for w in wins: win_state.setdefault(w["account_id"], w["state"])             # a win marker only where the Good news panel shows that win
    watch = [{"account_id": w["account_id"], "account_name": w["account_name"], "headline": plain.watch_headline(w, day), "step": plain.watch_step(w), "task": plain.watch_task(w), "since": plain.watch_since(w, day), "to": plain.watch_to(w),
              "reviewed": bool(w.get("reviewed")), "renewal": w.get("renewal"), "evidence": [ev for i in w.get("indicators") or [] for ev in (i.get("evidence") or [])[:1]],
              "indicators": [plain.quiet_words(i) for i in w.get("indicators") or []], "tags": [i["trigger_id"] for i in w.get("indicators") or []], "play": w.get("play"),
              "draft": plain.draft_for(day, w["account_id"], w.get("play")) if w.get("play") else None} for w in (plain.listed_watch(queue) if queue_ok else [])]
    watch_ids = {w["account_id"] for w in watch}; watch_step_by = {w["account_id"]: w["step"] for w in watch}
    def with_watch(aid, nxt, also):
        """The watch task shown with the account's own next step, so the CSM sees which task is theirs: it leads when nothing else is open."""
        ws = watch_step_by.get(aid)
        if not ws: return nxt, also
        if nxt == "Nothing needed" or nxt.startswith("No contact for "): return f"{ws} (on watch)", also
        return nxt, (also + "; " if also else "") + f"{ws} (on watch)"
    cards_by_account = battlecard.for_day(day)      # the sentinel's battle card text, word for word, next to each account the card touches
    inj_all = injection.notices(day); inj_by = {}
    for n_ in inj_all: inj_by.setdefault(n_["account_id"], []).append(n_)
    ovs = status_override.from_health(h, day)      # the CSM's own calls, beside the computed status
    def acct(aid, v):
        sg = sigs.get(aid, []); ren = plain.renewal(aid)
        return {"name": v["account_name"], "segment": v["segment"], "status": v["status"], "reasons": v["reasons"], "why": [plain.why(w, sg) for w in v["why"]] + ([champion_line(v["champion_watch"])] if v.get("champion_watch") else []), "risk_band": v.get("risk_band"),
                "call": ovs.get(aid), "call_text": status_override.beside(v["status"], ovs[aid], labels) if aid in ovs else "", "call_line": status_override.line(v["status"], ovs.get(aid), labels), "tuned": status_override.tuning_text(aid, v["status"]),
                "risk_score": v.get("risk_score"), "expansion_points": v.get("expansion_points"), "expansion_parts": v.get("expansion_parts") or [],
                "expansion_word": "enough evidence" if v["status"] == "green_expansion" else ("some, not enough yet" if v.get("expansion_points") else "none"),
                "parked": ({**v["parked_expansion"], "note": plain.summary(v["parked_expansion"].get("note"))} if v.get("parked_expansion") else None),
                "next_step": with_watch(aid, *steps(aid))[0], "also_step": with_watch(aid, *steps(aid))[1], "deck": plain.deck_for(day, aid), "decks": plain.decks_for(day, aid), "renewal": ren, "renewal_text": plain.renewal_text(ren),
                "watch": aid in watch_ids, "battle_cards": cards_by_account.get(aid, []), "wins": (v.get("wins") or []) if aid in win_state else [], "win_state": win_state.get(aid), "direction": tr[aid][0], "direction_why": tr[aid][1], "spark": spark_values(aid), "trend_html": trend_line(tr[aid][0], tr[aid][2]), "signals": sg, "carried": carried_note(aid), "quiet": plain.quiet_notes(aid), "injections": [{**n_, "line": injection.line(n_)} for n_ in inj_by.get(aid, [])], "history": [r for r in hist.get(aid, {}).get("runs", [])][-10:]}
    dc = load_json("state/data_checks.json") or {}
    dchecks = dc.get("checks") or [] if dc.get("date") == day else []
    fyi_rep, fyi_status = brief_match.load_report(day)
    fyi = battlecard.fyi(fyi_rep) if fyi_rep and fyi_rep.get("date") == day else []
    unreviewed = [k for k in ("risk", "expansion") if not (ROOT / f"signals/{k}/{day}.jsonl").is_file()]      # a kind with no reviewed file: its empty list means "not read", not "none"
    data = {"day": day, "unreviewed": unreviewed, "labels": labels, "fyi": fyi, "fyi_title": battlecard.FYI_TITLE, "fyi_label": battlecard.FYI_LABEL, "reasons": REASONS, "order": H.ORDER, "glossary": glossary(labels), "top5": top5, "top_n": sum(1 + len(t["also"]) for t in top5), "wins": wins, "watch": watch, "order_note": (queue.get("order_note") or "") if queue_ok else "",
            "top5_note": "" if queue_ok else "not available: no ranked action list for today (run scripts/rank_actions.py)",
            "counts": {st: sum(v["status"] == st for v in accs.values()) for st in H.ORDER}, "notes": h.get("notes") or [],
            "movement": {"previous_run": prev, "since": since, "week": week},
            "accounts": {aid: acct(aid, v) for aid, v in accs.items()}}
    if dchecks: data["data_checks"] = dchecks
    reg, reg_note = risk_register.current(day); data["risk_register"] = reg or {"date": day, "rows": [], "counts": None, "note": reg_note}

    def item(aid, v):
        rs = " ".join(v["reasons"])
        return (f'<button class="item" type="button" data-account="{e(aid)}" data-state="{e(v["status"])}" data-reasons="{e(rs)}" data-q="{e((v["account_name"] + " " + v["segment"]).lower())}" aria-pressed="false">'
                f'<b>{e(v["account_name"])}{(HELDMARK if data["accounts"][aid]["win_state"] == "held" else WINMARK) if v.get("wins") else ""}{WATCHMARK if data["accounts"][aid]["watch"] else ""}{INJMARK if data["accounts"][aid]["injections"] else ""}</b><span>{badge(v["status"], labels)}{(" <small>" + e(data["accounts"][aid]["call_text"]) + "</small>") if data["accounts"][aid]["call"] else ""}{(" <small>" + e(data["accounts"][aid]["tuned"]) + "</small>") if data["accounts"][aid]["tuned"] else ""} {e(v["segment"].replace("_", " "))}{" · " + e(", ".join(REASONS.get(r, r) for r in v["reasons"])) if v["reasons"] else ""}</span>'
                f'<span class="why">{e(data["accounts"][aid]["why"][0] if v["why"] else "")}</span>{trend_line(tr[aid][0], tr[aid][2])}'
                f'<span class="next"><small>Next step</small> {e(data["accounts"][aid]["next_step"])}</span>'
                + (f'<span class="also"><small>Also</small> {e(data["accounts"][aid]["also_step"])}</span>' if data["accounts"][aid]["also_step"] else "") + '</button>')
    cov = next((v.get("coverage") for v in accs.values() if v.get("coverage")), None)
    def cov_tail(st): return f" · {cov['text']}" if cov and st in H.GREENS else ""      # coverage beside every Green: "Green · 6 of 58 checks available with this data"
    groups = []
    for st in H.ORDER:
        mine = sorted(((a, v) for a, v in accs.items() if v["status"] == st), key=lambda kv: kv[1]["account_name"])
        if st == "yellow":   # grouped by its first reason; the reason filter finds an account under any of its reasons
            subs = [(r, [(a, v) for a, v in mine if next((x for x in YELLOW_BY if x in v["reasons"]), "other") == r]) for r in YELLOW_BY + ["other"]]
            body = "".join(f'<div class="sub" data-grp><h4>{e(labels[st])} · {e(REASONS.get(r, "Other"))} <small>{len(xs)}</small></h4>{"".join(item(a, v) for a, v in xs)}</div>' for r, xs in subs if xs)
        else: body = "".join(item(a, v) for a, v in mine)
        none_today = '<p class="empty">None today.</p>'
        groups.append(f'<div class="grp" data-grp><h3>{badge(st, labels)} <small>{len(mine)}{cov_tail(st)}</small></h3>{body or none_today}</div>')
    counts = "".join(f'<button class="tile {TONE[st]}" type="button" data-set-state="{st}"><b>{sum(v["status"] == st for v in accs.values())}</b><span>{e(labels[st])}{e(cov_tail(st))}{(" (" + str(sum(1 for v in accs.values() if v["status"] == st and v.get("watch"))) + " on watch)") if any(v["status"] == st and v.get("watch") for v in accs.values()) else ""}</span></button>' for st in H.ORDER)
    dirs = "".join(f'<span class="chip dir {DIR_TONE[k]}">{DIR_MARK[k]} {e(k)} <b>{dcount[k]}</b></span>' for k in H.DIRECTIONS)
    yel = [a for a, v in accs.items() if v["status"] == "yellow"]
    by_reason = "".join(f'<button class="tab" type="button" data-set-reason="{r}">{e(REASONS[r])} <b>{sum(r in accs[a]["reasons"] for a in yel)}</b></button>' for r in YELLOW_BY)
    def moves(ms, kind, empty):
        if not ms: return f'<p class="empty">{e(empty)}</p>'
        return "<ul class=\"moves\">" + "".join(
            f'<li data-move="{kind}" data-account="{e(m["account_id"])}" data-from="{e(m["from"] or "")}" data-to="{e(m["to"])}">'
            f'<button class="link" type="button" data-open="{e(m["account_id"])}">{e(name(m["account_id"]))}</button>'
            f'<span class="path">{badge(m["from"], labels)}<span aria-hidden="true">→</span><span class="sr">became</span>{badge(m["to"], labels)}</span>'
            f'<span class="muted small">{e(m.get("date") or day)}{" (from " + e(m["from_date"]) + ")" if m.get("from_date") else ""}</span></li>' for m in ms) + "</ul>"
    since_html = moves(since, "since", "No account changed state since the last run.") if prev else '<p class="empty">No earlier run on record: movement starts with the next run.</p>'
    week_html = moves(week, "week", "No account changed state in the last seven days.")
    ci = H.coverage_info()
    notes = "".join(f'<li>{e(n)}</li>' for n in (h.get("notes") or []) + ([f"Coverage: {ci['text']} ({ci['full']} in full, {ci['limited']} with limits); every Green rests on these only."] + [f"{r['text']}. {r['action']}" for r in ci["reasons"]] if ci else []))
    dc_html = ('<h3>Data checks</h3><ul class="notes">' + "".join(f'<li>{e(c["text"])} (fix in: {e(c["fix_in"])})</li>' for c in dchecks) + '</ul>') if dchecks else ""
    opts = "".join(f'<option value="{st}">{e(labels[st])}</option>' for st in H.ORDER)
    ropts = "".join(f'<option value="{r}">{e(l)}</option>' for r, l in REASONS.items())
    fictional = (company() or {}).get("profile") == "dummy"
    def top_li(t):
        links = [f'<a href="../{e(t[k])}">{e(t["draft_label"] if k == "draft" else lbl)}</a>' + (f' <span class="verdict" data-verdict="{e(t["verdict"])}">({e(t["verdict"])})</span>' if k == "draft" and t["verdict"] else "")
                 for k, lbl in (("draft", "Draft email"), ("prep", "Prep sheet"), ("plan", "Plan")) if t.get(k)]
        links += [f'<a href="../{e(k["pptx"])}" data-deck="1" data-deck-ready="{1 if k["ready"] else 0}">{e(k["label"])}</a>' for k in t.get("decks") or []] or ([f'<a href="../{e(t["deck"])}" data-deck="1">Deck</a>'] if t.get("deck") else [])
        ren = e(t["renewal"])
        more = "".join(f'<div class="t-also small"><b>{e(b["step"])}</b>: {e(b["reason"])} <span class="tag" title="trigger code">{e(b["tag"])}</span></div>' for b in t["also"])
        return (f'<li data-top="{e(t["account_id"])}"><div class="t-main"><b>{e(t["step"])}</b> <span class="t-for">for</span> <button class="link" type="button" data-open="{e(t["account_id"])}">{e(t["account_name"])}</button></div>'
                f'<div class="t-why">{e(t["reason"])}</div>{more}'
                f'<div class="t-meta small muted"><span>{ren}</span><span class="t-files">{" · ".join(links) if links else "no draft yet"}</span><span class="tag" title="trigger code">{e(t["tag"])}</span></div></li>')
    top_html = (f'<p class="muted">{e(data["order_note"])}.</p>' if data["order_note"] else "") + (f'<ol class="top5">{"".join(top_li(t) for t in top5)}</ol>' if top5 else f'<p class="empty">{e(data["top5_note"] or "Nothing open in the digest today.")}</p>')
    def reg_li(r):
        mr = r["main_risk"]; due = (r["due"] or "not set") + (" (date has passed)" if r["due_passed"] else "")
        return (f'<li data-register="{e(r["account_id"])}" data-stale="{"true" if r["stale"] else "false"}"><div class="t-main"><button class="link" type="button" data-open="{e(r["account_id"])}">{e(r["account_name"])}</button>'
                f' {badge(r["status"], labels)}' + (f' <span class="winmark held">stale: {e(r["stale_reason"])}</span>' if r["stale"] else "") + '</div>'
                f'<div class="t-why">{"Main risk: " + e(mr["trigger_id"]) + " " + e(mr["severity"]) + ": " + e(mr["summary"]) if mr else "Main risk: not available (no open risk signal on record)"}'
                + (f' <span class="muted small">Evidence: {e("; ".join(mr["evidence"]) or "not available")}</span>' if mr else "") + '</div>'
                f'<div class="t-meta small muted"><span>Risk band {e(r["risk_band"] or "not available")}</span><span>ARR {e(r["arr"]["text"])}</span><span>{e(r["renewal_text"])}</span><span>CRM forecast: {e(r["forecast_category"])}</span></div>'
                f'<div class="t-meta small muted"><span>Owner: {e(r["owner"] or "not set")}</span><span>Plan: {e(r["plan"] or "not set")}</span><span>Due: {e(due)}</span>'
                f'<span>Last update: {e(r["last_update"] or "none")}</span></div></li>')
    reg_html = (f'<section class="stack" aria-labelledby="h-reg"><h2 id="h-reg">Renewal risk register</h2><p class="muted small">Accounts that need a named recovery plan. Owner, plan and due date are your own entries (python3 scripts/risk_register.py update). It never changes a state and sends nothing.</p>'
                f'<p class="small"><b>{e(risk_register.count_line(reg))}</b></p>' + (f'<ul class="top5">{"".join(reg_li(r) for r in reg["rows"])}</ul>' if reg and reg["rows"] else "") + '</section>') if reg else \
               f'<section class="stack" aria-labelledby="h-reg"><h2 id="h-reg">Renewal risk register</h2><p class="empty">{e(risk_register.count_line(None, reg_note))}</p></section>'
    draft_html = lambda w: ('<a href="../' + e(w["draft"]) + '">' + e(w["draft"]) + '</a>') if w["draft"] else "none yet"
    good_li = lambda w: (f'<li data-win="{e(w["account_id"])}" data-win-state="{e(w["state"])}"><div class="t-main"><b>{e(w["account_name"])}</b>: {e(w["headline"])}'
                         + (' <span class="winmark held">held</span>' if w["state"] == "held" else "") + '</div>'
                         + (f'<div class="t-meta small muted"><span class="held">Held until: {e(w["held_until"])}</span></div>' if w["held_until"] else "")
                         + f'<div class="t-meta small muted"><span>Next: {e(w["step"])}</span><span>To: {e(w["to"])}</span><span>Draft: {draft_html(w)}</span>'
                         + (f'<span>Also: {e(w["also"])}</span>' if w["also"] else "") + '</div>'
                         f'<details class="log small muted"><summary>For the log</summary><span class="tag" title="trigger code">{e(w["trigger_id"])}</span> play {e(w["play"] or "none")}</details></li>')
    good_html = (f'<section class="stack" aria-labelledby="h-good"><h2 id="h-good">Good news</h2><p class="muted small">Progress worth a word to the customer. It never changes an account\'s state.</p>'
                 f'<ul class="top5 wins">{"".join(good_li(w) for w in wins)}</ul></section>') if wins else ""
    watch_li = lambda w: (f'<li data-watch="{e(w["account_id"])}"><div class="t-main"><b>{e(w["account_name"])}</b>: {e(w["headline"])}'
                          + ('' if w["reviewed"] else ' <span class="winmark held">not reviewed yet</span>') + '</div>'
                          + f'<div class="t-meta small muted"><span>{e(w["task"])}</span>' + (f'<span>{e(w["since"])}</span>' if w["since"] else '') + f'<span>To: {e(w["to"])}</span><span>Draft: {draft_html(w)}</span></div></li>')
    good_html += (f'<section class="stack" aria-labelledby="h-watch"><h2 id="h-watch">Green, on watch</h2><p class="muted small">Green by the status rules, with several quiet signs from different areas of the relationship. The watch weight is a separate count and never adds to the risk score. It never changes an account\'s state and is not counted against the action budget.</p>'
                  f'<ul class="top5 wins">{"".join(watch_li(w) for w in watch)}</ul></section>') if watch else ""
    def inj_li(n_):
        return (f'<li data-inj="{e(n_["account_id"])}"><div class="t-main"><button class="link" type="button" data-open="{e(n_["account_id"])}">{e(n_["account_name"])}</button>: '
                f'{e(injection.line(n_))}</div></li>')
    inj_html = (f'<section class="stack" aria-labelledby="h-inj"><h2 id="h-inj">Possible injected instructions</h2><p class="muted small">Text in your data that reads like an order to an AI. '
                f'The system did not follow it and it changed no status or score. Check the record at its source.</p><ul class="top5">{"".join(inj_li(n_) for n_ in inj_all)}</ul></section>') if inj_all else ""
    gloss = "".join(f'<li><b>{e(k)}</b> {e(t)}</li>' for k, t in data["glossary"])
    cs = lambda t, b: battlecard.cite_html(t, b.get("source_map"))
    def fyi_li(b):
        gen = " <span class=\"chip\" title=\"filled from a template\">generic</span>" if "why_it_matters" in (b.get("generic") or []) else ""
        return (f'<li class="bcard" data-fyi="{e(b["id"])}"><p><span class="chip">{e(b["kind"])}</span> <b>{e(b["vendor"])}</b>: {e(b["title"])}</p>'
                f'<p><b>Why it matters:</b> {cs(b["why_it_matters"], b) if b.get("why_it_matters") else "not available"}{gen}</p>'
                f'<details><summary>Customer question, talk track and next step</summary><p><b>Customer question:</b> {cs(b["customer_question"], b) if b.get("customer_question") else "not available"}</p>'
                f'<p><b>Talk track:</b> {cs(b["talk_track"], b) if b.get("talk_track") else "not available"}</p>'
                f'<p><b>Counter-arguments:</b> {" | ".join(cs(x, b) for x in b["counter_arguments"]) if b.get("counter_arguments") else "not available"}</p>'
                f'<p><b>Next step:</b> {cs(b["next_step"], b) if b.get("next_step") else "not available"}</p></details></li>')
    nb = plain.brief_not_assessed()
    fyi_html = (f'<ul class="stack fyil" style="list-style:none;padding:0;margin:0">{"".join(fyi_li(b) for b in fyi)}</ul>' if fyi else
                (f'<p class="empty">{e(nb)}</p>' if nb else
                 ('<p class="empty">Nothing in this week\'s brief falls outside your accounts.</p>' if fyi_rep and fyi_rep.get("date") == day else
                  '<p class="empty">brief: not assessed (no brief match for today: ask me to match the brief to your accounts)</p>')))
    page = (PAGE.replace("__TOPN__", str(data["top_n"])).replace("__TOP5__", top_html).replace("__REGISTER__", reg_html).replace("__GOOD__", good_html + inj_html).replace("__GLOSS__", gloss).replace("__DELIVERY__", delivery_strip(day)).replace("__DIRS__", dirs).replace("__DAY__", e(day)).replace("__ASOF__", e(draft_lib.fmt_date(day))).replace("__N__", str(len(accs))).replace("__COUNTS__", counts).replace("__BYREASON__", by_reason)
            .replace("__FYITITLE__", e(battlecard.FYI_TITLE)).replace("__FYILABEL__", e(battlecard.FYI_LABEL)).replace("__FYI__", fyi_html).replace("__PREV__", e(prev or "none")).replace("__SINCE__", since_html).replace("__WEEK__", week_html).replace("__GROUPS__", "".join(groups))
            .replace("__OPTS__", opts).replace("__ROPTS__", ropts).replace("__NOTES__", (f'<ul class="notes">{notes}</ul>' if notes else "") + dc_html)
            .replace("__FICTIONAL__", '<span class="chip">Fictional data</span>' if fictional else ('<span class="chip">Your list, demo set-up: wording, thresholds and competitors are the demo\'s until /setup</span>' if (company() or {}).get("profile") == "quick_start" else ""))
            .replace("__DATA__", json.dumps(data).replace("</", "<\\/")))
    import run_status; page = page.replace("<body>", "<body>" + run_status.banner_html(day), 1)      # WI-03: a failure, staleness or stop leads the board
    jp = ROOT / f"state/board/{day}.json"; jp.parent.mkdir(parents=True, exist_ok=True); jp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    dest = ROOT / (out or "site/board.html"); dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(page, encoding="utf-8")
    return dest, day, len(accs), prev, since, week

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%22-4%20-4%20288%20240%22%3E%3Cstyle%3E%40media%20%28prefers-color-scheme%3Adark%29%7B.k%7Bfill%3A%23fff%7D%7D%3C%2Fstyle%3E%3Cdefs%3E%3CclipPath%20id%3D%22s%22%3E%3Cpath%20d%3D%22M172%203C205%203%20242%2022%20245%2078C247%20128%20228%20170%20195%20200C166%20228%20126%20232%2092%20218C52%20204%2018%20188%204%20173C3%20168%207%20165%2014%20163C48%20156%2086%20142%20100%20105C104%2092%2099%2070%20106%2048C116%2018%20141%203%20172%203Z%22%2F%3E%3C%2FclipPath%3E%3C%2Fdefs%3E%3Cpath%20class%3D%22k%22%20d%3D%22M172%203C205%203%20242%2022%20245%2078C247%20128%20228%20170%20195%20200C166%20228%20126%20232%2092%20218C52%20204%2018%20188%204%20173C3%20168%207%20165%2014%20163C48%20156%2086%20142%20100%20105C104%2092%2099%2070%20106%2048C116%2018%20141%203%20172%203Z%22%20fill%3D%22%231F2130%22%2F%3E%3Cg%20clip-path%3D%22url%28%23s%29%22%3E%3Ccircle%20cx%3D%22234%22%20cy%3D%22216%22%20r%3D%2282%22%20fill%3D%22%23E1CCB1%22%2F%3E%3C%2Fg%3E%3Cpath%20d%3D%22M65%20158L106%20101C128%20100%20142%20118%20139%20136C136%20158%20100%20175%2065%20158Z%22%20fill%3D%22%2306ACD3%22%2F%3E%3Cpath%20d%3D%22M236%2042L275%2054C278%2056%20277%2059%20274%2061L244%2079Z%22%20fill%3D%22%23E1CCB1%22%2F%3E%3Ccircle%20cx%3D%22190%22%20cy%3D%2258%22%20r%3D%2214%22%20fill%3D%22%2306ACD3%22%2F%3E%3C%2Fsvg%3E" type="image/svg+xml"><title>Account board</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;600&family=JetBrains+Mono:wght@400;500&display=swap">
<style>
:root{
  --bg:#ffffff; --surface:#ffffff; --sunk:#f5eee2; --ink:#1f2130; --muted:#655f55; --line:#e1ccb1;
  --accent:#1f2130; --accent-ink:#ffffff; --accent-soft:#f1e7d6;
  --ok:#18794e; --ok-soft:#e2f3ea; --warn:#8f5a00; --warn-soft:#fbefd7; --bad:#b8430f; --bad-soft:#fbe8db; --info:#0b6f8a; --info-soft:#d8eef4; --na:#5d5f6b; --na-soft:#ececef;
  --display:"Space Grotesk",system-ui,sans-serif; --body:"Inter",system-ui,sans-serif; --mono:"JetBrains Mono",ui-monospace,Menlo,monospace;
}
@media (prefers-color-scheme: dark){ :root:not([data-theme="light"]){
  --bg:#1f2130; --surface:#272a3d; --sunk:#30344a; --ink:#f3e9da; --muted:#b9ae9e; --line:#3d4158;
  --accent:#e1ccb1; --accent-ink:#1f2130; --accent-soft:#2f3350;
  --ok:#5fd09a; --ok-soft:#173327; --warn:#f0b95a; --warn-soft:#3a2c12; --bad:#f2845a; --bad-soft:#3a2c33; --info:#8fd3e6; --info-soft:#1c3447; --na:#c3c5d0; --na-soft:#363a4f; color-scheme:dark } }
:root[data-theme="dark"]{
  --bg:#1f2130; --surface:#272a3d; --sunk:#30344a; --ink:#f3e9da; --muted:#b9ae9e; --line:#3d4158;
  --accent:#e1ccb1; --accent-ink:#1f2130; --accent-soft:#2f3350;
  --ok:#5fd09a; --ok-soft:#173327; --warn:#f0b95a; --warn-soft:#3a2c12; --bad:#f2845a; --bad-soft:#3a2c33; --info:#8fd3e6; --info-soft:#1c3447; --na:#c3c5d0; --na-soft:#363a4f; color-scheme:dark }
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--body);font-size:15px;line-height:1.55}
.wrap{max-width:1080px;margin:0 auto;padding-block:28px 64px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:flex;flex-direction:column;gap:32px}
h1,h2,h3,h4{font-family:var(--display);font-weight:600;text-wrap:balance;margin:0;line-height:1.2}
h1{font-size:clamp(26px,4vw,36px)} h2{font-size:21px} h3{font-size:16px} h4{font-size:13px;color:var(--muted);font-weight:500}
p{margin:0;max-width:70ch} small{color:var(--muted);font-weight:500}
.stack{display:flex;flex-direction:column;gap:14px} .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:999px;padding:3px 10px;font-size:12.5px;color:var(--muted);background:var(--surface);white-space:nowrap}
.winmark{display:inline-block;margin-left:6px;font-size:11px;font-weight:500;padding:0 6px;border-radius:999px;border:1px solid var(--line);background:var(--sunk);color:var(--ink);vertical-align:middle}
.held{color:var(--muted);font-style:italic}
.injmark{display:inline-block;margin-left:6px;font-size:11px;font-weight:500;padding:0 6px;border-radius:999px;border:1px solid var(--warn);background:var(--warn-soft);color:var(--warn);vertical-align:middle}
.tag{display:inline-block;font-family:var(--mono);font-size:11.5px;padding:1px 6px;border-radius:4px;background:var(--sunk);color:var(--ink);overflow-wrap:anywhere}
.ok{background:var(--ok-soft);color:var(--ok)} .warn{background:var(--warn-soft);color:var(--warn)} .bad{background:var(--bad-soft);color:var(--bad)} .info{background:var(--info-soft);color:var(--info)}
.exp{background:var(--accent-soft);color:var(--accent)} .none{background:var(--sunk);color:var(--muted)} .na{background:var(--na-soft);color:var(--na)}
.badge{display:inline-block;font-size:12px;font-weight:600;padding:1px 8px;border-radius:999px;white-space:nowrap;border:1px solid currentColor}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:10px;min-width:0} .pad{padding:16px}
button{font:inherit;color:inherit;cursor:pointer}
.tiles{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}
.tile{all:unset;box-sizing:border-box;cursor:pointer;border-radius:10px;padding:12px 14px;display:flex;flex-direction:column;gap:2px;border:1px solid var(--line);min-width:0}
.tile b{font-family:var(--display);font-size:30px;line-height:1.1} .tile span{font-size:13px;font-weight:600;overflow-wrap:anywhere}
.tile[aria-pressed="true"]{outline:2px solid currentColor;outline-offset:1px}
.tile.bad{background:var(--bad-soft);color:var(--bad)} .tile.warn{background:var(--warn-soft);color:var(--warn)} .tile.exp{background:var(--accent-soft);color:var(--accent)} .tile.ok{background:var(--ok-soft);color:var(--ok)} .tile.na{background:var(--na-soft);color:var(--na)}
.tabs{display:flex;flex-wrap:wrap;gap:6px}
.tab{all:unset;box-sizing:border-box;cursor:pointer;padding:5px 12px;border:1px solid var(--line);border-radius:999px;font-size:13px;background:var(--surface)}
.tab[aria-pressed="true"]{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}
.moves{list-style:none;margin:0;padding:0;display:flex;flex-direction:column}
.moves li{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line)} .moves li:last-child{border-bottom:0}
.path{display:inline-flex;gap:6px;align-items:center}
.link{all:unset;cursor:pointer;color:var(--accent);font-weight:600;text-decoration:underline;text-underline-offset:2px}
.tools{display:flex;flex-wrap:wrap;gap:8px} .tools label{display:flex;flex-direction:column;gap:2px;font-size:12px;color:var(--muted);flex:1 1 160px;min-width:0}
input,select,textarea{font:inherit;font-size:14px;color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:7px 10px;min-width:0;width:100%}
.pick{display:grid;grid-template-columns:330px minmax(0,1fr);gap:0}
.pick>.list{border-right:1px solid var(--line);display:flex;flex-direction:column;max-height:760px;overflow:auto}
.grp>h3,.sub>h4{padding:10px 14px 6px;display:flex;gap:8px;align-items:center;position:sticky;top:0;background:var(--surface);z-index:1}
.sub>h4{padding-left:22px}
.item{all:unset;box-sizing:border-box;cursor:pointer;padding:9px 14px;border-bottom:1px solid var(--line);display:flex;flex-direction:column;gap:3px;width:100%}
.item:hover{background:var(--sunk)} .item[aria-pressed="true"]{background:var(--accent-soft);box-shadow:inset 3px 0 0 var(--accent)}
.item:focus-visible,.tab:focus-visible,.tile:focus-visible,.link:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.item b{font-weight:600;font-size:14px} .item span{font-size:12.5px;color:var(--muted)} .item .why{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.item.picked b::after{content:" · not saved yet";font-weight:500;font-size:11.5px;color:var(--accent)}
.body{padding:16px;display:flex;flex-direction:column;gap:12px;min-width:0}
.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}
.kv div{background:var(--sunk);border-radius:8px;padding:8px 10px;min-width:0}
.kv small{display:block;font-size:11.5px;letter-spacing:.03em;text-transform:uppercase} .kv b{font-weight:600;font-size:14px;overflow-wrap:anywhere}
.sig{border:1px solid var(--line);border-radius:8px;padding:10px 12px;display:flex;flex-direction:column;gap:6px;min-width:0}
.sig .head{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.bcard{border:1px solid var(--line);border-left:4px solid var(--exp);border-radius:8px;padding:8px 12px;overflow-wrap:anywhere}
.cite{font-size:11px;vertical-align:super;line-height:0}.cite a{text-decoration:none}
.bcard p{margin:4px 0}.bcard .bc-label{font-size:13px;color:var(--muted);font-style:italic}.bcard summary{cursor:pointer;color:var(--accent);padding:4px 0}.bcard ul{margin:4px 0;padding-left:20px}
.quote{font-size:13px;color:var(--muted);border-left:2px solid var(--line);padding-left:10px;overflow-wrap:anywhere}
.note{border-left:3px solid var(--accent);background:var(--accent-soft);padding:10px 12px;border-radius:0 8px 8px 0;font-size:14px}
ul.why{margin:0;padding-left:20px} .notes{margin:0;padding-left:20px;font-size:13.5px;color:var(--muted)}
pre{font-family:var(--mono);font-size:12.5px;background:var(--sunk);padding:12px;border-radius:8px;overflow-x:auto;margin:0;white-space:pre-wrap;overflow-wrap:anywhere}
.btn{border:1px solid var(--line);background:var(--surface);border-radius:8px;padding:6px 12px;font-size:13.5px} .btn.primary{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}
.btn:disabled{opacity:.5;cursor:default}
.callbar{position:fixed;left:0;right:0;bottom:0;z-index:30;display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:center;padding:10px 16px;background:var(--surface);border-top:2px solid var(--accent)} .callbar[hidden]{display:none} body.has-calls{padding-bottom:84px}
.fb{display:grid;grid-template-columns:auto auto minmax(0,1fr) auto;gap:8px;align-items:center}
.muted{color:var(--muted)} .small{font-size:13px} .empty{color:var(--muted);font-size:14px;padding:6px 14px}
.trend{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center;min-width:0} .dir{display:inline-block;font-size:12px;font-weight:600;border-radius:999px;padding:0 8px;white-space:nowrap}
.spark{color:var(--muted);max-width:100%;flex:none}
.item .dir.bad{color:var(--bad)} .item .dir.ok{color:var(--ok)} .item .dir.warn{color:var(--warn)} .item .dir.info{color:var(--info)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
[hidden]{display:none!important}
.top5{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:8px;counter-reset:t}
.top5 li{counter-increment:t;background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:10px 14px 10px 44px;position:relative;display:flex;flex-direction:column;gap:2px;min-width:0}
.top5 li::before{content:counter(t);position:absolute;left:12px;top:9px;width:22px;height:22px;border-radius:50%;background:var(--accent);color:var(--accent-ink);font:600 13px var(--display);display:flex;align-items:center;justify-content:center}
.top5.wins li::before{content:"+"}
.t-main{font-size:15px;overflow-wrap:anywhere} .t-for{color:var(--muted)} .t-why{font-size:14px;overflow-wrap:anywhere}
.t-also{color:var(--muted);overflow-wrap:anywhere;padding-left:10px;border-left:2px solid var(--line)} .t-meta{display:flex;flex-wrap:wrap;gap:2px 14px;align-items:center}
.item .also{color:var(--muted);font-size:12.5px} .item .also small{text-transform:uppercase;font-size:10.5px;letter-spacing:.04em;margin-right:4px} details.log summary{cursor:pointer}
.item .next{color:var(--ink);font-weight:500} .item .next small{text-transform:uppercase;font-size:10.5px;letter-spacing:.04em;margin-right:4px}
.glossary ul{margin:0;padding-left:18px;font-size:13.5px;color:var(--muted);display:flex;flex-direction:column;gap:2px} .glossary h2{font-size:15px}
.sig .renew{font-size:12.5px;color:var(--muted)}
@media (max-width:760px){ .pick{grid-template-columns:1fr} .pick>.list{border-right:0;border-bottom:1px solid var(--line);max-height:none;overflow:visible} .tiles{grid-template-columns:repeat(2,minmax(0,1fr))} .fb{grid-template-columns:1fr 1fr} .fb input{grid-column:1/-1} }
</style></head><body>
<div class="wrap">
  <header class="stack">
    <div class="row">__FICTIONAL__<span class="chip">Run date __DAY__</span><span class="chip">__N__ accounts</span><span class="chip">Read only: nothing on this page is sent</span></div>
    <h1>Account board</h1>
    <p class="muted">Renewal dates and days to renewal are as of __ASOF__, the run date. Every account's state from today's run, what moved, and why. The states come from the risk band and the reviewed signals; no agent chose them. Pick an account to see its evidence and record whether you agree.</p>
    __NOTES__
  </header>
  <section class="stack" aria-labelledby="h-top"><h2 id="h-top">Today's top __TOPN__</h2>__TOP5__</section>
  __REGISTER__
  __GOOD__
  <section class="stack" aria-labelledby="h-states"><h2 id="h-states">Today</h2><div class="tiles">__COUNTS__</div>
    <div class="row"><span class="small muted">Yellow by reason:</span><div class="tabs">__BYREASON__</div></div>
    <div class="row"><span class="small muted">Trend, context only (beside the state, never changing it):</span>__DIRS__</div></section>
  <section class="stack" aria-labelledby="h-fyi"><h2 id="h-fyi">__FYITITLE__</h2><p class="muted small">__FYILABEL__</p>__FYI__</section>
  <section class="stack" aria-labelledby="h-move"><h2 id="h-move">Movement</h2>
    <div class="grid2"><div class="panel pad stack"><h3>Since the last run <small>(__PREV__)</small></h3>__SINCE__</div>
    <div class="panel pad stack"><h3>Last 7 days</h3>__WEEK__</div></div></section>
  <section class="stack" aria-labelledby="h-acc"><h2 id="h-acc">Accounts</h2>
    <div class="tools"><label>Search<input id="q" type="search" placeholder="Account name or segment" autocomplete="off"></label>
      <label>State<select id="fs"><option value="">All states</option>__OPTS__</select></label>
      <label>Reason<select id="fr"><option value="">All reasons</option>__ROPTS__</select></label></div>
    <p class="small muted" id="shown" aria-live="polite"></p>
    <div class="panel pick"><div class="list" id="list" role="group" aria-label="Accounts">__GROUPS__</div>
      <div class="body" id="detail" tabindex="-1"><p class="muted">Pick an account to see why it is in its state, the signals behind it and any parked expansion.</p></div></div></section>
  <section class="stack" aria-labelledby="h-fb"><h2 id="h-fb">Your calls</h2>
    <div class="panel pad stack"><p class="small"><b>Nothing here is saved yet.</b> This page cannot write anything: a call you pick waits in this browser until you paste it to Claude, and Claude saves it (for __DAY__). Use "Copy for Claude" in the bar, paste into Claude: Claude shows what it will record, and it is recorded only once you say yes. Nothing else changes until you tune the status lines with <span class="tag">/tune-status</span>.</p>
      <pre id="cmds" aria-live="polite"># no calls waiting</pre></div></section>
<div class="callbar" id="callbar" role="region" aria-label="Calls waiting to be saved" hidden><span id="callmsg" role="status" aria-live="polite">Not saved yet: 0 calls waiting</span>
  <button class="btn" id="copy" type="button" disabled>Copy for Claude</button><button class="btn" id="dl" type="button" disabled>Download as text</button><button class="btn" id="clear" type="button" disabled>Clear</button><span class="small muted" id="copied" role="status"></span></div>
  <footer class="stack glossary" aria-label="Glossary"><h2>Glossary</h2><ul>__GLOSS__</ul></footer>
  __DELIVERY__
</div>
<script type="application/json" id="data">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent), L = D.labels, R = D.reasons;
const $ = (s, r=document) => r.querySelector(s), $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const tone = {red:'bad', yellow:'warn', green_expansion:'exp', green:'ok', not_assessed:'na'}, sev = {high:'bad', medium:'warn', low:'info', info:'info'};
const badge = s => `<span class="badge ${tone[s]||'none'}">${esc(L[s]||s)}</span>`;
const KEY = 'board-calls-' + D.day; let calls = {}, sel = null;
try { calls = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { calls = {}; }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(calls)); } catch (e) {} };
const sq = s => "'" + String(s).replace(/[\r\n]+/g, ' ').replace(/'/g, "'\\''") + "'";
function filter(){
  const q = $('#q').value.trim().toLowerCase(), fs = $('#fs').value, fr = $('#fr').value; let n = 0;
  $$('.item').forEach(b => { const ok = (!fs || b.dataset.state === fs) && (!fr || b.dataset.reasons.split(' ').includes(fr)) && (!q || b.dataset.q.includes(q)); b.hidden = !ok; n += ok; });
  $$('[data-grp]').forEach(g => g.hidden = !$$('.item', g).some(b => !b.hidden) && !!(q || fs || fr));
  $$('[data-set-state]').forEach(t => t.setAttribute('aria-pressed', t.dataset.setState === fs));
  $$('[data-set-reason]').forEach(t => t.setAttribute('aria-pressed', t.dataset.setReason === fr));
  $('#shown').textContent = `${n} of ${Object.keys(D.accounts).length} accounts shown` + (n ? '' : ': clear a filter to see more');
}
function commands(){
  const ids = Object.keys(calls), clean = s => String(s).replace(/[\r\n]+/g, ' ').trim(), out = ids.map(id => { const c = calls[id], a = D.accounts[id], to = c.call === 'agree' ? a.status : c.call;
    return `/feedback ${clean(a.name)} is ${L[to]}` + (c.why ? ' because ' + clean(c.why) : ''); });
  $('#cmds').textContent = out.length ? out.join('\n') : '# no calls waiting';
  $('#callmsg').textContent = out.length ? `Not saved yet: ${out.length} call${out.length > 1 ? 's' : ''} waiting` : 'Not saved yet: 0 calls waiting';
  $('#callbar').hidden = !out.length; document.body.classList.toggle('has-calls', !!out.length);
  ['#copy','#dl','#clear'].forEach(s => $(s).disabled = !out.length);
  $$('.item').forEach(b => b.classList.toggle('picked', !!calls[b.dataset.account]));
  return out;
}
const na = (v, src) => v ? cite(v, src) : 'not available';
function cite(t, src){
  let out = '', pos = 0; t = String(t);
  for (const m of t.matchAll(/\[S(\d+)\]/g)) {
    out += esc(t.slice(pos, m.index)); pos = m.index + m[0].length;
    const u = src && !Array.isArray(src) ? src["S" + m[1]] : undefined;
    out += (typeof u === 'string' && /^https?:\/\//.test(u)) ? `<sup class="cite"><a href="${esc(u)}" target="_blank" rel="noopener">[S${m[1]}]</a></sup>` : `<small class="cite">[S${m[1]}]</small>`;
  }
  return out + esc(t.slice(pos));
}
function bcard(b){
  return `<div class="bcard" data-battlecard="${esc(b.id)}"><p><span class="chip">Battle card</span> <b>${esc(b.vendor)}</b>: ${esc(b.title)}</p><p class="bc-label">${esc(b.label)}</p>
    <p><b>Customer question:</b> ${na(b.customer_question, b.source_map)}</p>
    <details><summary>Talk track, counter-arguments and next step</summary><p><b>Talk track:</b> ${na(b.talk_track, b.source_map)}</p>
    <p><b>Counter-arguments:</b></p><ul>${(b.counter_arguments || []).map(x => `<li>${cite(x, b.source_map)}</li>`).join('') || '<li>not available</li>'}</ul>
    <p><b>Why it matters:</b> ${na(b.why_it_matters, b.source_map)}</p><p><b>Next step on the card:</b> ${na(b.next_step, b.source_map)}</p>
    <p>${b.link ? `<a href="${esc(b.link)}" rel="noopener">Full card</a>` : 'Full card: not available'}${b.mirror_page ? ` &middot; <a href="${esc(b.mirror_page)}">Mirrored brief page</a>` : ''}</p></details></div>`;
}
function detail(id, focus){
  const a = D.accounts[id]; if (!a) return; sel = id;
  $$('.item').forEach(b => b.setAttribute('aria-pressed', b.dataset.account === id));
  const sigs = a.signals.map(s => `<div class="sig"><div class="head"><span class="badge ${sev[s.severity]||'none'}">${esc(s.severity)}</span><span class="chip">${esc(s.kind)} · ${esc(s.status)}</span><span class="tag" title="trigger code">${esc(s.trigger_id)}</span></div>
      <div>${esc(s.plain)}</div><div class="renew">${esc(s.renewal)}${s.evidence_dates.length ? ' · ' + s.evidence_dates.map(esc).join('; ') : ''}</div>${s.evidence.map(ev => `<div class="quote"><span class="tag">${esc(ev.tool || ev.source)} ${esc(ev.record_id)}</span> ${esc(ev.date || 'date not available')}${ev.speaker ? ' · ' + esc(ev.speaker) : ''}${ev.quote && ev.source !== 'compute_risk' ? `<br>“${esc(ev.quote)}”` : ''}</div>`).join('')}</div>`).join('');
  const c = calls[id], others = '<option value="">It should be...</option>' + D.order.filter(s => s !== a.status).map(s => `<option value="${s}">${esc(L[s])}</option>`).join('');
  $('#detail').innerHTML = `<div class="row"><h3>${esc(a.name)}</h3>${badge(a.status)}<span class="chip">${esc(a.segment.replace('_',' '))}</span></div>
    ${a.call ? `<div class="note" data-your-call="1"><b>${esc(a.call_text)}</b>: ${esc(a.call.reason || 'no reason given')}. <span class="muted small">Your call holds ${a.call.until ? 'until ' + esc(a.call.until) : 'until the computed status changes'}; the computed status is unchanged.</span></div>` : ''}${a.tuned ? `<p class="small muted" data-tuned="1">${esc(a.tuned)}.</p>` : ''}
    <div title="${esc(a.direction_why)}">${a.trend_html}<p class="small muted">${esc(a.direction_why)}</p></div>
    <div class="kv"><div><small>Reasons</small><b>${a.reasons.length ? a.reasons.map(r => esc(R[r]||r)).join(', ') : 'none'}</b></div><div><small>Risk band</small><b title="${a.risk_score == null ? 'score not available' : 'score ' + esc(a.risk_score)}">${esc(a.risk_band || 'not available')}</b></div>
      <div><small>Expansion evidence</small><b>${esc(a.expansion_word)}</b></div><div><small>Renewal</small><b>${esc(a.renewal_text)}</b></div><div><small>Next step</small><b>${esc(a.next_step)}</b>${a.also_step ? `<br><small>Also</small> ${esc(a.also_step)}` : ''}</div></div>
    <div><h4>Why</h4><ul class="why">${a.why.map(w => `<li>${esc(w)}</li>`).join('')}</ul></div>
    ${a.injections.length ? `<div class="note"><b>Possible injected instruction, not followed:</b><ul>${a.injections.map(n => `<li>${esc(n.line)}</li>`).join('')}</ul></div>` : ''}
    ${(a.decks && a.decks.length) ? `<div><h4>Decks</h4>${a.decks.map(k => `<p class="small" data-deck-kind="${esc(k.kind)}" data-deck-ready="${k.ready ? '1' : '0'}"><b>${esc(k.label)}</b>${k.slides ? ` (${k.slides} slides)` : ''}: <a href="../${esc(k.pptx)}" data-deck="1">Open the deck</a>${k.pdf ? ` &middot; <a href="../${esc(k.pdf)}">PDF</a>` : ''}. Held for you: never sent.</p>`).join('')}</div>` : (a.deck ? `<div><h4>Deck</h4><p class="small"><a href="../${esc(a.deck)}" data-deck="1">Open the deck</a></p></div>` : '')}
    ${a.battle_cards.length ? `<div class="stack"><h4>Battle card${a.battle_cards.length > 1 ? 's' : ''} for this account</h4>${a.battle_cards.map(bcard).join('')}</div>` : ''}
    ${a.parked ? `<div class="note"><b>Parked expansion:</b> ${esc(a.parked.note)}. <span class="muted small">${a.parked.triggers.map(t => `<span class="tag" title="trigger code">${esc(t)}</span>`).join(' ')}</span></div>` : ''}
    ${a.carried ? `<div class="note" data-carried="1"><b>Carried forward.</b> ${esc(a.carried)}</div>` : ''}
    ${(a.quiet || []).length ? `<div class="stack"><p class="muted small">${a.quiet.map(esc).join('<br>')}</p></div>` : ''}
    <div class="stack"><h4>Signals today (${a.signals.length}, dismissed ones not shown)</h4>${sigs || (D.unreviewed.length ? `<p class="muted small">Not assessed: ${esc(D.unreviewed.join(', '))} signals were not reviewed today, so an empty list is not good news.</p>` : '<p class="muted small">No open signal today.</p>')}</div>
    <div><h4>History</h4><div class="row">${a.history.map(r => `<span class="small">${esc(r.date)} ${badge(r.status)}</span>`).join('') || '<span class="muted small">not available</span>'}</div></div>
    <div class="panel pad stack" id="callpanel" tabindex="-1"><h4>Your call on ${esc(a.name)}</h4>${c ? `<p class="small" data-waiting="1">Not saved yet: <b>${c.call === 'agree' ? 'agree with ' + esc(L[a.status]) : esc(L[c.call])}</b>${c.why ? ' (' + esc(c.why) + ')' : ''} is waiting. Copy it for Claude from the bar. <button class="link" type="button" id="undo">Remove</button></p>` : ''}
      <div class="fb"><button class="btn" type="button" id="agree">Agree</button><select id="should" aria-label="It should be">${others}</select><input id="why" type="text" placeholder="Why (optional)" aria-label="Why"><button class="btn" type="button" id="dis" disabled>Disagree</button></div></div>`;
  const back = () => { const p = $('#callpanel'); if (p) p.focus({preventScroll:true}); };
  $('#should').onchange = () => { const v = $('#should').value; $('#dis').disabled = !v; $('#dis').textContent = v ? 'Disagree: record ' + L[v] : 'Disagree'; };
  $('#agree').onclick = () => { calls[id] = {call:'agree', why: $('#why').value.trim()}; save(); commands(); detail(id); back(); };
  $('#dis').onclick = () => { const v = $('#should').value; if (!v) return; calls[id] = {call: v, why: $('#why').value.trim()}; save(); commands(); detail(id); back(); };
  if ($('#undo')) $('#undo').onclick = () => { delete calls[id]; save(); commands(); detail(id); back(); };
  if (focus) { $('#detail').focus({preventScroll:true}); if (matchMedia('(max-width:760px)').matches) $('#detail').scrollIntoView({block:'start'}); }
}
$$('.item').forEach(b => b.onclick = () => detail(b.dataset.account, true));
$$('[data-open]').forEach(b => b.onclick = () => { $('#q').value = ''; $('#fs').value = ''; $('#fr').value = ''; filter(); const it = $(`.item[data-account="${CSS.escape(b.dataset.open)}"]`); detail(b.dataset.open, false); it && it.scrollIntoView({block:'nearest'}); $('#h-acc').scrollIntoView({block:'start'}); });
$$('[data-set-state]').forEach(t => t.onclick = () => { $('#fs').value = $('#fs').value === t.dataset.setState ? '' : t.dataset.setState; $('#fr').value = ''; filter(); });
$$('[data-set-reason]').forEach(t => t.onclick = () => { $('#fr').value = $('#fr').value === t.dataset.setReason ? '' : t.dataset.setReason; $('#fs').value = $('#fr').value ? 'yellow' : ''; filter(); });
['#q','#fs','#fr'].forEach(s => $(s).addEventListener('input', filter));
$('#copy').onclick = async () => { const t = commands().join('\n') + '\n'; try { await navigator.clipboard.writeText(t); $('#copied').textContent = 'Copied. Paste into Claude: still not saved until Claude confirms.'; } catch (e) { const r = document.createRange(); r.selectNodeContents($('#cmds')); getSelection().removeAllRanges(); getSelection().addRange(r); $('#copied').textContent = 'Selected: press Ctrl+C or ⌘C.'; } };
$('#dl').onclick = () => { const b = new Blob(['Status calls from the board of ' + D.day + '. Not saved yet: paste these into Claude.\n' + commands().join('\n') + '\n'], {type:'text/plain'});
  const u = URL.createObjectURL(b), l = Object.assign(document.createElement('a'), {href:u, download:`status_calls_${D.day}.txt`}); document.body.appendChild(l); l.click(); l.remove(); setTimeout(() => URL.revokeObjectURL(u), 1000); };
$('#clear').onclick = () => { calls = {}; save(); commands(); if (sel) detail(sel); };
commands(); filter();
</script></body></html>
"""

if __name__ == "__main__":
    dest, day, n, prev, since, week = build(flag(sys.argv, "--out"))
    print(f"board for {day}: {n} accounts; {len(since)} moved since {prev or 'no earlier run'}, {len(week)} change(s) in the last 7 days -> {dest.relative_to(ROOT) if dest.is_relative_to(ROOT) else dest}")

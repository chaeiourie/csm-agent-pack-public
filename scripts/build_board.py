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
`/tell <account> is <status> because <reason>` lines ("Copy for Claude") to paste to Claude on the same day: /tell
shows "I will record: ..." (scripts/feedback_text.py --propose) and records it through scripts/status_feedback.py only once the
CSM says yes (--confirm). Nothing on the page is sent anywhere.
"""
import html, json, re, sys
from datetime import date, timedelta
from common import red_sentence, ROOT, company, today, load_json, read_jsonl, final_signals, flag, vocab
import health_status as H
import plain, battlecard, deliver, brief_match, draft_lib, injection, risk_register, review_check, status_override
import held as HELD
import why as WHY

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
    xy = [(i * W / (len(vals) - 1), (Ht / 2 if hi == lo else 2 + (Ht - 4) * (hi - v) / (hi - lo))) for i, v in enumerate(vals)]
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" fill="currentColor"/>' for x, y in (xy[0], xy[-1]))      # UI-020: the two ends the values below name
    f, l = s.get("first") or {}, s.get("last") or {}
    title = f"{vocab().Live_share} {f.get('value', 'not available')}% on {f.get('date', 'date not available')} to {l.get('value', 'not available')}% on {l.get('date', 'date not available')} (line scaled to its own range, not 0 to 100)"
    return d, why, (f'<svg class="spark" viewBox="0 0 {W} {Ht}" width="{W}" height="{Ht}" role="img" aria-label="{e(title)}"><title>{e(title)}</title>'
                    f'<polyline points="{pts}" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/>{dots}</svg>')

def spark_text(aid):
    """UI-020 / UI-029: the line's window and its two ends as stored in the trend file, window first: '84-day trend: 92.7% on 21 Aug 2026 to 77.5%
    on 13 Nov 2026 (13 readings), derived'. '' when there is no assessed line. Nothing is computed here."""
    try: tr = load_json(f"data/trends/{aid}.json")
    except (ValueError, OSError): tr = None
    s = ((tr or {}).get("series") or {}).get("activation_pct") or {}
    f, l = s.get("first") or {}, s.get("last") or {}
    if s.get("status") != "assessed" or f.get("value") is None or l.get("value") is None: return ""
    win = f"{s['span_days']}-day trend" if isinstance(s.get("span_days"), int) else "Trend"
    rd = f" ({plain.plural(s['points'], 'reading')})" if isinstance(s.get("points"), int) else ""
    return (f"{win} of {vocab().live_share}: {f['value']}% on {plain.short_date(f.get('date')) or 'date not available'} to {l['value']}% on "
            f"{plain.short_date(l.get('date')) or 'date not available'}{rd}, {s.get('label') or 'derived'}")

def spark_values(aid):
    """The activation spark values exactly as stored in the trend file (nothing computed); [] when there is none."""
    try: tr = load_json(f"data/trends/{aid}.json")
    except (ValueError, OSError): tr = None
    return [v for v in (((tr or {}).get("series") or {}).get("activation_pct") or {}).get("spark") or [] if isinstance(v, (int, float))]

ROW_PAGE = 50      # rows of the account list shown at once (WI-46); the rest come with "Show n more" / "Show all"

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

SEV_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}
SEG_WORD = {"white_glove": "White glove", "scale": "Scale"}

def arr_of(aid):
    """ARR as the account record carries it (data/accounts/<id>.json arr), with the text shown; 'not available' when it is not on record."""
    r = (load_json(f"data/accounts/{aid}.json") or {}).get("arr")
    amt, cur = (r.get("amount"), r.get("currency")) if isinstance(r, dict) else (r, None)
    if not isinstance(amt, (int, float)) or isinstance(amt, bool): return {"amount": None, "currency": cur, "text": "not available"}
    lab = r.get("label") if isinstance(r, dict) else None      # an "estimated" or "derived" label travels with the figure
    return {"amount": amt, "currency": cur, "text": f"{amt:,.0f} {cur or ''}".strip() + (f" ({lab})" if lab else "")}

def renews_short(ren):
    """The renewal cell: plain.renewal_text, the one renewal sentence every surface shows (WI-04), so an anniversary or an unsure date reads as such."""
    return plain.renewal_text(ren)

def ranked_because(a, n):
    """The queue's own sentence when rank_actions wrote one (ranked_because); otherwise one built from its rank_reason and severity."""
    if a.get("ranked_because"): return a["ranked_because"]
    rr = a.get("rank_reason") or ""; sev = a.get("severity") or "not available"
    if rr.startswith("red band, or exit language"):
        why = "exit language comes first, ahead of severity" if a.get("trigger_id") == "R-10" else "a red risk band comes first, ahead of severity"
    elif rr.startswith("low severity"): why = "low severity: it comes after every medium or high action, then by priority"
    elif rr.startswith("folded"): why = rr
    elif rr: why = f"{sev} severity (medium and high rank together), then the queue's priority"
    else: why = "of its place in today's ranked list (no reason recorded)"
    m = re.search(r"chosen by the account review \(script rank (\d+)", rr)
    if m: why += f"; chosen as the account's lead step by the account review (the script ranked it {m.group(1)})"
    return f"Ranked #{n} because {why}."

def due_soon(summary):
    """'Due soon: expires in N days' when the signal itself states an expiry under 14 days (read from its words, not worked out)."""
    m = re.search(r"\bexpir\w*\s+in\s+(\d+)\s+days?\b", str(summary or ""), re.I)
    return f"Due soon: expires in {m.group(1)} days" if m and int(m.group(1)) < 14 else ""

DUE_RE = re.compile(r"\b(?:by|due|before|until)\s+(\d{1,2} [A-Za-z]+ \d{4}|\d{4}-\d{2}-\d{2})", re.I)
def overdue(text, day):
    """UI-017: 'Overdue since 22 Sep 2026: do this now' when a step or reason says 'by <date>' / 'due <date>' and that date is before the run
    date; '' otherwise. The date is read from the text and compared by the script (no date maths in a model); the text itself is unchanged."""
    for m in DUE_RE.finditer(str(text or "")):
        d = draft_lib.parse_date(m.group(1))
        if d and d < date.fromisoformat(day): return f"Overdue since {plain.short_date(d)}: do this now"
    return ""

def code_titles():
    """Code -> plain words, from the glossary skill (shown as the tag's tooltip; the sentence itself never needs the code)."""
    try: t = (ROOT / ".claude/skills/glossary/SKILL.md").read_text(encoding="utf-8")
    except OSError: return {}
    out = {}
    for m in re.finditer(r"\b([ARQWT]-\d\d) ([^.]+?)\.(?=\s|$)", t): out.setdefault(m.group(1), m.group(2).strip())
    cfg = company(); extra = list((cfg.get("expansion") or {})) + [d.get("id") for d in ((cfg.get("adoption") or {}).get("expiring_dependencies") or [])] + list(((cfg.get("risk") or {}).get("triggers") or {}))
    for c in list(out) + list(getattr(plain, "TITLES", {})) + [x for x in extra if isinstance(x, str) and re.fullmatch(r"[A-Z]-\d\d", x)]:
        if plain.code_title(c): out[c] = plain.code_title(c)       # the configured plain title wins over the glossary line
    return out

def risk_thresholds():
    """The score at which each band starts (config risk.bands), so the score reads as a plain number with its thresholds."""
    return [b.get("min") for b in ((company().get("risk") or {}).get("bands") or []) if b.get("min")]

def main_reason(v, sg):
    """One primary reason per account, in plain words, with its code: the worst open signal that explains the status; else the status's own line."""
    keep = [s for s in sg if s["kind"] != "expansion" or v["status"] == "green_expansion"]
    if v["status"] == "green_expansion": keep = [s for s in keep if s["kind"] == "expansion"] or keep
    if v["status"] != "green" and keep: return {"text": keep[0]["plain"], "code": keep[0]["trigger_id"]}
    return {"text": plain.why(v["why"][0], sg) if v.get("why") else "not available", "code": None}      # the status's own line, in the same words as its Why list

def run_state(day):
    """What ran today, from files only: the run tracker, which analysts' reviewed files exist, drafts by state, and the use-case counts."""
    kinds = {}
    for k in ("risk", "adoption", "expansion"):
        rev = (ROOT / f"signals/{k}/{day}.jsonl").is_file(); cand = (ROOT / f"signals/{k}/{day}.candidates.jsonl").is_file()
        kinds[k] = "reviewed" if rev else ("not reviewed" if cand else "not run")
    tracked = None
    try:
        import run_tracker; r = run_tracker.find(day)
        if r: tracked = {"finished": run_tracker.next_step(r) is None, "line": run_tracker.summary_line(r), "mode": r.get("mode")}
    except Exception: tracked = None
    d = ROOT / f"drafts/{day}"; dr = {"ready": 0, "held": 0, "not_ready": 0}
    heldd = {e["draft"] for e in HELD.entries(include_decided=True, day=day)}
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        if p.name.endswith((".plan.md", ".prep.md")): continue
        rel = f"drafts/{day}/{p.name}"
        dr["held" if rel in heldd else "ready" if plain.verdict_text(rel) == "checked" else "not_ready"] += 1
    caps = (load_json("state/capabilities.json") or {}).get("summary") or {}
    state = "ran" if tracked and tracked["finished"] else "stopped" if tracked else "not-run"
    return {"state": state, "tracked": tracked, "kinds": kinds, "drafts": dr, "caps": caps}

def run_line(run, asof):
    """(tone, html) for the run-state line under the title."""
    k = run["kinds"]; dr = run["drafts"]; c = run["caps"]
    kinds = "; ".join(f"{n}: {'checked' if st == 'reviewed' else 'not checked (' + st + ')'}" for n, st in k.items())
    caps = (f"Checks: {c.get('active', 'not available')} run in full, {c.get('degraded', 'not available')} on a fallback, {c.get('inactive', 'not available')} not assessed (missing data). "
            "Ask Claude “what was not assessed?”") if c else "Checks: not available (state/capabilities.json not found)."
    nd = dr["ready"] + dr["held"] + dr["not_ready"]
    drafts = (f"{nd} draft{'s' if nd != 1 else ''} filed: {dr['ready']} ready to review, {dr['held']} held" + (f", {dr['not_ready']} not ready" if dr["not_ready"] else "") + ". Nothing was sent."
              if nd else "No draft was filed. Nothing was sent.")
    if run["state"] == "ran":
        return "ok", f'<b>Today\'s scan ran for {e(asof)}.</b> {e(run["tracked"]["line"])} {e(drafts)} <span class="more muted">Signals: {e(kinds)}. {e(caps)}</span>'
    if run["state"] == "stopped":
        return "warn", f'<b>Today\'s scan did not finish.</b> {e(run["tracked"]["line"])} What is below may be incomplete: absence here is not good news. To resume, say <code>/scan</code> in Claude. {e(drafts)} <span class="more muted">Signals: {e(kinds)}. {e(caps)}</span>'
    return "warn", (f'<b>Analysts not run yet for {e(asof)}: statuses are the scripts\' first reading of the signals on file.</b> No scan was tracked today, so no draft, deck or held message is written yet, '
                    f'and absence here is not good news. To run them, say <code>/scan</code> in Claude; <code>/scan plan</code> shows what it would cost first. <span class="more muted">Signals: {e(kinds)}. {e(caps)}</span>')

def artefact(t, day, run):
    """The state of what was prepared for one Today item: ready, held, not-ready, none or not-run, with its words."""
    if t.get("draft"):
        h = HELD.for_draft(t["draft"])
        if h and h["verdict"] == "by_hand": return {"state": "ready", "text": h["badge"], "held": None}      # nothing to fix: automatic sending is off, so it is the CSM's to send
        if h: return {"state": "held", "text": h["badge"], "held": h}
        v = t.get("verdict")
        if v == "checked": return {"state": "ready", "text": "Ready to review", "held": None}
        return {"state": "not-ready", "text": f"Not ready: {v}", "held": None}
    if t.get("prep") or t.get("plan") or t.get("decks") or t.get("deck"): return {"state": "ready", "text": "Ready to review", "held": None}
    if run["state"] != "ran": return {"state": "not-run", "text": "No draft yet: the analysts haven't run", "held": None}
    return {"state": "none", "text": "No draft for this step", "held": None}

def build(out=None):
    day = today().isoformat(); h = load_json(f"state/health/{day}.json")
    if not h: sys.exit(f"STOP: state/health/{day}.json not found. Run python3 scripts/health_status.py first.")
    labels = H.labels(company()); hist = load_json(H.HISTORY, {}); accs = h["accounts"]
    prev, since, week = movement(hist, day); sigs = signals_for(day)
    for v_ in sigs.values(): v_.sort(key=lambda x: SEV_ORDER.get(x.get("severity"), 9))      # worst first, everywhere the signals are listed
    run = run_state(day)
    tr = {aid: trend_of(aid) for aid in accs}
    rplan = load_json(f"state/review_plan/{day}.json") or {}
    def carried_note(aid):
        """Said on the account, so a skipped account is never mistaken for a reviewed one: the day of the full review its decisions come from, and how long nothing changed."""
        e = (rplan.get("accounts") or {}).get(aid)
        if not rplan.get("enabled") or not e or e.get("review"): return ""
        return f"Carried forward, not re-reviewed today: its signals come from the full review of {e.get('last_full_review') or 'not available'}. No record changed for {plain.plural(e['idle_days'], 'day') if e.get('idle_days') is not None else 'not available days'}. The status, quiet-risk watch and risk register were still computed today."
    dcount = {k: sum(1 for a in accs if tr[a][0] == k) for k in H.DIRECTIONS}
    name = lambda aid: accs.get(aid, {}).get("account_name") or hist.get(aid, {}).get("account_name") or aid
    queue = load_json("actions/queue.json") or {}
    queue_ok = queue.get("date") == day
    acts = queue.get("actions", []) if queue_ok else []
    top_n = int((company().get("ranking") or {}).get("daily_digest") or 7)      # the digest's number, from the same config line
    opn = [a for a in acts if a.get("state") == "open" and a.get("in_digest")]      # the queue's own order is final: the board never re-ranks
    keep = {id(a) for a in [a for a in opn if not a.get("budget_exempt")][:top_n]}        # the daily limit's n, plus every action outside the limit (budget_exempt, WI-06), as plain.top_actions
    top5 = []; ranked = [a for a in opn if id(a) in keep or a.get("budget_exempt")]; firsts = []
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
                              for b in ranked if b["account_id"] == a["account_id"] and b is not a],
                     "segment": a.get("segment") or (accs.get(a["account_id"]) or {}).get("segment"), "status": (accs.get(a["account_id"]) or {}).get("status"),
                     "arr": arr_of(a["account_id"]), "ranked_because": ranked_because(a, len(top5) + 1), "due_soon": due_soon(a.get("summary")),
                     "overdue": overdue(" ".join([plain.verb(a.get("play"), a), plain.summary(a["summary"])] + [plain.verb(b.get("play"), b) for b in ranked if b["account_id"] == a["account_id"] and b is not a]), day)})
        top5[-1]["artefact"] = artefact(top5[-1], day, run)
    def steps(aid):
        """(next step, also): an open listed win's step leads and the account's action step follows as 'also'; a held win never leads (the account has a live problem)."""
        mine = sorted((a for a in acts if a["account_id"] == aid and a.get("state") == "open"), key=lambda a: a.get("rank") or 10**6)
        act = plain.verb(mine[0].get("play"), mine[0]) if mine else None
        win = next((w for w in wins if w["account_id"] == aid), None)
        if win and win["state"] == "open": return win["step"], (act if act and act != win["step"] else "")
        held_ = sorted((a for a in acts if a["account_id"] == aid and a.get("state") in ("queued", "held", "cooldown")), key=lambda a: a.get("rank") or 10**6)
        none = (f"{held_[0]['state']}: {held_[0]['state_reason']} ({plain.verb(held_[0].get('play'), held_[0])})" if held_ else plain.nothing_needed(aid)) if queue_ok else "not assessed: no ranked action list for today (say /scan in this chat, then ask me to rebuild this page)"      # no queue is a missing source, not "nothing to do"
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
    watch = [{"account_id": w["account_id"], "account_name": w["account_name"], "headline": plain.watch_headline(w, day), "step": plain.watch_step(w), "task": plain.watch_task(w), "overdue": overdue(plain.watch_step(w), day), "since": plain.watch_since(w, day), "to": plain.watch_to(w),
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
    risk_day = (load_json(f"state/risk/{day}.json") or {}).get("accounts") or {}; cfg_ = company()
    def would_change(aid, v):      # WI-30: the nearest status moves, in the words /why uses (why.change_lines); no arithmetic here
        return [plain.unsnake(plain.dates_in(x)) for x in WHY.change_lines(v, risk_day.get(aid), cfg_)]
    ovs = status_override.from_health(h, day)      # the CSM's own calls, beside the computed status
    def acct(aid, v):
        sg = sigs.get(aid, []); ren = plain.renewal(aid)
        return {"name": v["account_name"], "segment": v["segment"], "status": v["status"], "reasons": v["reasons"], "why": [plain.why(w, sg) for w in v["why"]] + ([champion_line(v["champion_watch"])] if v.get("champion_watch") else []), "risk_band": v.get("risk_band"), "would_change": would_change(aid, v),
                "call": ovs.get(aid), "call_text": status_override.beside(v["status"], ovs[aid], labels) if aid in ovs else "", "call_line": status_override.line(v["status"], ovs.get(aid), labels), "tuned": status_override.tuning_text(aid, v["status"]),
                "risk_score": v.get("risk_score"), "expansion_points": v.get("expansion_points"), "expansion_parts": v.get("expansion_parts") or [],
                "expansion_word": "enough evidence" if v["status"] == "green_expansion" else ("some, not enough yet" if v.get("expansion_points") else "none"),
                "parked": ({**v["parked_expansion"], "note": plain.summary(v["parked_expansion"].get("note"))} if v.get("parked_expansion") else None),
                "next_step": with_watch(aid, *steps(aid))[0], "also_step": with_watch(aid, *steps(aid))[1], "overdue": overdue(" ".join(x for x in with_watch(aid, *steps(aid)) if x), day), "deck": plain.deck_for(day, aid), "decks": plain.decks_for(day, aid), "renewal": ren, "renewal_text": plain.renewal_text(ren),
                "watch": aid in watch_ids, "battle_cards": cards_by_account.get(aid, []), "wins": (v.get("wins") or []) if aid in win_state else [], "win_state": win_state.get(aid), "direction": tr[aid][0], "direction_why": tr[aid][1], "spark": spark_values(aid), "spark_text": spark_text(aid), "trend_html": trend_line(tr[aid][0], tr[aid][2]), "signals": sg, "carried": carried_note(aid), "arr": arr_of(aid), "main_reason": main_reason(v, sg), "renews_short": renews_short(ren), "quiet": plain.quiet_notes(aid), "injections": [{**n_, "line": injection.line(n_)} for n_ in inj_by.get(aid, [])], "history": [r for r in hist.get(aid, {}).get("runs", [])][-10:]}
    dc = load_json("state/data_checks.json") or {}
    dchecks = dc.get("checks") or [] if dc.get("date") == day else []
    fyi_rep, fyi_status = brief_match.load_report(day)
    fyi = battlecard.fyi(fyi_rep) if fyi_rep and fyi_rep.get("date") == day else []
    unreviewed = [k for k, st in run["kinds"].items() if st != "reviewed"]      # a kind with no reviewed file: its empty list means "not checked", not "checked, none found"
    held_all = HELD.entries(day=day)
    data = {"day": day, "unreviewed": unreviewed, "run": run, "held": held_all, "codes": code_titles(), "send": {k: plain.send_label(k) for k in getattr(plain, "SEND_TITLES", {})}, "risk_thresholds": risk_thresholds(), "kinds": run["kinds"], "labels": labels, "fyi": fyi, "fyi_title": battlecard.FYI_TITLE, "fyi_label": battlecard.FYI_LABEL, "reasons": REASONS, "order": H.ORDER, "glossary": glossary(labels), "top5": top5, "top_n": sum(1 + len(t["also"]) for t in top5), "wins": wins, "watch": watch, "order_note": (queue.get("order_note") or "") if queue_ok else "",
            "top5_note": "" if queue_ok else "not available: no ranked action list for today (run scripts/rank_actions.py)",
            "counts": {st: sum(v["status"] == st for v in accs.values()) for st in H.ORDER}, "notes": h.get("notes") or [],
            "movement": {"previous_run": prev, "since": since, "week": week},
            "accounts": {aid: acct(aid, v) for aid, v in accs.items()}}
    if dchecks: data["data_checks"] = dchecks
    reg, reg_note = risk_register.current(day); data["risk_register"] = reg or {"date": day, "rows": [], "counts": None, "note": reg_note}

    seg_word = lambda s: SEG_WORD.get(s, str(s or "").replace("_", " "))
    codes = data["codes"]
    def tag(c, kind="trigger code"):
        if not c: return ""
        if kind == "send check": return f'<span class="tag" title="send check {e(c)}">{e(plain.send_label(c) if c in getattr(plain, "SEND_TITLES", {}) else c)}</span>'
        t = codes.get(c); return f'<span class="tag" title="{e(kind + " " + c + (": " + t if t else ""))}">{e(f"{t} [{c}]" if t else c)}</span>'
    def marks(aid, v):
        a = data["accounts"][aid]
        return ((HELDMARK if a["win_state"] == "held" else WINMARK) if v.get("wins") and a["win_state"] else "") + (WATCHMARK if a["watch"] else "") + (INJMARK if a["injections"] else "")
    order_ix = {st: i for i, st in enumerate(H.ORDER)}
    cov = next((v.get("coverage") for v in accs.values() if v.get("coverage")), None)
    def cov_tail(st): return f" · {cov['text']}" if cov and st in H.GREENS else ""      # WI-02: coverage beside every Green: "Green · 6 of 58 checks available with this data"
    def row(aid, v):
        a = data["accounts"][aid]; mr = a["main_reason"]; ren = a["renewal"]
        days = ren["days"] if ren["days"] is not None else ""
        yours = (f' <small class="yourcall">{e(a["call_text"])}</small>' if a["call"] else "") + (f' <small class="tuned">{e(a["tuned"])}</small>' if a["tuned"] else "")      # WI-10: the CSM's call beside the computed status
        q = " ".join([v["account_name"], seg_word(v["segment"]), labels.get(v["status"], "")])
        attrs = (f'data-state="{e(v["status"])}" data-reasons="{e(" ".join(v["reasons"]))}" data-seg="{e(v["segment"])}" data-arr="{e(a["arr"]["amount"] if a["arr"]["amount"] is not None else "")}" '
                 f'data-days="{e(days)}" data-watch="{1 if a["watch"] else 0}" data-order="{order_ix.get(v["status"], 9)}" data-name="{e(v["account_name"])}" data-q="{e(q)}"')
        return (f'<tr class="item" {attrs} data-account="{e(aid)}"><th scope="row" class="c-name"><button class="rowbtn" type="button" data-open="{e(aid)}"><bdi><b>{e(v["account_name"])}{marks(aid, v)}</b></bdi></button>'
                f'<span class="seg">{e(seg_word(v["segment"]))}</span></th><td class="c-st">{badge(v["status"], labels)}{yours}</td>'
                f'<td class="c-why"><span class="why" title="{e(mr["text"])}">{e(mr["text"])}</span><span class="wmeta">{tag(mr["code"])}{trend_line(tr[aid][0], tr[aid][2])}</span></td>'
                f'<td class="num c-arr"><span class="lbl">ARR </span>{e(a["arr"]["text"])}</td><td class="c-ren">{e(a["renews_short"])}</td>'
                f'<td class="c-next"><span class="next"><small class="lbl">Next step</small> {e(a["next_step"])}</span>' + (f'<span class="due">{e(a["overdue"])}</span>' if a["overdue"] else "")
                + (f'<span class="also"><small class="lbl">Also</small> {e(a["also_step"])}</span>' if a["also_step"] else "") + '</td></tr>')
    sort_key = lambda kv: (order_ix.get(kv[1]["status"], 9), -(data["accounts"][kv[0]]["arr"]["amount"] or 0), kv[1]["account_name"])
    # WI-46: a large book is paged. The first ROW_PAGE rows are shown; "Show n more" and "Show all" open the rest, and the filters and the
    # jump box still reach every account. Without scripts the page is the same table with the later rows hidden until the button is used.
    rows = "".join(row(a, v).replace('<tr class="item" ', '<tr class="item" hidden ', 1) if i >= ROW_PAGE else row(a, v) for i, (a, v) in enumerate(sorted(accs.items(), key=sort_key)))
    cnt = data["counts"]
    def tile(st):
        n = cnt.get(st, 0); w = sum(1 for a in accs if accs[a]["status"] == st and data["accounts"][a]["watch"])
        return (f'<button class="tile {TONE[st]}" type="button" data-set-state="{st}" aria-pressed="false"' + (' aria-disabled="true"' if not n else "") +
                f'><b>{n}</b><span>{e(labels[st])}{e(cov_tail(st))}{f" ({w} on watch)" if w else ""}</span></button>')
    counts = "".join(tile(st) for st in H.ORDER)
    dirs = "".join(f'<span class="chip dir {DIR_TONE[k]}">{DIR_MARK[k]} {e(k)} <b>{dcount[k]}</b></span>' for k in H.DIRECTIONS)
    yel = [a for a, v in accs.items() if v["status"] == "yellow"]
    by_reason = "".join(f'<button class="tab" type="button" aria-pressed="false" data-set-reason="{r}">{e(REASONS[r])} <b>{sum(r in accs[a]["reasons"] for a in yel)}</b></button>' for r in YELLOW_BY)
    def moves(ms, kind, empty):
        if not ms: return f'<p class="empty">{e(empty)}</p>'
        return "<ul class=\"moves\">" + "".join(
            f'<li data-move="{kind}" data-account="{e(m["account_id"])}" data-from="{e(m["from"] or "")}" data-to="{e(m["to"])}">'
            f'<button class="link" type="button" data-open="{e(m["account_id"])}"><bdi>{e(name(m["account_id"]))}</bdi></button>'
            f'<span class="path">{badge(m["from"], labels)}<span aria-hidden="true">→</span><span class="sr">became</span>{badge(m["to"], labels)}</span>'
            f'<span class="muted small">{e(m.get("date") or day)}{" (from " + e(m["from_date"]) + ")" if m.get("from_date") else ""}</span></li>' for m in ms) + "</ul>"
    since_html = moves(since, "since", "No account changed state since the last run.") if prev else '<p class="empty">No earlier run on record: movement starts with the next run.</p>'
    week_html = moves(week, "week", "No account changed state in the last seven days.")
    ci = H.coverage_info()
    notes = "".join(f'<li data-review-gap="1"><b>{e(n)}</b></li>' for n in review_check.board_lines(day)) + "".join(f'<li>{e(n)}</li>' for n in (h.get("notes") or []) + ([f"Coverage: {ci['text']} ({ci['full']} in full, {ci['limited']} with limits); every Green rests on these only."] + [f"{r['text']}. {r['action']}" for r in ci["reasons"]] if ci else []))
    dc_html = ('<h3>Data checks</h3><ul class="notes">' + "".join(f'<li>{e(c["text"])} (fix in: {e(c["fix_in"])})</li>' for c in dchecks) + '</ul>') if dchecks else ""
    nb_sum = (f"Coverage: {ci['text']}" if ci else "Notes on this run") + (" · data checks" if dc_html else "")
    notes_box = (f'<details class="datanotes" id="datanotes" open><summary>{e(nb_sum)}</summary><div class="dn-body">' + (f'<ul class="notes">{notes}</ul>' if notes else "") + dc_html + '</div></details>') if (notes or dc_html) else ""      # below the counts, closed on a phone (opened again for print); WI-02's lines unchanged inside
    opts = "".join(f'<option value="{st}">{e(labels[st])}</option>' for st in H.ORDER)
    ropts = "".join(f'<option value="{r}">{e(l)}</option>' for r, l in REASONS.items())
    fictional = (company() or {}).get("profile") == "dummy"

    def held_box(hd, summary_words=None):
        items = "".join(f'<div class="hitem"><p><b>{i}.</b> {e(x["plain"])} {tag(x["code"], "send check")}</p>'
                        + ('<p class="small">The check itself reads ok, but it still stops the send.</p>' if x["ok_but_blocks"] else "")
                        + f'<p class="small"><b>Who fixes it:</b> {e(x["who"])}. <b>What to do:</b> {e(x["say"])}</p>'
                        + (f'<p class="small muted">The check said: {e(x["detail"])}</p>' if x["detail"] else "") + '</div>' for i, x in enumerate(hd["items"], 1))
        return (f'<details class="heldbox" data-held="{e(hd["account_id"] or "")}"><summary>{e(summary_words or "What to fix, who fixes it, what to do")}</summary>{items}'
                f'<p class="small"><b>{e(hd["by_hand"])}</b></p><p class="small muted">{e(hd["record"])}</p></details>')
    def top_li(n, t):
        links = [f'<a href="../{e(t[k])}">{e(t["draft_label"] if k == "draft" else lbl)}</a>' + (f' <span class="verdict" data-verdict="{e(t["verdict"])}">({e(t["verdict"])})</span>' if k == "draft" and t["verdict"] and t["artefact"]["state"] != "held" else "")
                 for k, lbl in (("draft", "Draft email"), ("prep", "Prep sheet"), ("plan", "Plan")) if t.get(k)]
        links += [f'<a href="../{e(k["pptx"])}" data-deck="1" data-deck-ready="{1 if k["ready"] else 0}">{e(k["label"])}</a>' for k in t.get("decks") or []] or ([f'<a href="../{e(t["deck"])}" data-deck="1">Deck</a>'] if t.get("deck") else [])
        art = t["artefact"]; st = art["state"]
        cls = {"ready": "ready", "held": "heldst", "not-ready": "heldst", "none": "nodraft", "not-run": "notrun"}[st]
        art_html = f'<span class="state {cls}">{e(art["text"])}</span>'
        if links: art_html += f'<span class="t-files">{" · ".join(links)}</span>'
        if st == "held": art_html += '<span class="small">You can send it by hand after fixing it.</span>'
        elif st == "none": art_html += f'<span class="muted small">This one is yours to do. Prep in Claude: <code>/prep {e(t["account_name"])}</code></span>'
        elif st == "not-run": art_html += '<span class="muted small">A draft is written only after the analysts review this signal (<code>/scan</code>).</span>'
        more = "".join(f'<div class="t-also small"><b>{e(b["step"])}</b>: {e(b["reason"])} {tag(b["tag"])}</div>' for b in t["also"])
        return (f'<li class="card" data-art="{e(st)}" data-top="{e(t["account_id"])}"><span class="rank" aria-hidden="true">{e(t["rank"]) if t.get("rank") is not None else n}</span><div class="t-body">'
                f'<div class="t-main"><b>{e(t["step"])}</b> <span class="t-for">for</span> <button class="link" type="button" data-open="{e(t["account_id"])}"><bdi>{e(t["account_name"])}</bdi></button> {badge(t["status"], labels) if t.get("status") else ""}</div>'
                f'<div class="t-why">{e(t["reason"])} {tag(t["tag"])}</div>' + (f'<div class="due">{e(t["due_soon"])}</div>' if t["due_soon"] else "") + (f'<div class="due">{e(t["overdue"])}</div>' if t["overdue"] else "") + more +
                f'<div class="t-meta small muted"><span>{e(seg_word(t["segment"]))}</span><span>ARR {e(t["arr"]["text"])}</span><span>{e(t["renewal"])}</span></div>'
                f'<div class="because small muted">{e(t["ranked_because"])}</div></div><div class="art">{art_html}</div>'
                + (held_box(art["held"]) if st == "held" else "") + '</li>')
    order_key = (f'<p class="orderkey">{e(data["order_note"])}.</p>' if data["order_note"] else '<p class="orderkey">In the order of today\'s ranked list: exit language and Red first, then medium or high severity, then priority.</p>')
    top_html = order_key + (f'<ol class="top5">{"".join(top_li(i, t) for i, t in enumerate(top5, 1))}</ol>' if top5 else f'<p class="empty">{e(data["top5_note"] or "Nothing open in the digest today.")}</p>')

    def rare(sid, hid, title, chip, body, extra=""):
        return (f'<section class="rare-wrap" aria-labelledby="{hid}"{extra}><details class="rare" id="{sid}"><summary><h2 id="{hid}">{e(title)}</h2><span class="chip">{e(chip)}</span></summary>'
                f'<div class="rbody">{body}</div></details></section>')
    def reg_li(r):
        mr = r["main_risk"]; due = (r["due"] or "not set") + (" (date has passed)" if r["due_passed"] else "")
        new = not (r["owner"] or r["plan"])
        return (f'<li data-register="{e(r["account_id"])}" data-stale="{"true" if r["stale"] else "false"}"><div class="t-main"><button class="link" type="button" data-open="{e(r["account_id"])}"><bdi>{e(r["account_name"])}</bdi></button>'
                f' {badge(r["status"], labels)}' + (' <span class="winmark held">New: needs an owner and a plan</span>' if new else (f' <span class="winmark held">stale: {e(r["stale_reason"])}</span>' if r["stale"] else "")) + '</div>'
                f'<div class="t-why">{"Main risk: " + e(plain.summary(mr["summary"])) + " " + tag(mr["trigger_id"]) + " (" + e(mr["severity"]) + ")" if mr else "Main risk: not available (no open risk signal on record)"}'
                + (f' <span class="muted small">Evidence: {e("; ".join(mr["evidence"]) or "not available")}</span>' if mr else "") + '</div>'
                f'<div class="t-meta small muted"><span>ARR {e(r["arr"]["text"])}</span><span>{e(r["renewal_text"])}</span><span>CRM forecast: {e(r["forecast_category"])}</span></div>'
                f'<div class="t-meta small muted"><span>Owner: {e(r["owner"] or "not set")}</span><span>Plan: {e(r["plan"] or "not set")}</span><span>Due: {e(due)}</span>'
                f'<span>Last update: {e(r["last_update"] or "none")}</span></div>'
                + (f'<div class="small muted">Say to Claude: “set the owner and plan for {e(r["account_name"])} in the risk register”.</div>' if new else "") + '</li>')
    reg_intro = '<p class="muted small">Accounts that need a named recovery plan. Owner, plan and due date are your own entries: tell the assistant in your own words, for example &ldquo;the plan is an exec call, owner me, due 5 Dec&rdquo;. It never changes a status and sends nothing.</p>'
    if reg:
        reg_html = rare("register", "h-reg", "Renewal risk register", risk_register.count_line(reg), reg_intro + (f'<ul class="top5 plain">{"".join(reg_li(r) for r in reg["rows"])}</ul>' if reg["rows"] else ""))
    else:
        reg_html = rare("register", "h-reg", "Renewal risk register", "not available", f'<p class="empty">{e(risk_register.count_line(None, reg_note))}</p>')
    draft_html = lambda w: ('<a href="../' + e(w["draft"]) + '">' + e(w["draft"]) + '</a>') if w["draft"] else "none yet"
    good_li = lambda w: (f'<li data-win="{e(w["account_id"])}" data-win-state="{e(w["state"])}"><div class="t-main"><b><bdi>{e(w["account_name"])}</bdi></b>: {e(w["headline"])}'
                         + (' <span class="winmark held">held</span>' if w["state"] == "held" else "") + '</div>'
                         + (f'<div class="t-meta small muted"><span class="held">Held until: {e(w["held_until"])}</span></div>' if w["held_until"] else "")
                         + f'<div class="t-meta small muted"><span>Next: {e(w["step"])}</span><span>To: {e(w["to"])}</span><span>Draft: {draft_html(w)}</span>'
                         + (f'<span>Also: {e(w["also"])}</span>' if w["also"] else "") + '</div>'
                         f'<details class="log small muted"><summary>For the log</summary><span class="tag" title="trigger code">{e(w["trigger_id"])}</span> play {e(w["play"] or "none")}</details></li>')
    nheld_w = sum(1 for w in wins if w["state"] == "held")
    good_html = rare("goodnews", "h-good", "Good news", f'{len(wins)}' + (f' · {nheld_w} held while a problem is open' if nheld_w else ""),
                     '<p class="muted small">Progress worth a word to the customer. It never changes an account\'s status.</p>' + f'<ul class="top5 plain wins">{"".join(good_li(w) for w in wins)}</ul>') if wins else ""
    watch_li = lambda w: (f'<li data-watch="{e(w["account_id"])}"><div class="t-main"><b><bdi>{e(w["account_name"])}</bdi></b>: {e(w["headline"])}'
                          + ('' if w["reviewed"] else ' <span class="winmark held">not reviewed yet</span>') + '</div>'
                          + (f'<div class="due">{e(w["overdue"])}</div>' if w["overdue"] else "") + f'<div class="t-meta small muted"><span>{e(w["task"])}</span>' + (f'<span>{e(w["since"])}</span>' if w["since"] else '') + f'<span>To: {e(w["to"])}</span><span>Draft: {draft_html(w)}</span></div></li>')
    watch_html = rare("watch", "h-watch", "Green, on watch", str(len(watch)),
                      '<p class="muted small">Green by the status rules, with several quiet signs from different areas of the relationship. The watch weight is a separate count and never adds to the risk score. It never changes an account\'s status and is not counted against the action budget.</p>'
                      + f'<ul class="top5 plain wins">{"".join(watch_li(w) for w in watch)}</ul>') if watch else ""
    def inj_li(n_):
        return (f'<li data-inj="{e(n_["account_id"])}"><div class="t-main"><button class="link" type="button" data-open="{e(n_["account_id"])}"><bdi>{e(n_["account_name"])}</bdi></button>: '
                f'{e(injection.line(n_))}</div></li>')
    inj_html = rare("injected", "h-inj", "Possible injected instructions", f"{len(inj_all)} found, none followed",
                    '<p class="muted small">Text in your data that reads like an order to an AI. The system did not follow it and it changed no status or score. Check the record at its source. ' + e(injection.DETECTION_NOTE) + '</p>'
                    + f'<ul class="top5 plain">{"".join(inj_li(n_) for n_ in inj_all)}</ul>') if inj_all else ""
    held_li = lambda hd: (f'<li data-held-msg="{e(hd["ticket"] or "")}"><div class="t-main">' + (f'<button class="link" type="button" data-open="{e(hd["account_id"])}"><bdi>{e(hd["account_name"])}</bdi></button>' if hd["account_id"] in accs else f'<b><bdi>{e(hd["account_name"] or "Account not available")}</bdi></b>')
                          + f': “{e(hd["subject"])}”' + (f' to {e(hd["to"])}' if hd["to"] else "") + f'</div><div><span class="state heldst">{e(hd["badge"])}</span> <span class="muted small">{e(hd["day"])}</span></div>{held_box(hd)}</li>')
    held_html = rare("held", "h-held", "Held messages", f"{len(held_all)} waiting for you",
                     '<p class="muted small">Messages the send check stopped. Nothing here was sent. Each one says what to fix, who fixes it and what to do.</p>'
                     + f'<ul class="top5 plain">{"".join(held_li(x) for x in held_all)}</ul>') if held_all else ""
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
    fyi_body = (f'<ul class="stack fyil" style="list-style:none;padding:0;margin:0">{"".join(fyi_li(b) for b in fyi)}</ul>' if fyi else
                (f'<p class="empty">{e(nb)}</p>' if nb else
                 ('<p class="empty">Nothing in this week\'s brief falls outside your accounts.</p>' if fyi_rep and fyi_rep.get("date") == day else
                  '<p class="empty">brief: not assessed (no brief match for today: ask me to match the brief to your accounts)</p>')))
    fyi_html = rare("fyi", "h-fyi", battlecard.FYI_TITLE, str(len(fyi)) if fyi else "none", f'<p class="muted small">{e(battlecard.FYI_LABEL)}</p>' + fyi_body)
    move_chip = (f"{len(since)} since {prev}" if prev else "first run: nothing to compare")
    move_html = rare("moved", "h-move", "What changed", move_chip, f'<div class="grid2"><div class="stack"><h3>Since the last run <small>({e(prev or "none")})</small></h3>{since_html}</div><div class="stack"><h3>Last 7 days</h3>{week_html}</div></div>')
    tone, runhtml = run_line(run, draft_lib.fmt_date(day))
    anchors = [("today", f"Today ({len(top5)})"), ("accounts", f"All accounts ({len(accs)})")] + [(sid, lbl) for sid, lbl, on in (
        ("held", f"Held ({len(held_all)})", held_all), ("register", "Risk register", True), ("watch", f"On watch ({len(watch)})", watch), ("injected", "Injected text", inj_all),
        ("goodnews", f"Good news ({len(wins)})", wins), ("fyi", "Market brief", True), ("moved", "What changed", True), ("calls", "Your calls", True)) if on]
    nav = "".join(f'<a href="#{sid}">{e(lbl)}</a>' for sid, lbl in anchors)
    rare_html = held_html + reg_html + watch_html + inj_html + good_html + fyi_html + move_html
    page = (PAGE.replace("__TOPN__", str(data["top_n"])).replace("__TOP5__", top_html).replace("__RARE__", rare_html).replace("__GLOSS__", gloss).replace("__DELIVERY__", delivery_strip(day))
            .replace("__DIRS__", dirs).replace("__DAY__", e(day)).replace("__ASOF__", e(draft_lib.fmt_date(day))).replace("__N__", str(len(accs))).replace("__COUNTS__", counts).replace("__BYREASON__", by_reason)
            .replace("__RUNTONE__", tone).replace("__RUNICO__", "✓" if tone == "ok" else "!").replace("__RUNLINE__", runhtml).replace("__NAV__", nav).replace("__ROWS__", rows).replace("__PAGE__", str(ROW_PAGE))
            .replace("__OPTS__", opts).replace("__ROPTS__", ropts).replace("__NOTES__", notes_box)
            .replace("__FICTIONAL__", '<span class="chip">Fictional data</span>' if fictional else ('<span class="chip">Your list, demo set-up: wording, thresholds and competitors are the demo\'s until /setup</span>' if (company() or {}).get("profile") == "quick_start" else ""))
            .replace("__DATA__", json.dumps(data).replace("</", "<\\/")))
    import run_status; page = page.replace("<body>", "<body>" + run_status.banner_html(day), 1)      # WI-03: a failure, staleness or stop leads the board
    jp = ROOT / f"state/board/{day}.json"; jp.parent.mkdir(parents=True, exist_ok=True); jp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    dest = ROOT / (out or "site/board.html"); dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(page, encoding="utf-8")
    return dest, day, len(accs), prev, since, week

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%22-4%20-4%20288%20240%22%3E%3Cstyle%3E%40media%20%28prefers-color-scheme%3Adark%29%7B.k%7Bfill%3A%23fff%7D%7D%3C%2Fstyle%3E%3Cdefs%3E%3CclipPath%20id%3D%22s%22%3E%3Cpath%20d%3D%22M172%203C205%203%20242%2022%20245%2078C247%20128%20228%20170%20195%20200C166%20228%20126%20232%2092%20218C52%20204%2018%20188%204%20173C3%20168%207%20165%2014%20163C48%20156%2086%20142%20100%20105C104%2092%2099%2070%20106%2048C116%2018%20141%203%20172%203Z%22%2F%3E%3C%2FclipPath%3E%3C%2Fdefs%3E%3Cpath%20class%3D%22k%22%20d%3D%22M172%203C205%203%20242%2022%20245%2078C247%20128%20228%20170%20195%20200C166%20228%20126%20232%2092%20218C52%20204%2018%20188%204%20173C3%20168%207%20165%2014%20163C48%20156%2086%20142%20100%20105C104%2092%2099%2070%20106%2048C116%2018%20141%203%20172%203Z%22%20fill%3D%22%231F2130%22%2F%3E%3Cg%20clip-path%3D%22url%28%23s%29%22%3E%3Ccircle%20cx%3D%22234%22%20cy%3D%22216%22%20r%3D%2282%22%20fill%3D%22%23E1CCB1%22%2F%3E%3C%2Fg%3E%3Cpath%20d%3D%22M65%20158L106%20101C128%20100%20142%20118%20139%20136C136%20158%20100%20175%2065%20158Z%22%20fill%3D%22%2306ACD3%22%2F%3E%3Cpath%20d%3D%22M236%2042L275%2054C278%2056%20277%2059%20274%2061L244%2079Z%22%20fill%3D%22%23E1CCB1%22%2F%3E%3Ccircle%20cx%3D%22190%22%20cy%3D%2258%22%20r%3D%2214%22%20fill%3D%22%2306ACD3%22%2F%3E%3C%2Fsvg%3E" type="image/svg+xml"><title>Account board · Stuey</title>
<style>
:root{
  --bg:#ffffff; --surface:#ffffff; --sunk:#f5eee2; --ink:#1f2130; --muted:#655f55; --line:#e1ccb1;
  --accent:#1f2130; --accent-ink:#ffffff; --accent-soft:#f1e7d6;
  --ok:#18794e; --ok-soft:#e2f3ea; --warn:#8a5600; --warn-soft:#fbefd7; --bad:#b0400d; --bad-soft:#fbe8db; --info:#0b6f8a; --info-soft:#d8eef4; --na:#5d5f6b; --na-soft:#ececef;
  --display:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; --body:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; --mono:ui-monospace,Menlo,Consolas,monospace;
  --scrim:rgba(31,33,48,.35);
}
@media (prefers-color-scheme: dark){ :root:not([data-theme="light"]){
  --bg:#1f2130; --surface:#272a3d; --sunk:#30344a; --ink:#f3e9da; --muted:#b9ae9e; --line:#3d4158;
  --accent:#e1ccb1; --accent-ink:#1f2130; --accent-soft:#2f3350;
  --ok:#5fd09a; --ok-soft:#173327; --warn:#f0b95a; --warn-soft:#3a2c12; --bad:#f2845a; --bad-soft:#3a2c33; --info:#8fd3e6; --info-soft:#1c3447; --na:#c3c5d0; --na-soft:#363a4f; --scrim:rgba(0,0,0,.55); color-scheme:dark } }
:root[data-theme="dark"]{
  --bg:#1f2130; --surface:#272a3d; --sunk:#30344a; --ink:#f3e9da; --muted:#b9ae9e; --line:#3d4158;
  --accent:#e1ccb1; --accent-ink:#1f2130; --accent-soft:#2f3350;
  --ok:#5fd09a; --ok-soft:#173327; --warn:#f0b95a; --warn-soft:#3a2c12; --bad:#f2845a; --bad-soft:#3a2c33; --info:#8fd3e6; --info-soft:#1c3447; --na:#c3c5d0; --na-soft:#363a4f; --scrim:rgba(0,0,0,.55); color-scheme:dark }
*{box-sizing:border-box}
html{scroll-padding-top:72px}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--body);font-size:15px;line-height:1.55;overflow-wrap:anywhere}
body.locked{overflow:hidden}
.skip{position:absolute;left:-999px;top:8px;background:var(--accent);color:var(--accent-ink);padding:8px 12px;border-radius:8px;z-index:70}
.skip:focus{left:16px}
.wrap{max-width:1180px;margin:0 auto;padding-block:20px 64px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:flex;flex-direction:column;gap:24px}
h1,h2,h3,h4{font-family:var(--display);font-weight:600;text-wrap:balance;margin:0;line-height:1.2}
h1{font-size:clamp(24px,4vw,32px)} h2{font-size:20px} h3{font-size:16px} h4{font-size:13px;color:var(--muted);font-weight:500}
p{margin:0;max-width:75ch} small{color:var(--muted);font-weight:500}
code{font-family:var(--mono);font-size:.92em}
.stack{display:flex;flex-direction:column;gap:12px} .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:999px;padding:2px 10px;font-size:12.5px;color:var(--muted);background:var(--surface);white-space:nowrap}
.winmark{display:inline-block;margin-left:6px;font-size:11px;font-weight:500;padding:0 6px;border-radius:999px;border:1px solid var(--line);background:var(--sunk);color:var(--ink);vertical-align:middle}
.held{color:var(--muted);font-style:italic}
.injmark{display:inline-block;margin-left:6px;font-size:11px;font-weight:500;padding:0 6px;border-radius:999px;border:1px solid var(--warn);background:var(--warn-soft);color:var(--warn);vertical-align:middle}
.tag{display:inline-block;font-family:var(--mono);font-size:11px;padding:0 5px;border-radius:4px;background:var(--sunk);color:var(--muted);border:1px solid var(--line);white-space:nowrap;cursor:help;vertical-align:baseline}
.ok{background:var(--ok-soft);color:var(--ok)} .warn{background:var(--warn-soft);color:var(--warn)} .bad{background:var(--bad-soft);color:var(--bad)} .info{background:var(--info-soft);color:var(--info)}
.exp{background:var(--ok-soft);color:var(--ok)} .none{background:var(--sunk);color:var(--muted)} .na{background:var(--na-soft);color:var(--na)}
.badge{display:inline-block;font-size:12px;font-weight:600;padding:1px 8px;border-radius:999px;white-space:nowrap;border:1px solid currentColor}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:10px;min-width:0} .pad{padding:16px}
button{font:inherit;color:inherit;cursor:pointer}
.btn{border:1px solid var(--line);background:var(--surface);border-radius:8px;padding:7px 12px;font-size:13.5px;font-weight:500;min-height:36px}
.btn.primary{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}
.btn:disabled{opacity:.5;cursor:not-allowed}
.link{all:unset;cursor:pointer;color:var(--accent);font-weight:600;text-decoration:underline;text-underline-offset:2px}
:is(.btn,.tile,.tab,.link,.rowbtn,summary,input,select,a,[tabindex]):focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#dName:focus,main:focus{outline:none}
.muted{color:var(--muted)} .small{font-size:13px} .empty{color:var(--muted);font-size:14px;padding:6px 0}
input,select,textarea{font:inherit;font-size:14px;color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:7px 10px;min-width:0;width:100%}
pre{font-family:var(--mono);font-size:12.5px;background:var(--sunk);padding:10px 12px;border-radius:8px;overflow-x:auto;margin:0;white-space:pre-wrap;overflow-wrap:anywhere}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
[hidden]{display:none!important}
.notes{margin:0;padding-left:20px;font-size:13.5px;color:var(--muted)}
.datanotes{border:1px solid var(--line);border-radius:10px;padding:8px 12px;font-size:13.5px} .datanotes>summary{cursor:pointer;font-weight:600;color:var(--muted)} .datanotes .dn-body{margin-top:6px;display:flex;flex-direction:column;gap:6px}
/* header and run line */
.head{display:flex;flex-direction:column;gap:10px}
.runline{display:flex;gap:10px;align-items:flex-start;border-radius:10px;padding:10px 12px;font-size:14px;border:1px solid var(--line);background:var(--surface)}
.runline .ico{flex:none;width:22px;height:22px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:13px}
.runline.ok .ico{background:var(--ok-soft);color:var(--ok)}
.runline.warn{background:var(--warn-soft);border-color:var(--warn)} .runline.warn .ico{background:var(--surface);color:var(--warn)}
.runline p{max-width:none}
/* sticky calls bar */
.callbar{position:sticky;top:0;z-index:20;background:var(--bg);padding-block:8px;margin-block:-8px}
.callbar .inner{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;border:1px solid var(--warn);background:var(--warn-soft);border-radius:10px;padding:8px 12px}
.callbar strong{color:var(--warn)}
/* counts and jump */
.overview{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:14px;align-items:end}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:8px}
.tile{all:unset;box-sizing:border-box;cursor:pointer;border-radius:10px;padding:10px 12px;display:flex;flex-direction:column;border:1px solid transparent;min-width:0}
.tile b{font-family:var(--display);font-size:28px;line-height:1.1} .tile span{font-size:13px;font-weight:600}
.tile[aria-pressed="true"]{outline:2px solid currentColor;outline-offset:1px}
.tile[aria-disabled="true"]{opacity:.6;cursor:default}
.tile.bad{background:var(--bad-soft);color:var(--bad)} .tile.warn{background:var(--warn-soft);color:var(--warn)} .tile.ok{background:var(--ok-soft);color:var(--ok)} .tile.exp{background:var(--ok-soft);color:var(--ok);border-color:var(--ok)} .tile.exp b::after{content:" +";font-size:20px} .tile.na{background:var(--na-soft);color:var(--na)}
.jump{position:relative}
.jump label{display:block;font-size:12.5px;font-weight:600;margin-bottom:4px}
.jump input{padding:10px 12px;font-size:15px}
.jump ul{position:absolute;left:0;right:0;top:100%;margin:4px 0 0;padding:4px;list-style:none;background:var(--surface);border:1px solid var(--line);border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.12);z-index:30;max-height:300px;overflow:auto}
.jump li{padding:7px 10px;border-radius:6px;cursor:pointer;display:flex;justify-content:space-between;gap:8px;font-size:14px}
.jump li[aria-selected="true"],.jump li:hover{background:var(--accent-soft)}
.anchors{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:13.5px}
.anchors a{color:var(--muted);text-decoration:none;border-bottom:1px solid var(--line)} .anchors a:hover{color:var(--ink)}
/* today list */
.sechead{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:baseline;justify-content:space-between}
.orderkey{font-size:13px;color:var(--muted)}
.top5{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:8px}
.card{display:grid;grid-template-columns:36px minmax(0,1fr) 240px;gap:4px 14px;padding:12px 14px;background:var(--surface);border:1px solid var(--line);border-radius:10px;min-width:0}
.rank{font-family:var(--display);font-size:22px;font-weight:600;color:var(--muted);line-height:1.1}
.t-body{display:flex;flex-direction:column;gap:2px;min-width:0}
.t-main{font-size:15px} .t-for{color:var(--muted)} .t-why{font-size:14px}
.t-also{color:var(--muted);padding-left:10px;border-left:2px solid var(--line)} .t-meta{display:flex;flex-wrap:wrap;gap:2px 14px;align-items:center}
.because{margin-top:2px}
.due{font-weight:600;color:var(--bad);font-size:13px}
.art{border-left:1px solid var(--line);padding-left:14px;display:flex;flex-direction:column;gap:6px;font-size:13px;min-width:0}
.state{display:inline-flex;gap:6px;align-items:center;font-weight:600;font-size:12.5px;padding:2px 8px;border-radius:6px;width:fit-content}
.state.ready{background:var(--ok-soft);color:var(--ok)} .state.heldst{background:var(--bad-soft);color:var(--bad)} .state.nodraft{background:var(--sunk);color:var(--muted)} .state.notrun{background:var(--warn-soft);color:var(--warn)}
.heldbox{grid-column:2 / -1;border:1px solid var(--bad);border-radius:8px;padding:8px 12px;background:var(--bad-soft);font-size:13.5px}
.heldbox summary{cursor:pointer;font-weight:600;color:var(--bad);min-height:28px}
.heldbox .hitem{display:flex;flex-direction:column;gap:2px;padding:6px 0;border-bottom:1px solid var(--line)}
.top5.plain li{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:10px 14px;display:flex;flex-direction:column;gap:4px;min-width:0}
/* accounts */
.filters{display:flex;flex-wrap:wrap;gap:8px;align-items:end}
.filters label{display:flex;flex-direction:column;gap:2px;font-size:12px;color:var(--muted);font-weight:600}
.filters select{width:auto;max-width:100%}
.check{flex-direction:row!important;align-items:center;gap:6px!important;font-size:13px!important;color:var(--ink)!important;font-weight:500!important;padding-bottom:8px}
.check input{width:auto}
.tabs{display:flex;flex-wrap:wrap;gap:6px}
.tab{all:unset;box-sizing:border-box;cursor:pointer;padding:3px 10px;border:1px solid var(--line);border-radius:999px;font-size:12.5px;background:var(--surface)}
.tab[aria-pressed="true"]{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}
.resultline{font-size:13px;color:var(--muted);display:flex;gap:10px;align-items:center;flex-wrap:wrap}
table.acc{width:100%;border-collapse:collapse;font-size:14px}
table.acc caption{text-align:left;font-size:12.5px;color:var(--muted);padding:8px 10px;caption-side:top}
table.acc th[scope="col"]{font-size:12px;text-align:left;color:var(--muted);font-weight:600;padding:8px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
table.acc td,table.acc th[scope="row"]{padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left;font-weight:400}
table.acc tbody tr:last-child>*{border-bottom:0}
.item:hover>*{background:var(--sunk)} .item[aria-current="true"]>*{background:var(--accent-soft)}
.item[aria-current="true"]>th{box-shadow:inset 3px 0 0 var(--accent)}
.rowbtn{all:unset;cursor:pointer;font-weight:600;text-decoration:underline;text-decoration-color:var(--line);text-underline-offset:3px}
.rowbtn b{font-weight:600}
.c-name .seg{display:block;font-size:12px;color:var(--muted)}
.c-why{font-size:13.5px} .c-next{font-size:13.5px} .c-next .due{display:block}
.c-why .why,.c-next .next{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.wmeta{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:center;margin-top:2px} .c-why .trend{font-size:11.5px;margin-top:0}
.c-name{min-width:190px} .c-why .trend .spark{height:16px} .also{display:block;color:var(--muted);font-size:12.5px}
.lbl{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.trend{display:flex;flex-wrap:wrap;gap:2px 8px;align-items:center;min-width:0;margin-top:2px} .dir{display:inline-block;font-size:11.5px;font-weight:600;border-radius:999px;padding:0 6px;white-space:nowrap}
.spark{color:var(--muted);max-width:100%;flex:none}
.c-why .dir.bad{color:var(--bad)} .c-why .dir.ok{color:var(--ok)} .c-why .dir.warn{color:var(--warn)} .c-why .dir.info{color:var(--info)}
.emptyres{padding:18px;text-align:center;display:flex;flex-direction:column;gap:8px;align-items:center}
/* rare sections */
details.rare{background:var(--surface);border:1px solid var(--line);border-radius:10px}
details.rare>summary{list-style:none;cursor:pointer;padding:12px 16px;display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;min-height:44px}
details.rare>summary::-webkit-details-marker{display:none}
details.rare>summary::before{content:"▸";color:var(--muted)}
details.rare[open]>summary::before{content:"▾"}
details.rare>summary h2{font-size:16px} details.rare>summary .chip{white-space:normal}
details.rare .rbody{padding:0 16px 16px;display:flex;flex-direction:column;gap:10px}
.rare-wrap+.rare-wrap{margin-top:-14px}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}
.moves{list-style:none;margin:0;padding:0;display:flex;flex-direction:column}
.moves li{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line)} .moves li:last-child{border-bottom:0}
.path{display:inline-flex;gap:6px;align-items:center}
.bcard{border:1px solid var(--line);border-left:4px solid var(--exp);border-radius:8px;padding:8px 12px;overflow-wrap:anywhere}
.cite{font-size:11px;vertical-align:super;line-height:0}.cite a{text-decoration:none}
.bcard p{margin:4px 0}.bcard .bc-label{font-size:13px;color:var(--muted);font-style:italic}.bcard summary{cursor:pointer;color:var(--accent);padding:4px 0}.bcard ul{margin:4px 0;padding-left:20px}
.glossary ul{margin:0;padding-left:18px;font-size:13.5px;color:var(--muted);display:flex;flex-direction:column;gap:2px} .glossary h2{font-size:15px}
details.log summary{cursor:pointer}
/* calls section */
.calllist{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}
.calllist li{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.calllist code{flex:1 1 240px;background:var(--sunk);padding:6px 8px;border-radius:6px;font-size:12.5px}
/* detail drawer */
.scrim{position:fixed;inset:0;background:var(--scrim);z-index:39}
.drawer{position:fixed;top:0;right:0;bottom:0;width:min(580px,100%);background:var(--surface);border-left:1px solid var(--line);z-index:40;display:flex;flex-direction:column;box-shadow:-12px 0 32px rgba(0,0,0,.12)}
.dhead{display:flex;gap:8px;align-items:center;justify-content:space-between;padding:10px 16px;border-bottom:1px solid var(--line);background:var(--surface)}
.dhead .nav{display:flex;gap:6px}
.dbody{overflow:auto;padding:16px;display:flex;flex-direction:column;gap:16px;overscroll-behavior:contain;flex:1}
.dbody h2{font-size:22px}
.lead{border-radius:10px;padding:12px 14px;font-size:15px}
.lead b{font-family:var(--display)}
.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}
.kv div{background:var(--sunk);border-radius:8px;padding:8px 10px;min-width:0}
.kv .wide{grid-column:1 / -1} .kv small{display:block;font-size:11px;letter-spacing:.03em;text-transform:uppercase} .kv b{font-weight:600;font-size:14px} .kv .hint{display:block;font-size:12px;color:var(--muted)}
.sig{border:1px solid var(--line);border-radius:8px;padding:10px 12px;display:flex;flex-direction:column;gap:6px;min-width:0}
.sig .head{display:flex;flex-direction:row;flex-wrap:wrap;gap:6px;align-items:center}
.sig .renew{font-size:12.5px;color:var(--muted)}
.quote{font-size:13px;color:var(--muted);border-left:2px solid var(--line);padding-left:10px}
td.c-st small{display:block;font-size:11.5px;color:var(--muted);margin-top:3px;max-width:22ch}
.note{border-left:3px solid var(--accent);background:var(--accent-soft);padding:10px 12px;border-radius:0 8px 8px 0;font-size:14px}
ul.why{margin:0;padding-left:20px}
.callbox{border:1px solid var(--line);border-radius:10px;padding:12px 14px;display:flex;flex-direction:column;gap:10px;background:var(--sunk)}
.callbox label{font-size:12.5px;font-weight:600;display:flex;flex-direction:column;gap:2px}
.callbox .btns{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.callbox .done{border:1px solid var(--warn);background:var(--warn-soft);border-radius:8px;padding:8px 10px;font-size:13.5px}
.cmd{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.cmd code{flex:1 1 200px;background:var(--surface);padding:6px 8px;border-radius:6px;font-size:12.5px;border:1px solid var(--line)}
.toast{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:var(--accent);color:var(--accent-ink);padding:10px 14px;border-radius:10px;z-index:60;font-size:14px;box-shadow:0 8px 24px rgba(0,0,0,.2);max-width:calc(100% - 32px)}
.toast button{all:unset;cursor:pointer;margin-left:10px;text-decoration:underline;font-weight:600}
@media (pointer:coarse){ .btn,.tab,.rowbtn,.link,select,input,.jump li,summary,.anchors a,.skip{min-height:44px} .tab,.rowbtn,.link,.anchors a,.skip{display:inline-flex;align-items:center} .anchors{gap:2px 14px} .check input{min-height:0;width:22px;height:22px} }
@media (max-width:860px){ .overview{grid-template-columns:1fr} .card{grid-template-columns:28px minmax(0,1fr)} .art{grid-column:2;border-left:0;padding-left:0;border-top:1px solid var(--line);padding-top:8px} .heldbox{grid-column:1 / -1} }
@media (max-width:640px){
  .tiles{gap:6px} .tile{padding:8px} .tile b{font-size:22px} .tile span{font-size:11.5px;line-height:1.25}
  .runline{font-size:13.5px;padding:8px 10px} .runline .more{display:none}
  .wrap{gap:18px}
  table.acc thead{display:none} table.acc caption{display:block;width:auto}
  table.acc,table.acc tbody,table.acc tr,table.acc td,table.acc th[scope="row"]{display:block;width:100%}
  table.acc tr{border-bottom:1px solid var(--line);padding:10px 12px}
  table.acc td,table.acc th[scope="row"]{border:0;padding:0}
  table.acc td.c-st{margin-top:4px;display:inline-block;width:auto;margin-right:8px} table.acc td.c-why{margin-top:2px} table.acc .wmeta{display:none} .c-name .seg{display:inline;margin-left:6px}
  table.acc td.c-arr,table.acc td.c-ren{display:inline-block;width:auto;margin-right:12px;font-size:12.5px;color:var(--muted);text-align:left}
  table.acc .lbl{position:static;width:auto;height:auto;clip:auto;font-size:11px;text-transform:uppercase;letter-spacing:.03em;color:var(--muted)}
  .drawer{width:100%;border-left:0;box-shadow:none} .scrim{display:none}
  .callbox .btns{grid-template-columns:1fr}
}
@media print{ .callbar,.jump,.filters,.tabs,.drawer,.scrim,.toast,.skip,.anchors,#callsCopy,.cmd button{display:none!important} details.rare{break-inside:avoid} details.rare>.rbody{display:flex} .card,.item{break-inside:avoid} body{font-size:12px} }
</style></head><body>
<a class="skip" href="#main">Skip to today's list</a>
<div class="wrap">
  <header class="head">
    <div class="row">__FICTIONAL__<span class="chip">Run date __DAY__</span><span class="chip">__N__ accounts</span><span class="chip">Read only: this page sends nothing and saves nothing</span></div>
    <h1>Stuey · Account board</h1>
    <div class="runline __RUNTONE__" id="runline" role="status"><span class="ico" aria-hidden="true">__RUNICO__</span><p>__RUNLINE__</p></div>
    <p class="muted small">Renewal dates and days to renewal are as of __ASOF__, the run date. Each status comes from the risk band and the reviewed signals; no agent chose it. Open an account to see why, and say whether you agree.</p>
  </header>
  <div id="callbar" class="callbar" role="region" aria-label="Calls waiting to be saved" hidden><div class="inner" aria-live="polite"><span><strong id="callsN">Not saved yet</strong> <span id="callsSub" class="small"></span></span>
    <span class="row"><button type="button" class="btn primary" id="copyCalls">Copy for Claude</button><button type="button" class="btn" id="reviewCalls">Review calls</button></span></div></div>
  <section class="overview" aria-labelledby="h-states">
    <div class="stack" style="gap:6px"><h2 class="sr" id="h-states">Status counts</h2><div class="tiles">__COUNTS__</div>
      <p class="small muted">Status is what you act on. Tap a count to filter the account list.</p></div>
    <div class="jump"><label for="jump">Jump to account</label>
      <input id="jump" type="text" autocomplete="off" spellcheck="false" placeholder="Type a name, a segment or a status" role="combobox" aria-expanded="false" aria-controls="jumpList" aria-autocomplete="list" aria-describedby="jumpHint">
      <span id="jumpHint" class="sr">Use the arrow keys to choose, Enter to open.</span>
      <ul id="jumpList" role="listbox" aria-label="Matching accounts" hidden></ul></div>
  </section>
  __NOTES__
  <nav class="anchors" aria-label="On this page">__NAV__</nav>
  <main id="main" class="stack" style="gap:28px" tabindex="-1">
    <section id="today" class="stack" aria-labelledby="h-top"><div class="sechead"><h2 id="h-top">Today's top __TOPN__, in order</h2></div>__TOP5__</section>
    <section id="accounts" class="stack" aria-labelledby="h-acc">
      <div class="sechead"><h2 id="h-acc">All accounts</h2><span class="resultline"><span id="shown" aria-live="polite"></span><button type="button" class="link" id="clearF" hidden>Clear filters</button></span></div>
      <div class="filters">
        <label>Status<select id="fs"><option value="">All statuses</option>__OPTS__</select></label>
        <label>Reason<select id="fr"><option value="">All reasons</option>__ROPTS__</select></label>
        <label>Segment<select id="fseg"><option value="">Both segments</option><option value="white_glove">White glove</option><option value="scale">Scale</option></select></label>
        <label>Sort<select id="fsort"><option value="status">Status, then ARR</option><option value="arr">ARR, high to low</option><option value="renew">Renews soonest</option><option value="name">Name A to Z</option></select></label>
        <label class="check"><input type="checkbox" id="frenew"> Renews within 90 days</label>
        <label class="check"><input type="checkbox" id="fwatch"> On watch only</label>
      </div>
      <div class="row"><span class="small muted">Yellow by reason:</span><div class="tabs">__BYREASON__</div></div>
      <div class="row small muted"><span>Trend, context only (it never changes a status):</span>__DIRS__</div>
      <div class="panel">
        <table class="acc" id="accTable"><caption>Accounts, filtered and sorted by the controls above. Open a name for its detail.</caption>
          <thead><tr><th scope="col">Account</th><th scope="col">Status</th><th scope="col">Main reason</th><th scope="col" class="num">ARR</th><th scope="col">Renewal</th><th scope="col">Next step</th></tr></thead>
          <tbody id="accBody">__ROWS__</tbody></table>
        <div id="accEmpty" class="emptyres" hidden></div>
        <div id="accMore" class="row pad" data-page="__PAGE__" hidden><button type="button" class="btn" id="moreBtn">Show more</button><button type="button" class="link" id="allBtn">Show all</button></div>
      </div>
    </section>
    <section id="calls" class="stack" aria-labelledby="h-fb"><h2 id="h-fb">Your calls</h2>
      <div class="panel pad stack"><p class="small">This page cannot save. Each Agree or Disagree waits here, <b>not saved yet</b>, until you copy it to Claude. Claude shows what it will record, and it is recorded only once you say yes. Nothing changes a status until a person tunes and applies new rules (<code>/tune-status</code>).</p>
        <p id="callsEmpty" class="muted small">No calls yet. Open an account and say whether its status is right.</p>
        <ul class="calllist" id="callList"></ul>
        <div class="row"><button class="btn primary" id="callsCopy" type="button" disabled>Copy for Claude</button><button class="btn" id="dl" type="button" disabled>Download as text</button><button class="btn" id="clear" type="button" disabled>Clear all…</button><span class="small muted" id="copied" aria-live="polite"></span></div>
      </div></section>
    <div class="stack" style="gap:24px">__RARE__</div>
  </main>
  <footer class="stack glossary" aria-label="Glossary"><h2>Glossary</h2><ul>__GLOSS__</ul>__DELIVERY__</footer>
</div>
<div class="scrim" id="scrim" hidden></div>
<div class="drawer" id="drawer" role="dialog" aria-modal="false" aria-labelledby="dName" hidden>
  <div class="dhead"><button type="button" class="btn" id="dBack">← Back to accounts</button>
    <span class="nav"><button type="button" class="btn" id="dPrev" aria-label="Previous account">↑ Prev</button><button type="button" class="btn" id="dNext" aria-label="Next account">↓ Next</button></span></div>
  <div class="dbody" id="detail"></div>
</div>
<div class="toast" id="toast" role="status" aria-live="polite" hidden></div>
<script type="application/json" id="data">__DATA__</script>
<script>
(function(){
"use strict";
const D = JSON.parse(document.getElementById('data').textContent), L = D.labels, R = D.reasons;
const $ = (s, r=document) => r.querySelector(s), $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const tone = {red:'bad', yellow:'warn', green_expansion:'exp', green:'ok', not_assessed:'na'}, sevRank = {high:0, medium:1, low:2, info:3};
const SEG = {white_glove:'White glove', scale:'Scale'};
const badge = s => `<span class="badge ${tone[s]||'none'}">${esc(L[s]||s)}</span>`;
const tag = (c, kind) => c ? `<span class="tag" title="${esc((kind||'trigger code') + ' ' + c + (D.codes[c] ? ': ' + D.codes[c] : ''))}">${esc(kind === 'send check' ? (D.send[c] || c) : (D.codes[c] ? D.codes[c] + ' [' + c + ']' : c))}</span>` : '';
const fold = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const phone = () => matchMedia('(max-width:640px)').matches;
const KEY = 'board-calls-' + D.day; let calls = {};
try { calls = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { calls = {}; }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(calls)); } catch (e) {} };
const sq = s => "'" + String(s).replace(/[\r\n]+/g, ' ').replace(/'/g, "'\\''") + "'";
let toastT = null;
function toast(msg, undo){
  const t = $('#toast'); clearTimeout(toastT);
  t.innerHTML = esc(msg) + (undo ? ' <button type="button" id="undoT">Undo</button>' : ''); t.hidden = false;
  if (undo) $('#undoT').onclick = () => { undo(); t.hidden = true; };
  toastT = setTimeout(() => { t.hidden = true; }, undo ? 5000 : 3500);
}
/* ---------- filters, sort, tiles ---------- */
const rows = () => $$('#accBody tr.item');
const N = Object.keys(D.accounts).length;
const PAGE = Number($('#accMore').dataset.page) || 50; let limit = PAGE;      /* WI-46: a large book is shown a page at a time */
function filter(){
  const fs = $('#fs').value, fr = $('#fr').value, seg = $('#fseg').value, rn = $('#frenew').checked, wa = $('#fwatch').checked; let n = 0, s = 0;
  rows().forEach(r => { const d = r.dataset, days = d.days === '' ? null : Number(d.days);
    const ok = (!fs || d.state === fs) && (!fr || d.reasons.split(' ').includes(fr)) && (!seg || d.seg === seg) && (!rn || (days !== null && days >= 0 && days <= 90)) && (!wa || d.watch === '1');
    const show = ok && s < limit; r.hidden = !show; n += ok; s += show; });
  const mo = $('#accMore'); mo.hidden = s >= n;
  if (s < n) { $('#moreBtn').textContent = `Show ${Math.min(PAGE, n - s)} more`; $('#allBtn').textContent = `Show all ${n}`; }
  const any = !!(fs || fr || seg || rn || wa);
  $$('[data-set-state]').forEach(t => t.setAttribute('aria-pressed', String(t.dataset.setState === fs)));
  $$('[data-set-reason]').forEach(t => t.setAttribute('aria-pressed', String(t.dataset.setReason === fr)));
  $('#shown').textContent = s < n ? `${s} of ${n} shown` + (n < N ? ` (${N} accounts in all)` : '') : `${n} of ${N} shown`; $('#clearF').hidden = !any;
  const em = $('#accEmpty'); em.hidden = !!n;
  if (!n) { em.innerHTML = `<p>No account matches these filters${fs ? ': none is ' + esc(L[fs]) + ' today' : ''}.</p><button type="button" class="btn" id="showAll">Show all ${N}</button>`; $('#showAll').onclick = () => { clearFilters(); $('#accTable').focus?.(); }; }
}
function sortRows(){
  const how = $('#fsort').value, b = $('#accBody');
  const num = (v, dflt) => v === '' ? dflt : Number(v);
  const key = {status: r => [Number(r.dataset.order), -num(r.dataset.arr, 0), r.dataset.name], arr: r => [-num(r.dataset.arr, -1), r.dataset.name],
               renew: r => [num(r.dataset.days, 1e9) < 0 ? 1e9 : num(r.dataset.days, 1e9), r.dataset.name], name: r => [r.dataset.name.toLowerCase()]}[how];
  const cmp = (x, y) => { for (let i = 0; i < x.length; i++) { if (x[i] < y[i]) return -1; if (x[i] > y[i]) return 1; } return 0; };
  rows().map(r => [key(r), r]).sort((a, c) => cmp(a[0], c[0])).forEach(([, r]) => b.appendChild(r));
}
function clearFilters(){ ['#fs','#fr','#fseg'].forEach(s => $(s).value = ''); $('#frenew').checked = false; $('#fwatch').checked = false; filter(); }
function toList(){ const s = $('#accounts'); s.scrollIntoView({behavior: reduce ? 'auto' : 'smooth', block: 'start'}); }
$$('[data-set-state]').forEach(t => t.onclick = () => {
  const st = t.dataset.setState;
  if (t.getAttribute('aria-disabled') === 'true') { toast(`No account is ${L[st]} today.`); return; }
  $('#fs').value = $('#fs').value === st ? '' : st; $('#fr').value = ''; filter(); toList(); });
$$('[data-set-reason]').forEach(t => t.onclick = () => { $('#fr').value = $('#fr').value === t.dataset.setReason ? '' : t.dataset.setReason; $('#fs').value = $('#fr').value ? 'yellow' : ''; filter(); });
['#fs','#fr','#fseg','#frenew','#fwatch'].forEach(s => $(s).addEventListener('change', filter));
$('#fsort').addEventListener('change', () => { sortRows(); filter(); });
$('#clearF').onclick = clearFilters;
$('#moreBtn').onclick = () => { limit += PAGE; filter(); };
$('#allBtn').onclick = () => { limit = Infinity; filter(); };
/* ---------- jump to account (accent-insensitive combobox) ---------- */
const jin = $('#jump'), jl = $('#jumpList'); let jsel = -1, jhits = [];
const jdocs = Object.entries(D.accounts).map(([id, a]) => [id, fold([a.name, SEG[a.segment] || a.segment, L[a.status]].join(' '))]);
function jrender(){
  const q = fold(jin.value.trim());
  jhits = q ? jdocs.filter(([, t]) => q.split(/\s+/).every(w => t.includes(w))).slice(0, 8).map(([id]) => id) : [];
  jsel = jhits.length ? 0 : -1;
  jl.innerHTML = jhits.map((id, i) => `<li role="option" id="jo-${i}" data-id="${esc(id)}" aria-selected="${i === jsel}"><bdi>${esc(D.accounts[id].name)}</bdi> ${badge(D.accounts[id].status)}</li>`).join('')
    || (q ? '<li role="option" aria-disabled="true" aria-selected="false">No account matches</li>' : '');
  const open = !!q; jl.hidden = !open; jin.setAttribute('aria-expanded', String(open));
  jmark();
}
function jmark(){ $$('li[role=option]', jl).forEach((li, i) => li.setAttribute('aria-selected', String(i === jsel))); if (jsel >= 0) jin.setAttribute('aria-activedescendant', 'jo-' + jsel); else jin.removeAttribute('aria-activedescendant'); }
function jclose(){ jl.hidden = true; jin.setAttribute('aria-expanded', 'false'); jin.removeAttribute('aria-activedescendant'); }
jin.addEventListener('input', jrender);
jin.addEventListener('keydown', ev => {
  if (ev.key === 'ArrowDown' && jhits.length) { jsel = (jsel + 1) % jhits.length; jmark(); ev.preventDefault(); }
  else if (ev.key === 'ArrowUp' && jhits.length) { jsel = (jsel - 1 + jhits.length) % jhits.length; jmark(); ev.preventDefault(); }
  else if (ev.key === 'Enter') { if (jsel >= 0) { ev.preventDefault(); const id = jhits[jsel]; jclose(); open(id, true, jin); } }
  else if (ev.key === 'Escape') { jclose(); }
});
jl.addEventListener('mousedown', ev => { const li = ev.target.closest('li[data-id]'); if (!li) return; ev.preventDefault(); jclose(); open(li.dataset.id, true, jin); });
jin.addEventListener('blur', () => setTimeout(jclose, 100));
/* ---------- calls (this page cannot save) ---------- */
const clean = s => String(s).replace(/[\r\n]+/g, ' ').trim();
function feedbackLine(id){ const c = calls[id], a = D.accounts[id]; if (!c || !a) return '';      // one line /tell accepts (scripts/feedback_text.py); an agree names the status it agrees with
  const to = c.call === 'agree' ? a.status : c.call;
  return `/tell ${clean(a.name)} is ${L[to]}` + (c.why ? ' because ' + clean(c.why) : ''); }
function commands(){
  const ids = Object.keys(calls).filter(id => D.accounts[id]);
  const out = ids.map(feedbackLine);
  ['#dl','#clear','#callsCopy'].forEach(s => $(s).disabled = !out.length);
  $('#callList').innerHTML = ids.map(id => `<li><code>${esc(feedbackLine(id))}</code><button type="button" class="btn" data-remove="${esc(id)}">Remove</button></li>`).join('');
  $('#callsEmpty').hidden = !!ids.length;
  $$('[data-remove]').forEach(b => b.onclick = () => removeCall(b.dataset.remove));
  const bar = $('#callbar'); bar.hidden = !ids.length;
  $('#callsN').textContent = `Not saved yet: ${ids.length} call${ids.length === 1 ? '' : 's'} waiting`;
  $('#callsSub').textContent = 'Copy them to Claude to save them.';
  rows().forEach(r => r.toggleAttribute('data-call', !!calls[r.dataset.account]));
  return out;
}
function removeCall(id){ const was = calls[id]; delete calls[id]; save(); commands(); if (sel === id) detail(id);
  toast(`Call on ${D.accounts[id].name} removed.`, () => { calls[id] = was; save(); commands(); if (sel === id) detail(id); }); }
async function copyText(text, fallbackEl, msgEl){
  try { await navigator.clipboard.writeText(text); msgEl.textContent = 'Copied. Paste it to Claude to save.'; return true; }
  catch (e) { const r = document.createRange(); r.selectNodeContents(fallbackEl); getSelection().removeAllRanges(); getSelection().addRange(r); msgEl.textContent = 'Selected: press Ctrl+C or ⌘C.'; return false; }
}
const claudeText = () => Object.keys(calls).filter(id => D.accounts[id]).map(feedbackLine).join('\n') + '\n';
$('#callsCopy').onclick = () => copyText(claudeText(), $('#callList'), $('#copied'));
const copyToast = ok => toast(ok ? 'Copied the calls for Claude. They are saved only once Claude records them.' : 'Could not copy here: the calls are selected in Your calls; press Ctrl+C or ⌘C.');
$('#copyCalls').onclick = async () => copyToast(await copyText(claudeText(), $('#callList'), $('#copied')));
$('#reviewCalls').onclick = () => { $('#calls').scrollIntoView({behavior: reduce ? 'auto' : 'smooth'}); $('#callsCopy').focus({preventScroll:true}); };
$('#dl').onclick = () => { const b = new Blob(['Status calls from the board of ' + D.day + '. Not saved yet: paste these into Claude.\n' + commands().join('\n') + '\n'], {type:'text/plain'});
  const u = URL.createObjectURL(b), l = Object.assign(document.createElement('a'), {href:u, download:`status_calls_${D.day}.txt`}); document.body.appendChild(l); l.click(); l.remove(); setTimeout(() => URL.revokeObjectURL(u), 1000); };
$('#clear').onclick = () => { const n = Object.keys(calls).length; if (!n || !confirm(`Clear all ${n} call${n === 1 ? '' : 's'}? They were not saved, so they will be gone.`)) return; calls = {}; save(); commands(); if (sel) detail(sel); };
/* ---------- detail drawer ---------- */
let sel = null, opener = null, pushed = false;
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
const kindWord = {risk:'Risk', adoption:'Adoption', expansion:'Expansion'};
function emptySignals(){
  return '<p class="muted small">' + Object.entries(D.kinds).map(([k, st]) => `${kindWord[k] || k}: ${st === 'reviewed' ? 'checked, none found' : 'not checked (' + esc(st) + ')'}`).join(' · ')
    + (D.unreviewed.length ? '. Not checked is not good news.' : '.') + '</p>';
}
function heldHtml(h){
  return `<div class="heldbox" style="grid-column:auto"><p><b>${esc(h.badge)}</b>: “${esc(h.subject)}”${h.to ? ' to ' + esc(h.to) : ''}</p>` + h.items.map((x, i) => `<div class="hitem"><p><b>${i + 1}.</b> ${esc(x.plain)} ${tag(x.code, 'send check')}</p>${x.ok_but_blocks ? '<p class="small">The check itself reads ok, but it still stops the send.</p>' : ''}<p class="small"><b>Who fixes it:</b> ${esc(x.who)}. <b>What to do:</b> ${esc(x.say)}</p></div>`).join('')
    + `<p class="small"><b>${esc(h.by_hand)}</b></p><details class="log small"><summary>How to record what you did</summary><p class="small muted">${esc(h.record)}</p></details></div>`;
}
function copyLine(text){ return `<div class="cmd"><code>${esc(text)}</code><button type="button" class="btn" data-copy="${esc(text)}">Copy</button></div>`; }
function visibleOrder(){ const v = rows().filter(r => !r.hidden).map(r => r.dataset.account); return v.includes(sel) ? v : rows().map(r => r.dataset.account); }
function detail(id){
  const a = D.accounts[id]; if (!a) return; sel = id;
  rows().forEach(r => r.setAttribute('aria-current', r.dataset.account === id ? 'true' : 'false'));
  const sigs = a.signals.map(s => `<div class="sig"><div class="head"><span class="badge ${({high:'bad',medium:'warn',low:'info',info:'info'})[s.severity]||'none'}">${esc(s.severity)}</span><span class="chip">${esc(kindWord[s.kind] || s.kind)} · ${esc(s.status)}</span>${tag(s.trigger_id)}</div>
      <div>${esc(s.plain)}</div><div class="renew">${esc(s.renewal)}${s.evidence_dates.length ? ' · ' + s.evidence_dates.map(esc).join('; ') : ''}</div>${s.evidence.map(ev => `<div class="quote"><span class="tag">${esc(ev.tool || ev.source)} ${esc(ev.record_id)}</span> ${esc(ev.date || 'date not available')}${ev.speaker ? ' · ' + esc(ev.speaker) : ''}${ev.quote && ev.source !== 'compute_risk' ? `<br>“${esc(ev.quote)}”` : ''}</div>`).join('')}</div>`).join('');
  const c = calls[id], others = '<option value="">It should be...</option>' + D.order.filter(s => s !== a.status).map(s => `<option value="${s}">${esc(L[s])}</option>`).join('');
  const top = D.top5.find(t => t.account_id === id), held = D.held.filter(h => h.account_id === id);
  const art = top ? `<div class="kv"><div><small>Next step</small><b>${esc(top.step)}</b><span class="hint">${esc(top.artefact.text)}</span></div></div>` : '';
  const ask = [`/why ${a.name}`, `/prep ${a.name}`].concat(a.segment === 'white_glove' ? [`/prep ${a.name} qbr`] : []);
  const mr = a.main_reason, thr = D.risk_thresholds.length ? `Higher is worse. The risk bands start at ${D.risk_thresholds.join(', ')}.` : 'Higher is worse.';
  const ix = visibleOrder().indexOf(id);
  $('#detail').innerHTML = `<div class="stack" style="gap:6px"><h2 id="dName" tabindex="-1"><bdi>${esc(a.name)}</bdi></h2><div class="row">${badge(a.status)}<span class="chip">${esc(SEG[a.segment] || a.segment)}</span>${a.watch ? '<span class="winmark watch">Green, on watch</span>' : ''}</div></div>
    <div class="lead ${tone[a.status] || 'none'}"><b>${esc(L[a.status])} because:</b> ${esc(mr.text)} ${tag(mr.code)}</div>
    <div class="stack" data-would-change="1"><h3>What would change it</h3><ul class="why">${(a.would_change || []).map(w => `<li>${esc(w)}</li>`).join('') || '<li>not available</li>'}</ul></div>
    <div class="kv"><div><small>ARR</small><b>${esc(a.arr.text)}</b></div><div><small>Renewal</small><b>${esc(a.renewal_text)}</b></div>
      <div><small>Risk score</small><b>${a.risk_score == null ? 'not available' : esc(a.risk_score)}</b><span class="hint">${esc(thr)}</span></div>
      <div><small>Expansion evidence</small><b>${esc(a.expansion_word)}</b></div><div class="wide"><small>Next step</small><b>${esc(a.next_step)}</b>${a.overdue ? `<span class="due">${esc(a.overdue)}</span>` : ''}${a.also_step ? `<span class="hint">Also: ${esc(a.also_step)}</span>` : ''}</div></div>
    ${a.call ? `<div class="note" data-your-call="1"><b>${esc(a.call_text)}</b>: ${esc(a.call.reason || 'no reason given')}. <span class="muted small">Your call holds ${a.call.until ? 'until ' + esc(a.call.until) : 'until the computed status changes'}; the computed status is unchanged.</span></div>` : ''}${a.tuned ? `<p class="small muted" data-tuned="1">${esc(a.tuned)}.</p>` : ''}
    ${top ? `<p class="small"><b>Prepared:</b> ${esc(top.artefact.text)}. ${esc(top.ranked_because)}</p>` : ''}
    ${held.map(heldHtml).join('')}
    <div class="callbox"><h3>Your call on <bdi>${esc(a.name)}</bdi></h3>
      <p class="small muted">The board says <b>${esc(L[a.status])}</b>. This page cannot save: a call waits on this page until you copy it to Claude.</p>
      ${c ? `<div class="done" role="status">Not saved yet: you said <b>${c.call === 'agree' ? esc(L[a.status]) + ' looks right' : 'it should be ' + esc(L[c.call])}</b>${c.why ? ' (' + esc(c.why) + ')' : ''}. Copy it to Claude to save it.<div class="cmd"><code>${esc(feedbackLine(id))}</code><button type="button" class="btn primary" id="copyHere">Copy for Claude</button></div><button class="link" type="button" id="undo">Remove my call</button></div>` : ''}
      <label for="should">It should be<select id="should">${others}</select></label>
      <label for="why">Because (optional)<input id="why" type="text" autocomplete="off"></label>
      <div class="btns"><button class="btn" type="button" id="agree">Agree: ${esc(L[a.status])} is right</button><button class="btn" type="button" id="dis" disabled>Disagree</button></div></div>
    <div class="stack"><h3>Why</h3><ul class="why">${a.why.map(w => `<li>${esc(w)}</li>`).join('')}</ul></div>
    ${a.injections.length ? `<div class="note"><b>Possible injected instruction, not followed:</b><ul>${a.injections.map(n => `<li>${esc(n.line)}</li>`).join('')}</ul></div>` : ''}
    <div class="stack"><h3>Signals today (${a.signals.length}, worst first; dismissed ones not shown)</h3>${sigs || emptySignals()}</div>
    <div class="stack"><h3>Ask Claude</h3>${ask.map(copyLine).join('')}</div>
    ${(a.decks && a.decks.length) ? `<div><h3>Decks</h3>${a.decks.map(k => `<p class="small" data-deck-kind="${esc(k.kind)}" data-deck-ready="${k.ready ? '1' : '0'}"><b>${esc(k.label)}</b>${k.slides ? ` (${k.slides} slides)` : ''}: <a href="../${esc(k.pptx)}" data-deck="1">Open the deck</a>${k.pdf ? ` &middot; <a href="../${esc(k.pdf)}">PDF</a>` : ''}. Held for you: never sent.</p>`).join('')}</div>` : (a.deck ? `<div><h3>Deck</h3><p class="small"><a href="../${esc(a.deck)}" data-deck="1">Open the deck</a></p></div>` : '')}
    ${a.battle_cards.length ? `<div class="stack"><h3>Battle card${a.battle_cards.length > 1 ? 's' : ''} for this account</h3>${a.battle_cards.map(bcard).join('')}</div>` : ''}
    ${a.parked ? `<div class="note"><b>Parked expansion:</b> ${esc(a.parked.note)}. <span class="muted small">${a.parked.triggers.map(t => tag(t)).join(' ')}</span></div>` : ''}
    ${a.carried ? `<div class="note" data-carried="1"><b>Carried forward.</b> ${esc(a.carried)}</div>` : ''}
    ${(a.quiet || []).length ? `<div class="stack"><p class="muted small">${a.quiet.map(esc).join('<br>')}</p></div>` : ''}
    <div class="stack"><h3>Trend (context only, never changes the status)</h3><div title="${esc(a.direction_why)}">${a.trend_html}${a.spark_text ? `<p class="small" data-spark-text="1">${esc(a.spark_text)}</p>` : ''}<p class="small muted">${esc(a.direction_why)}</p></div></div>
    <div><h3>History</h3><div class="row">${a.history.map(r => `<span class="small">${esc(r.date)} ${badge(r.status)}</span>`).join('') || '<span class="muted small">not available</span>'}</div></div>`;
  $('#dPrev').disabled = ix <= 0; $('#dNext').disabled = ix < 0 || ix >= visibleOrder().length - 1;
  const sh = $('#should'), dis = $('#dis');
  sh.onchange = () => { const v = sh.value; dis.disabled = !v; dis.textContent = v ? 'Disagree: record ' + L[v] : 'Disagree'; };
  const after = () => { save(); commands(); detail(id); const b = $('#copyHere'); b && b.focus({preventScroll:true}); };      // the Copy inside the panel: the sticky bar sits under the drawer
  if ($('#copyHere')) $('#copyHere').onclick = async () => copyToast(await copyText(claudeText(), $('#callList'), $('#copied')));
  $('#agree').onclick = () => { calls[id] = {call:'agree', why: $('#why').value.trim()}; after(); };
  dis.onclick = () => { if (!sh.value) return; calls[id] = {call: sh.value, why: $('#why').value.trim()}; after(); };
  if ($('#undo')) $('#undo').onclick = () => { removeCall(id); $('#dName').focus(); };
  $$('[data-copy]', $('#detail')).forEach(b => b.onclick = async () => { try { await navigator.clipboard.writeText(b.dataset.copy); toast('Copied: ' + b.dataset.copy); } catch (e) { const r = document.createRange(); r.selectNodeContents(b.previousElementSibling); getSelection().removeAllRanges(); getSelection().addRange(r); toast('Selected: press Ctrl+C or ⌘C.'); } });
}
function open(id, push, from){
  if (!D.accounts[id]) return;
  const wasOpen = !$('#drawer').hidden;
  if (!wasOpen) opener = from || document.activeElement;
  detail(id);
  $('#drawer').hidden = false; $('#scrim').hidden = phone() ? true : false;
  $('#drawer').setAttribute('aria-modal', phone() ? 'true' : 'false');
  document.body.classList.toggle('locked', phone());
  const h = '#account=' + encodeURIComponent(id);
  if (location.hash !== h) { if (push && !wasOpen) { history.pushState({board:1}, '', h); pushed = true; } else history.replaceState(history.state, '', h); }
  $('#dName').focus({preventScroll:true}); $('#detail').scrollTop = 0;
}
function shut(fromHistory){
  if ($('#drawer').hidden) return;
  $('#drawer').hidden = true; $('#scrim').hidden = true; document.body.classList.remove('locked');
  rows().forEach(r => r.setAttribute('aria-current', 'false'));
  const id = sel; sel = null;
  if (!fromHistory) { if (pushed) { pushed = false; history.back(); } else history.replaceState(null, '', location.pathname + location.search); }
  else pushed = false;
  const vis = el => el && el.isConnected && el !== document.body && !el.closest('[hidden]');      /* a row paged out of view cannot take focus: the jump box does */
  const row = $(`tr.item[data-account="${CSS.escape(id)}"] .rowbtn`);
  const back = vis(opener) ? opener : vis(row) ? row : $('#jump');
  if (back) back.focus({preventScroll:false});
  opener = null;
}
function step(d){ const v = visibleOrder(), i = v.indexOf(sel), n = v[i + d]; if (n) open(n, false); }
$('#dBack').onclick = () => shut(false); $('#scrim').onclick = () => shut(false);
$('#dPrev').onclick = () => step(-1); $('#dNext').onclick = () => step(1);
document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && !$('#drawer').hidden && !ev.target.closest('#jump')) { ev.preventDefault(); shut(false); } });
function fromHash(){ const m = /^#account=(.+)$/.exec(location.hash); const id = m ? decodeURIComponent(m[1]) : null;
  if (id && D.accounts[id]) { if (sel !== id) open(id, false); } else if (!$('#drawer').hidden) shut(true); }
window.addEventListener('popstate', fromHash); window.addEventListener('hashchange', fromHash);
document.addEventListener('click', ev => { const b = ev.target.closest('[data-open]'); if (!b) return; ev.preventDefault(); open(b.dataset.open, true, b); });
$$('.anchors a').forEach(a => a.addEventListener('click', () => { const t = document.getElementById(a.getAttribute('href').slice(1)); if (t && t.tagName === 'DETAILS') t.open = true; }));
{ const dn = $('#datanotes'); if (dn && matchMedia('(max-width:760px)').matches) dn.open = false; }      // a phone opens on the counts; the notes are one tap away
window.addEventListener('beforeprint', () => $$('details.rare, #datanotes').forEach(d => { d.dataset.wasOpen = d.open ? '1' : ''; d.open = true; }));
window.addEventListener('afterprint', () => $$('details.rare, #datanotes').forEach(d => { d.open = d.dataset.wasOpen === '1'; }));
commands(); filter(); fromHash();
})();
</script></body></html>
"""

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    dest, day, n, prev, since, week = build(flag(sys.argv, "--out"))
    print(f"board for {day}: {n} accounts; {len(since)} moved since {prev or 'no earlier run'}, {plain.plural(len(week), 'change')} in the last 7 days -> {dest.relative_to(ROOT) if dest.is_relative_to(ROOT) else dest}")

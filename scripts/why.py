#!/usr/bin/env python3
"""Explain one account's status in plain words, from the run's own files. No model; nothing is written.

Usage: python3 scripts/why.py "<account id or name>" [--day YYYY-MM-DD]

Reads state/health/<day>.json (scripts/health_status.py), state/risk/<day>.json, the day's signals, actions/queue.json
and the expansion gate file, and prints:
  the status and the reasons behind it
  each signal that counts towards it, with one line of evidence, and the other open signals
  what was set aside, parked or queued, and why
  what would change the status and how far away that is: every line is tried with health_status.decide on the
  account's stored features, never worked out by hand
  how to disagree
  a Trajectory section: the direction sentence, one line per assessed series, today's shadow trend candidates (context for the
  analysts; they do not change the status) and the series not assessed, all copied from data/trends/<id>.json and
  signals/trend/<day>.candidates.jsonl (written by compute_trends.py and trend_triggers.py); nothing is worked out here
A name may be the full name or its first word(s) when only one account starts that way.
"""
import status_words as sw
import difflib, re, sys
from common import licence_words, red_sentence, ROOT, company, today, load_json, read_jsonl, final_signals, flag, vocab
from common import plural as count_noun
import health_status as H, tune_status, plain, injection, status_override

CAUSE = {"risk": "the risk score has reached the Yellow line or more",      # replaced by cause_text() with the account's real band "risk-pending": "a higher status is waiting for a second run to confirm it",
         "support": "a P1 (urgent) support ticket is open", "adoption": "a high-severity adoption signal is open", "champion": "the champion or sponsor has left (an open R-04): a departure is a fact on the contact record, so it is never left under Green",
         "expansion": "the expansion evidence reaches the opportunity line",
         "not-assessed": "risk was not scored for this account in this run, so it has no status yet (Not assessed, never Green)",
         "churned": "the lifecycle stage in your file says the customer has churned, so it is not given a Green status",
         "stale": "a source the status rests on is stale or missing today, so the last assessed status is held (stale, direction unknown)"}

def cause_text(code, v, cfg):
    """One reason line. The risk reason names the account's real band and score, and for Red the line from config."""
    if code == "risk" and v.get("risk_band"):
        if v["status"] == "red": return f"{plain.status_score(v['risk_score'], cfg)}: " + red_sentence(cfg)
        return f"{plain.status_score(v['risk_score'], cfg)}, at or over the Yellow line"
    return CAUSE.get(code, code)

def detail_word(line, cfg):
    """A status 'why' line with the risk band shown as a risk score (no colour word of its own) and codes given plain titles."""
    m = re.fullmatch(r"risk band \w+ \(score ([\d.]+)\)", line)
    if m: return plain.status_score(float(m.group(1)), cfg)
    m = re.fullmatch(r"band (\w+) pending a second run \(score ([\d.]+)\)", line)
    if m: return f"{plain.status_score(float(m.group(2)), cfg)}; a higher status waits for the next run to agree"
    return plain.plainly(line).replace("signal(s)", "signals")

def find_account(q, accts):
    """(account id, None) or (None, what is wrong). accts: {id: name}. Case-insensitive: an exact id or name first, then any part
    of a name or id. When nothing matches, suggest the closest names (difflib)."""
    q = (q or "").strip(); low = q.lower()
    hit = [k for k, n in accts.items() if low in (k.lower(), n.lower())]
    if not hit and low: hit = [k for k, n in accts.items() if low in n.lower() or low in k.lower()]
    if len(hit) == 1: return hit[0], None
    if not hit:
        by_name = {n: k for k, n in accts.items()}
        close = difflib.get_close_matches(q, list(by_name) + list(accts), n=3, cutoff=0.5)
        names = list(dict.fromkeys(accts[by_name[c]] if c in by_name else accts[c] for c in close))
        more = f" Did you mean {', '.join(repr(x) for x in names)}?" if names else " Use the account's full name or its id, as shown on /today."
        return None, f"no account called {q!r} in today's status file.{more}"
    return None, f"{q!r} matches {len(hit)} accounts: " + ", ".join(sorted(accts[k] for k in hit)) + ". Give the full name."

def names(cfg):
    """Trigger id -> short name, from the capability profile, else the risk config."""
    out = {t: v["name"] for t, v in cfg["risk"]["triggers"].items()}
    for u in (load_json("state/capabilities.json") or {}).get("use_cases", []): out.setdefault(u["id"], u["name"])
    out["E-01"] = "At or over " + licence_words(cfg)[0]      # the licence, the allowance, or both: the company's words (common.licence_words)
    return out

def evidence_line(s):
    e = (s.get("evidence") or [{}])[0]
    q = " ".join(str(e.get("quote", "")).split()[:20])
    rid = str(e.get("record_id", ""))
    if not IDS and re.match(r"(risk|adoption|expansion|trend)-", rid): rid = ""      # a derived signal's own id is for the log; --ids shows it
    return f"{e.get('source', 'source not available')} {rid}".replace("  ", " ").strip() + f", {e.get('date', 'date not available')}: \"{q}\""

def moves(f, L):
    """Each single change that would move the status, as dicts {what, field, now, at, gap, to}, nearest first.
    Every 'to' is what health_status.decide returns for the changed features."""
    state = H.decide(f, **L); out = []
    def tryit(what, field, at, gap, **change):
        to = H.decide({**f, **change}, **L)
        if to != state: out.append({"what": what, "field": field, "now": f.get(field), "at": at, "gap": round(gap, 1), "to": to})
    s, p = f.get("risk_score"), f.get("expansion_points") or 0
    if s is not None:
        for line in ("red_min", "yellow_min"):
            if s < L[line]: tryit("risk_up", "risk_score", L[line], L[line] - s, risk_score=L[line])
        for line in ("red_min", "yellow_min"):
            if s >= L[line]: tryit("risk_down", "risk_score", L[line], s - L[line], risk_score=round(L[line] - 0.1, 1))
    if p < L["exp_min"]: tryit("expansion_up", "expansion_points", L["exp_min"], L["exp_min"] - p, expansion_points=L["exp_min"], customer_evidence=True)
    elif state == "green_expansion": tryit("expansion_down", "expansion_points", L["exp_min"], p - L["exp_min"], expansion_points=round(L["exp_min"] - 0.1, 1))
    for k in ("p1_open", "high_adoption", "pending"):
        if f.get(k): tryit(f"clear_{k}", k, None, 0, **{k: False})
    if state in ("yellow", "red") and not any(m["to"] in ("green", "green_expansion") for m in out):
        clear = {"p1_open": False, "high_adoption": False, "pending": False}
        if s is not None and s >= L["yellow_min"]: clear["risk_score"] = round(L["yellow_min"] - 0.1, 1)
        tryit("clear_all", "all", None, 0, **clear)
    seen = set(); uniq = []
    for m in sorted(out, key=lambda m: m["gap"]):
        if (m["what"], m["to"]) not in seen: seen.add((m["what"], m["to"])); uniq.append(m)
    return uniq

def cheapest(points, gap, skip=()):
    """The smallest single trigger whose full points cover the gap, or None."""
    c = sorted((v, t) for t, v in points.items() if v is not None and v >= gap and t not in skip)
    return c[0] if c else None

def say_move(m, lab, cfg, tn, have_risk, have_exp, have_cust=False, still=0):
    to = lab[m["to"]]
    tail = (f" That is what the status rules count; it does not make the {plain.plural(still, 'other open sign')} listed above go away." if still else "")
    if m["what"] == "risk_up":
        c = cheapest({t: v["points"] for t, v in cfg["risk"]["triggers"].items()}, m["gap"], skip=have_risk)
        ex = f" For example, one new {plain.label(c[1])} ({c[0]} points at full weight) would cross it." if c else " No single risk signal is worth that much; it would take more than one."
        return f"A risk score of {m['at']} makes it {to}; it is at {m['now']}, {m['gap']} below.{ex}"
    if m["what"] == "risk_down":
        return f"It would be {to} below a risk score of {m['at']}; it is at {m['now']}, {m['gap']} above that. Risk signals count less as they age and drop out when they expire or are dismissed."
    if m["what"] == "expansion_up":
        hx = cfg["health"]["expansion"]; c = cheapest(hx["points"], m["gap"], skip=have_exp)
        ex = f" For example, a confirmed {plain.label(c[1])} ({c[0]} points)" + (" would reach it." if c[1] in hx["customer_evidence_triggers"] or have_cust else ", with something the customer did or said behind it, would reach it.") if c else " No single signal is worth that much."
        return f"{to} (an expansion opportunity) needs {m['at']} points; it has {m['now']}, {m['gap']} short.{ex}"
    if m["what"] == "expansion_down": return f"Below {m['at']} expansion points it would be {to}; it has {m['now']}, {m['gap']} at or above it."
    if m["what"] == "clear_p1_open": return f"By the status rules, once the open P1 ticket is closed it would be {to}." + tail
    if m["what"] == "clear_high_adoption": return f"By the status rules, once the high-severity adoption signal is resolved it would be {to}." + tail
    if m["what"] == "clear_pending": return f"If the second run does not confirm the higher band it would be {to}." + tail
    return f"Only once every reason above is cleared would it be {to}." + tail

def change_lines(v, risk, cfg, still=0):
    """The 'what would change it' sentences for one account (nearest first), from its stored features; the same lines /why prints.
    v: the account's entry in state/health/<day>.json; risk: its entry in state/risk/<day>.json or None; still: count of other open signs."""
    lab = H.labels(cfg); tn = names(cfg); f = v["features"]; L = tune_status.current(cfg)
    have_risk = {t for c in (risk or {}).get("contributions", []) for t in c["triggers"]}; have_exp = {p["trigger_id"] for p in v.get("expansion_parts") or []}
    return [say_move(m, lab, cfg, tn, have_risk, have_exp, f.get("customer_evidence"), still) for m in moves(f, L)] or ["no single change on record would move it"]

WATCH_WHY = ("green because nothing pushes it to yellow or red, BUT on watch: several quiet signs together. "
             "The watch weight is a separate count and never adds to the risk score.")

def watch_entry(aid, day):
    """The account's entry in today's actions/queue.json watch list, or {}."""
    q = load_json("actions/queue.json") or {}
    if q.get("date") != day: return {}
    return next((w for w in q.get("watch") or [] if w.get("account_id") == aid), {})

def evidence_tail(i, day):
    """'(source record, date)' for a sign: no email addresses, and no date after the run date."""
    e = (i.get("evidence") or [{}])[0]
    rid = str(e.get("record_id") or ""); rid = "" if "@" in rid else rid
    d = plain.draft_lib.parse_date(e.get("date"))
    ds = "date not available" if not d else (None if d.isoformat() > str(day) else plain.short_date(d))
    return "(" + " ".join(x for x in (e.get("source", "source not available"), rid) if x) + (f", {ds}" if ds else "") + ")"

def watch_lines(v, aid, day):
    """The "Green, on watch" block for a watched account, in plain words; nothing for an account that is not watched. The state above is untouched by it."""
    w = v.get("watch")
    if not w: return []
    qc = H.quiet_config(); ent = watch_entry(aid, day)
    n, k = len(w["indicators"]), len(w["families"]); mf = qc["min_families"]
    w = {**w, "indicators": ent.get("indicators") or w["indicators"]}      # the queue's copy carries `also_open`
    ww = {**w, "renewal_date": ent.get("renewal_date") or (load_json(f"data/accounts/{aid}.json", {}) or {}).get("renewal", {}).get("date")}
    clauses = {i["trigger_id"]: c for i, c in zip(sorted(w["indicators"], key=lambda i: (-(i.get("points") or 0), str(i.get("trigger_id")))), plain.watch_signs(ww, day))}
    out = [f"{plain.WATCH_NAME} because {n} quiet sign{'s' if n != 1 else ''} from {k} area{'s' if k != 1 else ''} ({', '.join(w['families'])}) add up to watch weight {w['points']}; "
           f"the watch starts at {qc['min_points']}, with signs from at least {plain.NUMBER_WORD.get(mf, mf)} areas ({plain.AREAS}):"]
    for i in sorted(w["indicators"], key=lambda i: (-(i.get("points") or 0), str(i.get("trigger_id")))):
        out.append(f"  - {clauses[i['trigger_id']]} {evidence_tail(i, day)}" + ("" if not i.get("doubt") else f" [reviewer's doubt: {' '.join(str(i['doubt']).split()[:20])}]"))
    if any(i["trigger_id"] == "Q-04" for i in w["indicators"]):
        out.append("  Quiet support counts only when other areas are quiet too: on its own, fewer tickets from a calm, busy customer is good news, and it is not a sign.")
    if plain.watch_since(w): out.append(f"  {plain.watch_since(w)}.")
    out.append("  The watch does not change the status and is not part of the risk score." + ("" if w.get("reviewed") else " These signs have not been reviewed yet today."))
    out.append("  What would clear it: " + "; ".join(sorted({plain.quiet_clear(i) for i in w["indicators"]})) + f". It clears when what is left is under a watch weight of {qc['min_points']} or from one area only.")
    out.append(f"  {plain.watch_task(ent or {'play': w.get('play')})}.")
    return out

DIR_NAMES = {"activation_pct": vocab().live_noun, "active_30d_pct": "active share", "tickets_opened": "tickets opened"}

def direction_label(tr):
    """The direction word, naming the measure it comes from when that is not activation alone: 'worsening (active share)'. Copied from each series' own direction; nothing is worked out."""
    d = tr.get("direction", "not assessed")
    if d not in ("worsening", "improving", "mixed"): return d
    names = []
    for k, nm in DIR_NAMES.items():
        s = (tr.get("series") or {}).get(k) or {}
        if str(s.get("status")) != "assessed" or s.get("direction") in (None, "flat"): continue
        bad = (s["direction"] == "rising") == (k == "tickets_opened")      # a rising ticket count is worse; a falling share is worse
        if d == "mixed" or bad == (d == "worsening"): names.append(nm)
    return f"{d} ({', '.join(names)})" if names and names != [DIR_NAMES["activation_pct"]] else d

def trajectory(aid, day):
    """The Trajectory section as lines, copied from the account's trend file and today's trend candidates. No arithmetic."""
    try: tr = load_json(f"data/trends/{aid}.json")
    except (ValueError, OSError): tr = None
    if not isinstance(tr, dict): return ["Longer trend: not assessed (no trend file; say /scan in this chat)"]
    out = [f"Longer trend (readings up to {tr.get('as_of', 'date not available')}, history {tr.get('history', 'not available')}):",
           f"  direction: {direction_label(tr)}: {tr.get('direction_why') or 'no reason recorded'}"]
    series = tr.get("series") or {}; ok = {k: s for k, s in series.items() if str(s.get("status")) == "assessed"}
    for k, s in ok.items():
        if k == "deal":      # not a numeric series: say what moved, or that nothing did
            mv = [o for o in s.get("opportunities") or [] if o.get("pushes") or o.get("stage_moves_backward")]
            out.append(f"  - deal: {s.get('points', 'not available')} snapshots; " + ("; ".join(f"{o.get('type') or 'opportunity'} {o.get('id')}: close date moved later {count_noun(o.get('pushes'), 'time')}, {o.get('close_date_first')} to {o.get('close_date_last')}" for o in mv) or "no close date moved later and no stage moved backward") + " (derived)")
            continue
        f, l = s.get("first") or {}, s.get("last") or {}
        gl = s.get("gaps") or []
        gaps = ("; ".join(f"{g.get('from')} to {g.get('to')} ({g.get('days')} days)" for g in gl[:2]) + (f"; and {len(gl) - 2} more" if len(gl) > 2 else "")) or "none"
        out.append(f"  - {k}: {f.get('value', 'not available')} on {f.get('date', 'date not available')} to {l.get('value', 'not available')} on {l.get('date', 'date not available')}, "
                   f"{s.get('points', 'not available')} readings, gaps: {gaps} ({s.get('label', 'label not available')})")
    if not ok: out.append("  - no series assessed")
    cp = f"signals/trend/{day}.candidates.jsonl"
    if not (ROOT / cp).is_file(): out.append(f"  trend candidates: not assessed ({cp} not found)")
    else:
        cands = [c for c in read_jsonl(cp) if c.get("account_id") == aid]
        if cands:
            out.append("  Trend candidates are context for the analysts; they do not change the status.")
            out += [f"    - {plain.label(c.get('trigger_id'), plain.clip(plain.summary(c.get('summary', '')), 30))} ({c.get('severity', '')})" for c in cands]
        else: out.append("  Trend candidates today: none.")
    na = [(k, s.get("status")) for k, s in series.items() if k not in ok]
    if na: out += ["  Not assessed:"] + [f"    - {k}: {st}" for k, st in na]
    return out

def not_counted(aid, v, other, cfg):
    """What the status rules do not look at, said plainly, so a Green or a short list of changes is never read as 'nothing else to worry about'. Every figure is copied from the run's files."""
    m = load_json(f"data/metrics/{aid}.json", {}) or {}; V = vocab()
    out = ["What the status does not count (it is decided by the risk score, an open P1 ticket, a high-severity adoption signal and expansion evidence only):"]
    if other: out.append(f"  - {plain.plural(len(other), 'open sign')} listed above as 'Other open signals': they are on record and in the action queue, and none moves the status by itself.")
    d, dw = v.get("direction") or "not assessed", v.get("direction_why") or ""
    if d in ("worsening", "mixed"): out.append(f"  - the trend is {d} ({dw}): a trend sits beside the status and never moves it.")
    dr = m.get("days_to_renewal")
    if isinstance(dr, (int, float)) and 0 <= dr <= cfg["risk"].get("renewal_window_days", 120): out.append(f"  - the renewal is {plain.when_days(dr)} (data/metrics/{aid}.json): the date alone does not move the status; it counts only through a renewal risk signal when one is open.")
    nonp1 = (m.get("tickets_open") or 0) - (m.get("p1_open") or 0)
    if nonp1 > 0 and sw.open_known_for(aid): out.append(f"  - {plain.plural(nonp1, 'open ticket')} {'that is' if nonp1 == 1 else 'that are'} not P1 (high priority is not P1): only P1 tickets count towards the status.")
    touch, lim = m.get("days_since_last_touch"), cfg["risk"].get("no_contact_days_white_glove")
    if v.get("segment") == "scale" and isinstance(touch, (int, float)) and isinstance(lim, (int, float)) and touch >= lim:
        out.append(f"  - no contact for {plain.days(touch)} (data/metrics/{aid}.json): silence is not a scale-account trigger (the {plain.label('R-05')} rule for no contact applies to white-glove accounts; scale accounts are judged on low active use), so this account stays as it is; look at it yourself if it matters.")
    for q in plain.quiet_notes(aid): out.append(f"  - {q} (a low reading then is expected, so nothing is flagged; it is not 'no fall').")
    if len(out) == 1: out.append("  - nothing else on record that the rules leave out.")
    out.append("  - what is not in your exports at all (see the 'not assessed' lines) is not counted either; a Green is only as complete as the data behind it.")
    return out

def explain(q, day=None):
    """The explanation as a list of lines, or raises SystemExit with what is missing."""
    cfg = company(); day = day or today().isoformat(); lab = H.labels(cfg); tn = names(cfg)
    h = load_json(f"state/health/{day}.json")
    if not h: raise SystemExit(f"STOP: no status for {day} (state/health/{day}.json). Run python3 scripts/health_status.py first.")
    aid, err = find_account(q, {k: v["account_name"] for k, v in h["accounts"].items()})
    if err: raise SystemExit(err)
    v = h["accounts"][aid]; f = v["features"]; L = tune_status.current(cfg)
    risk = ((load_json(f"state/risk/{day}.json") or {}).get("accounts") or {}).get(aid)
    sigs, notes = {}, []
    for kind in ("risk", "expansion", "adoption"):
        rows, src = final_signals(kind, day, or_candidates=True)
        if src != "final": notes.append(f"{kind} signals are {src}")
        sigs.update({s["signal_id"]: s for s in rows if s["account_id"] == aid})
    out = [f"{v['account_name']} ({v['segment']}) is {lab[v['status']]} on {plain.long_date(day) or day}."]
    ov = status_override.for_account(aid, v["status"], day)
    if ov: out.append("Your call: " + status_override.line(v["status"], ov, lab))
    tm = status_override.tuning_text(aid, v["status"])
    if tm: out.append(f"Status tuning: {tm}.")
    watched = bool(v.get("watch"))
    first = [f"  - {cause_text(r, v, cfg)}" for r in v["reasons"]] or ["  - " + (WATCH_WHY if watched else "nothing the status rules count pushes it to yellow or red (see 'What the status does not count' below)")]
    if watched and v["reasons"]: first.append("  - but on watch: several quiet signs together. The watch weight is a separate count and never adds to the risk score.")
    out += ["Why:"] + first + [f"    detail: {'; '.join(detail_word(w, cfg) for w in v['why'])}"] + watch_lines(v, aid, day)
    inj = [n for n in injection.notices(day) if n["account_id"] == aid]
    if inj:
        out += ["Possible injected instruction in this account's records (text that reads like an order to an AI; not followed; it changes no status or score):"] + [f"  - {injection.line(n)}" + ("" if n["reviewed"] else " [not reviewed yet today]") for n in inj]
    used = set(); sig_head = "Risk signals behind it:" if watched else "Signals behind it:"; out.append(sig_head)
    for c in (risk or {}).get("contributions", []):
        out.append(f"  - {' + '.join(plain.label(t) for t in c['triggers'])}: {c['points']} points" + (" (linked, scored once)" if c.get("scored_once") else ""))
        for sid in c["signals"]:
            used.add(sid); s = sigs.get(sid)
            out.append(f"      {sid + ': ' if IDS else ''}" + (evidence_line(s) if s else "signal not found in today's file"))
    for p in v.get("expansion_parts") or []:
        used.add(p["signal_id"]); s = sigs.get(p["signal_id"])
        out.append(f"  - {plain.label(p['trigger_id'])}: {p['points']} points\n      {p['signal_id'] + ': ' if IDS else ''}" + (evidence_line(s) if s else "signal not found in today's file"))
    for s in sigs.values():
        if s["signal_id"].startswith("adoption-") and s.get("severity") == "high" and s.get("status") != "dismissed" and f.get("high_adoption"):
            used.add(s["signal_id"]); out.append(f"  - {plain.label(s['trigger_id'])}, high (the rule: {tn.get(s['trigger_id'], 'not available')})\n      {s['signal_id'] + ': ' if IDS else ''}{evidence_line(s)}")
    if f.get("p1_open"): out.append(f"  - support: {sw.open_p1_text(aid, load_json(f'data/metrics/{aid}.json', {}).get('p1_open', 'not available'))} (data/metrics/{aid}.json)")
    if risk is None: out.append("  - risk score not computed for this day: not available")
    if out[-1] == sig_head: out.append("  - none")
    zero = [x for x in v.get("open_risk") or [] if not x["points"]]      # a signal that adds points is listed above, never here
    if zero:
        out.append("Open risk signals that add no points to the risk score: " + "; ".join(f"{plain.label(x['trigger_id'])} {x['severity']}" + (f" ({x['points']} points)" if x["points"] else (" (not scored: context, not a measured risk)" if not x["scores"] else " (scored 0)")) for x in zero) + ". They are on record and in the action queue.")
    other = [s for s in sigs.values() if s["signal_id"] not in used and s.get("status") not in ("dismissed",) and not s["trigger_id"].startswith(("R-BAND", "X-"))]
    if other:
        out.append("Other open signals (they do not change the status):")
        out += [f"  - {plain.label(s['trigger_id'], plain.clip(plain.summary(s.get('summary', '')), 18))} ({s.get('severity', '')})" for s in other]
    held = [f"  - {plain.label(s['trigger_id'])} set aside by the analyst: {' '.join(str(s.get('judgement_reason') or s.get('uncertainty') or 'no reason recorded').split()[:20])}" for s in sigs.values() if s.get("status") == "dismissed"]
    if v.get("parked_expansion"): held.append(f"  - {v['parked_expansion']['note']}" + (f" ({', '.join(v['parked_expansion']['triggers'])})" if v['parked_expansion']['triggers'] else ""))
    g = next((x for x in load_json(f"signals/expansion/{day}.gated.json") or [] if x["account_id"] == aid), None)
    if g: held.append(f"  - expansion {', '.join(g['would_have_fired'])} not raised: {'; '.join(g['reasons'])} ({g['instead']})")
    q_ = load_json("actions/queue.json") or {}
    if q_.get("date") == day: held += [f"  - action {a['action_id']} ({a['play']}) {a['state']}: {a['state_reason']}" for a in q_["actions"] if a["account_id"] == aid and a["state"] != "open"]
    if v.get("watch"):
        ent = watch_entry(aid, day); held.append(f"  - {plain.watch_task(ent or {'play': v['watch'].get('play')})}" + (f" (open adoption action {', '.join(sorted({x for i in ent.get('indicators') or [] for x in (i.get('also_open') or [])}))} covers the unused product, so it is not a second task)" if any(i.get("also_open") for i in ent.get("indicators") or []) else ""))
    if risk and risk.get("pending_band") and risk["pending_band"] != risk.get("band"): held.append(f"  - a higher status waits for a second run before it counts (risk score {risk.get('score', 'not available')})")
    out += ["Set aside, parked or queued:"] + (held or ["  - nothing"])
    out.append("What would change it (nearest first):")
    out += [f"  - {x}" for x in change_lines(v, risk, cfg, len(other))]
    out += not_counted(aid, v, other, cfg)
    out += ["If you see it differently, say so in your own words, for example:",
            f"  /tell {v['account_name']} is <{'|'.join(lab[k] for k in H.ORDER if k != 'not_assessed')}> because <your reason>",
            f"  or agree: /tell {v['account_name']} agree"]
    out += trajectory(aid, day)
    rv = load_json(f"state/account_review/{day}/{aid}.json")      # the account-reviewer's read of the whole account: shown beside the computed status, never changing it
    if rv:
        out += [f"Account review (an LLM read of the whole account, {day}; it proposes, it never changes the status):",
                f"  proposed {rv['proposed_status']} against computed {rv['computed_status']} ({rv['confidence']} confidence): {rv['status_reason']}", f"  story: {rv['story']}", f"  main concern: {rv['main_concern']}"]
        if rv.get("what_would_change_my_mind"): out.append(f"  would change its mind: {rv['what_would_change_my_mind']}")
        if rv.get("lead"): l = rv["lead"]; out.append(f"  lead action {l['action_id']}: play {l['play']}" + (f" (the script's was {l['script_play']})" if l["play_changed"] else "") + (f"; folded in: {', '.join(l['fold'])}" if l["fold"] else "") + f": {l['why']}")
        if rv.get("originated_action"): out.append(f"  action added at half weight: {rv['originated_action']['play']} ({rv['originated_action']['severity']}): {rv['originated_action']['why']}")
    return out + [f"note: {n}" for n in notes]

IDS = False      # --ids shows signal ids (they are for the log); the CSM's view shows the evidence only
def show(lines):
    """The CSM's text: one date format, internal field names and enums as words, and a footer that says what a code means."""
    t = plain.unsnake(plain.dates_in("\n".join(lines)))
    return t + "\nWhat a code in [brackets] means: ask 'what is R-10?'. Ids behind each signal: add --ids."

def main():
    args = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and sys.argv[i - 1] != "--day"]
    if not args: sys.exit(__doc__)
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was read.")
    global IDS; IDS = "--ids" in sys.argv
    print(show(explain(" ".join(args), flag(sys.argv, "--day"))))

if __name__ == "__main__":
    import linewrap; linewrap.printed(main)      # the assistant pastes this output into its reply: lines stay under about 110 characters

#!/usr/bin/env python3
"""Plain words for the CSM-facing pages and messages: the board, the digest and the alert.

No judgement and no arithmetic here. Every sentence is a signal's own summary with trigger codes and decimal
scores taken out; the code stays available as a small tag. Renewal date and days to renewal are read from the
account record (data/accounts) and data/metrics, never worked out. A value that is not on record is "not available".
"""
import re
from pathlib import Path
from common import tickets_of, licence_words, ROOT, load_json, company, vocab, expiring_deps, expansion_triggers
import draft_lib

V = vocab()

# A company whose value shows as a usage volume (config usage.value_basis volume or both) is spoken to in that volume's words, never in unit counts or licences.
_U = (company() or {}).get("usage") or {}
VOLUME = (str(_U.get("volume_unit") or "").strip() or "usage") if _U.get("value_basis") in ("volume", "both") else None
def over_words(measure=None):
    """What the AE is told about, in the words of the measure that fired (common.licence_words decides licence or allowance). measure 'units': 'the licence true-up';
    'volume': 'use over the API calls allowance' with an allowance, 'use over the agreed API calls' without one; None (measure not known): a volume-only company reads the volume
    wording, a company with seats and a volume reads both, any other the licence true-up."""
    vol = (str(_U.get("volume_unit") or "").strip() or "usage")
    volw = f"use over the {vol} allowance" if _U.get("has_allowance") else f"use over the agreed {vol}"
    if measure == "units": return "the " + licence_words(None, "units")[2]
    if measure == "volume": return volw
    if _U.get("value_basis") == "volume": return volw
    if _U.get("value_basis") == "both": return f"{licence_words(None, 'units')[2]} or {volw}"
    return "the " + licence_words()[2]
def over_allowance_words(): return over_words()      # the earlier name

# One plain verb phrase per play (playbooks/<play>.md). A play not listed falls back to "Review this signal".
PLAY_VERB = {
    "provisioning-troubleshooting": f"Help get {V.live_noun} moving", "activate-product": "Get an unused product switched on",
    "budget-defence": "Talk through the budget pressure", "build-success-plan": "Build a success plan",
    "bundling-defence": "Respond to the bundling pressure", "champion-change": "Find a new champion",
    "competitive-defence": "Respond to the competitor evaluation", "exit-risk-response": "Brief the AE on the exit signal and open the renewal-risk conversation",
    "usage-drop-check": f"Find out why {VOLUME} dropped" if VOLUME else f"Find out why {V.live_noun} dropped", "education-pack": "Send training for the repeated question",
    "activation-plan": f"Agree a plan to lift {V.live_noun}", "feature-adoption": "Encourage use of an unused core feature",
    "licence-true-up": f"Flag {over_words()} to the account owner", "new-entity": "Explore the new entity",
    "onboarding-stall": "Restart the stalled onboarding", "plan-consolidation": "Look at combining products",
    "platform-extend": f"Discuss more {V.unit} types",
    "qbr": "Prepare a business review", "re-engage": "Get back in touch", "detractor-follow-up": "Ask what drove the low score", "renewal-t120": "Start the renewal conversation",
    "stale-units": f"Check why {V.units} are inactive", "success-plan-review": "Review the overdue success-plan outcome",
    "support-escalation": "Look into the support problems", "training-invite": "Invite an admin to a free starter course",
    "momentum-recognise": "Recognise the customer's progress", "deployment-milestone": "Mark the deployment milestone",
    "support-win": "Acknowledge the calmer support queue", "advocacy-ask": "Consider asking for a reference",
    "green-check-in": "Check in about next year's plans", "multi-thread": "Ask the AE to reach the economic buyer or sponsor",
    "exec-reconnect": "Plan a meeting with the senior sponsor", "adoption-ae-note": "Tell the AE about the drop before the customer hears from us",
    "success-story": "Write up the success story", "headroom-plan": ("Tell the AE that the account is close to its licence count" if _U.get("value_basis") != "volume" else (f"Tell the AE that the account is close to its {VOLUME} allowance" if _U.get("has_allowance") else f"Tell the AE that the account is close to the agreed {VOLUME}")),
}
# Plays that come from the company's own config: one renewal play per expiring credential, one pitch per ticket-pattern add-on.
_CFG = company() or {}
for _d in expiring_deps(_CFG): PLAY_VERB.setdefault(_d["playbook"], f"Get the {_d['name']} renewed")
for _t, _e in expansion_triggers(_CFG):
    PLAY_VERB.setdefault(_e["play"], _e.get("plain_title") or f"Offer help with {tickets_of((_CFG.get('ticket_category_names') or {}).get(_e.get('category'), 'support'))}")
SOURCE_WORD = {"transcript": "Call", "tickets": "Ticket"}
CODE = r"[AREWQ]-\d{2}"

# Feature ids in plain words. config/company.json adoption.feature_names adds or overrides them (your own product's
# feature ids and names); an id with no entry is shown with its underscores as spaces.
FEATURE_WORDS = {"job_templates": "job templates", "route_planning": "route planning", "crew_groups": "crew groups", "timesheets": "customer portal",
                 "automation_rules": "automation rules",
                 **(((load_json("config/company.json") or {}).get("adoption") or {}).get("feature_names") or {})}
FEATURE_RE = re.compile(r"\b(" + "|".join(FEATURE_WORDS) + r")\b")
FIELD_WORDS = {"version_share": "app version shares", "call_id": "call ids", "ticket_id": "ticket ids", "activation_pct": f"the {V.live_noun} figure", "last_seen": f"{V.unit} last-seen dates"}

WEAK_COMPETITIVE = "Find out what is behind the competitor mention"

def verb(play, action=None):
    """The plain phrase for a play. Given the action, a competitor play whose reading is not 'evaluating' (unclear, or the analyst
    downgraded the row) is worded as a question to ask, not as a response to an evaluation that nobody has reported."""
    if action is not None and action.get("plain_step"): return summary(action["plain_step"]).rstrip(".")      # the ranking's own plain step (e.g. the AE's name on a licence true-up)
    if play == "competitive-defence" and action is not None and (action.get("context_class") != "evaluating" or action.get("downgraded")): return WEAK_COMPETITIVE
    return PLAY_VERB.get(play) or "Review this signal"

def summary(text):
    """A signal's own summary without trigger codes or decimal scores."""
    t = str(text or "")
    t = re.sub(r"Risk band is \w+ \(was (.*?)\)\. Score ([\d.]+):.*$", lambda m: f"Risk score is now {m.group(2)} ({thresholds_text()})." + (" First run, no earlier score." if "first run" in m.group(1) else ""), t)
    t = re.sub(r"\s*Score \d[\d.]*:.*$", "", t)                       # R-BAND: the score and the code breakdown
    t = re.sub(r"Renewal on [\d-]+ is (\d+) days? away \(inside the T-\d+ gate\)\.\s*No renewal record in this file", lambda m: f"Renews in {days(m.group(1))}; no renewal record in this file", t)
    t = re.sub(r"\s*\(inside the T-\d+ gate\)", "", t)                               # any gate wording left over
    t = re.sub(r"\s*Context not yet classified\.?", "", t)                       # a candidate's placeholder: never shown to the CSM once the signal is a reviewed row
    t = re.sub(r"\s*\((?:the )?play [a-z][a-z0-9-]*\)", "", t)                       # "(play headroom-plan)": the play id is for the log
    t = FEATURE_RE.sub(lambda m: FEATURE_WORDS[m.group(1)], t)                     # timesheets -> the name in config (Tallyroot Timesheets in the demo)
    t = t.replace("(was none (first run))", "(first run, no earlier band)")
    t = re.sub(rf"(signals?) {CODE}(?:(?:, | and ){CODE})*:", r"\1:", t)           # "signals A-02 and A-15:"
    t = re.sub(rf", {CODE}:", ":", t)                                              # "signal, A-04: activation fell"
    t = re.sub(rf"\s*\(?\b{CODE}\b\)?", "", t)                                      # any code left over
    return re.sub(r"\s+", " ", t).strip()

def thresholds_text():
    """'Yellow from 20, Red from 50': the status rules' risk-score lines, read from config via tune_status (never worked out here)."""
    try:
        import tune_status; L = tune_status.current(_CFG); return f"Yellow from {L['yellow_min']}, Red from {L['red_min']}"
    except Exception: return "thresholds not available"

def band_word(band): return band or "not available"

def why(line, signals=()):
    """One 'why' line of an account's status in plain words. `signals` are the account's signals (dicts with kind, trigger_id, severity, plain)."""
    m = re.fullmatch(r"risk band (\w+) \(score ([\d.]+)\)", line)
    if m: return status_score(float(m.group(2)))
    m = re.fullmatch(r"band (\w+) pending a second run \(score ([\d.]+)\)", line)
    if m: return f"a higher status may follow if the next run agrees ({status_score(float(m.group(2)))})"
    m = re.fullmatch(r"(\d+) open P1 ticket\(s\)", line)
    if m: return f"{m.group(1)} open top-priority (P1) ticket{'s' if m.group(1) != '1' else ''}"
    m = re.fullmatch(r"(\d+) P1 ticket\(s\) \(open or closed: not available[^)]*\)", line)
    if m: return f"{m.group(1)} top-priority (P1) ticket{'s' if m.group(1) != '1' else ''} " + re.search(r"\(.*\)", line).group(0)
    if line.startswith("open high-severity adoption signal(s)"):
        codes = re.findall(CODE, line); sig = [s["plain"].rstrip(".") for s in signals if s["kind"] == "adoption" and s.get("trigger_id") in codes and s.get("severity") == "high"]
        return "open high-severity adoption problem: " + "; ".join(sig) if sig else "open high-severity adoption problem"
    if line.startswith("expansion points"):
        codes = re.findall(rf"\b({CODE})\b", line); sig = [s["plain"].rstrip(".") for s in signals if s["kind"] == "expansion" and s.get("trigger_id") in codes]
        tail = " and nothing the customer did or said behind them" if "nothing the customer did or said" in line else ""
        if "below the threshold" in line: return "some expansion evidence, not enough yet" + (" and nothing the customer did or said behind it" if tail else "")
        return "expansion evidence: " + ("; ".join(sig) if sig else "see the signals below")
    return summary(line)

def renewal(account_id):
    """{'date', 'date_text', 'days', 'kind', 'note', 'next_anniversary_text', 'days_to_next_anniversary'} from the account record and data/metrics;
    each None when not on record. kind is compute_metrics.py's renewal_kind: renewal, anniversary or unsure (WI-04)."""
    acc = load_json(f"data/accounts/{account_id}.json") or {}; met = load_json(f"data/metrics/{account_id}.json") or {}
    d = (acc.get("renewal") or {}).get("date"); days = met.get("days_to_renewal"); na = met.get("next_anniversary")
    return {"date": d, "date_text": short_date(d) if d else None, "days": days, "kind": met.get("renewal_kind"), "note": met.get("renewal_note"),
            "next_anniversary_text": short_date(na) if na else None, "days_to_next_anniversary": met.get("days_to_next_anniversary")}

def renewal_text(r):
    """The one renewal sentence every surface shows (WI-04): /today, the board, the queue, the register, the weekly page and the fact sheet."""
    if not r or not r.get("date_text") and r.get("days") is None: return "renewal date not available"
    kind = r.get("kind") or "renewal"
    if r.get("date_text") and r.get("days") is not None and int(r["days"]) < 0:      # a date in the past is a record to fix, not a countdown (edge case D18)
        what = {"anniversary": "Contract anniversary", "unsure": "Renewal or anniversary date"}.get(kind, "Renewal date")
        return f"{what} {r['date_text']} passed {days(-int(r['days']))} ago: confirm it closed and update the CRM"
    when = (f"{r['date_text']}, {when_days(r['days'])}" if r.get("date_text") and r.get("days") is not None else
            f"{r['date_text']} (days to renewal not available)" if r.get("date_text") else f"{when_days(r['days'])} (date not available)")
    if kind == "anniversary": t = f"Contract anniversary {when}, not the end of the term: confirm with the AE"
    elif kind == "unsure": t = f"Renewal or anniversary {when}: confirm with the AE"
    else: t = f"Renews {when}" + (" (confirm the term with the AE)" if r.get("note") else "")
    dna = r.get("days_to_next_anniversary")
    if kind != "anniversary" and r.get("next_anniversary_text") and dna is not None and 0 <= int(dna) <= 90:
        t += f"; contract anniversary {r['next_anniversary_text']}, {when_days(dna)}"
    return t

def renewal_suffix(summary_text, r):
    """The renewal sentence to put after a signal's own summary: nothing when the summary already says the renewal date on record has passed
    (the R-09 'renewal-date-passed' summary and renewal_text state the same fact: one fact, one line)."""
    t = str(summary_text or "")
    if r and r.get("date") and str(r["date"]) in t and re.search(r"\bpassed\b", t) and r.get("days") is not None and int(r["days"]) < 0: return ""
    return renewal_text(r)

def evidence_dates(evidence):
    """For evidence that is a call or a ticket: that record's own date, e.g. 'Call on 2026-11-11', 'Ticket 48055 on 2026-11-03'."""
    out = []
    for ev in evidence or []:
        w = SOURCE_WORD.get(ev.get("source"))
        if not w: continue
        s = f"{w} {ev['record_id']} on {ev['date']}" if w == "Ticket" and ev.get("record_id") and ev.get("date") else (f"{w} on {ev['date']}" if ev.get("date") else f"{w}, date not available")
        if s not in out: out.append(s)
    return out[:3]

def files_for(day, account_id):
    """The draft, prep sheet and plan filed for an account on a day, as repository-relative paths (None when the file does not exist)."""
    d = ROOT / f"drafts/{day}"; names = sorted(p.name for p in d.glob(f"{account_id}*.md")) if d.is_dir() else []
    draft = next((n for n in names if n.startswith(account_id + "-") and not n.endswith((".plan.md", ".prep.md"))), None)
    prep = next((n for n in names if n.endswith(".prep.md")), None); plan = next((n for n in names if n.endswith(".plan.md")), None)
    rel = lambda n: f"drafts/{day}/{n}" if n else None
    return {"draft": rel(draft), "prep": rel(prep), "plan": rel(plan)}

def deck_for(day, account_id):
    """The rendered deck for an account on a day (decks/<day>/<account_id>-*.pptx) as a repository-relative path, or None when no such file exists."""
    d = ROOT / f"decks/{day}"
    hit = sorted(x for x in d.glob(f"{account_id}-*.pptx") if not x.name.endswith(".csm.pptx")) if d.is_dir() else []   # the customer copy; <name>.csm.pptx is the CSM's notes copy
    return f"decks/{day}/{hit[0].name}" if hit else None

DECK_LABELS = {"engagement": "Deck", "review": "Review deck", "meeting": "Meeting deck", "leave_behind": "Leave-behind"}

def _deck_verdict(day, deck_rel):
    """The verifier's verdict on the draft or note that names this deck (its header's "deck" field): checked, failed check, or not checked yet."""
    d = ROOT / f"drafts/{day}"
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        if p.name.endswith((".plan.md", ".prep.md")): continue
        try: h, _ = draft_lib.parse_draft(p)
        except Exception: continue
        if h.get("deck") == deck_rel: return verdict_text(f"drafts/{day}/{p.name}")
    return "not checked yet"

def decks_for(day, account_id):
    """Every rendered deck for an account on a day, customer copy only (never <name>.csm.pptx), each with its kind (none in the spec means engagement), its numbered
    slide count (appendix slides are the CSM's copy and are not counted), the PDF when one exists, and the verifier's verdict. Counting and reading only; no judgement.
    ready is True only for a deck whose draft or note passed the evidence check unchanged: a deck that is not ready is shown as such, never as ready."""
    d = ROOT / f"decks/{day}"; out = []
    for x in sorted(d.glob(f"{account_id}-*.pptx")) if d.is_dir() else []:
        if x.name.endswith(".csm.pptx"): continue
        spec_rel = f"decks/{day}/{x.name[:-5]}.deck.json"; spec = load_json(spec_rel) or {}
        kind = spec.get("kind") or "engagement"; verdict = _deck_verdict(day, spec_rel)
        slides = len([s for s in spec.get("slides") or [] if s.get("type") != "appendix"]) if spec else None
        pdf = x.with_suffix(".pdf"); label = DECK_LABELS.get(kind, "Deck")
        out.append({"pptx": f"decks/{day}/{x.name}", "pdf": f"decks/{day}/{pdf.name}" if pdf.is_file() else None, "kind": kind, "slides": slides, "verdict": verdict,
                    "ready": verdict == "checked", "label": f"{label} ready" if verdict == "checked" else f"{label}: {verdict}"})
    return out

AUDIENCE_WORDS = {"ae": "for the AE", "support": "for support", "self": "for you"}
VERDICT_WORDS = {"pass": "checked", "fail": "failed check", "held": "held: two verifier reviews disagree, you decide", "hold_timing": "held for timing"}      # held: WI-14 second review; hold_timing: WI-33

def draft_label(rel):
    """What a filed draft is, in the CSM's words: 'Draft email' or 'Internal note (for the AE / for support / for you)'. Read from its own header."""
    try: h, _ = draft_lib.parse_draft(ROOT / rel)
    except Exception: return "Draft email"
    if draft_lib.is_internal_note(h): return f"Internal note ({AUDIENCE_WORDS.get(h.get('audience'), 'internal')})"
    return "Draft email"

def verdict_text(rel):
    """The verifier's verdict beside a draft or note: checked, failed check, or not checked yet (no verdict file, or the file was edited after the check)."""
    p = ROOT / rel; v = load_json(rel[:-3] + ".verdict.json")
    if v is None or v.get("draft_sha256") != draft_lib.sha(p): return "not checked yet"
    try:      # WI-14: a white-glove customer draft passed by one verifier only is not ready
        import second_review
        if v.get("verdict") == "pass" and second_review.missing_second(p): return "passed once, second review missing"
    except Exception: return "second review could not be checked"
    return VERDICT_WORDS.get(v.get("verdict"), "not checked yet")

def hold_reason(rel):
    """Why the verifier held a draft for timing (verdict hold_timing), or None. Only while the verdict still covers the file as it is."""
    p = ROOT / rel; v = load_json(rel[:-3] + ".verdict.json")
    if v is None or v.get("verdict") != "hold_timing" or v.get("draft_sha256") != draft_lib.sha(p): return None
    return v.get("hold_reason")

def top_actions(queue, n=5):
    """Open actions in today's digest, by rank: the first n, plus every action outside the daily limit (budget_exempt, WI-06), which never waits."""
    acts = sorted((a for a in (queue or {}).get("actions", []) if a.get("state") == "open" and a.get("in_digest")), key=lambda a: a.get("rank") or 10**6)
    keep = {id(a) for a in [a for a in acts if not a.get("budget_exempt")][:n]}
    return [a for a in acts if id(a) in keep or a.get("budget_exempt")]

def wins_in_digest(queue):
    """Wins marked for today's digest (open ones first, then held), by rank. Wins are a separate lane: never in `actions`."""
    return sorted((w for w in (queue or {}).get("wins", []) if w.get("in_digest")), key=lambda w: w.get("rank") or 10**6)

def wins_more(queue):
    """How many open or held wins are not in the digest (the digest says "and <n> more")."""
    return sum(1 for w in (queue or {}).get("wins", []) if w.get("state") in ("open", "held") and not w.get("in_digest"))

def brief_gap():
    """None when this week's brief is on file for this company; else the plain reason there is none. For every surface that would otherwise say
    'nothing in the brief': no brief is "not assessed", never "nothing"."""
    import common
    try: week = load_json(f"{common.caps()['inbox']}/brief/week.json")
    except (ValueError, OSError): week = None
    import brief_age
    held = brief_age.blocked_reason((week or {}).get("week"))
    if held: return held
    if not week:
        ok, why = brief_age.brief_active()
        if not ok: return why
        return "no brief in the inbox: none was published, or the brief could not be fetched or was refused; ask me why"
    other = common.brief_for_other_company(week)
    if other: return f"the brief on file was built for another company ({other}), so it is not read"
    return None

def brief_not_assessed():
    """The one line every surface shows when there is no brief; None when there is one."""
    g = brief_gap()
    return f"brief: not assessed (no brief this week: {g})" if g else None

# ---- the CSM-facing digest and board: held wins, to-do lines, one caveat, notices -------------------------

RISK_WORD = {"R-01": "a competitor evaluation", "R-02": "a budget or bundling concern", "R-03": "a competitor or budget concern", "R-04": "a champion change",
             "R-05": "quiet contact or usage", "R-06": "adoption problems", "R-07": "support problems", "R-08": "a low NPS score", "R-09": "the renewal not yet in motion",
             "R-10": "an exit signal", "R-12": "market context"}
NO_RISK_LINE = "no open risk and no expansion evidence"
def days(n):
    """'1 day', '45 days': a count of days with the right noun."""
    try: k = int(n)
    except (TypeError, ValueError): return f"{n} days"
    return f"{k} day" + ("" if abs(k) == 1 else "s")

def plural(n, word, many=None):
    """A count with its noun, plural when it is not one: '1 open sign', '2 open signs', '0 use cases'. The plural is `many` when given, else common.plural_word."""
    try: k = int(n)
    except (TypeError, ValueError): return f"{n} {word}"
    import common
    return f"{k} {word}" if abs(k) == 1 else f"{k} {many or common.plural_word(word)}"

def when_days(n):
    """A day offset in the CSM's words: 'today', 'tomorrow', 'yesterday', 'in 45 days', '3 days ago'. Never 'in 0 days'."""
    try: k = int(n)
    except (TypeError, ValueError): return f"in {n} days"
    if k == 0: return "today"
    if k == 1: return "tomorrow"
    if k == -1: return "yesterday"
    return f"in {k} days" if k > 0 else f"{-k} days ago"

def where_word(kind):
    """Where a record lives, for 'Check the <kind> <id> ... in <where>': a ticket or case in the CSM's support tool, a call in the call-recording tool, anything else in the CS platform,
    each by the name the stack gives it; 'the CS platform' when the stack names none (never the CS platform for a ticket that lives in the help desk)."""
    k = str(kind or "").lower()
    caps = load_json("state/capabilities.json") or {}; systems = (load_json(f"config/stacks/{caps.get('stack')}.json") or {}).get("systems") or {}
    key = "support" if k in ("ticket", "case") else ("calls" if k == "call" else None)
    if key is None: return "the CS platform"
    name = re.split(r"\s*\(", str(systems.get(key) or "").strip(), 1)[0].strip()
    return name if name and not re.match(r"not exported|none|n/a", name, re.I) and " or " not in name else "the CS platform"

def tool_word(kind):
    """The CSM's own tool for a kind of record, from the stack in state/capabilities.json ('HubSpot company' -> 'HubSpot'); 'your CRM' / 'your CS platform' / 'your support tool' /
    'your call tool' when the stack does not say (a default stack names a pair of tools with 'or'). kind: crm, cs, support, calls."""
    caps = load_json("state/capabilities.json") or {}
    stack = load_json(f"config/stacks/{caps.get('stack')}.json") or {}
    raw = str((stack.get("systems") or {}).get({"crm": "crm", "cs": "cs_platform", "support": "support", "calls": "calls"}[kind]) or "").strip()
    name = re.split(r"\s*\(", raw, 1)[0].strip()
    if name and not re.match(r"not exported|none|n/a", name, re.I) and " or " not in name and "," not in name: return name
    return {"crm": "your CRM", "cs": "your CS platform", "support": "your support tool", "calls": "your call tool"}[kind]

def quiet_notes(aid):
    """One line per fall that a declared quiet period kept from being compared for this account, from data/metrics/<id>.json: 'quiet period (<name>): <measure> fall not compared'.
    An unseen fall is never a silence: a CSM reading a Green or a short list is told the comparison was not made. [] when none."""
    m = load_json(f"data/metrics/{aid}.json", {}) or {}; na = m.get("not_assessed") or {}; out = []
    for k, what in (("activation_change_points_30d", f"{V.live_noun} fall"), ("usage_change_pct_30d", f"{VOLUME or 'usage'} fall")):
        if str(na.get(k) or "").startswith("quiet period") and m.get("quiet_period"): out.append(f"quiet period ({m['quiet_period']}): {what} not compared")
    return out

def nothing_needed(aid):
    """'Nothing needed' for an account with no open action, except a scale account that has gone quiet: the board and the weekly page then say so (the rule is unchanged: silence
    is not a trigger for scale accounts, so the status does not move; the CSM decides)."""
    m = load_json(f"data/metrics/{aid}.json", {}) or {}; h = load_json(f"data/accounts/{aid}.json", {}) or {}
    lim = ((company() or {}).get("risk") or {}).get("no_contact_days_white_glove"); touch = m.get("days_since_last_touch")
    if h.get("segment") == "scale" and isinstance(touch, (int, float)) and isinstance(lim, (int, float)) and touch >= lim:
        return f"No contact for {days(touch)}; silence is not a trigger for scale accounts, so look at it yourself if it matters"
    if m.get("usage_unmatched"): return "Usage not assessed: no usage rows for this account (never used, or the usage export spells its name differently)"
    if m.get("usage_dark_since"): return f"No usage reading since {m['usage_dark_since']}: check whether usage stopped or the feed broke"
    return "Nothing needed"

def source_tool(src):
    """The tool that produced a piece of evidence, by the stack's own name ('Gong', 'Zendesk'), or None when the stack names none or the source is not a tool's record (usage data, a note)."""
    kind = {"gainsight": "cs", "gainsight_timeline": "cs", "salesforce": "crm", "transcript": "calls", "tickets": "support"}.get(src)
    t = tool_word(kind) if kind else ""
    return t if t and not t.startswith("your ") else None

def _record_word(kind): return f"{tool_word(kind)} record"

class _SourcePlain(dict):
    """Evidence source -> words, built from the CSM's own tool names when asked (so a HubSpot export never reads as Salesforce or Gainsight)."""
    def __getitem__(self, k):
        if k == "gainsight": return _record_word("cs")
        if k == "salesforce": return _record_word("crm")
        if k == "gainsight_timeline": return f"{tool_word('cs')} timeline entry"
        if k == "transcript": return f"{source_tool(k)} call" if source_tool(k) else "call"
        if k == "tickets": return f"{source_tool(k)} ticket" if source_tool(k) else "ticket"
        return dict.__getitem__(self, k)
    def get(self, k, d=None):
        try: return self[k]
        except KeyError: return d
SOURCE_PLAIN = _SourcePlain({"telemetry": "usage data", "metrics": "usage data", "gainsight": "", "salesforce": "", "transcript": "call", "tickets": "ticket", "gainsight_timeline": ""})

def open_risk_phrase(signals):
    """'support problems (2 P1 tickets in 90 days)' for each open risk signal of an account (the band line itself, R-BAND, is not one). '' when none."""
    out = []
    for s in signals or []:
        if s.get("kind") != "risk" or s.get("trigger_id") in (None, "R-BAND", "X-NOTE", "X-INJECTION") or s.get("status") == "dismissed": continue
        word = RISK_WORD.get(s["trigger_id"], "a risk signal")
        m = re.search(r"\d+ P1 tickets? in \d+ days", s.get("plain") or "") if s["trigger_id"] == "R-07" else None
        t = word + (f" ({m.group(0)})" if m else "")
        if t not in out: out.append(t)
    return "; ".join(out)

_why_base = why
def why(line, signals=()):                                   # noqa: F811  (the state's own line is unchanged; only this wording changes)
    """As before, plus: a green band with open risk actions does not read 'no open risk'."""
    if line == NO_RISK_LINE:
        p = open_risk_phrase(signals)
        if p: return f"no risk level crossed; open: {p}"
    m = re.match(r"risk band (\w+) \((?:score [\d.]+|score not available)\); open risk signal\(s\): ", line)
    if m:
        p = open_risk_phrase(signals)
        return f"risk score below the Yellow line; open: {p}" if p else "risk score below the Yellow line; risk signals are open on this account but too small to change the status (see the signals)"
    return _why_base(line, signals)

CAVEAT_RE = re.compile(r"[;,.]?\s*\bno renewal record in this file(?::\s*confirm the renewal conversation has started)?\.?", re.I)

def drop_renewal_caveat(text):
    """(text without the 'no renewal record in this file: confirm ...' caveat, whether it was there). The digest states it once in its header."""
    t = str(text or ""); had = bool(CAVEAT_RE.search(t))
    if had: t = re.sub(r"^Renews in \d+ days\s*[;.]?\s*$", "", re.sub(r"\s+", " ", CAVEAT_RE.sub("", t)).strip().rstrip(";,: "))
    return (t + "." if had and t and t[-1] not in ".!?" else t), had

def evidence_plain(a, limit=3):
    """Evidence in a sentence: 'call call-9101 of 11 November 2026'. Record ids of exports stay in the log section."""
    out = []
    for ev in (a.get("evidence") or [])[:limit]:
        src = SOURCE_PLAIN.get(ev.get("source"), "record"); d = draft_lib.fmt_date(ev["date"]) if ev.get("date") else "date not available"
        rid = f" {ev['record_id']}" if ev.get("source") in ("transcript", "tickets") and ev.get("record_id") else ""
        s = f"{src}{rid} of {d}"
        if s not in out: out.append(s)
    return "; ".join(out) or "not available"

def injection_record(summary_text):
    """(what, id, date text or None) for the record an injected-instruction notice names, read from the notice's own summary. (None, None, None) when it names none."""
    t = str(summary_text or "")
    m = re.search(r"\b(timeline-(\d{4}-\d{2}-\d{2})(?:-\d+)?)\b", t)
    if m: return "timeline entry", m.group(1), draft_lib.fmt_date(m.group(2))
    d = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", t); dt = draft_lib.fmt_date(d.group(1)) if d else None
    m = re.search(r"\b(call-[\w-]+)\b", t)
    if m: return "call", m.group(1), dt
    m = re.match(r"\s*(Ticket|Call|Email|Timeline entry|Note)\s+(\S+)", t, re.I) or re.search(r"\b(ticket|case)\s+#?(\d{3,})\b", t, re.I)
    if m: return m.group(1).lower(), m.group(2), dt
    return None, None, None

def notice_text(n):
    """What the CSM does about an injected-instruction notice (the system never followed it). Names the record and its date when the notice summary does."""
    if n.get("trigger_id") != "X-INJECTION": return summary(n.get("summary"))
    if n.get("record_id") and n.get("quote"):      # the notice carries its own record (rank_actions copies it from the evidence)
        dt = draft_lib.fmt_date(n["date"]) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(n.get("date") or "")) else None
        return (f"Check the {n.get('kind') or 'record'} {n['record_id']} on {n.get('account_name') or n.get('account_id')} in {where_word(n.get('kind'))}" + (f" (record dated {dt})" if dt else " (record date not available)")
                + f"; the system did not act on it. It said: \"{n['quote']}\" (not followed).")
    kind, rid, dt = injection_record(n.get("summary"))
    what = f"{kind} {rid}" if kind else "timeline entry (record id not available)"
    return f"Check the {what} on {n.get('account_name') or n.get('account_id')} in {where_word(kind)}" + (f" (record dated {dt})" if dt else "") + "; the system did not act on it."

QUIET_NA = [("contacts[].last_activity (Economic Buyer", "buyer or sponsor last-activity dates not in the export"), ("contacts[].last_activity", "contact last-activity dates not in the export"),
            ("contacts[].role (all blank)", "contact roles blank"), ("contacts", "contacts not in the export"), ("trained_admins", "trained-admin count not in the export"),
            ("tickets", "support tickets not in the export"), ("nps_date", "NPS response date not in the export"), ("gainsight (", lambda: f"no {tool_word('cs')} record for this account"),
            ("telemetry history (two readings", f"fewer than two {V.unit} readings in the window"), ("telemetry history (readings span", f"{V.unit} readings too close together in time"),
            ("products_owned_not_used", "unused products and features not in the export"), ("renewal date", "renewal date not in the export"),
            ("opportunities", "opportunities not in the export"), ("Q-02 not assessed", "needs the buyer or sponsor sign, which could not be assessed"),
            ("health score history", "fewer than two health score readings in the window"), ("success_plan", "success plan not in the export"),
            ("competitors_present", "competitors on site not in the export")]

def quiet_na(reason):
    """A quiet sign's 'not assessed' reason (a field name, as quiet_risk writes it) in plain words; unknown reasons are returned as they are."""
    r = str(reason or "")
    for k, v in QUIET_NA:
        if r.startswith(k): return v() if callable(v) else v
    return r

PATH_IN_TEXT = re.compile(r"(?<![`\w/.])((?:[\w.\-]+/)+[\w.\-]*\w\.(?:csv|json|jsonl|md|txt|html|pptx)|[\w\-]+__[\w\-]+\.csv)(?![`\w/])")
def code_paths(text):
    """Wraps file paths in backticks for a markdown reader (Slack, the digest): '_derived/transcripts__notes_index.csv' would otherwise show '__notes_index' in bold."""
    return PATH_IN_TEXT.sub(lambda m: f"`{m.group(1)}`", str(text or ""))

def _own_words(full):
    """The pack's own word for a field ('call_id' -> 'call ids'), else the field in the words of profile_data.plain_field with its article dropped
    ('gs_company.last_touch' -> 'last-contact date in the CS-platform company export'); (words, is_own)."""
    last = full.split(".")[-1]
    if last in FIELD_WORDS: return FIELD_WORDS[last], True
    import profile_data
    return re.sub(r"^an? ", "", profile_data.plain_field(full)), False

def missing_plain(text):
    """'missing telemetry.version_share' -> 'app version shares are not in the export'; 'missing gs_company.last_touch' -> 'no last-contact date in the CS-platform
    company export'; a use-case code in front is dropped. For CSM-facing lines; the raw text goes to the log."""
    t = re.sub(r"^\s*[AREW]-\d{2}\s+", "", str(text or ""))
    def miss(m):
        ws = [_own_words(f.strip()) for f in m.group(1).split(",") if f.strip()]
        if all(not own for _, own in ws): return "no " + " and no ".join(w for w, _ in ws)
        names = [w for w, _ in ws]
        return (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]) + (" are" if len(names) > 1 or names[0].endswith("s") else " is") + " not in the export"
    t = re.sub(r"missing ([\w.]+(?:\s*,\s*[\w.]+)*)", miss, t)
    return re.sub(r"\b[a-z_]+\.[a-z_]+\b", lambda m: _own_words(m.group(0))[0], t)

# ---- wins ----
def wins_per_day():
    w = (load_json("config/history.json", {}) or {}).get("wins") or {}
    return int(w.get("per_day") or 3)

def wins_open(queue): return sorted((w for w in (queue or {}).get("wins", []) if w.get("state") == "open"), key=lambda w: w.get("rank") or 10**6)
def wins_held(queue): return sorted((w for w in (queue or {}).get("wins", []) if w.get("state") == "held"), key=lambda w: w.get("rank") or 10**6)
def wins_shown(queue):
    """The wins the board and digest show: every open win, then every held win (held wins are never invisible)."""
    return wins_open(queue) + wins_held(queue)

def win_news(w, dated=True):
    """The win's own summary with the account name and codes taken out, and the reading dates when the summary has none."""
    t = summary(w.get("summary")); name = w.get("account_name") or ""
    if name: t = re.sub(r"\s+(?:on|for|at)\s+" + re.escape(name) + r"\.?$", "", t)
    t = t.rstrip(".")
    if dated and not re.search(r"\d{4}-\d{2}-\d{2}|\b\d{1,2} [A-Z][a-z]+ \d{4}", t):
        ds = sorted({ev["date"] for ev in (w.get("evidence") or []) if ev.get("date")})
        if len(ds) > 1: t += f" (readings of {draft_lib.fmt_date(ds[0])} and {draft_lib.fmt_date(ds[-1])})"
        elif ds: t += f" (reading of {draft_lib.fmt_date(ds[0])})"
    return t

def win_step(w): return verb(w.get("play"))

def win_send_to(w):
    r = w.get("raise_with")
    if isinstance(r, dict) and r.get("name"): return r["name"] + (f", {r['role']}" if r.get("role") else "")
    return w.get("recipient_note") or "not available"

def clean_release(t):
    """A release sentence for the CSM: risk and action codes taken out, 'the risk R-01 (Competitor ...)' read as 'the risk of a competitor evaluation'."""
    t = re.sub(r"\brisk (R-\d\d)(?: \([^)]*\))?", lambda m: "risk of " + RISK_WORD.get(m.group(1), "a risk signal"), str(t or ""))
    return summary(re.sub(r"\s*\([AREW]-\d\d\)", "", t)).rstrip(".")

def win_release(w):
    t = w.get("release_when") or ""
    if not t:
        t = re.split(r";\s*mention\b", w.get("state_reason") or "")[0]; t = re.sub(r"^held until ", "", t)
    t = clean_release(t) or "not available"
    return "the " + t[4:] if t.startswith("The ") else t  # it follows "until", so no capital

def draft_for(day, account_id, play):
    """Path of a draft or note in drafts/<day>/ for this account and play (read from the file's own header), else None."""
    d = ROOT / f"drafts/{day}"
    for p in sorted(d.glob(f"{account_id}*.md")) if d.is_dir() else []:
        if p.name.endswith((".plan.md", ".prep.md")): continue
        try: h, _ = draft_lib.parse_draft(p)
        except Exception: continue
        if h.get("play") == play: return f"drafts/{day}/{p.name}"
    return None

def win_headline(w):
    """One short clause with figures and dates: the ranking's `headline` when it has one, else the first clause of the summary (no account name, no codes)."""
    h = summary(w.get("headline")).rstrip(".") if w.get("headline") else ""
    name = w.get("account_name") or ""
    if h and name: h = re.sub(r"\s+(?:on|for|at)\s+" + re.escape(name) + r"$", "", re.sub(r"^" + re.escape(name) + r"\s*[:,-]\s*", "", h))
    return h or re.split(r";\s|,\s|\.\s", win_news(w, dated=False))[0].rstrip(".")

def win_to(w):
    r = w.get("raise_with")
    if isinstance(r, dict) and r.get("name"): return r["name"] + (f" ({r['role']})" if r.get("role") else "")
    return w.get("recipient_note") or "not available"

def win_also(w):
    f = w.get("follow_up")
    return summary(f.get("what")).rstrip(".") if isinstance(f, dict) and f.get("what") else ""

def listed_wins(queue):
    """The wins the digest lists: those the ranking marks `listed`; when no win carries that field, every open win then every held win."""
    ws = [w for w in (queue or {}).get("wins", []) if w.get("state") in ("open", "held")]
    if any("listed" in w for w in ws): ws = [w for w in ws if w.get("listed")]
    return sorted(ws, key=lambda w: (w.get("state") != "open", w.get("rank") or 10**6))

def win_block(w, day, full=True):
    """One win as a short block of lines. First line '<account>: <headline>'; then Next, To, Draft (full only) and Also (full only). A held win adds 'Held until: ...'
    straight after the first line. No play id and no trigger code in any line."""
    L = [f"{w['account_name']}: {win_headline(w)}"]
    if w.get("state") == "held": L.append(f"    Held until: {win_release(w)}")
    L += [f"    Next: {win_step(w)}", f"    To: {win_to(w)}"]
    if full:
        dr = draft_for(day, w["account_id"], w.get("play")) if w.get("play") else None
        L.append(f"    Draft: {dr or 'none yet'}")
        if win_also(w): L.append(f"    Also: {win_also(w)}")
    return L


# ---- green, on watch (docs/GREEN_CHURN.md) ----
# One plain phrase per indicator (no figures: the figures are in the evidence), and one for what would clear it.
QUIET_WORDS = {
    "Q-01": "only one person has been in touch lately", "Q-02": "no buyer or sponsor has been in touch lately",
    "Q-03": "no trained admin and no admin contact", "Q-04": "support requests have stopped after a busy year",
    "Q-05": "no recent survey answer", "Q-06": "nobody has replied to us in a while",
    "Q-07": f"fewer {V.live_word} {V.units} are active than before while the number of {V.units} is flat", "Q-08": "a product they own is not used, or core features are not in use",
    "Q-09": "the renewal is some way off and no renewal conversation has started", "Q-10": "the health score has slid",
    "Q-11": "no success plan, or an overdue objective", "Q-12": "a competitor is on site",
}
QUIET_CLEAR = {
    "Q-01": "a second active contact", "Q-02": "a conversation with the buyer or sponsor", "Q-03": "a trained admin or an admin contact",
    "Q-04": "a new support request", "Q-05": "a new survey answer", "Q-06": "a reply from any contact", "Q-07": f"active {V.units} back up",
    "Q-08": "the unused product or features in use", "Q-09": "a renewal opportunity opened", "Q-10": "the health score recovering",
    "Q-11": "a success plan with dated objectives", "Q-12": "the competitor no longer on site",
}

# The five shadow signs (docs/GREEN_CHURN.md section 7): plain words, what would clear them, and their not-assessed reasons.
QUIET_WORDS.update({
    "Q-13": "a buyer or sponsor has left or their email bounces, and nobody has taken their place",
    "Q-14": f"fewer {V.live_word} {V.units} are logging in, or fewer are on a current app version",
    "Q-15": "admins have almost stopped changing settings",
    "Q-16": "invoices are being paid late or are overdue",
    "Q-17": "the contract does not renew by itself and is in its last year",
})
QUIET_CLEAR.update({
    "Q-13": "a named, active buyer or sponsor", "Q-14": f"{V.unit} sign-ins and current app versions back up", "Q-15": "admin changes picking up again",
    "Q-16": "the invoices paid", "Q-17": "auto-renew on, or a renewal agreed",
})
QUIET_NA[0:0] = [
    ("contacts[].email_bounced", "email bounce flag not in the export"), ("contacts[].last_activity (departed sponsor", "departed sponsor has no date in the export"),
    ("telemetry.active_7d", "7-day check-in counts and current-OS share not in the export"), ("telemetry.admin_changes_30d", "admin change counts not in the export"),
    ("telemetry history (two readings of active_7d", "fewer than two check-in or OS readings in the window"), ("telemetry history (no admin_changes_30d", "no recent admin change count"),
    ("telemetry history (an admin_changes_30d", "no admin change count from about 90 days before"), 
    ("invoice (", "invoices not in the export"), ("renewal.auto_renew", "auto-renew not in the export"), ("renewal.term_months", "contract term not in the export"),
]

def quiet_words(ind):
    """The plain phrase for one indicator ({trigger_id, ...}); the summary without its code when the id is not known."""
    return QUIET_WORDS.get(ind.get("trigger_id")) or summary(ind.get("summary")).rstrip(".") or "not available"

def quiet_clear(ind): return QUIET_CLEAR.get(ind.get("trigger_id")) or "an update on record"

def watch_per_day():
    q = (load_json("config/history.json", {}) or {}).get("quiet") or {}
    return int(q.get("per_day") or 3)

def listed_watch(queue):
    """The watched accounts the digest and board list: those the ranking marks `listed`, strongest first."""
    ws = [w for w in (queue or {}).get("watch", []) if w.get("listed", True) and w.get("state") != "cooldown"]
    return sorted(ws, key=lambda w: w.get("rank") or 10**6)

WATCH_NAME = "Green, on watch"      # the one name for the overlay, everywhere (board tag, section titles, why, digest)
AREAS = "relationship, engagement, usage, commercial"
NUMBER_WORD = {1: "one", 2: "two", 3: "three", 4: "four"}
SAME_AS_OPEN = "the open adoption action covers the unused features"
WATCH_EXPLAIN = (f"Green accounts with several quiet signs at once (few people in touch, support stopped, fewer {V.units} active, no renewal talk yet). "
                 "The status stays green; this is a prompt to reconnect.")
INJECTION_WORDS = "possible injected instruction (text in the data that reads like an instruction; it was not followed)"

def short_date(d):
    """'23 May 2026' from an ISO date string or date; None when it is not a date."""
    d = d if hasattr(d, "year") else draft_lib.parse_date(d)
    if not d: return None
    import run_date      # the one date wording (WI-05): '14 Nov 2026'
    return run_date.words(d)

def _past_dates(i, day):
    """Evidence dates of one indicator that are not after the run date (a future date is never shown as evidence)."""
    out = []
    for e in i.get("evidence") or []:
        d = draft_lib.parse_date(e.get("date"))
        if d and (day is None or d.isoformat() <= str(day)): out.append(d)
    return out

def watch_sign(i, day=None, renewal=None):
    """One short clause for one quiet sign, with its date where there is one (CSM copy). `renewal` is the renewal date (ISO) for Q-09."""
    t, sm = i.get("trigger_id"), str(i.get("summary") or "")
    ds = _past_dates(i, day); last = short_date(max(ds)) if ds else None
    if t == "Q-02":
        if "on record" in sm: return "no buyer or sponsor on record"
        return f"buyer or sponsor last in touch on {last}" if last else "no recent contact with a buyer or sponsor"
    if t == "Q-04": return QUIET_WORDS["Q-04"] + (f" (last request on {last})" if last else "")
    if t == "Q-05": return "no survey answer on record" if sm.startswith("No NPS") or not last else f"no survey answer since {last}"
    if t == "Q-06": return f"nobody has replied to us since {last}" if last else QUIET_WORDS["Q-06"]
    if t == "Q-09":
        rd = short_date(renewal)
        return f"renewal on {rd}, no renewal conversation yet" if rd else QUIET_WORDS["Q-09"]
    if t == "Q-08" and i.get("also_open"): return QUIET_WORDS["Q-08"] + f" ({SAME_AS_OPEN})"
    if t == "Q-10" and "above the green line" in sm:
        gl = green_line()
        return QUIET_WORDS["Q-10"] + (f", though it is still above the green line of {gl}" if gl is not None else "")
    return quiet_words(i)

def watch_signs(w, day=None):
    """The clauses for a watch entry, strongest first (points, then id)."""
    inds = sorted(w.get("indicators") or [], key=lambda i: (-(i.get("points") or 0), str(i.get("trigger_id"))))
    return [watch_sign(i, day, w.get("renewal_date")) for i in inds]

def watch_headline(w, day=None):
    """Up to three signs as short clauses, then 'and N more (see why)' (CSM copy, never customer copy)."""
    cl = watch_signs(w, day)
    return "; ".join(cl[:3]) + (f"; and {len(cl) - 3} more (see why)" if len(cl) > 3 else "")

def green_line():
    """The health score a green account must stay above, as quiet_risk reads it (quiet.health_green_line in config/history.json); None when not set."""
    v = ((load_json("config/history.json", {}) or {}).get("quiet") or {}).get("health_green_line")
    return (int(v) if float(v) == int(v) else v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

def long_date(d):
    """'14 November 2026' from an ISO date string or date; None when it is not a date."""
    d = d if hasattr(d, "year") else draft_lib.parse_date(d)
    return f"{d.day} {d.strftime('%B %Y')}" if d else None

def watch_since(w, day=None):
    """'On watch since 14 Nov 2026 (6 days); weight up from 9' from the entry's since, days_on_watch and change (all worked out by health_status.py); '' when the entry has none."""
    since, n, ch = w.get("since"), w.get("days_on_watch"), str(w.get("change") or "")
    if not since or not isinstance(n, int): return ""
    word = ("new today" if ch == "new" else f"weight {ch}" if ch.startswith(("up from", "down from")) else "weight unchanged" if ch == "same" else "")
    if n == 0: return "New on watch today" + ("" if ch in ("new", "") else f"; {word}")
    return f"On watch since {short_date(since)} ({n} day{'s' if n != 1 else ''})" + (f"; {word}" if word else "")

def watch_task(w):
    """The step as the CSM's own task: 'Your task: ask the AE (name) to ...'."""
    st = watch_step(w)
    return "Your task: " + st[:1].lower() + st[1:]

def watch_step(w):
    """The single next-step line of a watch entry: the ranking's own line, else the play's plain verb."""
    return w.get("step") or verb(w.get("play"))

def watch_to(w):
    r = w.get("raise_with")
    if isinstance(r, dict) and r.get("name"): return r["name"] + (f" ({r['role']})" if r.get("role") else "")
    return w.get("recipient_note") or "not available"

# ---- WI-29: one vocabulary. Plain title first, the code as a small tag; one date format; one wording for status, windows, watch ----
TITLES = (load_json("config/plain_titles.json", {}) or {})
SEND_TITLES = TITLES.get("send") or {}
CODE_RE = re.compile(r"\b([ARQWTE]-\d{2}|R-BAND|X-[A-Z]+)\b")

def code_title(code):
    """The plain title for a pack code (R-10, A-04, T-01 ...). The company's own config comes first (expansion.E-xx.plain_title, the expiring dependencies' names, then a
    risk trigger's name where the static map has none); the static map in config/plain_titles.json is the fallback; None when nothing names it."""
    cfg = _CFG
    t = ((cfg.get("expansion") or {}).get(code) or {}).get("plain_title") if isinstance((cfg.get("expansion") or {}).get(code), dict) else None
    if not t:
        dep = next((d for d in ((cfg.get("adoption") or {}).get("expiring_dependencies") or []) if d.get("id") == code), None)
        t = (dep["name"][:1].upper() + dep["name"][1:]) if dep and dep.get("name") else None
    return t or TITLES.get(code) or (((cfg.get("risk") or {}).get("triggers") or {}).get(code) or {}).get("name")

def label(code, sentence=None, html=False):
    """'Plain title: sentence [code]' for text; with html=True the code is a small <abbr class="code"> tag. No sentence: 'Plain title [code]'.
    A code with no known title renders as the sentence (or the code) alone, never an empty label."""
    title = code_title(code)
    if title and sentence and [w.lower() for w in title.split()[:2]] == [w.lower() for w in str(sentence).split()[:2]]: title = None      # the sentence already opens with the title
    body = (f"{title}: {sentence}" if sentence else title) if title else (sentence or "")
    if html:
        from html import escape
        tag = f'<abbr class="code" title="{escape(title or "pack code")}; ask: what is {escape(code)}?">{escape(code)}</abbr>'
        return (f"{escape(body)} {tag}" if body else tag)
    return f"{body} [{code}]" if body else f"[{code}]"

def plainly(text):
    """Replace each bare code in a CSM sentence with 'plain title [code]' (a code with no title is left as it is)."""
    return CODE_RE.sub(lambda m: f"{code_title(m.group(1))} [{m.group(1)}]" if code_title(m.group(1)) else m.group(0), str(text or ""))

def send_label(check_id):
    """A send-review check as the CSM reads it: 'S-P1 (recipient allowed)'. The id in the data files is unchanged; the S- prefix keeps R9 from reading as risk R-09 and P1 as a P1 ticket."""
    cid = str(check_id or "").strip()
    return f"S-{cid} ({SEND_TITLES[cid]})" if cid in SEND_TITLES else (f"S-{cid}" if cid else "")

SEND_ID_RE = re.compile(r"^(?:agent: )?([RCPVBL]\d)\b\s*")
def send_reason(text):
    """A gatekeeper flag such as 'P2 message type is promotional' as 'Send check S-P2 (message type): message type is promotional'; text with no leading check id is returned as it is."""
    s = str(text or ""); m = re.match(r"([RCPVBL]\d)\b\s*(.*)", s)
    if not m or m.group(1) not in SEND_TITLES: return s
    return f"Send check {send_label(m.group(1))}" + (f": {m.group(2)}" if m.group(2) else "")

def date(d, none="not available"):
    """The one date format for CSM-facing text: '5 Dec 2026'. ISO stays in machine files. Not a date: `none`."""
    return short_date(d) or none

def dates_in(text):
    """Rewrite ISO dates and long-month dates inside a CSM sentence to the one format ('14 November 2026' and '2026-11-14' -> '14 Nov 2026')."""
    t = re.sub(r"(?<![\w/-])(\d{4}-\d{2}-\d{2})(?![\w-]|\.\w)", lambda m: short_date(m.group(1)) or m.group(1), str(text or ""))
    return re.sub(r"\b(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})\b",
                  lambda m: f"{int(m.group(1))} {m.group(2)[:3]} {m.group(3)}", t)

def status_score(score, cfg=None):
    """'risk score 15.0 (Yellow from 20, Red from 50)' with no colour word of its own; thresholds come from the status rules (config/company.json health), never worked out here."""
    cfg = cfg or _CFG; h = (cfg.get("health") or {})
    ym, rm = h.get("yellow_min"), h.get("red_min")
    if ym is None or rm is None:
        try:
            import tune_status; L = tune_status.current(cfg); ym, rm = L["yellow_min"], L["red_min"]
        except Exception: ym = rm = None
    sc = "not available" if score is None else score
    if ym is None or rm is None: return f"risk score {sc}"
    return f"risk score {sc} (Yellow from {ym}, Red from {rm})"

def window(change, days_n, frm=None, to=None):
    """'down 13.0 points over 30 days' (never a drop without its window). change: signed points; days_n: window in days. frm/to are optional readings."""
    try: c = float(change)
    except (TypeError, ValueError): return "not available"
    word = "down" if c < 0 else "up"
    out = f"{word} {abs(c):.1f} points over {days(days_n)}"
    return out + (f" ({frm} to {to})" if frm is not None and to is not None else "")

WATCH_OPTIMISER = "skip unchanged accounts"      # the change-watcher cost saver (config watch.enabled): CSM-facing name; "watch" alone means Green, on watch

SNAKE_RE = re.compile(r"(?<![/\w.\-])([a-z][a-z0-9]*(?:_[a-z0-9]+)+)(?![/\w.]|\-)")
SERIES_WORDS = {"active_30d_pct": "active share", "touch_gap_days": "days since last contact", "tickets_opened": "tickets opened", "features_in_use": "features in use", "health_score": "health score"}
SEGMENT_WORDS = {"white_glove": "white-glove", "scale": "scale"}
def unsnake(text):
    """Internal field names and enums in a CSM sentence as words: 'crew_groups' -> 'crew groups', 'activation_pct' -> the company's live-share noun, 'white_glove' -> 'white-glove'.
    Paths and file names (they contain / or .) are left alone."""
    t = str(text or "")
    for k, w in SEGMENT_WORDS.items(): t = re.sub(rf"\b{k}\b", w, t)
    t = re.sub(r"\bactivation_pct\b", V.live_noun, t)
    return SNAKE_RE.sub(lambda m: FEATURE_WORDS.get(m.group(1)) or SERIES_WORDS.get(m.group(1)) or m.group(1).replace("_", " "), t)

def clip(text, n=30):
    """The first n words of a sentence group, ended at a sentence end when the cut falls inside one, else with an ellipsis (never mid-sentence)."""
    w = str(text or "").split()
    if len(w) <= n: return " ".join(w)
    cut = " ".join(w[:n]); i = max(cut.rfind(". "), cut.rfind(".) "))
    return cut[:i + 1] if i > 0 else cut.rstrip(",;:") + " ..."

def chip(code):
    """The small tag beside a CSM-facing line: '<span class="tag">Plain title [code]</span>' with the title also as hover text (touch and keyboard see it in the tag itself)."""
    from html import escape
    t = code_title(code)
    return f'<span class="tag" title="{escape(t or "pack code")}">{escape(f"{t} [{code}]" if t else str(code))}</span>'

#!/usr/bin/env python3
"""The renewal risk register: one row per account that needs a named recovery plan (docs/RISK_REGISTER.md).

It reads what the run already produced (state/health/<today>.json, data/accounts, data/metrics, signals/risk) and the CSM's own
entries (reviews/risk_register.jsonl). It never changes a status, never sends, never writes to a system of record, and never writes
a plan, an owner or a date the CSM did not give: those columns say "not set" until the CSM fills them.

An account is enrolled when ANY of these holds (config/company.json risk.register):
  red            its status is Red, or the CSM called it Red (their call, shown beside the computed status)
  risk_renewal   a risk reason (enrol_reason_codes, default risk and champion) and the renewal inside enrol_risk_within_days (default 180)
  trigger        a reviewed risk signal listed in enrol_triggers is open at or above enrol_min_severity
  green_churn    it is Green on its numbers but the champion or sponsor has left (health_status.py champion_watch), with the renewal
                 inside enrol_risk_within_days; the switch is enrol_green_churn (default true)
Quiet-risk watch accounts (docs/GREEN_CHURN.md) are not enrolled: that overlay has its own list and never changes a status.

A row with no entry from the CSM in stale_days (default 14) days is flagged stale; a row with no entry at all is "New: needs an owner and a plan"
(it still counts as needing an update, but it is not called stale: on day one nothing can be stale).

Usage: python3 scripts/risk_register.py [--md]        build today's register -> state/risk_register/<today>.json; --md prints it in words
       python3 scripts/risk_register.py update "<account name or id>" [--owner <text>] [--plan <text>] [--due <YYYY-MM-DD>] [--note <text>]
              [--milestone "<step> by <date>"] (repeatable)
              appends the CSM's words, only the fields given, to reviews/risk_register.jsonl, then rebuilds today's register file
       python3 scripts/risk_register.py say "<what the CSM said>" [--dry]
              the CSM's own sentence, for example "Monsoon Peak plan is exec call with the ops director, owner me, due 5 Dec":
              the account is the one named; plan, owner, due, note and milestone are read from those words; a sentence with none of
              them is kept as the note. The assistant runs this for the CSM; --dry prints what would be recorded and records nothing.
A due date may be written 2026-12-05, 5 Dec, Dec 5 or 5 December 2026; without a year it is the next such date on or after the run date.
"""
import json, re, sys
from datetime import date
from common import ROOT, company, today, load_json, read_jsonl, accounts
import health_status as H
import plain, status_override

DEFAULTS = {"enrol_risk_within_days": 180, "enrol_reason_codes": ["risk", "champion"], "enrol_triggers": ["R-01", "R-04", "R-10"],
            "enrol_min_severity": "medium", "enrol_green_churn": True, "stale_days": 14}
SEV = {"low": 0, "medium": 1, "high": 2}
ENTRIES = "reviews/risk_register.jsonl"
FIELDS = ("owner", "plan", "due", "note")
NEW = "New: needs an owner and a plan"
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
NA = "not available"

def day(): return today().isoformat()
def out_path(d=None): return ROOT / f"state/risk_register/{d or day()}.json"

def settings(cfg=None):
    r = ((cfg or company()).get("risk") or {}).get("register") or {}
    s = {**DEFAULTS, **{k: v for k, v in r.items() if k in DEFAULTS}}
    s["enrol_risk_within_days"] = int(s["enrol_risk_within_days"]); s["stale_days"] = int(s["stale_days"])
    if s["enrol_min_severity"] not in SEV: s["enrol_min_severity"] = DEFAULTS["enrol_min_severity"]
    return s

def entries():
    """The CSM's entries, oldest first. A line that is not an object with an account id and a date is skipped."""
    return [x for x in read_jsonl(ENTRIES) if isinstance(x, dict) and x.get("account_id") and x.get("date")]

def latest(es, aid):
    """{owner, plan, due, note, last_update, note_date}: each field from its newest entry that gave it; last_update is the newest entry's date."""
    mine = [x for x in es if x["account_id"] == aid]; out = {k: None for k in FIELDS}; out["last_update"] = None; out["milestones"] = []
    for x in mine:
        out["milestones"] += [m for m in x.get("milestones") or [] if isinstance(m, dict) and m.get("step")]
        for k in FIELDS:
            if x.get(k) not in (None, ""): out[k] = x[k]
        out["last_update"] = max(out["last_update"] or "", x["date"])
    return out

def arr_of(acc):
    a = acc.get("arr") or {}; amt = a.get("amount"); ccy = a.get("currency")
    if amt is None: return {"amount": None, "currency": ccy, "text": NA}
    return {"amount": amt, "currency": ccy, "text": f"{amt:,.0f} {ccy}" if ccy else f"{amt:,.0f} (currency {NA})"}

def forecast_of(acc):
    """The CRM forecast category of the renewal opportunity (the one closing first); "not available" when there is none or it is blank."""
    ops = [o for o in acc.get("opportunities") or [] if str(o.get("type") or "").strip().lower() == "renewal"]
    ops.sort(key=lambda o: str(o.get("close_date") or "9999"))
    f = str((ops[0].get("forecast") if ops else "") or "").strip()
    return f or NA

def main_risk(v, sig_by_id):
    """The open, scored risk signal with the highest severity then points, with the ids of its evidence; None when nothing is open."""
    rows = [x for x in v.get("open_risk") or [] if x.get("scores") is not False]
    if not rows: return None
    x = max(rows, key=lambda r: (SEV.get(r.get("severity"), 0), r.get("points") or 0))
    s = sig_by_id.get(x.get("signal_id")) or {}
    ev = list(dict.fromkeys(f"{e.get('source')} {e.get('record_id')} {e.get('date')}" for e in s.get("evidence") or []))
    return {"trigger_id": x["trigger_id"], "severity": x.get("severity"), "signal_id": x.get("signal_id"),
            "summary": plain.summary(s.get("summary")) if s.get("summary") else NA, "evidence": ev}

def why_enrolled(v, m, cfg, ov=None, reviewed=None):
    """Why an account is enrolled. ov: the CSM's own status call (scripts/status_override.py). reviewed: the signal ids of today's reviewed
    risk file; a risk row that is not in it (a candidate no agent reviewed, or a review moved aside since the status was built) never enrols
    an account (WI-41)."""
    if reviewed is not None: v = {**v, "open_risk": [x for x in v.get("open_risk") or [] if x.get("signal_id") in reviewed]}
    s = settings(cfg); dtr = m.get("days_to_renewal"); near = dtr is not None and dtr <= s["enrol_risk_within_days"]; w = []
    if v.get("status") == "red": w.append("red")
    if ov and ov.get("status") == "red" and "red" not in w: w.append("csm_red")      # the CSM called it Red (scripts/status_override.py)
    if near and any(c in (v.get("reasons") or []) for c in s["enrol_reason_codes"]): w.append("risk_renewal")
    for x in v.get("open_risk") or []:
        if x.get("scores") is not False and x.get("trigger_id") in s["enrol_triggers"] and SEV.get(x.get("severity"), -1) >= SEV[s["enrol_min_severity"]]:
            w.append("trigger:" + x["trigger_id"])
    if s["enrol_green_churn"] and v.get("champion_watch") and near: w.append("green_churn")
    return w

def build(d=None, es=None):
    """(register, note). register is None with a note saying why when today's status file is missing."""
    d = d or day(); h = load_json(f"state/health/{d}.json")
    if not h: return None, f"not available: state/health/{d}.json is missing (say /scan in this chat to work out the statuses first)"
    cfg = company(); s = settings(cfg); labels = H.labels(cfg); es = entries() if es is None else es
    reviewed_file = (ROOT / f"signals/risk/{d}.jsonl").is_file()      # only reviewed signals enrol: with no review today, only Red accounts are enrolled
    sigs = {x.get("signal_id"): x for x in read_jsonl(f"signals/risk/{d}.jsonl") if x.get("status") in ("confirmed", "downgraded")} if reviewed_file else {}
    unreviewed_note = "" if reviewed_file else (f"risk signals not reviewed today (signals/risk/{d}.jsonl is missing): only Red accounts are enrolled, "
                                                "never on unreviewed candidates. Run /scan so the risk-sentinel reviews them")
    asof = date.fromisoformat(d); rows = []; ovs = status_override.from_health(h, d)
    for aid, v in h["accounts"].items():
        m = load_json(f"data/metrics/{aid}.json") or {}; acc = load_json(f"data/accounts/{aid}.json") or {}
        why = why_enrolled(v, m, cfg, ovs.get(aid), set(sigs))
        if not reviewed_file: why = [w for w in why if w in ("red", "csm_red")]
        if not why: continue
        e = latest(es, aid); lu = e["last_update"]; since = (asof - date.fromisoformat(lu)).days if lu else None
        stale = since is None or since >= s["stale_days"]
        ren = plain.renewal(aid); dtr = m.get("days_to_renewal")
        rows.append({"account_id": aid, "account_name": v["account_name"], "segment": v.get("segment"), "status": v["status"], "status_label": labels.get(v["status"], v["status"]), "your_call": ovs.get(aid), "status_text": status_override.beside(v["status"], ovs.get(aid), labels),
                     "risk_band": v.get("risk_band"), "risk_score": v.get("risk_score"), "arr": arr_of(acc),
                     "renewal_date": ren["date"], "days_to_renewal": dtr, "renewal_text": plain.renewal_text(ren), "forecast_category": forecast_of(acc),
                     "main_risk": main_risk({**v, "open_risk": [x for x in v.get("open_risk") or [] if x.get("signal_id") in sigs]}, sigs), "owner": e["owner"], "plan": e["plan"], "due": e["due"], "due_passed": bool(e["due"] and e["due"] < d),
                     "note": e["note"], "milestones": e["milestones"], "last_update": lu, "days_since_update": since, "stale": stale,
                     "stale_reason": (NEW if lu is None else f"no update in {since} days") if stale else None, "enrolled_by": why})
    rows.sort(key=lambda r: (r["status"] != "red", r["days_to_renewal"] is None, r["days_to_renewal"] if r["days_to_renewal"] is not None else 0, r["account_name"]))
    stale = [r for r in rows if r["stale"]]
    left = left_rows(d, h, es)
    return {"date": d, "stale_days": s["stale_days"], "counts": {"rows": len(rows), "stale": len(stale), "no_entry_yet": sum(1 for r in stale if r["last_update"] is None), **({"left": len(left)} if left else {})},
            "rows": rows, "left_rows": left, **({"note": unreviewed_note} if unreviewed_note else {})}, unreviewed_note

LEFT_KEEP_DAYS = 30

def left_rows(d, h, es):
    """Rows of accounts that were enrolled on the last register and are no longer in the account list: kept, marked as left, for LEFT_KEEP_DAYS days
    after they left, with the CSM's owner, plan and due date, so an open recovery plan never vanishes with the account."""
    reg = ROOT / "state/risk_register"
    prior = sorted(p.stem for p in reg.glob("*.json") if p.stem < d) if reg.is_dir() else []
    if not prior: return []
    prev = load_json(f"state/risk_register/{prior[-1]}.json") or {}
    have = set(h.get("accounts") or {}) | set(accounts())
    out = []
    for r in (prev.get("rows") or []) + (prev.get("left_rows") or []):
        aid = r.get("account_id")
        if not aid or aid in have: continue
        since = r.get("left_since") or d
        try: gone = (date.fromisoformat(d) - date.fromisoformat(since)).days
        except ValueError: gone = 0
        if gone >= LEFT_KEEP_DAYS: continue
        e = latest(es, aid)
        out.append({**r, **{k: e[k] for k in ("owner", "plan", "due", "note") if e.get(k)}, "left": True, "left_since": since, "stale": False, "stale_reason": None,
                    "status_label": "Left your account list", "left_note": f"no longer in your account list since {since}; kept here with its plan until {LEFT_KEEP_DAYS} days after it left"})
    return sorted(out, key=lambda r: r.get("account_name") or "")

def current(d=None):
    """(register, note) for the digest, the board and the briefing: built from today's files, nothing written. Same rows as the file the command writes."""
    return build(d)

def count_line(reg, note=""):
    """One line for the digest and the briefing's context; every figure comes from the register's counts."""
    if reg is None: return f"Renewal risk register: {note or NA}"
    c = reg["counts"]
    lft = f" {plain.plural(c['left'], 'account')} that left your account list are kept with their plans." if c.get("left") else ""
    if not c["rows"]: return "Renewal risk register: no account is enrolled today." + lft
    if not c["stale"]: return f"Renewal risk register: {plain.plural(c['rows'], 'account')} enrolled; none stale (a row is stale after {reg['stale_days']} days with no update)." + lft
    new, old = c["no_entry_yet"], c["stale"] - c["no_entry_yet"]
    return (f"Renewal risk register: {plain.plural(c['rows'], 'account')} enrolled; {c['stale']} need an update: {new} new (need an owner and a plan)"
            f" and {old} stale (no update in {reg['stale_days']} days)." + lft)

def md(reg, note=""):
    if reg is None: return f"# Renewal risk register\n\n{note}\n"
    L = [f"# Renewal risk register, {plain.date(reg['date'])}", "", count_line(reg), "", "Read only: it changes no status and sends nothing. Owner, plan and due date are the CSM's own words; \"not set\" means none were given.", ""]
    for r in reg["rows"]:
        mr = r["main_risk"]
        L += [f"## {r['account_name']}" + ((f" ({NEW})" if r["last_update"] is None else " (STALE: " + r["stale_reason"] + ")") if r["stale"] else ""),
              f"- Status: {r['status_text']}" + (f" ({r['your_call']['reason']})" if r.get("your_call") and r["your_call"].get("reason") else "") + f", {plain.status_score(r['risk_score'])}",
              f"- ARR: {r['arr']['text']}",
              f"- Renewal: {r['renewal_text']}",
              f"- CRM forecast category: {r['forecast_category']}",
              "- Main risk: " + (f"{plain.label(mr['trigger_id'], mr['summary'])} ({mr['severity']}; evidence: {'; '.join(mr['evidence']) or NA}; signal {mr['signal_id']})" if mr else f"{NA}: no open risk signal on record"),
              f"- Owner: {r['owner'] or 'not set'}",
              f"- Recovery plan: {r['plan'] or 'not set'}",
              f"- Due: {plain.date(r['due'], 'not set')}" + (" (date has passed)" if r["due_passed"] else ""),
              *[f"- Milestone: {m['step']}" + (f", owner {m['owner']}" if m.get("owner") else "") + (f", due {m['due']}" if m.get("due") else "") for m in r.get("milestones") or []],
              f"- Last update: {plain.date(r['last_update'], 'none')}" + (f" ({r['note']})" if r["note"] else ""),
              f"- Enrolled because: {', '.join(r['enrolled_by'])}", ""]
    for r in reg.get("left_rows") or []:
        L += [f"## {r['account_name']} (LEFT: {r['left_note']})", f"- Owner: {r.get('owner') or 'not set'}", f"- Recovery plan: {r.get('plan') or 'not set'}",
              f"- Due: {r.get('due') or 'not set'}", f"- Last update: {r.get('last_update') or 'none'}", ""]
    return "\n".join(L)

def resolve(text):
    accs = accounts(); t = text.strip().lower()
    hit = [k for k, a in accs.items() if k.lower() == t or str(a.get("name") or "").lower() == t]
    if not hit: hit = [k for k, a in accs.items() if t and t in str(a.get("name") or "").lower()]
    if not hit: raise SystemExit(f"STOP: no account matches {text!r}. Nothing was recorded.")
    if len(hit) > 1: raise SystemExit(f"STOP: {text!r} matches {len(hit)} accounts ({', '.join(accs[k]['name'] for k in hit[:5])}). Use the exact name or the id. Nothing was recorded.")
    return hit[0], accs[hit[0]].get("name")

def parse_due(text, d=None):
    """An ISO date for 2026-12-05, 5 Dec, Dec 5 or 5 December 2026; a date without a year is the next one on or after the run date. None if unreadable."""
    s = str(text or "").strip().rstrip(".,;").lower(); asof = date.fromisoformat(d or day())
    try: return date.fromisoformat(s).isoformat()
    except ValueError: pass
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3})[a-z]*\.?(?:,?\s+(\d{4}))?", s)
    if m: dd, mon, yy = m.group(1), m.group(2), m.group(3)
    else:
        m = re.fullmatch(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", s)
        if not m: return None
        mon, dd, yy = m.group(1), m.group(2), m.group(3)
    if mon not in MONTHS: return None
    try:
        if yy: return date(int(yy), MONTHS[mon], int(dd)).isoformat()
        x = date(asof.year, MONTHS[mon], int(dd))
        return (x if x >= asof else date(asof.year + 1, MONTHS[mon], int(dd))).isoformat()
    except ValueError: return None

def milestone(text):
    """{"step", "due"} from "<step> by <date>" (or "<step>, due <date>"); the whole text is the step when no date is readable."""
    m = re.match(r"(.+?)(?:,?\s+(?:by|due)\s+)([^,]+)$", text.strip())
    due = parse_due(m.group(2)) if m else None
    return {"step": m.group(1).strip(), "due": due} if due else {"step": text.strip()}

def record(aid, name, given, dry=False):
    """Append the CSM's fields for one account, rebuild today's register file, and say what was recorded."""
    if "due" in given:
        iso = parse_due(given["due"])
        if not iso: raise SystemExit(f"STOP: the due date {given['due']!r} could not be read. Say it like 5 Dec or 2026-12-05. Nothing was recorded.")
        given["due"] = iso
    entry = {"date": day(), "account_id": aid, "account_name": name, **given}
    shown = "; ".join(f"{k} {v}" if k != "milestones" else "milestone " + ", ".join(m["step"] + (f" by {m['due']}" if m.get("due") else "") for m in v) for k, v in given.items())
    if dry: print(f"I will record for {name}: {shown}. Nothing was recorded (--dry)."); return entry
    p = ROOT / ENTRIES; p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f: f.write(json.dumps(entry) + "\n")
    print(f"recorded for {name} ({', '.join(given)}): {shown} -> {ENTRIES}")
    reg, _ = build()
    if reg is not None:
        q = out_path(); q.parent.mkdir(parents=True, exist_ok=True); q.write_text(json.dumps(reg, indent=1) + "\n", encoding="utf-8")
        print("Today's register was rebuilt, so /today shows the change now." + ("" if any(r["account_id"] == aid for r in reg["rows"]) else
              f" Note: {name} is not on today's register (an account is enrolled only when its status or risk needs a recovery plan); the entry is kept for when it is."))
    return entry

def update(args):
    """Record only what the CSM gave. Returns the stored entry."""
    if not args or args[0].startswith("--"): raise SystemExit("STOP: give the account first: update \"<account>\" [--owner ..] [--plan ..] [--due YYYY-MM-DD] [--note ..] [--milestone \"<step> by <date>\"]")
    aid, name = resolve(args[0]); rest = args[1:]; given = {}; i = 0
    while i < len(rest):
        k = rest[i]
        if not k.startswith("--") or k[2:] not in FIELDS + ("milestone",): raise SystemExit(f"STOP: unknown option {k!r}. Options: --owner --plan --due --note --milestone. Nothing was recorded.")
        if i + 1 >= len(rest) or rest[i + 1].startswith("--"): raise SystemExit(f"STOP: {k} needs a value. Nothing was recorded.")
        if k == "--milestone": given.setdefault("milestones", []).append(milestone(rest[i + 1]))
        else: given[k[2:]] = rest[i + 1].strip()
        i += 2
    given = {k: v for k, v in given.items() if v}
    if not given: raise SystemExit("STOP: nothing to record: give at least one of --owner --plan --due --note --milestone.")
    return record(aid, name, given)

KEYS = re.compile(r"(?:^|(?<=[\s,;.]))(save plan|recovery plan|escalation plan|plan|owner|owned by|due|deadline|note|milestone)\b\s*(?:is|are|:|=|-)?\s*", re.I)
ME = re.compile(r"^(me|i|myself|mine)$", re.I)

def find_account(text):
    """(id, name, the words that named it) for the one account the sentence names: its full name, else the longest start of a name only it has."""
    accs = accounts(); low = text.lower()
    full = [(k, a.get("name")) for k, a in accs.items() if a.get("name") and str(a["name"]).lower() in low]
    if len(full) > 1:
        top = max(len(n) for _, n in full); longest = [x for x in full if len(x[1]) == top]
        if len(longest) == 1 and all(n.lower() in longest[0][1].lower() for _, n in full): full = longest
    if len(full) == 1: return full[0][0], full[0][1], full[0][1]
    if full: raise SystemExit(f"STOP: the sentence names {len(full)} accounts ({', '.join(n for _, n in full[:5])}). Say one account. Nothing was recorded.")
    hits = []
    for k, a in accs.items():
        words = str(a.get("name") or "").split()
        for n in range(len(words), 0, -1):
            part = " ".join(words[:n])
            if len(part) >= 4 and re.search(r"\b" + re.escape(part.lower()) + r"\b", low): hits.append((k, a["name"], part)); break
    best = max((len(h[2]) for h in hits), default=0); hits = [h for h in hits if len(h[2]) == best]
    if len(hits) == 1: return hits[0]
    if not hits: raise SystemExit("STOP: no account is named in the sentence. Say the account's name, for example \"Monsoon Peak plan is ..., owner me, due 5 Dec\". Nothing was recorded.")
    raise SystemExit(f"STOP: {hits[0][2]!r} matches {len(hits)} accounts ({', '.join(h[1] for h in hits[:5])}). Use the full name. Nothing was recorded.")

def say(text, dry=False):
    """The CSM's own sentence -> the fields it names. A sentence that names no field is kept whole as the note."""
    if (ROOT / "state/KILL_SWITCH").exists(): raise SystemExit("STOP: state/KILL_SWITCH exists. Nothing was recorded.")
    aid, name, said = find_account(text)
    rest = re.sub(re.escape(said), " ", text, count=1, flags=re.I)
    marks = list(KEYS.finditer(rest)); given = {}
    for i, m in enumerate(marks):
        val = rest[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(rest)]
        val = re.sub(r"^(?:for|of|on)\b\s*", "", val.strip(" \t:,;.-'")).strip(" \t:,;.-")
        key = m.group(1).lower()
        if not val: continue
        if key in ("save plan", "recovery plan", "escalation plan", "plan"): given["plan"] = val
        elif key in ("owner", "owned by"): given["owner"] = "the CSM" if ME.match(val) else val
        elif key in ("due", "deadline"): given["due"] = val
        elif key == "note": given["note"] = val
        elif key == "milestone": given.setdefault("milestones", []).append(milestone(val))
    if not given: given = {"note": text.strip()}
    return record(aid, name, given, dry)

def main(a):
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was read or written.")
    import common; common.stop_if_nothing_ingested()      # nothing ingested: stop, never print an empty register as if checked
    if a[:1] == ["update"]: update(a[1:]); return
    if a[:1] == ["say"] and len(a) >= 2: say(" ".join(x for x in a[1:] if x != "--dry"), "--dry" in a); return
    if a and a != ["--md"]: sys.exit(__doc__)
    reg, note = build()
    if reg is None: sys.exit("STOP: " + note)
    p = out_path(); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(reg, indent=1) + "\n", encoding="utf-8")
    print(md(reg) if "--md" in a else count_line(reg) + f" -> {p.relative_to(ROOT)}")
    if note: print("Note: " + note)

if __name__ == "__main__": main(sys.argv[1:])

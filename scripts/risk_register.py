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

A row with no entry from the CSM in stale_days (default 14) days is flagged stale; a row with no entry at all is flagged "no entry yet".

Usage: python3 scripts/risk_register.py [--md]        build today's register -> state/risk_register/<today>.json; --md prints it in words
       python3 scripts/risk_register.py update "<account name or id>" [--owner <text>] [--plan <text>] [--due <YYYY-MM-DD>] [--note <text>]
              appends the CSM's words, only the fields given, to reviews/risk_register.jsonl
"""
import json, sys
from datetime import date
from common import ROOT, company, today, load_json, read_jsonl, accounts
import health_status as H
import plain, status_override

DEFAULTS = {"enrol_risk_within_days": 180, "enrol_reason_codes": ["risk", "champion"], "enrol_triggers": ["R-01", "R-04", "R-10"],
            "enrol_min_severity": "medium", "enrol_green_churn": True, "stale_days": 14}
SEV = {"low": 0, "medium": 1, "high": 2}
ENTRIES = "reviews/risk_register.jsonl"
FIELDS = ("owner", "plan", "due", "note")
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
    mine = [x for x in es if x["account_id"] == aid]; out = {k: None for k in FIELDS}; out["last_update"] = None
    for x in mine:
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
    if not h: return None, f"not available: state/health/{d}.json is missing (run python3 scripts/health_status.py first)"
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
                     "note": e["note"], "last_update": lu, "days_since_update": since, "stale": stale,
                     "stale_reason": ("no entry yet" if lu is None else f"no update in {since} days") if stale else None, "enrolled_by": why})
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
    return (f"Renewal risk register: {plain.plural(c['rows'], 'account')} enrolled; {c['stale']} stale (no update in {reg['stale_days']} days"
            + (f"; {c['no_entry_yet']} of them with no entry yet" if c["no_entry_yet"] else "") + ")." + lft)

def md(reg, note=""):
    if reg is None: return f"# Renewal risk register\n\n{note}\n"
    L = [f"# Renewal risk register, {plain.date(reg['date'])}", "", count_line(reg), "", "Read only: it changes no status and sends nothing. Owner, plan and due date are the CSM's own words; \"not set\" means none were given.", ""]
    for r in reg["rows"]:
        mr = r["main_risk"]
        L += [f"## {r['account_name']}" + (" (STALE: " + r["stale_reason"] + ")" if r["stale"] else ""),
              f"- Status: {r['status_text']}" + (f" ({r['your_call']['reason']})" if r.get("your_call") and r["your_call"].get("reason") else "") + f", {plain.status_score(r['risk_score'])}",
              f"- ARR: {r['arr']['text']}",
              f"- Renewal: {r['renewal_text']}",
              f"- CRM forecast category: {r['forecast_category']}",
              "- Main risk: " + (f"{plain.label(mr['trigger_id'], mr['summary'])} ({mr['severity']}; evidence: {'; '.join(mr['evidence']) or NA}; signal {mr['signal_id']})" if mr else f"{NA}: no open risk signal on record"),
              f"- Owner: {r['owner'] or 'not set'}",
              f"- Recovery plan: {r['plan'] or 'not set'}",
              f"- Due: {plain.date(r['due'], 'not set')}" + (" (date has passed)" if r["due_passed"] else ""),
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

def update(args):
    """Record only what the CSM gave. Returns the stored entry."""
    if not args or args[0].startswith("--"): raise SystemExit("STOP: give the account first: update \"<account>\" [--owner ..] [--plan ..] [--due YYYY-MM-DD] [--note ..]")
    aid, name = resolve(args[0]); rest = args[1:]; given = {}; i = 0
    while i < len(rest):
        k = rest[i]
        if not k.startswith("--") or k[2:] not in FIELDS: raise SystemExit(f"STOP: unknown option {k!r}. Options: --owner --plan --due --note. Nothing was recorded.")
        if i + 1 >= len(rest) or rest[i + 1].startswith("--"): raise SystemExit(f"STOP: {k} needs a value. Nothing was recorded.")
        given[k[2:]] = rest[i + 1].strip(); i += 2
    given = {k: v for k, v in given.items() if v}
    if not given: raise SystemExit("STOP: nothing to record: give at least one of --owner --plan --due --note.")
    if "due" in given:
        try: date.fromisoformat(given["due"])
        except ValueError: raise SystemExit(f"STOP: --due must be a date like 2026-12-15, not {given['due']!r}. Nothing was recorded.")
    entry = {"date": day(), "account_id": aid, "account_name": name, **given}
    p = ROOT / ENTRIES; p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f: f.write(json.dumps(entry) + "\n")
    print(f"recorded for {name} ({', '.join(given)}) -> {ENTRIES}")
    return entry

def main(a):
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was read or written.")
    import common; common.stop_if_nothing_ingested()      # nothing ingested: stop, never print an empty register as if checked
    if a[:1] == ["update"]: update(a[1:]); return
    if a and a != ["--md"]: sys.exit(__doc__)
    reg, note = build()
    if reg is None: sys.exit("STOP: " + note)
    p = out_path(); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(reg, indent=1) + "\n", encoding="utf-8")
    print(md(reg) if "--md" in a else count_line(reg) + f" -> {p.relative_to(ROOT)}")
    if note: print("Note: " + note)

if __name__ == "__main__": main(sys.argv[1:])

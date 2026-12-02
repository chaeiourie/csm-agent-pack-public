#!/usr/bin/env python3
"""/week: what the CSM did this week and what is coming, built only from what was logged. No model, nothing sent.

Usage: python3 scripts/week.py [--days N] [--no-write]        N days ending on the as-of date (default 7)

Sources, and only these (never git log, never memory):
  actions/history.jsonl           what the CSM did with ranked actions (done, dismissed, wrong)
  reviews/status_feedback.jsonl   the CSM's own status calls
  state/health/history.json       status moves between runs
  state/review_ledger.jsonl       held messages and what the CSM decided about them
  drafts/<date>/                  drafts and prep sheets written (a draft is never sent by the pack)
  reviews/risk_register.jsonl     renewal risk register updates
  data/notes/                     what the CSM logged: notes, calls, contacts, handovers
  data/accounts, data/metrics     renewals in the next 7 days after the as-of date
A source that is missing says so. Meetings: the pack holds no calendar, so next week's meetings are "not available" here.
Dates: each line's own date; a line with no date of its own is counted from its `at` stamp. Writes state/week/<as-of>.md (never under site/).
"""
import json, sys
from datetime import date, timedelta
from common import ROOT, today, read_jsonl, accounts, metrics, parse_date
import portfolio

NA = "not available"

def _rows(rel):
    p = ROOT / rel
    return [x for x in read_jsonl(rel) if isinstance(x, dict)] if p.is_file() else None

def _day(x):
    d = x.get("date") or str(x.get("at") or "")[:10]
    return parse_date(d) if d else None

def window(rows, lo, hi):
    """(in the window, dated after the as-of date). A row with no usable date is left out, and counted by the caller."""
    inn, after = [], []
    for r in rows or []:
        d = _day(r)
        if d is None: continue
        (inn if lo <= d <= hi else after if d > hi else []).append(r)
    return inn, after

def build(days=7):
    accs = accounts(); asof = parse_date(portfolio.as_of(accs) or "")
    if not asof: sys.exit("STOP: as-of date not available (no metrics file). Run python3 scripts/compute_metrics.py first; the system clock is not used.")
    lo = asof - timedelta(days=days - 1)
    names = {k: v.get("name") or k for k, v in accs.items()}; nm = lambda x: x.get("account_name") or names.get(x.get("account_id")) or x.get("account_id") or NA
    L = [f"Your week: {lo.isoformat()} to {asof.isoformat()} (as of {asof.isoformat()}). Built only from what was logged; nothing here was written from memory."]

    acts = _rows("actions/history.jsonl")
    L += ["", "Actions you decided"]
    if acts is None: L.append(f"  {NA}: actions/history.jsonl does not exist (no action decision has been recorded).")
    else:
        inn, after = window(acts, lo, asof)
        L += [f"  {_day(x).isoformat()}  {nm(x)}: {x.get('play') or x.get('trigger_id')} marked {x.get('csm_decision')}" + (f" ({x['note']})" if x.get("note") else "") for x in inn] or ["  none logged in this window."]
        if after: L.append(f"  {len(after)} more dated after {asof.isoformat()}: the machine clock is ahead of the as-of date; see actions/history.jsonl.")

    calls = _rows("reviews/status_feedback.jsonl")
    L += ["", "Your status calls"]
    if calls is None: L.append(f"  {NA}: reviews/status_feedback.jsonl does not exist (no status call has been recorded).")
    else:
        inn, after = window(calls, lo, asof)
        L += [f"  {_day(x).isoformat()}  {nm(x)}: the script said {x.get('script_status')}, you said {x.get('csm_status')}" + (f" ({x['why']})" if x.get("why") else "") for x in inn] or ["  none logged in this window."]
        if after: L.append(f"  {len(after)} more dated after {asof.isoformat()}: see reviews/status_feedback.jsonl.")

    hist = ROOT / "state/health/history.json"; moves = []
    L += ["", "Status moves between runs"]
    if not hist.is_file(): L.append(f"  {NA}: state/health/history.json does not exist.")
    else:
        for aid, v in sorted(json.loads(hist.read_text(encoding="utf-8")).items(), key=lambda kv: kv[1].get("account_name", "")):
            runs = sorted(v.get("runs") or [], key=lambda r: r.get("date", ""))
            for a, b in zip(runs, runs[1:]):
                d = parse_date(b.get("date"))
                if d and lo <= d <= asof and a.get("status") != b.get("status"): moves.append(f"  {b['date']}  {v.get('account_name', aid)}: {portfolio.WORD.get(a.get('status'), a.get('status'))} to {portfolio.WORD.get(b.get('status'), b.get('status'))}")
        L += moves or ["  no status moved between two recorded runs in this window."]

    led = _rows("state/review_ledger.jsonl"); L += ["", "Held messages"]
    if led is None: L.append(f"  {NA}: state/review_ledger.jsonl does not exist.")
    else:
        inn, _ = window(led, lo, asof); latest = {}
        for x in inn: latest[x.get("ticket")] = x
        L += [f"  ticket {t}: gatekeeper said {x.get('gatekeeper_verdict')}, your decision: {x.get('csm_decision') or 'none yet'}" for t, x in latest.items()] or ["  none logged in this window."]

    L += ["", "Drafts and prep sheets written (a draft is never sent by the pack)"]
    dd = ROOT / "drafts"; found = []
    for d in sorted(dd.iterdir()) if dd.is_dir() else []:
        dt = parse_date(d.name)
        if dt and lo <= dt <= asof:
            for p in sorted(d.glob("*.md")):
                if p.name.endswith(".plan.md"): continue
                kind = "prep sheet" if p.name.endswith(".prep.md") else "draft"
                aid = next((k for k in accs if p.name.startswith(k)), None); found.append(f"  {d.name}  {names.get(aid, p.name)}: {kind} ({p.name})")
    L += found or ["  none in this window."] if dd.is_dir() else [f"  {NA}: no drafts folder."]

    reg = _rows("reviews/risk_register.jsonl"); L += ["", "Risk register updates you made"]
    if reg is None: L.append("  none on record (reviews/risk_register.jsonl does not exist).")
    else:
        inn, _ = window(reg, lo, asof)
        L += [f"  {x['date']}  {names.get(x.get('account_id'), x.get('account_id'))}: " + "; ".join(f"{k} {x[k]}" for k in ("owner", "plan", "due", "note") if x.get(k)) for x in inn] or ["  none in this window."]

    L += ["", "What you logged (notes, calls, contacts, handovers)"]
    nd = ROOT / "data/notes"; got = []
    for p in sorted(nd.glob("*.jsonl")) if nd.is_dir() else []:
        for x in (_rows(f"data/notes/{p.name}") or []):
            d = _day(x)
            if d and lo <= d <= asof: got.append(f"  {x['date']}  {names.get(p.stem, p.stem)}: [{x.get('kind')}] {x.get('text') or ''}" + ("  (HELD: possible injected instruction)" if x.get("injection_flags") else ""))
    L += got or ["  none logged in this window."]

    hi = asof + timedelta(days=7); L += ["", f"Renewals in the next 7 days ({(asof + timedelta(days=1)).isoformat()} to {hi.isoformat()})"]
    nxt = []
    for r in portfolio.rows(accs, portfolio.newest_health()[0]):
        d = parse_date(r["renewal"]) if r["renewal"] else None
        if d and asof < d <= hi: nxt.append((d, f"  {r['renewal']}  {r['name']} ({portfolio.seg(r)}, {portfolio.label(r)}) - {portfolio.renew_text(r)}"))
    L += [x for _, x in sorted(nxt)] or ["  none."]
    L += ["", f"Next week's meetings: {NA} (the pack holds no calendar; check your calendar)."]
    return asof, "\n".join(L)

def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if "-h" in a or "--help" in a: print(__doc__); return 0
    days = 7
    bad = [x for i, x in enumerate(a) if x.startswith("-") and x not in ("--days", "--no-write")]
    if bad: sys.exit(f"unknown option {bad[0]!r}: nothing was written. Usage: python3 scripts/week.py [--days N] [--no-write]")
    if "--days" in a:
        i = a.index("--days")
        try: days = int(a[i + 1])
        except (IndexError, ValueError): sys.exit("--days takes a whole number")
    if not accounts(): sys.exit("STOP: no accounts in data/accounts. Run /start or python3 scripts/ingest.py first.")
    asof, text = build(days); print(text)
    if "--no-write" not in a:
        out = ROOT / f"state/week/{asof.isoformat()}.md"; out.parent.mkdir(parents=True, exist_ok=True); out.write_text(text + "\n", encoding="utf-8")
    return 0

if __name__ == "__main__":
    sys.exit(main())

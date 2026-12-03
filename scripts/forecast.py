#!/usr/bin/env python3
"""The renewal forecast and the one renewal list. No model: every sum, count and day count is made here.

Usage: python3 scripts/forecast.py [--md]            the forecast in words (default) and state/forecast/<today>.json (the snapshot next week compares with)
       python3 scripts/forecast.py --renewals         the ONE renewal list: weekly plan and renewal review both copy this, inside 30 days first
       python3 scripts/forecast.py --summary          the five lines a team lead can paste into a VP update
       python3 scripts/forecast.py --json | --no-write | --window <days> (default 180)

What it holds (all from data/accounts, data/metrics and state/health, nothing estimated):
  renewals by month (count and ARR), ARR by status and by risk band, ARR at risk (accounts whose status is Red or Yellow), and the change
  since an earlier snapshot of this same file. With no earlier snapshot the change says "not available". ARR is never added across
  currencies: each currency has its own total. The renewal date and the day count are plain.renewal()'s (one source for both).
It states no GRR or NRR: those need last year's book, which is not in the exports ("not available").
Scope: one CSM's book. Nothing is rolled up across CSMs (docs/TEAM_LEADS.md).
"""
import json, sys
from datetime import date, timedelta
from common import ROOT, today, load_json, accounts, metrics, flag, plural as count_noun
import plain, renewals_ahead

NA = "not available"
INSIDE = 30                      # renewals inside this many days go first in the list
STATUS_ORDER = ["red", "yellow", "green_expansion", "green"]
AT_RISK = ("red", "yellow")
SNAP = "state/forecast"

def _newest(folder, day):
    r = load_json(f"{folder}/{day}.json")
    if r is None:
        fs = [f for f in sorted((ROOT / folder).glob("*.json")) if f.stem != "history"] if (ROOT / folder).is_dir() else []
        r = load_json(f"{folder}/{fs[-1].name}") if fs else None
    return r or {}

def rows(day=None):
    """One row per account: ARR, renewal date and days (plain.renewal), status, band, gates passed."""
    day = day or today().isoformat()
    h = _newest("state/health", day); health = h.get("accounts") or {}; risk = _newest("state/risk", day).get("accounts") or {}
    out = []
    for aid, a in accounts().items():
        m = metrics(aid) or {}; r = plain.renewal(aid); hs = health.get(aid) or {}; k = risk.get(aid) or {}
        arr = a.get("arr") or {}
        out.append({"account_id": aid, "name": a.get("name") or aid, "segment": a.get("segment"),
                    "arr": arr.get("amount"), "currency": arr.get("currency") or NA,
                    "date": r["date"], "days": r["days"], "renewal_text": plain.renewal_text(r),
                    "status": hs.get("status") or NA, "label": hs.get("label") or NA, "band": k.get("band") or hs.get("risk_band") or NA,
                    "score": k.get("score"), "gates": k.get("renewal_gates_passed") or [],
                    "final_term_year": m.get("is_final_term_year"), "kind": r.get("kind"), "channel": a.get("channel_model"), "partner": a.get("partner_name")})
    return out, h.get("date")

def _add(tot, cur, v):
    if v is None: return
    tot[cur] = round(tot.get(cur, 0) + v, 2)

def month_view(f):
    """Renewals by month for a page, every figure the forecast's own: [{month, count, arr, arr_at_risk}] as text, with "not available" where
    an ARR or a status is missing (weekly_page.py shows it; no sum is made there)."""
    out = []
    for m, e in f["renewals_by_month"].items():
        miss, nost = e.get("arr_missing", 0), e.get("status_missing", 0)
        arr = (_money(e["arr"]) if e["arr"] else "") + (f"{'; ' if e['arr'] else ''}{NA} for {miss} of {e['count']}" if miss else "")
        risk = _money(e.get("arr_at_risk") or {}) + (f"; {NA} for {nost} with no status" if nost else "")
        out.append({"month": m, "count": e["count"], "arr": arr or NA, "arr_at_risk": risk})
    return out

def _money(tot):
    return ", ".join(f"{v:,.0f} {c}" for c, v in sorted(tot.items())) if tot else "0"

def renewal_list(rs, window=180):
    """Accounts with a renewal date passed or inside the window, soonest first; those inside INSIDE days (and passed dates) are marked
    `priority`. A multi-year account that is not in its last term year has an anniversary, not a renewal: marked `anniversary`."""
    # ONE selection for the first 90 days: scripts/renewals_ahead.py decides which accounts are in it (the same function /today and the
    # monthly renewal review use), so the weekly plan and the review can never list different accounts. Beyond 90 days it is the days alone.
    ahead = {x["account_id"] for x in renewals_ahead.rows()}
    sel = [r for r in rs if r["days"] is not None and r["days"] <= window and (r["days"] > 90 or r["account_id"] in ahead)]
    sel.sort(key=lambda r: (r["days"], r["name"]))
    for r in sel:
        r["priority"] = r["days"] <= INSIDE
        r["anniversary"] = (r["kind"] == "anniversary") if r.get("kind") else r["final_term_year"] is False
    return sel

def build(day=None, window=180):
    day = day or today().isoformat()
    rs, hdate = rows(day)
    arr_total = {}; by_month = {}; by_status = {}; by_band = {}; at_risk = {}; at_risk_window = {}; no_date = []
    for r in rs:
        cur = r["currency"]; _add(arr_total, cur, r["arr"])
        s = by_status.setdefault(r["status"], {"label": r["label"], "count": 0, "arr": {}}); s["count"] += 1; _add(s["arr"], cur, r["arr"])
        b = by_band.setdefault(r["band"], {"count": 0, "arr": {}}); b["count"] += 1; _add(b["arr"], cur, r["arr"])
        if r["status"] in AT_RISK:
            _add(at_risk, cur, r["arr"])
            if r["days"] is not None and r["days"] <= window: _add(at_risk_window, cur, r["arr"])
        if r["date"] is None: no_date.append(r["name"]); continue
        e = by_month.setdefault(r["date"][:7], {"count": 0, "arr": {}, "arr_at_risk": {}, "arr_missing": 0, "status_missing": 0}); e["count"] += 1; _add(e["arr"], cur, r["arr"])
        if r["arr"] is None: e["arr_missing"] += 1      # a renewal with no ARR on record: its month's sum leaves it out and says so
        if r["status"] in AT_RISK: _add(e["arr_at_risk"], cur, r["arr"])
        elif r["status"] == NA: e["status_missing"] += 1      # no status worked out: whether it is at risk is not available
    lst = renewal_list(rs, window)
    inside = [r for r in lst if r["days"] <= INSIDE]
    f = {"as_of": day, "health_as_of": hdate, "accounts": len(rs), "arr_total": arr_total, "renewals_by_month": dict(sorted(by_month.items())),
         "arr_by_status": by_status, "arr_by_band": by_band, "arr_at_risk": at_risk, "arr_at_risk_inside_window": at_risk_window,
         "at_risk_definition": "status Red or Yellow (derived: the status words are the pack's, the sum is a script's)", "window_days": window,
         "renewals_inside_30": {"count": len(inside), "arr": {}}, "renewals_inside_window": {"count": len(lst), "arr": {}},
         "status_of": {r["account_id"]: r["status"] for r in rs}, "no_renewal_date": no_date,
         "grr_nrr": f"{NA}: needs last year's book, which no export holds"}
    for r in inside: _add(f["renewals_inside_30"]["arr"], r["currency"], r["arr"])
    for r in lst: _add(f["renewals_inside_window"]["arr"], r["currency"], r["arr"])
    f["change"] = change(f, rs)
    return f, lst

def previous(day):
    """The earlier snapshot nearest to a week before `day`. (date text, dict) or (None, None)."""
    d = ROOT / SNAP; best = None; today_d = date.fromisoformat(day)
    if d.is_dir():
        want = today_d - timedelta(days=7)
        for p in d.glob("*.json"):
            try: pd = date.fromisoformat(p.stem)
            except ValueError: continue
            if pd < today_d and (best is None or abs((pd - want).days) < abs((best - want).days)): best = pd
    return (best.isoformat(), load_json(f"{SNAP}/{best.isoformat()}.json")) if best else (None, None)

def change(f, rs):
    pd, p = previous(f["as_of"])
    if not p: return {"available": False, "text": f"{NA}: no earlier forecast snapshot (state/forecast/) to compare with; this run writes one"}
    out = {"available": True, "since": pd, "days_between": (date.fromisoformat(f["as_of"]) - date.fromisoformat(pd)).days}
    for k in ("arr_total", "arr_at_risk"):
        d = {}
        for c in set(f[k]) | set(p.get(k) or {}): d[c] = round(f[k].get(c, 0) - (p.get(k) or {}).get(c, 0), 2)
        out[k + "_change"] = d
    out["accounts_change"] = f["accounts"] - p.get("accounts", 0)
    old = p.get("status_of") or {}; names = {r["account_id"]: r["name"] for r in rs}
    out["status_moves"] = [{"account": names.get(a, a), "from": old[a], "to": s} for a, s in f["status_of"].items() if a in old and old[a] != s]
    out["new_accounts"] = [names.get(a, a) for a in f["status_of"] if a not in old]
    out["left_accounts"] = [a for a in old if a not in f["status_of"]]
    return out

def _signed(d): return ", ".join(f"{v:+,.0f} {c}" for c, v in sorted(d.items())) or "0"

def summary(f):
    """Five lines, no more, to paste. Every figure is the forecast's own."""
    s = f["arr_by_status"]; c = lambda k: s.get(k, {"count": 0})["count"]; ch = f["change"]
    l5 = (f"Change since {ch['since']}: ARR {_signed(ch['arr_total_change'])}, ARR at risk {_signed(ch['arr_at_risk_change'])}, {count_noun(len(ch['status_moves']), 'account')} changed status."
          if ch["available"] else f"Change since last week: {NA} (no earlier snapshot yet). GRR and NRR: {NA}.")
    return [f"Book as of {f['as_of']} (one CSM's book): {f['accounts']} accounts, ARR {_money(f['arr_total'])}.",
            f"Renewals: {f['renewals_inside_30']['count']} inside 30 days ({_money(f['renewals_inside_30']['arr'])}), {f['renewals_inside_window']['count']} inside {f['window_days']} days ({_money(f['renewals_inside_window']['arr'])}).",
            f"Status: Red {c('red')}, Yellow {c('yellow')}, Green with expansion {c('green_expansion')}, Green {c('green')}.",
            f"ARR at risk (Red or Yellow): {_money(f['arr_at_risk'])}; of it, renewing inside {f['window_days']} days: {_money(f['arr_at_risk_inside_window'])}.",
            l5]

def renewal_lines(lst):
    if not lst: return ["No renewal date is on record inside the window."]
    out = []; seen_in = seen_out = False
    for r in lst:
        if r["priority"] and not seen_in: out.append("-- Inside 30 days (or the date has passed) --"); seen_in = True
        if not r["priority"] and not seen_out: out.append("-- 31 days to the end of the window --"); seen_out = True
        arr = f"{r['arr']:,.0f} {r['currency']}" if r["arr"] is not None else f"ARR {NA}"
        gates = f"; gates passed: T-{', T-'.join(map(str, r['gates']))}" if r["gates"] else ""
        note = "; anniversary of a multi-year contract, not a renewal: annual value review" if r["anniversary"] else ""
        chan = (f"; channel {r['channel'].replace('_', ' ')}" + (f", partner {r['partner']}" if r["partner"] else "")) if r["channel"] and r["channel"] != "direct" else ""
        out.append(f"{r['name']} ({str(r['segment']).replace('_', ' ')}): {r['renewal_text']}; {arr}; {r['label']}, risk band {r['band']}{gates}{note}{chan}")
    return out

def render(f, lst):
    L = [f"# Renewal forecast as of {f['as_of']}", "", f"{f['accounts']} accounts; ARR {_money(f['arr_total'])}. One CSM's book; nothing is rolled up across CSMs.", "", "## Renewals by month (count, ARR)"]
    L += [f"- {m}: {e['count']} ({_money(e['arr'])})" for m, e in f["renewals_by_month"].items()] or ["- none"]
    order = lambda kv: STATUS_ORDER.index(kv[0]) if kv[0] in STATUS_ORDER else 9
    L += ["", "## ARR by status"] + [f"- {v.get('label', k)}: {v['count']} accounts, {_money(v['arr'])}" for k, v in sorted(f["arr_by_status"].items(), key=order)]
    L += ["", "## ARR by risk band"] + [f"- {k}: {v['count']} accounts, {_money(v['arr'])}" for k, v in sorted(f["arr_by_band"].items())]
    L += ["", f"## ARR at risk", f"- definition: {f['at_risk_definition']}", f"- all: {_money(f['arr_at_risk'])}", f"- renewing inside {f['window_days']} days: {_money(f['arr_at_risk_inside_window'])}"]
    ch = f["change"]; L += ["", f"## Change since {ch['since']}" if ch["available"] else "## Change since last week"]
    if not ch["available"]: L.append(f"- {ch['text']}")
    else:
        L += [f"- compared with {ch['since']} ({ch['days_between']} days earlier)", f"- ARR {_signed(ch['arr_total_change'])}; ARR at risk {_signed(ch['arr_at_risk_change'])}; accounts {ch['accounts_change']:+d}"]
        L += [f"- {m['account']}: {m['from']} to {m['to']}" for m in ch["status_moves"]] or ["- no account changed status"]
    L += ["", "## GRR and NRR", f"- {f['grr_nrr']}", "", "## Renewal list (the one list; inside 30 days first)"] + [x if x.startswith("--") else f"- {x}" for x in renewal_lines(lst)]
    if f["no_renewal_date"]: L += ["", "## No renewal date on record", *[f"- {n}" for n in f["no_renewal_date"]]]
    return "\n".join(L) + "\n"

def main(argv):
    if any(a in ("-h", "--help") for a in argv): print(__doc__); return 0
    known = {"--md", "--renewals", "--summary", "--json", "--no-write", "--window"}
    bad = [a for a in argv if a.startswith("--") and a not in known]
    if bad: print(f"STOP: unknown option {bad[0]}. See --help."); return 2
    if not str(flag(argv, "--window", 180)).isdigit(): print(f"STOP: --window needs a whole number of days, not {flag(argv, '--window')!r}."); return 2
    window = int(flag(argv, "--window", 180)); f, lst = build(window=window)
    if not {"--renewals", "--summary", "--json", "--no-write"} & set(argv):
        p = ROOT / SNAP / f"{f['as_of']}.json"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(f, indent=1), encoding="utf-8")
        (ROOT / SNAP / f"{f['as_of']}.md").write_text(render(f, lst), encoding="utf-8")
    if "--summary" in argv: print("\n".join(summary(f)))
    elif "--renewals" in argv: print("\n".join(renewal_lines(lst)))
    elif "--json" in argv: print(json.dumps({"forecast": f, "renewals": lst}, indent=1))
    else: print(render(f, lst), end="")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

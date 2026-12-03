#!/usr/bin/env python3
"""The monthly renewal review's table, from what today's daily scan already wrote. No model; it re-runs nothing.

Usage: python3 scripts/renewal_review.py [--account <id or name>] [--print]

It reads state/risk/<today>.json (written by the daily scan's scoring step), data/accounts, data/metrics and actions/queue.json, and
lists every account with renewal gates passed: days to renewal, gates passed, risk band and score, what drives the score, whether it
auto-renews, the contract term, the channel and partner ("align with the partner and the AE first" when the channel is not direct)
and its open action. Then the renewals in the next 30, 60 and 90 days (scripts/renewals_ahead.py). Forecast: not available.
It writes state/renewal_review/<today>.md (with --print or --account it prints instead and writes nothing).

It never runs ingest, metrics, the analysts or the run tracker: when today's risk file is missing it stops and says to run the daily
scan first (/scan), so a renewal review leaves no daily run behind.
"""
import sys
from common import ROOT, today, load_json, accounts, flag
import plain, renewals_ahead

def main():
    day = today().isoformat()
    risk = load_json(f"state/risk/{day}.json")
    if not risk:
        print(f"STOP: state/risk/{day}.json is not there: today's daily scan has not scored the accounts yet. Run the daily scan first (/scan); "
              "this review reads its output and does not re-run ingest, metrics or the analysts.")
        return 1
    accs = accounts(); queue = load_json("actions/queue.json") or {}
    if queue.get("date") != day: queue = {}
    health = load_json(f"state/health/{day}.json")
    want = flag(sys.argv, "--account")
    rows = []
    for aid, r in sorted((risk.get("accounts") or {}).items(), key=lambda kv: (kv[1].get("days_to_renewal") if isinstance(kv[1].get("days_to_renewal"), (int, float)) else 10**6, kv[0])):
        if not r.get("renewal_gates_passed"): continue
        a = accs.get(aid) or {}
        if want and want.lower() not in (aid.lower(), str(a.get("name") or "").lower()): continue
        m = load_json(f"data/metrics/{aid}.json", {}) or {}
        drivers = ", ".join(t for c in r.get("contributions") or [] for t in c.get("triggers") or []) or "nothing scored"
        ch = a.get("channel_model") or "not available"
        partner = f", partner {a['partner_name']}" if a.get("partner_name") else ""
        align = "" if ch == "direct" else " Align with the partner and the AE first."
        term = m.get("term_months")
        term_txt = f"{int(term)}-month term" if isinstance(term, (int, float)) else "term not available"
        if m.get("is_final_term_year") is False: term_txt += f", contract year {m.get('contract_year')}: the date on record may be an anniversary; check whether it ends the term"
        op = next((x for x in sorted(queue.get("actions") or [], key=lambda x: x.get("rank") or 10**6) if x.get("account_id") == aid and x.get("state") == "open"), None)
        act = f"open action #{op.get('rank')}: {plain.verb(op.get('play'), op)}" if op else "no action"
        ren_txt = plain.renewal_text(plain.renewal(aid)) if m.get("as_of") == day else f"Days to renewal not available (metrics dated {m.get('as_of') or 'unknown'})"
        rows.append(f"- {r.get('account_name') or a.get('name') or aid} ({str(a.get('segment') or '').replace('_', ' ')}): {ren_txt}. "
                    f"Gates passed: {', '.join(str(g) for g in r['renewal_gates_passed'])}. Risk band {r.get('band')} (score {r.get('score')}); drivers: {drivers}. "
                    f"{renewals_ahead.auto_words(renewals_ahead.auto_renews(a)).capitalize()}; {term_txt}. Channel {ch}{partner}.{align} {act[:1].upper() + act[1:]}.")
    out = [f"# Renewal review, {day}", "", f"Read from state/risk/{day}.json (today's daily scan); nothing was re-run.", "",
           "## Accounts inside a renewal gate", ""] + (rows or ["- No account has passed a renewal gate."])
    if not want:
        ls = renewals_ahead.lines(queue or None, health)
        out += ["", "## Renewals in the next 30, 60 and 90 days", ""] + ([f"- {l}" for l in ls] or ["- No renewal date on record falls in the next 90 days."])
        try:
            import forecast
            f, _ = forecast.build(day)
            out += ["", "## Forecast (scripts/forecast.py; GRR and NRR are not available)", ""] + [f"- {l}" for l in forecast.summary(f)]
        except Exception as ex: out += ["", f"Forecast: not available ({type(ex).__name__}); run python3 scripts/forecast.py."]
    text = "\n".join(out) + "\n"
    if want or "--print" in sys.argv: print(text, end=""); return 0
    p = ROOT / f"state/renewal_review/{day}.md"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
    print(text, end=""); print(f"-> state/renewal_review/{day}.md")
    return 0

if __name__ == "__main__":
    if any(a in ("-h", "--help") for a in sys.argv[1:]): sys.exit(__doc__)
    sys.exit(main())

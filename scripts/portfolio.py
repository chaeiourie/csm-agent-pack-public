#!/usr/bin/env python3
"""Answers about the portfolio, from the run state, with no model: lists, counts, renewals, open tickets.

Usage: python3 scripts/portfolio.py status <red|yellow|green|green_expansion|all>   accounts with that status (or every account, grouped)
       python3 scripts/portfolio.py counts                                          accounts by status and by segment
       python3 scripts/portfolio.py renewals --before <YYYY-MM-DD> [--after <YYYY-MM-DD>]
       python3 scripts/portfolio.py tickets "<account name or id>"                  open tickets for one account
       python3 scripts/portfolio.py accounts                                        every account with its status, segment and renewal

Every answer starts with the "as of" date (the one compute_metrics.py prints) and the file the status came from, and every number is counted
here, never by the assistant. A question the script cannot answer is said so: the assistant must not fill the gap from memory.
Reads state/health, data/accounts and data/metrics only; writes nothing.
"""
import re, sys
from common import ROOT, load_json, accounts, metrics, parse_date
from common import plural as count_noun
import suggest

ORDER = ["red", "yellow", "green_expansion", "green"]
WORD = {"red": "Red", "yellow": "Yellow", "green_expansion": "Green + expansion", "green": "Green"}

def newest_health():
    files = sorted(f for f in (ROOT / "state/health").glob("*.json") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", f.stem)) if (ROOT / "state/health").is_dir() else []
    return (load_json(str(files[-1].relative_to(ROOT))), files[-1].name) if files else (None, None)

def as_of(accs):
    for aid in accs:
        d = (metrics(aid) or {}).get("as_of")
        if d: return d
    return None

def as_of_line(accs):
    d = as_of(accs); return f"As of {d}." if d else "As of date not available: no metrics file (run python3 scripts/compute_metrics.py); the system clock is not used."

def header(accs, health, fname):
    line = as_of_line(accs).rstrip(".")
    if health and as_of(accs) and health.get("date") != as_of(accs): line += f" (the newest status file is state/health/{fname}, dated {health.get('date')})"
    return line + f". {len(accs)} accounts on record."

def rows(accs, health):
    """One dict per account: id, name, segment, status, renewal date, days to renewal."""
    hs = (health or {}).get("accounts") or {}
    out = []
    for aid, a in accs.items():
        m = metrics(aid) or {}; h = hs.get(aid) or {}
        out.append({"id": aid, "name": a.get("name") or aid, "segment": a.get("segment") or "not available", "status": h.get("status"),
                    "renewal": ((a.get("renewal") or {}).get("date")), "days": m.get("days_to_renewal"),
                    "final_year": m.get("is_final_term_year")})
    return sorted(out, key=lambda r: (ORDER.index(r["status"]) if r["status"] in ORDER else 9, r["name"].lower()))

def label(r): return WORD.get(r["status"], "status not available")
def seg(r): return str(r["segment"]).replace("_", " ")
def renew_text(r):
    if not r["renewal"]: return "renewal date not available"
    t = f"{r['renewal']}" + (f", in {r['days']} days" if r["days"] is not None else "")
    return t + (" (a contract anniversary, not the end of the term)" if r["final_year"] is False else "")

def cmd_status(accs, health, args):
    want = (args[0] if args else "all").lower().replace("+", "_").replace(" ", "_").replace("-", "_")
    if want not in ORDER + ["all"]: sys.exit("usage: portfolio.py status <red|yellow|green|green_expansion|all>")
    if not health: return ["Status not available: no state/health file. Run python3 scripts/health_status.py first."]
    rs = rows(accs, health); out = []
    for st in (ORDER if want == "all" else [want]):
        hit = [r for r in rs if r["status"] == st]
        out.append(f"{WORD[st]}: {count_noun(len(hit), 'account')}")
        out += [f"  {r['name']} ({seg(r)}) - {renew_text(r)}" for r in hit]
    miss = [r for r in rs if r["status"] not in ORDER]
    if want == "all" and miss: out.append(f"No status on record: {count_noun(len(miss), 'account')}: " + ", ".join(r["name"] for r in miss))
    return out

def cmd_counts(accs, health, args):
    rs = rows(accs, health); out = []
    if not health: out.append("Status not available: no state/health file. Run python3 scripts/health_status.py first.")
    else:
        none = sum(r["status"] not in ORDER for r in rs)
        out.append("By status: " + ", ".join(f"{WORD[s]} {sum(r['status'] == s for r in rs)}" for s in ORDER) + (f", none on record {none}" if none else ""))
    segs = sorted({r["segment"] for r in rs})
    out.append("By segment: " + ", ".join(f"{str(s).replace('_', ' ')} {sum(r['segment'] == s for r in rs)}" for s in segs))
    out.append(f"Total: {len(rs)}")
    return out

def cmd_renewals(accs, health, args):
    def opt(n):
        if n in args:
            i = args.index(n)
            if i + 1 < len(args): return args[i + 1]
        return None
    b, a = opt("--before"), opt("--after")
    if not b: sys.exit("usage: portfolio.py renewals --before <YYYY-MM-DD> [--after <YYYY-MM-DD>]")
    bd = parse_date(b); ad = parse_date(a) if a else None
    if not bd or (a and not ad): sys.exit("dates must be YYYY-MM-DD")
    rs = rows(accs, health); hit = []
    for r in rs:
        d = parse_date(r["renewal"]) if r["renewal"] else None
        if d and d <= bd and (not ad or d >= ad): hit.append((d, r))
    out = [f"Renewals on or before {bd.isoformat()}" + (f" and on or after {ad.isoformat()}" if ad else "") + f": {count_noun(len(hit), 'account')}"]
    out += [f"  {r['renewal']}  {r['name']} ({seg(r)}, {label(r)}) - {renew_text(r)}" for d, r in sorted(hit, key=lambda x: (x[0], x[1]["name"]))]
    miss = [r["name"] for r in rs if not r["renewal"]]
    if miss: out.append(f"Renewal date not available for {count_noun(len(miss), 'account')}: " + ", ".join(miss))
    return out

def cmd_tickets(accs, health, args):
    if not args: sys.exit('usage: portfolio.py tickets "<account name or id>"')
    pr = suggest.pairs_from(accs); name = " ".join(args); aid = suggest.resolve(name, pr)
    if not aid:
        part = [i for i, n in pr if name.lower() in n.lower()]      # a start of a name that fits exactly one account
        aid = part[0] if len(part) == 1 else None
    if not aid: sys.exit(f"account {name!r} not found." + (suggest.didyoumean(name, pr) or " Run python3 scripts/portfolio.py accounts to list them."))
    a = accs[aid]; ts = a.get("tickets")
    if ts is None: return [f"{a['name']}: tickets not available (no ticket export)."]
    if a.get("tickets_open_state"): return [f"{a['name']}: open or closed not available ({a['tickets_open_state']})."]
    open_ = [t for t in ts if not t.get("closed") and str(t.get("status") or "").lower() != "closed"]
    out = [f"{a['name']}: {count_noun(len(open_), 'open ticket')} of {len(ts)} on record."]
    out += [f"  {t.get('id')}  opened {t.get('created')}, priority {t.get('priority') or 'not available'}, {t.get('subject') or 'subject not available'}" for t in open_]
    return out

def cmd_accounts(accs, health, args):
    return [f"{r['name']} ({seg(r)}): {label(r)}, {renew_text(r)}" for r in rows(accs, health)]

CMDS = {"status": cmd_status, "counts": cmd_counts, "renewals": cmd_renewals, "tickets": cmd_tickets, "accounts": cmd_accounts}

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help") or argv[0] not in CMDS:
        print(__doc__); return 0 if not argv or argv[0] in ("-h", "--help") else 2
    accs = accounts()
    if not accs: sys.exit("STOP: no accounts in data/accounts. Run /start or python3 scripts/ingest.py first.")
    health, fname = newest_health()
    print("\n".join([header(accs, health, fname)] + CMDS[argv[0]](accs, health, argv[1:])))
    return 0

if __name__ == "__main__":
    sys.exit(main())

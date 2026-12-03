#!/usr/bin/env python3
"""The next actions in the queue: the open ones that did not fit in today's digest, ten at a time. No model; reads actions/queue.json only.

Usage: python3 scripts/queue_view.py [--next 10] [--skip 0] [--segment scale|white_glove]
"""
import sys
from common import load_json, flag, plural as count_noun
import plain, volume

def main(argv):
    if any(a in ("-h", "--help") for a in argv): print(__doc__); return 0
    q = load_json("actions/queue.json")
    if not q: print("No ranked actions found: run /scan first."); return 0
    for k in ("--next", "--skip"):
        if not str(flag(argv, k, 0)).isdigit(): print(f"STOP: {k} needs a whole number, not {flag(argv, k)!r}."); return 2
    n = int(flag(argv, "--next", 10)); skip = int(flag(argv, "--skip", 0)); seg = flag(argv, "--segment")
    rest = sorted((a for a in q.get("actions", []) if a.get("state") == "open" and not a.get("in_digest") and (not seg or a.get("segment") == seg)), key=lambda a: a.get("rank") or 10**6)
    shown_today = sum(1 for a in q.get("actions", []) if a.get("state") == "open" and a.get("in_digest"))
    print(f"Ranked {q.get('date')}: {count_noun(shown_today, 'open action')} in today's digest, {len(rest)} more queued behind them" + (f" ({seg} only)" if seg else "") + ".")
    page = rest[skip:skip + n]
    if not page: print("Nothing further is queued."); return 0
    print(f"The next {len(page)} (queue positions {skip + 1} to {skip + len(page)}):")
    for a in page:
        r = plain.renewal(a["account_id"]) if a.get("account_id") else None
        ren = f" Renewal: {plain.renewal_text(r)}." if r and plain.renewal_text(r) else ""
        print(f"- #{a.get('rank')} {a.get('account_name')} ({a.get('severity')}): {plain.verb(a.get('play'), a)}. {plain.summary(a.get('summary', ''))}{ren}")
    left = len(rest) - skip - len(page)
    if left > 0: print(f"and {left} more: python3 scripts/queue_view.py --skip {skip + len(page)}")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

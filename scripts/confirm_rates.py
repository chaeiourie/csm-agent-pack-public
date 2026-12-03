#!/usr/bin/env python3
"""Confirm rates per indicator, for the system-maintainer (WI-50).

An indicator that its reviewer confirms every time is not being weighed: either it is true of everyone (a near-universal indicator carries no
information) or the review is a rubber stamp. This counts, over the reviewed signal files of the quiet-risk watch (signals/quiet), the adoption-monitor
(signals/adoption), the risk-sentinel (signals/risk) and the wins review (signals/wins), how many rows of each trigger were confirmed, downgraded and
dismissed, and says plainly which ones sit at or above the line (default 95 percent of at least 10 rows).

Usage: python3 scripts/confirm_rates.py [--min-rows N] [--line PCT]
Read-only: it writes nothing. The rates come from here; nobody counts by hand.
"""
import sys
from common import ROOT, read_jsonl, flag, plural

KINDS = ("quiet", "adoption", "risk", "wins")
SKIP = {"R-BAND", "X-NOTE", "X-INJECTION", "X-NEW"}

def rates(root=None):
    """{trigger_id: {"rows": n, "confirmed": c, "downgraded": d, "dismissed": x, "accounts": n_accounts}} over every reviewed (not candidate) file."""
    base = (root or ROOT) / "signals"; out = {}
    for kind in KINDS:
        for f in sorted((base / kind).glob("*.jsonl")) if (base / kind).is_dir() else []:
            if f.name.count(".") > 1: continue      # a candidates or part file is not a review
            for r in read_jsonl(f):
                tid = r.get("trigger_id"); st = r.get("status")
                if not tid or tid in SKIP or st not in ("confirmed", "downgraded", "dismissed"): continue
                o = out.setdefault(tid, {"rows": 0, "confirmed": 0, "downgraded": 0, "dismissed": 0, "_accs": set()})
                o["rows"] += 1; o[st] += 1; o["_accs"].add(r.get("account_id"))
    for o in out.values(): o["accounts"] = len(o.pop("_accs"))
    return out

def rubber_stamps(r, min_rows=10, line=95.0):
    """The trigger ids whose confirmed share is at or above `line` percent over at least `min_rows` rows."""
    return sorted(t for t, o in r.items() if o["rows"] >= min_rows and 100.0 * o["confirmed"] / o["rows"] >= line)

def main():
    min_rows = int(flag(sys.argv, "--min-rows") or 10); line = float(flag(sys.argv, "--line") or 95)
    r = rates()
    if not r: print("confirm rates: not available (no reviewed signal files yet)"); return
    for t in sorted(r):
        o = r[t]; pct = round(100.0 * o["confirmed"] / o["rows"], 1)
        print(f"{t}: {o['confirmed']} of {o['rows']} confirmed ({pct}%), {o['downgraded']} downgraded, {o['dismissed']} dismissed, on {plural(o['accounts'], 'account')}")
    rs = rubber_stamps(r, min_rows, line)
    print(("confirmed almost every time (check whether it says anything about one account, or the review is a rubber stamp): " + ", ".join(rs)) if rs
          else f"no indicator with at least {min_rows} rows is confirmed {line:g}% of the time or more")

if __name__ == "__main__":
    main()

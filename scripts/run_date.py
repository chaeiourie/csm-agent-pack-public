#!/usr/bin/env python3
"""The one "today" (WI-05): print the run date every script, file path and answer uses, and do day counts against it.

Usage:
  python3 scripts/run_date.py                    the run date and where it comes from, in one line
  python3 scripts/run_date.py --date             the run date only (YYYY-MM-DD), for file paths such as drafts/<date>/
  python3 scripts/run_date.py --days-to DATE     whole days from the run date to DATE (negative when DATE has passed)
  python3 scripts/run_date.py --json             all of the above as JSON

The run date is the demo's pinned date (config/company.json today_override) in the demo, CSM_TODAY when a test sets it,
and otherwise today's date in the CSM's time zone (config/company.json csm.timezone), never the host machine's clock.
An answer or a draft that needs "today" or "in N days" reads it here; nobody counts days by hand (CLAUDE.md Never 8, Always 9).
"""
import json, sys
from datetime import date
from common import company, today, run_date_source

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def words(d):
    """14 Nov 2026: an absolute date in words, for customer copy and the line that opens a chat."""
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def line():
    d, src = today(), run_date_source()
    if src == "pinned (demo data)":
        return f"Demo data dated {words(d)}: every 'today' and day count in the demo is as of that date, not the calendar date. (run date {d.isoformat()})"
    return f"Run date {d.isoformat()} ({words(d)}), {src}."


def main(argv):
    if any(a in ("-h", "--help") for a in argv): print(__doc__); return 0
    known = {"--date", "--json", "--days-to"}
    for a in argv:
        if a.startswith("--") and a not in known: sys.exit(f"run_date.py: unknown option {a}. See python3 scripts/run_date.py --help")
    d = today()
    if "--days-to" in argv:
        i = argv.index("--days-to")
        if i + 1 >= len(argv): sys.exit("run_date.py: --days-to needs a date, for example --days-to 2027-03-22")
        try: other = date.fromisoformat(argv[i + 1][:10])
        except ValueError: sys.exit(f"run_date.py: {argv[i + 1]!r} is not a date in YYYY-MM-DD form")
        n = (other - d).days
        if "--json" not in argv: print(n); return 0
    if "--json" in argv:
        out = {"run_date": d.isoformat(), "words": words(d), "source": run_date_source(), "timezone": ((company() or {}).get("csm") or {}).get("timezone")}
        if "--days-to" in argv: out["days_to"] = n
        print(json.dumps(out)); return 0
    if "--date" in argv: print(d.isoformat()); return 0
    print(line()); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

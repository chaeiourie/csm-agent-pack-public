---
description: (used by /scan) The monthly renewal review. Start it with /scan renewals.
---
<today> below is the date `python3 scripts/run_date.py --date` prints (the run date, never the system clock); any "in N days" comes from the fact sheet or `python3 scripts/run_date.py --days-to <date>`, never your own count.
This review reads what today's daily scan already wrote. It never runs ingest, metrics or the analysts, and it never opens the run tracker (no `run_tracker.py start`): a renewal review leaves no daily run behind.

1. If state/KILL_SWITCH exists, stop and say so.
2. `python3 scripts/renewal_review.py`. It reads state/risk/<today>.json, data/accounts, data/metrics and actions/queue.json and writes state/renewal_review/<today>.md. If it prints STOP (today's risk file is missing), say that the daily scan has not run today and offer /scan; do not run the scan's steps from here.
3. The file lists, for every account with renewal gates passed: days to renewal, gates passed, band, score, what drives the score, auto-renew, contract term, channel model and partner, and the open action or "no action"; then the renewals in the next 30, 60 and 90 days, whatever the status. Show it as it is.
4. Multi-year accounts: where the file says the date may be an anniversary, say so and suggest an annual value review (play qbr) to be confirmed against the contract; never decide it yourself.
5. Partner-led, distributor or unknown-channel accounts carry "align with the partner and the AE first"; keep it.
6. Forecast: the file ends with the forecast summary (scripts/forecast.py). For the full forecast run `python3 scripts/forecast.py` (renewals by month, ARR by status and band, ARR at risk, change since last week) and `python3 scripts/forecast.py --summary` (five lines); show them as printed. GRR and NRR are "not available": never estimate them yourself, and add no number, date or name that is not in the file.
7. Bill: `python3 scripts/run_cost.py bill`, as printed (this review makes no model call, so it usually says "not available"; say that plainly).

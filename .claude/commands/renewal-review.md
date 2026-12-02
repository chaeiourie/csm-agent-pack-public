---
description: Monthly review of every account inside 180 days of a renewal - gate status and risk band. 1st of each month.
---
<today> below is the date `python3 scripts/run_date.py --date` prints (the run date, never the system clock); any "in N days" comes from the fact sheet or `python3 scripts/run_date.py --days-to <date>`, never your own count.

1. If state/KILL_SWITCH exists, stop and say so.
2. `python3 scripts/ingest.py`, `python3 scripts/compute_metrics.py`, then call the adoption-monitor and the risk-sentinel as in /daily-scan.
3. Read state/risk/<today>.json. For every account with renewal_gates_passed not empty, list: account, days to renewal, gates passed, band, score, what drives the score, channel model and partner (from data/accounts/<id>.json).
4. Multi-year accounts: copy the risk-sentinel's "anniversary, not a renewal" notes; those get an annual value review (play qbr), not a renewal motion.
5. Partner-led, distributor or unknown-channel accounts: mark "align with the partner and the AE first".
6. Write state/renewal_review/<today>.md. Forecast: "not available (scripts/forecast.py is not built)". Never estimate GRR or NRR yourself.

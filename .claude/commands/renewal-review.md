---
description: Monthly review of every account inside 180 days of a renewal - gate status and risk band. 1st of each month.
---
<today> below is the date `python3 scripts/run_date.py --date` prints (the run date, never the system clock); any "in N days" comes from the fact sheet or `python3 scripts/run_date.py --days-to <date>`, never your own count.

1. If state/KILL_SWITCH exists, stop and say so.
2. `python3 scripts/ingest.py`, `python3 scripts/compute_metrics.py`, then call the adoption-monitor and the risk-sentinel as in /daily-scan.
3. Run `python3 scripts/forecast.py --renewals`: it is the one renewal list (the weekly plan copies it too). Copy it as it is: renewals inside 30 days first, then the rest of the 180 days, each with days to renewal, ARR, status, band, gates passed, channel and partner. Add what drives the score from state/risk/<today>.json for each account. Never drop an account the list holds.
4. Multi-year accounts: copy the risk-sentinel's "anniversary, not a renewal" notes; those get an annual value review (play qbr), not a renewal motion.
5. Partner-led, distributor or unknown-channel accounts: mark "align with the partner and the AE first".
6. Write state/renewal_review/<today>.md. Forecast: run `python3 scripts/forecast.py` and copy its sections (renewals by month, ARR by status and band, ARR at risk, change since last week); add `python3 scripts/forecast.py --summary` at the end. GRR and NRR are "not available". Never estimate them yourself.

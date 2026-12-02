---
description: Monthly review of every account inside 180 days of a renewal - gate status and risk band. 1st of each month.
---
1a. Cost first, before anything starts. Run `python3 scripts/scan_plan.py --gate` (add `--unattended` when no person is in this session: a scheduled or `claude -p` run, which has CSM_UNATTENDED=1). If it prints STOP (scans paused, kill switch, or an unattended run with no spending cap), show it and stop. Otherwise show its lines as they are and ask its last line, "Run it? (about N agent calls, about $X, about M minutes)", and wait for the CSM's yes. Start nothing before the yes (not the tracker, not ingest); a no ends here. An unattended run asks nothing, because the script has already refused it without a cap. Dollar figures are estimated: say so.
1. If state/KILL_SWITCH exists, stop and say so. Then `python3 scripts/run_tracker.py start renewals` (it refuses while scans are paused; run `begin <id>` and `done <id>` around steps 2 and 6 with ids data, analysts, review). For `/prep <account> renewal` skip the tracker.
<today> below is the date `python3 scripts/run_date.py --date` prints (the run date, never the system clock); any "in N days" comes from the fact sheet or `python3 scripts/run_date.py --days-to <date>`, never your own count.

2. `python3 scripts/ingest.py`, `python3 scripts/compute_metrics.py`, then call the adoption-monitor and the risk-sentinel as in /daily-scan.
3. Read state/risk/<today>.json. For every account with renewal_gates_passed not empty, list: account, days to renewal, gates passed, band, score, what drives the score, channel model and partner (from data/accounts/<id>.json).
4. Multi-year accounts: copy the risk-sentinel's "anniversary, not a renewal" notes; those get an annual value review (play qbr), not a renewal motion.
5. Partner-led, distributor or unknown-channel accounts: mark "align with the partner and the AE first".
6. Write state/renewal_review/<today>.md. Forecast: "not available (scripts/forecast.py is not built)". Never estimate GRR or NRR yourself.

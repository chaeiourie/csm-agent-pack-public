---
description: Run the scan - daily (the default), weekly (the plan after your weekly brief) or renewals (monthly renewal review) - or preview what a scan would cost (plan). One entry point for the scheduled runs.
argument-hint: [daily|weekly|renewals|plan|today]
---
Mode: $ARGUMENTS

Pick the procedure from the first word and follow that command file exactly, step by step. It is the same procedure as the old command name, which still works.
- nothing, `daily`, `now` or `run`: follow .claude/commands/daily-scan.md (/daily-scan). Its first step shows what the scan would cost and asks "Run it? (about N agent calls, about $X, about M minutes)"; start nothing before the CSM's yes. Do not ask a second time.
- `weekly`, `week` or `monday`: follow .claude/commands/weekly-plan.md (/weekly-plan), which asks the same question first.
- `renewals` or `renewal`: follow .claude/commands/renewal-review.md (/renewal-review), which asks the same question first.
- `plan` or `preview`: run `python3 scripts/scan_plan.py --all` and show it as it is: the agent calls, estimated dollars and minutes for a day and for a week, for each run profile. Make no agent call, then say how to choose (/profile) and stop.
- `today`, `morning` or `view`: this is the morning view, not a run. Follow .claude/commands/today.md (/today). It runs nothing, spends nothing and sends nothing. Never start a scan for these words.
- Word map, so there is no doubt: today, morning, view = look (no run); daily, now, run = scan, after the question and a yes. "Run the morning scan" means a scan, so it asks the question first.
- A scheduled or headless run (cron, a workflow, `claude -p`) must set `CSM_UNATTENDED=1` in its environment: then no question is asked, and the run refuses to start without a spending cap. `scan_plan.py --command` prints the line.
- If scans are paused (/pause; /resume ends it) the first step of each scan says so and stops.
- anything else: say which modes exist and stop; do not guess.
- If this session runs in the cloud (no local browser), publish site/weekly.html as a private page for the CSM and give the CSM the link; never publish a page that contains real customer data outside the CSM's own account. (This applies to every mode above.)

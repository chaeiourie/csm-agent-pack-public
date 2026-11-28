---
description: Run the scan - daily (the default), weekly (Monday plan) or renewals (monthly renewal review). One entry point for the scheduled runs.
argument-hint: [daily|weekly|renewals|morning]
---
Mode: $ARGUMENTS

Pick the procedure from the first word and follow that command file exactly, step by step. It is the same procedure as the old command name, which still works.
- nothing, `daily` or `today`: follow .claude/commands/daily-scan.md (/daily-scan).
- `weekly`, `week` or `monday`: follow .claude/commands/weekly-plan.md (/weekly-plan).
- `renewals` or `renewal`: follow .claude/commands/renewal-review.md (/renewal-review).
- `morning`, `now` or `view`: follow .claude/commands/today.md (/today), the one-page morning view of what the last run left for you. It runs nothing and sends nothing.
- anything else: say which modes exist and stop; do not guess.
- If this session runs in the cloud (no local browser), publish site/weekly.html as a private page for the CSM and give the CSM the link; never publish a page that contains real customer data outside the CSM's own account. (This applies to every mode above.)

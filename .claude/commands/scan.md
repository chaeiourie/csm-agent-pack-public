---
description: Run the scan - daily (the default), weekly (the plan after your weekly brief) or renewals (monthly renewal review) - or preview what a scan would cost (plan). One entry point for the scheduled runs.
argument-hint: [daily|weekly|renewals|plan|morning]
---
Mode: $ARGUMENTS

Pick the procedure from the first word and follow that command file exactly, step by step. Run every agent in the foreground, and after each analyst run `python3 scripts/review_check.py <kind>` as /daily-scan step 2 says: a step that did not run is said plainly and the board shows it as "review not run". It is the same procedure as the old command name, which still works.
- nothing, `daily` or `today`: follow .claude/commands/daily-scan.md (/daily-scan).
- `weekly`, `week` or `monday`: follow .claude/commands/weekly-plan.md (/weekly-plan).
- `renewals` or `renewal`: follow .claude/commands/renewal-review.md (/renewal-review).
- `plan` or `preview`: run `python3 scripts/scan_plan.py --all` and show it as it is. It counts the agent calls a daily scan would make on the CSM's accounts for each run profile (lite, standard, full), with the tokens each could use, marked estimate until a real run is recorded. Make no agent call, then say how to choose (/profile) and stop.
- `morning`, `now` or `view`: follow .claude/commands/today.md (/today), the one-page morning view of what the last run left for you. It runs nothing and sends nothing.
- anything else: say which modes exist and stop; do not guess.
- If this session runs in the cloud (no local browser), publish site/weekly.html as a private page for the CSM and give the CSM the link; never publish a page that contains real customer data outside the CSM's own account. (This applies to every mode above.)

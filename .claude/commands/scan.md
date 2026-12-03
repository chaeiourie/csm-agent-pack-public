---
description: Run the scan - daily (default), weekly or renewals. 'plan' shows the cost first.
argument-hint: [daily|weekly|renewals|plan|morning|schedule]
---
Mode: $ARGUMENTS

Pick the procedure from the first word and follow that command file exactly, step by step. It is the same procedure as the old command name, which still works.
- nothing, `daily` or `today`: follow .claude/commands/daily-scan.md (/daily-scan).
- `weekly`, `week` or `monday`: follow .claude/commands/weekly-plan.md (/weekly-plan) On a day the daily scan already ran, the weekly plan reuses its account reviews (the tracker says REUSE) and adds the brief matches, renewals at each gate and queued work; it writes its own digest and leaves the daily one as it was.
- `renewals` or `renewal`: follow .claude/commands/renewal-review.md (/renewal-review).
- `plan` or `preview`: run `python3 scripts/scan_plan.py --all` and then paste its whole output into your reply, word for word, inside a fenced block (the tool block is collapsed in the app, so the CSM sees nothing unless you paste it; never write "the output is above"). It counts the agent calls a daily scan would make on the CSM's accounts for each run profile (lite, standard, full), with the tokens each could use, marked estimate until a real run is recorded. Make no agent call, then say how to choose (/profile) and stop.
- `schedule`: follow .claude/commands/schedule.md (/schedule): set the runs above to happen on their own (Claude Code scheduled tasks or cron), never without a spending cap.
- `morning`, `now` or `view`: follow .claude/commands/today.md (/today), the one-page morning view of what the last run left for you. It runs nothing and sends nothing.
- anything else: say which modes exist and stop; do not guess.
- If this session runs in the cloud (no local browser), publish site/weekly.html as a private page for the CSM and give the CSM the link; never publish a page that contains real customer data outside the CSM's own account. (This applies to every mode above.)

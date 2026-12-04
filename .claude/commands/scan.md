---
description: Run the scan - daily (default), weekly or renewals. 'plan' shows the cost first.
argument-hint: [daily|weekly|renewals|plan|today|schedule]
---
Mode: $ARGUMENTS

Pick the procedure from the first word and follow that command file exactly, step by step. Run every agent in the foreground, and after each analyst run `python3 scripts/review_check.py <kind>` as /daily-scan step 2 says: a step that did not run is said plainly and the board shows it as "review not run". It is the same procedure as the old command name, which still works.
- nothing, `daily`, `now` or `run`: follow .claude/commands/daily-scan.md (/daily-scan). Its first step shows what the scan would cost and asks "Run it? (about N agent calls, about $X, about M minutes)"; start nothing before the CSM's yes. Do not ask a second time. The question also offers "yes, and don't ask again": then the scan runs without pausing from now on and the bill comes at the end (needs a spending cap; /profile). When the CSM has chosen that, the first step shows the estimate and a line "Running now without asking ...", and you go on without waiting.
- `weekly`, `week` or `monday`: follow .claude/commands/weekly-plan.md (/weekly-plan), which asks the same question first. On a day the daily scan already ran, the weekly plan reuses its account reviews (the tracker says REUSE) and adds the brief matches, renewals at each gate and queued work; it writes its own digest and leaves the daily one as it was.
- `renewals` or `renewal`: follow .claude/commands/renewal-review.md (/renewal-review), which asks the same question first.
- `plan` or `preview`: run `python3 scripts/scan_plan.py --all` and then paste its whole output into your reply, word for word, inside a fenced block (the tool block is collapsed in the app, so the CSM sees nothing unless you paste it; never write "the output is above"). It shows the agent calls, estimated dollars and minutes for a day and for a week, for each run profile (lite, standard, full); tokens and dollars are marked estimate until a real run is recorded. Make no agent call, then say how to choose (/profile) and stop.
- `schedule`: follow .claude/commands/schedule.md (/schedule): set the runs above to happen on their own (Claude Code scheduled tasks or cron), never without a spending cap.
- `today`, `morning` or `view`: this is the morning view, not a run. Follow .claude/commands/today.md (/today). It runs nothing, spends nothing and sends nothing. Never start a scan for these words.
- Word map, so there is no doubt: today, morning, view = look (no run); daily, now, run = scan, after the question and a yes. "Run the morning scan" means a scan, so it asks the question first.
- A scheduled or headless run (cron, a workflow, `claude -p`) must set `CSM_UNATTENDED=1` in its environment: then no question is asked, and the run refuses to start without a spending cap. `scan_plan.py --command` prints the line.
- If scans are paused (/pause; /resume ends it) the first step of each scan says so and stops.
- anything else: say which modes exist and stop; do not guess.
- If this session runs in the cloud (no local browser), publish site/weekly.html as a private page for the CSM and give the CSM the link; never publish a page that contains real customer data outside the CSM's own account. (This applies to every mode above.)

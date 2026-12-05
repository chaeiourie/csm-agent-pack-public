---
description: (advanced) Set up the daily, weekly and monthly runs on a schedule.
argument-hint: [show|cron|task|write]
---
Mode: $ARGUMENTS

Read docs/SCHEDULING.md first. You run one script; you install nothing yourself and you never edit .claude/settings.json or config/permissions.json.

1. If state/KILL_SWITCH exists, stop and say so.
2. Run `python3 scripts/schedule.py show` and show it as it prints. It lists every run in the CSM's time zone (config/company.json csm.timezone), the weekly slot from config/market.json brief.delivery, when the last scan finished, and whether unattended runs are ready.
3. If it says "NOT READY" (no dollar spending cap), say so plainly and stop: an unattended run is never set up without a cap. Offer `/profile` (it sets the cap with `python3 scripts/run_profile.py cap --usd N`; the number is the CSM's own, never propose one) and show `python3 scripts/scan_plan.py --all` if they want to see what a scan uses.
4. With a cap: ask which they want, unless the mode above already says so:
   - `task`: Claude Code scheduled tasks. Run `python3 scripts/schedule.py task` and show it as it prints. The CSM creates each task in Claude Code.
   - `cron`: this computer's own scheduler. Run `python3 scripts/schedule.py cron` and show it as it prints.
   - `write`: both, saved as files. Run `python3 scripts/schedule.py write` and give the two paths it prints.
   Say that installing is theirs: `crontab state/schedule/crontab.txt` replaces their crontab (or they paste the lines with `crontab -e`), and a scheduled task is created in Claude Code. Never run crontab yourself.
5. Say these, once each, in plain words:
   - The permissions an unattended session needs are listed in the recipe: the unattended allow-list (WI-13; the command-reference skill, Unattended runs). The show output's "Allow-list" line says which rules .claude/settings.json lacks; a scheduled task uses that file, a guarded one: only the CSM adds a line, after reading what it allows.
   - Every scheduled line starts with `python3 scripts/schedule.py preflight <run>`, which stops the run on the kill switch or a missing cap.
   - On the weekly day the weekly plan reuses that morning's daily scan, so it adds only the brief, the renewals at each gate and the queued work.
   - The weekly brief needs no git: the `brief` line builds it on this computer an hour before the weekly plan. Skip that line if the GitHub workflow already builds it.
   - Nothing is ever sent by a scheduled run, and lessons and graduations are never accepted from one.
   - Use a current Claude Code, and check the first run after your clocks change: older versions could move a cloud scheduled task by an hour at a clock change (fixed in 2.1.336) or list a cron step over 59 minutes with the wrong interval (fixed in 2.1.334). The runs here are fixed local times in your own time zone, so a shifted run is easy to miss.

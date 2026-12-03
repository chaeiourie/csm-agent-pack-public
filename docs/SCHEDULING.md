# Scheduling the runs

Nothing in the pack runs on its own until you schedule it. The times in [HOW_IT_WORKS.md](HOW_IT_WORKS.md) ("weekdays 06:40", "Friday 16:10") are the
rhythm the pack is built for; until you set them up, each run starts only when you type its command. `/schedule` (or `/scan schedule`) sets them up.

## What gets scheduled

`python3 scripts/schedule.py show` prints this for your own time zone (`config/company.json` `csm.timezone`):

| When | Run | Command |
|---|---|---|
| Weekdays 05:20 | Health check | `/maintain` |
| Weekdays 06:40 | Daily scan | `/scan daily` |
| One hour before the weekly plan | The weekly market brief, built on this computer | `python3 apps/sentinel/run.py --check-only --live` (no Claude session) |
| Your brief delivery (`config/market.json` `brief.delivery`; the demo's is Monday 07:30) | Weekly plan | `/scan weekly` |
| Fridays 16:10 | Learning review | `/learn-from-reviews` |
| 1st of the month, 08:30 | Renewal review | `/scan renewals` |

When the brief's delivery names another time zone, the script converts it to yours for the coming week; a daylight-saving change can move it by an hour.
On the weekly day the weekly plan comes after that morning's daily scan and reuses its account reviews, so it costs the brief match, the plan and the page, not a second scan.

## Before anything is scheduled: a spending cap

An unattended run has nobody to stop it, so `schedule.py` refuses to print a recipe until you set a dollar cap:
`python3 scripts/run_profile.py cap --usd N` (`/profile`). Every scheduled line passes it to Claude Code as `--max-budget-usd`, the hard stop for a `claude -p` run.
Every line first runs `python3 scripts/schedule.py preflight <run>`, which stops the run when `state/KILL_SWITCH` exists or the cap is missing.

## Two ways to schedule

- **Claude Code scheduled tasks**: `python3 scripts/schedule.py task` prints one task per run: when, the prompt (which starts with the preflight), and the same run as a `claude -p` line.
- **This computer's scheduler (cron)**: `python3 scripts/schedule.py cron` prints the crontab lines; `python3 scripts/schedule.py write` saves both recipes to `state/schedule/`.
  `crontab state/schedule/crontab.txt` installs them and replaces your current crontab; to keep other lines, paste them with `crontab -e`. The lines set `CRON_TZ`, which
  cronie and systemd cron honour and macOS cron ignores (on a Mac the computer's own clock is used). Each run's output goes to `state/schedule/logs/<run>.log`.

The pack never installs a schedule for you and never edits `.claude/settings.json` or `config/permissions.json`.

## Permissions for an unattended run

A scheduled session cannot answer a permission prompt: a prompt, or a capability in `approve` mode, stalls it. The recipe passes the narrow tool list
`Bash(python3 scripts/*)` (and, for the `/maintain` run only, `Bash(python3 tests/*)` and `Bash(python3 evals/*)` for its health check), Read, Glob, Grep and Task, and Write and Edit only in the run-output folders a scan writes (`signals/`, `state/`,
`drafts/`, `decks/`, `actions/`). It grants no write to `.claude/`, `config/`, `scripts/` or any other folder, so a scheduled run cannot change the
pack's code, settings or guardrails even where the path-guard hook is not active; a scheduled `/maintain` therefore reports and never changes code. Those Bash rules are the unattended allow-list (the command-reference skill, "Unattended runs"; `scripts/unattended.py` names them once for the
recipe and the health check). A `claude -p` line grants them itself; a Claude Code scheduled task uses `.claude/settings.json`, so its
`permissions.allow` must carry them. `/schedule` says which ones it lacks. That file is guarded: only you add a line, after reading what it allows.
As shipped it allows all three (`Bash(python3 evals/*)` was added on 3 Dec 2026 with the CSM's approval), so a scheduled `/maintain` task
does not stop at its health check. `python3 scripts/clone_check.py` treats the three as the pack's own lines.

## The brief without git

The weekly brief is built by `apps/sentinel`. In a clone on GitHub its workflow builds it and `scripts/fetch_brief.py` reads it from the `sentinel-state` branch.
A plugin install or a copied folder has no git: the scheduled `brief` line builds the week on this computer into `apps/sentinel/state/store/`, and
`fetch_brief.py` reads it from there. Without git installed, `fetch_brief.py` treats the branch as absent and uses that local build.

## Is it running?

`/today` opens with "Last scan: <date> (N days ago)", counted by `scripts/schedule.py last` from the newest daily scan that finished every step.
If that date is older than you expect, the schedule did not run: read `state/schedule/logs/daily.log`.

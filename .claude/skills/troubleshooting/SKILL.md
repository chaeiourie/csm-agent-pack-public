---
name: troubleshooting
description: What to do when a run stops or a check holds something - a STOP line, FLOOD, a kill switch, a missing country, a missing cost record, "not assessed: <field>". Read when the CSM says something stopped, was held or is missing.
---
# Troubleshooting

For the CSM. Read the message the script printed first; every STOP line says what is missing and what to do. Never work around a stop by editing a protected file (hooks, settings, `config/permissions.json`, `config/do_not_contact.json`, `config/compliance.json`, `config/csm_identity.json`): those need the owner's decision, and an agent must ask first and say what the change could expose.

| What you see | What it means | What to do |
|---|---|---|
| `STOP: state/KILL_SWITCH exists` | Someone turned the kill switch on. Nothing was read or written. | A person deletes `state/KILL_SWITCH` when it is safe. No agent removes it. |
| `STOP: no account export found` / `required columns missing` / `has a header row but no rows` | Ingest has no account list, or a required column is gone. | Export the accounts again, or add the column's name as an alias in `config/data_contract.json`. Run `python3 scripts/selfcheck.py` for the next fix. |
| `FLOOD: <n> system-of-record writes intended, limit <m>` | The run wants more Gainsight or Salesforce writes than `writes_per_run` allows. Nothing was written; today's digest is still made. On a first run this is expected, every account gets a first entry. | Run `python3 scripts/scribe.py --plan` for the smallest limit a first run needs. Only the owner changes the limit. On a later run it means something upstream is wrong. |
| `STOP: nothing is recorded in state/run_costs.jsonl for <date>` | The scribe will not finish a day with no cost record. | Run `python3 scripts/run_cost.py record ...` for the day's agents, then the scribe again. |
| A message is held with "country is not in the record or in config/compliance.json" (P3), or "no country on the account record" | A message cannot be checked against a country's rules. | Add the country to the account in your CRM export, or add its rule to `config/compliance.json` and its working days and holidays to `config/send_policy.json`, spelled as on the record. Then run the same check again: the whole batch is checked from scratch. |
| A message is held at P8, or a draft was not filed (do-not-contact, country, a rejected message) | No recipient list is confirmed for that account, or the draft is addressed to someone not on it; or a filing gate stopped it. | Run `python3 scripts/held_help.py` (add the draft path for one): it gives the check's words, what to add and the command to re-run. For P8: `python3 scripts/confirm_recipients.py propose <account>`, then `confirm <account>` yourself in a terminal. |
| Held for "holiday calendar not verified" (V3) | The year's holidays are not loaded. | Add the year's dates to `config/send_policy.json` and the year to `calendar_verified_for_years`. |
| `STOP: state/health/<date>.json is missing` | A step ran before health status was computed. | Run `python3 scripts/health_status.py`, then the step again. |
| `STOP: ... already carries tier marks or decisions` | Running candidates again would erase decisions already made. | Do not rerun it. Review the existing file; a rerun is a person's decision. |
| `not assessed: <field>` | The data a check needs is not in your exports; nothing was guessed. | `python3 scripts/optional_fields.py` shows where each field could come from and which checks it switches on. |
| A file is missing, or a script is not found (a folder set up from the plugin) | The folder's copy of the pack lost a file, or the pack was updated and this folder was not. | Run `/csm-agent-pack:update` (outside Claude Code: `python3 scripts/plugin_install.py status --into .`). It adds missing files and never replaces one the CSM changed. A clone uses `git status` and `git pull` instead. |
| Columns renamed or new | A rule matched a new column name; it is not used until you confirm. | `python3 scripts/accept_data.py status`, then `confirm <id>` or `reject <id>`. |
| An email or draft is "held" | The verifier or gatekeeper flagged something, or the class is not graduated. Nothing is sent automatically by default. | Open the held item; each flag names its check (codes: `.claude/skills/glossary/SKILL.md`). Fix it, or record what you did with `/feedback`. |

If the message is not in this table: quote it to the CSM as printed, say which step printed it, and run `python3 scripts/selfcheck.py`. Do not guess a cause.

## Specific stops and their way out

- **"is missing, so nothing was run. Make it by running: ..."** (`common.py` require). A file a step needs has not been made yet. Ask Claude to run the command the message names, then run the step again. Nothing was changed.
- **"is not valid JSON (line N, column M)"** (`common.py` read_json_or_stop). The file is damaged, usually from an interrupted write. Ask Claude to move that file aside and run the step that wrote it again. The file itself is not changed by the check.
- **A history STOP that says the demo's history is held while this copy is set up for your company** (`history_store.py`, `ingest.py`). The demo's history store is in the way. Ask Claude to run `python3 scripts/history.py clear-demo`. It moves the demo's store aside, keeps it as a folder you can delete later, and starts a clean history. Nothing of yours is in it.
- **"is not in a dated folder"** (`render_deck.py`). The deck file must sit in `decks/<run date>/`. Move it there, or ask Claude to write the deck again with `/prep <account> deck`.
- **"Run this yourself in a terminal"** (refusals in `allowlist.py`, `confirm_csm_email.py`, `confirm_recipients.py`, `graduate.py`, `history.py`, `tune_status.py`). Only you can make this decision. To open a terminal: on a Mac, open the Terminal app; on Windows, open PowerShell. Go to the pack's folder and type the line the message gives. Claude cannot do it for you.
- **A weekly brief that is "NOT CONNECTED"** (`fetch_brief.py`). In a git copy, the weekly brief arrives from the sentinel-state branch. In a plugin install there is no git history: save the week's brief file as `data/inbox/brief/week.json`, or build it with the command the message gives.
- **"no account called ... Did you mean ...?"** (`why.py`). Use one of the suggested names, or the full name or id shown on /today. Matching ignores capitals and works on any part of a name.

## Every other STOP, grouped by script

Each of these scripts stops with a message that names the file or the setting at fault and the way out. Read the message, follow its way out, and run the step again. If the way out is unclear, ask Claude to explain it. Nothing is sent when a script stops.

- **Set-up and company profile** (`setup_interview.py`, `setup_company.py`, `setup_stack.py`, `brand_setup.py`, `run_profile.py`, `scan_plan.py`, `status_feedback.py`, `suggest.py`): an answer, profile name or spending setting is missing or wrong. Choose one of the listed options, or answer the question again.
- **Ingest and data missing** (`start.py`, `ingest.py`, `profile_data.py`, `api_pull.py`, `change_watch.py`, `edit_capture.py`, `join_report.py`, `cluster_tickets.py`, `fetch_public_web.py`): an export is missing, unreadable, or from the wrong place. Put the file in the inbox folder named in the message, or run ingest again.
- **Scores and board not built yet** (`compute_risk.py`, `compute_trends.py`, `trend_triggers.py`, `win_triggers.py`, `rank_actions.py`, `risk_register.py`, `quiet_risk.py`, `build_board.py`, `account_review.py`, `briefing.py`, `backtest_watch.py`): the step needs an earlier step to run first. Run the step the message names, in the order /scan gives.
- **Weekly plan and pages** (`weekly.py`, `weekly_page.py`, `llm_read.py`, `presettle.py`, `render_playbook.py`, `deck_checks.py`): an earlier output is missing or failed its check. Run the earlier step again, or ask Claude which one.
- **Guard and run checks** (`guard_proof.py`, `run_tracker.py`): a run cannot be marked done until its outputs exist, and a guard has not run this session. For the tracker, run the step it names again. For the guard, the guard that proves the safety hooks ran has not run in this session. Open the folder in Claude Code and accept the trust prompt, then run again.
- **Portfolio answers, your week and your notes** (`portfolio.py`, `week.py`, `csm_notes.py`): the run date or an account is not known yet, or the account name matches none or several. Run /scan first, or use the full name the message suggests. A note held as a possible injected instruction is kept but never used; say it again in plain words.
- **Demo data rebuild** (`generate_dummy_data.py`): data/inbox holds files this script did not write (your own exports, or files added by hand), so regenerating the demo would delete them. Nothing was changed. Move your own exports to a folder of their own and give that folder to /start, or delete data/inbox yourself if it holds only test files.
- **Renewal review** (`renewal_review.py`): today's risk file is missing, so the daily scan has not run today. Run /scan, then the review again.
- **Updating and personal settings** (`update_pack.py`, `personal_set.py`): the copy is not set up, a file you changed is in the way, or a setting name is unknown. Do what the message names; nothing was changed.
- **Scheduled runs** (`schedule.py`): no dollar spending cap is set, the kill switch is on, or the run name is not one of the listed runs. Set a cap with `python3 scripts/run_profile.py cap --usd <amount>`, or use a run name from `python3 scripts/schedule.py show`; nothing was installed.
- **Held-message decisions** (`record_decision.py`): the ticket is missing, too short, or matches no held message or more than one, or `--addressed` has no value. Use the 16-character ticket from the digest; nothing was recorded.
- **Draft names and second reviews** (`draft_name.py`, `second_review.py`): the action is not in today's ranked queue, or the first review it compares against has not been written yet. Run the ranking or the first review the message names, then run the step again.
- **Feedback text** (`feedback_text.py`): the text or file given is missing or not in the expected form. Give the text in quotes, or check the file path.

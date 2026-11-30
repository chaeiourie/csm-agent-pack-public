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

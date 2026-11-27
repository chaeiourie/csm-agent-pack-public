---
description: One-page prep sheet for one account - what changed, open signals, stakeholders, three questions, matching brief cards. On demand.
argument-hint: <account id or name>
---
Account: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so.
2. Find the account id: if a name was given, search data/accounts/*.json for it. If more than one matches, list them and stop.
3. `python3 scripts/fact_sheet.py --account <id>` and `python3 scripts/brief_match.py --account <id>`.
4. Read .claude/skills/meeting-prep/SKILL.md and write drafts/<today>/<id>.prep.md in that format, using only facts from the fact sheet (with their ids), the account record and the matched brief cards.
5. Print the prep sheet. It is internal: for the CSM only. Create no customer draft and contact nobody.
If the latest signals are not from today, say which date they are from.

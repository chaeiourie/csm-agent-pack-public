---
description: Hand an expansion to the AE - a record (what, why, evidence, the ask, due date) and a copy-for-AE export. Nothing is sent and nothing is written to Salesforce.
argument-hint: <account> <what and ask in words>
---
Input: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so. Find the account.
2. Ask the CSM for the one-sentence "what" and the one-sentence "ask" if they were not given. Then `python3 scripts/ae_handoff.py create "<account>" --what "..." --ask "..." [--due <date>] [--play <play>]`. If it refuses for price, discount or term wording, tell the CSM and reword.
3. `python3 scripts/ae_handoff.py export "<account>"` prints the text to copy. Give it to the CSM to paste into an email or a Salesforce note. If the CSM wants a Gmail draft, create a draft only (never send) to the AE from that text.
4. For licence overage (play licence-true-up) the export carries the script-made overage figure (scripts/roi.py), labelled derived. It is for the AE, never for the customer.

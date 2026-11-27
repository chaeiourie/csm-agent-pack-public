# score-usage-mismatch: Score rising while usage falls

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
T-04 context, used by an analyst who already has a signal

## Goal
Check the score inputs before trusting either the score or the usage.

## Check first
- The dated score and usage readings on the fact sheet (shadow context only).
- What feeds the score: which inputs are stale, manual or missing.
- Whether usage fell for a known reason such as a seasonal return of {{units}}.

## Steps for the CSM
1. List the score inputs and their dates.
2. Compare each with the usage readings; note which one is out of date.
3. Report the doubt and take the lower severity; do not change a status.

## Internal tasks
- Timeline entry.
- The CSM logs: the inputs checked, which looks stale, the date.

## Drafting guidance
There is no wording to copy here. Write the note fresh, in your own words, from the fact sheet, after weighing this guidance against your own read of the account. Where your read points somewhere else, follow it and say why in the plan.

A note to the CSM: the score rose while usage fell, with the dated readings. Say to check the inputs and their dates before trusting either, and record the doubt that the score may be stale or set by hand. Nothing here changes a status.
## Do not
- Do not change a status or write a signal from this trend alone.
- Never show the score to the customer.
- Do not pick one reading as right without checking the inputs.

## Exit condition
The inputs are checked and the mismatch is explained or recorded as unexplained.

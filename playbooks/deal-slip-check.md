# deal-slip-check: Renewal close date pushed twice

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
T-09 context, used by an analyst who already has a signal

## Goal
Check why a renewal close date moved twice and whether the account is at risk.

## Check first
- The close dates and when each changed, on the fact sheet (shadow context only).
- Any open risk signal or blocker: open P1, champion left, competitor mention.
- Channel model.

## Steps for the CSM
1. Ask the AE what moved the date, in one question.
2. Match the answer to the open signals; do not change a status from the trend alone.
3. If a blocker exists, open the play that fits it.

## Internal tasks
- Timeline entry.
- CTA 'Check renewal timing' only if the AE confirms a real blocker.
- The CSM logs: the dates, the AE's answer, the play opened.

## Drafting guidance
There is no wording to copy here. Write the note fresh, in your own words, from the fact sheet, after weighing this guidance against your own read of the account. Where your read points somewhere else, follow it and say why in the plan.

A note to the AE: the close date has moved more than once, with the dates from the fact sheet. Ask what moved it and say that you want to know whether anything on the customer side needs support. State no cause yourself.
## Do not
- Do not write a signal or change a status from this trend alone.
- Do not contact the customer about the slip.
- No price, term or discount.

## Exit condition
The reason is recorded, or the slip is recorded as unexplained after one follow-up.

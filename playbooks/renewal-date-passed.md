# renewal-date-passed: Renewal date has passed

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
R-09 renewal-date-passed

## Goal
Find out whether the renewal closed and get the CRM correct.

## Check first
- Is a renewal opportunity recorded, and with what status and close date?
- Has the licensed count or term changed in the latest export?
- Channel model and who to ask: the AE, and the partner where there is one.

## Steps for the CSM
1. Ask the AE today whether the renewal closed.
2. If it closed, ask for the CRM to be updated. If it did not, follow the renewal-t120 steps for an account inside 30 days.
3. Do not guess the outcome from usage.

## Internal tasks
- Timeline entry.
- CTA 'Confirm renewal status', due in 2 working days.
- Who is told: the AE; the partner first for partner-led, distributor or unknown channels (internal note, audience ae).
- The CSM logs: the answer, the date, the CTA.

## Drafting guidance
There is no wording to copy here. Write the note fresh, in your own words, from the fact sheet, after weighing this guidance against your own read of the account. Where your read points somewhere else, follow it and say why in the plan.

A note to the AE: the renewal date on file has passed and no outcome is recorded. Ask them to confirm whether it closed and to update the CRM if so.
## Do not
- Do not tell the customer anything about their renewal.
- Do not assume it closed or lapsed.
- No price, term or discount.

## Exit condition
The renewal status is confirmed and the CRM is correct.

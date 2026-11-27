# payroll-key-renewal: payroll-sync key expiring or expired

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Example play for the demo company's own expiring item. Set-up replaces it with one play per expiring item you name (from playbooks/_templates/dependency-renewal.md).*

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-15

## Goal
Get the key renewed so new starters from payroll are picked up automatically.

## Check first
- Expiry date.
- Linked low-{{live_noun}} signal (A-02)?
- Admin contact.

## Steps for the CSM
1. Send the reminder with the how-to link.
2. If A-02 is linked, say {{live_noun}} should recover after renewal; do not promise it.

## Internal tasks
- Timeline entry.
- CTA due before expiry.

## Drafting guidance
There is no wording to copy here. Write the message fresh, in your own words, from this account's facts, after weighing this guidance against your own read of the account (its internal signals, the weekly brief, the public profile). Where your read points somewhere else, follow it and say why in the plan.

Say that the key linking the customer's payroll system to {{core_product}} needs renewing, with the date from the fact sheet and the effect the playbook describes. Give the resource link and offer help. Write to the person who holds the key.
## Do not
- Do not send to an executive.

## Exit condition
The key's expiry date moves out.

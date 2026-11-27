# accounting-sync-renewal: accounting-sync connection expiring or expired

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Example play for the demo company's own expiring item. Set-up replaces it with one play per expiring item you name (from playbooks/_templates/dependency-renewal.md).*

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-14

## Goal
Get the accounting-sync connection reconnected before it lapses, so invoices keep reaching the accounting system.

## Check first
- Exact expiry date from the record.
- Who is the {{core_product}} admin with a login to the accounting system (not the Managing Director)?
- Has a reminder already gone in the last 14 days?

## Steps for the CSM
1. Send the reminder to the admin with the how-to link.
2. If inside 7 days and no reply, call.

## Internal tasks
- Timeline entry.
- CTA 'Accounting-sync connection expiry', due before the expiry date.

## Drafting guidance
There is no wording to copy here. Write the message fresh, in your own words, from this account's facts, after weighing this guidance against your own read of the account (its internal signals, the weekly brief, the public profile). Where your read points somewhere else, follow it and say why in the plan.

Say plainly which connection expires and on what date (fact sheet), and what stops working if it lapses, using only what the playbook and resource page state. Say who needs to act (an admin login is usually needed) and give the resource link. Ask them to say once it is done or if they want help. Write to the admin who holds the connection, not to an executive. Decide the tone from how close the date is.
## Do not
- Do not send to an executive.
- Do not send twice in 14 days.

## Exit condition
The expiry date on record moves out.

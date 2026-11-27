# maps-key-renewal: mapping-service API key expiring or expired

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Example play for the demo company's own expiring item. Set-up replaces it with one play per expiring item you name (from playbooks/_templates/dependency-renewal.md).*

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-16

## Goal
Get the mapping-service API key renewed.

## Check first
- Expiry date.
- Admin contact.

## Steps for the CSM
1. Send the reminder with the how-to link.

## Internal tasks
- Timeline entry.

## Drafting guidance
There is no wording to copy here. Write the message fresh, in your own words, from this account's facts, after weighing this guidance against your own read of the account (its internal signals, the weekly brief, the public profile). Where your read points somewhere else, follow it and say why in the plan.

Say which key expires and when (fact sheet), what in {{core_product}} stops working without it, as the playbook and resources state, and where the steps are. Write to the person who holds the key. Let the date and the stakes set the tone.
## Do not
- Do not send to an executive.

## Exit condition
The key's expiry date moves out.

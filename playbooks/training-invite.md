# training-invite: No trained administrator

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-17

## Goal
Point the admin to the free starting course.

## Check first
- Is there really no trained admin on record, or is the field empty?
- Course in config/resources.json.

## Steps for the CSM
1. Invite the admin to the self-paced course.

## Internal tasks
- Timeline entry.

## Drafting guidance
There is no wording to copy here. Write the message fresh, in your own words, from this account's facts, after weighing this guidance against your own read of the account (its internal signals, the weekly brief, the public profile). Where your read points somewhere else, follow it and say why in the plan.

Offer the self-paced introductory course for anyone newer to {{core_product}}, with its resource link, only if it fits the account's situation. Offer to suggest a path afterwards.
## Do not
- An invitation to a paid course or an event is promotional and is never sent automatically.

## Exit condition
A trained admin appears on the record, or the customer declines.

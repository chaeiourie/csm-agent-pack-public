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

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: A free starting course for your {{core_product}} admins

Hi {{first_name}},

If anyone on your team is newer to {{core_product}}, the self-paced introductory course is a good place to start and costs nothing: {{resource_link}}

Happy to suggest a path after that if useful.

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- An invitation to a paid course or an event is promotional and is never sent automatically.

## Exit condition
A trained admin appears on the record, or the customer declines.

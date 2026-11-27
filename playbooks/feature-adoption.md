# feature-adoption: Core feature unused

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-11

## Goal
Show one unused core feature that fits what they do.

## Check first
- Do they use another tool for that job?
- Which feature, and a resource for it.

## Steps for the CSM
1. Pick one feature, not a list.
2. Link one resource.

## Internal tasks
- Timeline entry.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: One {{core_product}} feature that may save your team time

Hi {{first_name}},

One thing I noticed for {{account_name}}: {{topic}} is not in use yet. Teams like yours usually find it saves routine work. A short guide: {{resource_link}}

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not list every unused feature.

## Exit condition
The feature shows usage, or a reason is recorded.

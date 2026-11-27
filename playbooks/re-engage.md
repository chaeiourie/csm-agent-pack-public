# re-engage: Account gone quiet

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
R-05, R-08

## Goal
Restart a useful conversation with something specific to them.

## Check first
- Seasonality or a planned pause?
- Any open ticket or adoption signal to lead with?

## Steps for the CSM
1. Lead with one concrete, helpful thing from their own data.
2. One ask only.

## Internal tasks
- Timeline entry.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: A quick check-in on your {{core_product}} use

Hi {{first_name}},

It has been a while since we spoke. One thing I noticed for {{account_name}}: {{topic}}.

Would a short call in the next two weeks be useful to go through it?

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- No 'just logging in' with nothing to say: if there is nothing specific, send nothing.

## Exit condition
A two-way contact is logged.

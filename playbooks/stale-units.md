# stale-units: Many {{live_word}} {{units}} inactive

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-05

## Goal
Find out whether inactive {{units}} are spares, seasonal, or no longer used.

## Check first
- A seasonality note on record (a quiet season, a planned pause)?
- A known stock of spare {{units}}?

## Steps for the CSM
1. Suggest the admin lists the {{units}} with no sign-in for 30 days and reviews them.
2. Offer the how-to resource.

## Internal tasks
- Timeline entry.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: {{Units}} that have not logged in recently

Hi {{first_name}},

A share of the {{units}} {{live_word}} for {{account_name}} have not logged in to {{core_product}} recently. Often these are spares or seasonal {{units}}, which is fine.

If it would help, here is a short guide to finding them: {{resource_link}}

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not raise it during a period the seasonality note predicts.

## Exit condition
Active share recovers, or the reason is recorded.

# activate-product: Product owned but unused

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-06

## Goal
Get the owned product deployed, or learn why it is waiting.

## Check first
- Purchased very recently?
- A deployment date on record?
- Who owns this product on their side?

## Steps for the CSM
1. Ask whether deployment is scheduled.
2. Offer onboarding help for that product.
3. Tell the AE: unused product is a renewal risk.

## Internal tasks
- Timeline entry.
- CTA 'Shelfware', due in 14 days.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: Getting started with {{product}}

Hi {{first_name}},

{{account_name}} has {{product}} but it does not look deployed yet. If it is scheduled, tell me when and I will line up help.

If it has been waiting for time or guidance, I can arrange a short session to plan the rollout. Would that be useful?

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not pitch anything else until this is in use (expansion gate).

## Exit condition
Usage appears in telemetry, or a date is recorded.

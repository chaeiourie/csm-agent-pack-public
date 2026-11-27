# usage-drop-check: {{#volume}}{{Volume_unit}}{{/volume}}{{^volume}}{{Live_noun}}{{/volume}} fell sharply

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-04

## Goal
{{#volume}}
Learn whether the drop in {{volume_unit}} was on purpose.
{{/volume}}
{{^volume}}
Learn whether the drop in {{units}} {{live_word}} was on purpose.
{{/volume}}

## Check first
- Seasonality note?
{{#volume}}
- A planned pause, a migration, a change of how they send or count {{volume_unit}}, or a project that ended, on record?
- A volume the customer moved to another system or provider (check the risk signals for the account before you ask)?
{{/volume}}
{{^volume}}
- A migration, office closure or {{unit}} return on record?
{{/volume}}
- An expiring item that lapsed (an A-14 to A-16 signal, if the company tracks any)?

## Steps for the CSM
1. Compare the two snapshot dates in the signal.
2. Ask the admin what changed in that window.
3. If unexplained, open a support case with them.

## Internal tasks
- Timeline entry.
- CTA '{{#volume}}{{Volume_unit}}{{/volume}}{{^volume}}{{Live_noun}}{{/volume}} drop', due in 5 days.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
{{#volume}}
Subject: A change in your {{volume_unit}}

Hi {{first_name}},

The number of {{volume_unit}} through {{core_product}} for {{account_name}} has fallen over the last month. If that was planned (a quiet period, a project that ended), no action is needed.

If it was not expected, I would like to help find the cause quickly. Could we look at it together this week?
{{/volume}}
{{^volume}}
Subject: A change in the number of {{units}} {{live_word}}

Hi {{first_name}},

The number of {{units}} {{live_word}} in {{core_product}} for {{account_name}} has fallen over the last month. If that was planned ({{units}} retired or returned), no action is needed.

If it was not expected, I would like to help find the cause quickly. Could we look at it together this week?
{{/volume}}

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not state a cause.

## Exit condition
{{#volume}}
The drop is explained on record, or {{volume_unit}} recover.
{{/volume}}
{{^volume}}
The drop is explained on record, or {{live_noun}} recovers.
{{/volume}}

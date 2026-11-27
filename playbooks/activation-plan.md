# activation-plan: {{Live_noun}} below 80% at day 90

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-03

## Goal
Agree a dated plan to reach full {{live_noun}}.

## Check first
- Is a phased rollout or hiring plan on record?
- Were {{units}} bought ahead of need?

## Steps for the CSM
1. Ask for the remaining phases and dates.
2. Record the plan in csm_notes so later runs stop alerting.

## Internal tasks
- Timeline entry.
- CTA only if no plan exists after two weeks.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: Your remaining {{core_product}} rollout

Hi {{first_name}},

{{activated}} of {{licensed}} licensed {{units}} are {{live_word}}. Could you share the plan for the rest, even roughly? I will line up help for each phase.

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not treat a phased plan as a problem.

## Exit condition
A dated plan is on record, or {{live_noun}} passes the threshold.

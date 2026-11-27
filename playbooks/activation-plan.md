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

## Drafting guidance
There is no wording to copy here. Write the message fresh, in your own words, from this account's facts, after weighing this guidance against your own read of the account (its internal signals, the weekly brief, the public profile). Where your read points somewhere else, follow it and say why in the plan.

State how many licensed {{units}} are {{live_word}}, from the fact sheet with its date, and ask for the plan for the rest, even roughly. Offer help for each phase. Keep it short; do not read meaning into the figure.
## Do not
- Do not treat a phased plan as a problem.

## Exit condition
A dated plan is on record, or {{live_noun}} passes the threshold.

# onboarding-stall: Onboarding stall

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-01 (day 30, {{#volume}}no {{volume_unit}} yet{{/volume}}{{^volume}}no {{unit}} {{live_word}}{{/volume}}) or A-13 (still onboarding after day 100)

## Goal
{{#volume}}
Get the first {{volume_unit}} flowing, or learn the real start date.
{{/volume}}
{{^volume}}
Get the first {{units}} {{live_word}}, or learn the real start date.
{{/volume}}

## Check first
{{#volume}}
- Is there a planned start date, or a date the first {{volume_unit}} are due, on record?
{{/volume}}
{{^volume}}
- Is there a planned start date, or a go-live date for the first {{units}}, on record?
{{/volume}}
- Has the kickoff call happened? Who owns the rollout on their side?
- Is something on their side still open that must happen first (access, an approval, an integration, a security review)? If the company tracks expiring items, are they in date (A-14 to A-16 signals)?

## Steps for the CSM
1. Read csm_notes and the timeline for a stated start date.
{{#volume}}
2. Offer a 30-minute working session to get the first {{volume_unit}} through {{core_product}} together.
{{/volume}}
{{^volume}}
2. Offer a 30-minute working session to get the first {{unit}} {{live_word}} together.
{{/volume}}
3. If there is no reply in 7 days, call the champion; then involve the AE.

## Internal tasks
- Timeline entry: outreach sent.
- CTA 'Onboarding stalled', due in 7 days.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
{{#volume}}
Subject: Getting your first {{volume_unit}} through {{core_product}}
{{/volume}}
{{^volume}}
Subject: Getting your first {{units}} into {{core_product}}
{{/volume}}

Hi {{first_name}},

{{#volume}}I noticed no {{volume_unit}} have come through {{core_product}} yet for {{account_name}}.{{/volume}}{{^volume}}I noticed no {{units}} are {{live_word}} in {{core_product}} yet for {{account_name}}.{{/volume}} If the rollout is planned for a later date, just tell me when and I will plan around it.

If you would like to start now, I can set up a short working session to get the first {{#volume}}{{volume_unit}} flowing with{{/volume}}{{^volume}}{{unit}} {{live_word}} with{{/volume}} your team. Would a time next week suit?

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not assume a fault: a later planned start is a valid reason.
- Do not copy the customer's manager.

## Exit condition
{{#volume}}{{Volume_unit}} are coming through, or a start date is recorded in csm_notes.{{/volume}}{{^volume}}A {{unit}} is {{live_word}}, or a start date is recorded in csm_notes.{{/volume}}

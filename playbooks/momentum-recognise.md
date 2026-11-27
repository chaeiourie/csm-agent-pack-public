# momentum-recognise: {{#volume}}{{Volume_unit}} climbing{{/volume}}{{^volume}}{{Live_noun}} climbing{{/volume}}

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
W-01

## Goal
Share the two dated readings of the climb and offer a short call to hear how it has gone. No thanks for the change and no cause.

## Check first
- A win is held when the account has an open P1 ticket, a confirmed risk of medium or higher today, or an orange or red risk band; this {{#volume}}usage{{/volume}}{{^volume}}{{unit}}{{/volume}} win is also held by an open adoption action of medium or higher on the account {{^volume}}(for example "Agree a plan to lift {{live_noun}}", A-03){{/volume}}, and by an open P1 or P2 ticket raised by the person the win would go to (good news to someone waiting on a fix reads badly). The queue gives the reason, naming each item, and release_when; mention the good news in that conversation, not before.
- Who to write to is raise_with in actions/queue.json (Admin, else Champion, else the first active contact). When raise_with is null, write an internal note to the CSM (audience self), not a customer email.
{{#volume}}
- Both dated readings of {{volume_unit}} on the fact sheet; the volume itself must have risen.
{{/volume}}
{{^volume}}
- Both dated {{live_noun}} readings and the {{live_word}} counts on the fact sheet; the {{live_word}} count must have risen, not only the percentage.
{{/volume}}
- Who to write to: the hands-on admin, not the most senior contact.
- Cooldown: no win message to this account in the last 30 days.

## Steps for the CSM
1. Write the two readings with their dates, as the fact sheet gives them. {{topic}} is filled from the win facts: the two dated readings, copied as written, with their dates.
2. Say it is good to see. Do not thank anyone for the change and do not say who or what caused it. A thank-you for something the customer did that is on record (a reply, a meeting) is fine.
3. Offer a short call to hear how it has gone, so it can be kept.
4. One ask only: a yes, or a time.

## Internal tasks
- Timeline entry.
- No CTA unless the admin says something needs follow-up.
- The CSM logs: the readings used, the date.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
{{#volume}}
Subject: {{Volume_unit}} are up at {{account_name}}
{{/volume}}
{{^volume}}
Subject: {{Live_noun}} is up at {{account_name}}
{{/volume}}

Hi {{first_name}},

{{topic}} {{#volume}}That is a real climb in {{volume_unit}} through {{core_product}}, and it is good to see.{{/volume}}{{^volume}}That is a real climb in {{units}} active in {{core_product}}, and it is good to see.{{/volume}}

If you are willing, I would like a short call to hear how it has gone, so it can be kept as the rollout grows. Would a time in the next two weeks suit?

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not say what caused the climb, and do not credit any {{core_product}} feature or event.
- Do not send while the win is held (open P1 ticket, confirmed risk of medium or higher, orange or red band, an open adoption action of medium or higher, or an open P1 or P2 ticket raised by the recipient): wait for release_when.
- Do not thank anyone for the change.
- Do not mention any score, price or term.

## Exit condition
The admin has acknowledged, or how it has gone is recorded on the timeline.

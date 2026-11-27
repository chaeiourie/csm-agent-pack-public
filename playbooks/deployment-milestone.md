# deployment-milestone: {{#volume}}{{Volume_unit}} near what was committed{{/volume}}{{^volume}}{{Units}} fully {{live_word}}{{/volume}}

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
W-02

## Goal
{{#volume}}
Mark that {{volume_unit}} have reached the milestone against what the customer committed to, and suggest the one next step that fits.
{{/volume}}
{{^volume}}
Mark that {{live_noun}} has reached the milestone and suggest the one next step that fits.
{{/volume}}

## Check first
- A win is held when the account has an open P1 ticket, a confirmed risk of medium or higher today, or an orange or red risk band; this {{#volume}}usage{{/volume}}{{^volume}}{{unit}}{{/volume}} win is also held by an open adoption action of medium or higher on the account {{^volume}}(for example "Agree a plan to lift {{live_noun}}", A-03){{/volume}}, and by an open P1 or P2 ticket raised by the person the win would go to (held until that ticket is resolved: good news to someone waiting on a fix reads badly). The queue gives the reason, naming each item, and release_when; mention the good news in that conversation, not before.
- Who to write to is raise_with in actions/queue.json (Admin, else Champion, else the first active contact). When raise_with is null, write an internal note to the CSM (audience self), not a customer email.
- The two dated readings: below the full threshold first, at or above it last.
- What they already use: the core features the fact sheet lists as in use. Suggest one they do not use yet.
{{#volume}}
- Is the volume close to the committed volume? If so, tell the AE in a separate note (see licence-true-up, the {{true_up_word}} play).
{{/volume}}
{{^volume}}
- Is the {{live_word}} count close to the licensed count? If so, see headroom-plan.
{{/volume}}
- When the summary says headroom is small, keep capacity out of the customer message: it is a separate conversation with the AE.

## Steps for the CSM
1. State the milestone with its two dated readings.
2. Suggest one next step that fits their setup, for example a core feature they do not use yet, with one resource link from config/resources.json (one exists for every core feature: topics include the feature name and deployment-milestone). {{topic}} is filled from the win facts: the two dated readings, copied as written, with their dates.
3. One ask: a short call, or a yes to the resource.
4. When the win carries `follow_up` (a W-06 rode along in `also`), also write the short internal note to the AE about capacity (play headroom-plan, audience ae); keep capacity out of the customer message.
{{#volume}}
5. State the reading as the fact sheet gives it, with its dates. Say nothing about price, a larger commitment or what they should buy.
{{/volume}}
{{^volume}}
5. State the reading, never "fully {{live_word}}": the milestone is a percentage short of every {{unit}} (say how many are not yet {{live_word}} only when the fact sheet has the count).
{{/volume}}

## Internal tasks
- Timeline entry.
- CTA 'Next step after the milestone' only if the admin agrees to one.
- The CSM logs: the readings used, the next step suggested, the date.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
{{#volume}}
Subject: Your {{volume_unit}} have reached {{pct}} of what you committed to
{{/volume}}
{{^volume}}
Subject: {{Live_noun}} in {{core_product}} has reached {{pct}}
{{/volume}}

Hi {{first_name}},

{{topic}} It is good to see.

A step that often fits next is {{product}}. A short guide: {{resource_link}}

Would a short call help to look at it together?

{{csm_name}}
Customer Success, {{company}}
```

## Do not
{{#volume}}
- Do not call the commitment "used up" or "full"; state the reading. Do not claim what drove the volume, and do not thank anyone for the change.
{{/volume}}
{{^volume}}
- Do not call the rollout "fully {{live_word}}" or "full"; state the reading. Do not claim what got {{live_noun}} there, and do not thank anyone for the change.
{{/volume}}
- Do not suggest more than one next step.
- Do not mention price, {{licence_word}} terms or a renewal.

## Exit condition
The next step is agreed or declined, and the outcome is on the timeline.

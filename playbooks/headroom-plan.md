# headroom-plan: {{Live_noun}} approaching the licensed count

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
W-06

## Goal
Tell the AE, with dates, that {{live_noun}} is nearing the licensed count so capacity is planned before it goes over its {{licence_word}}.

## Check first
- The two dated {{live_noun}} readings, the {{live_word}} count and the licensed count on the fact sheet.
- Channel model: direct, partner-led, distributor or unknown.
- Renewal date, and any hiring wave or planned onboarding that explains the climb.

## Steps for the CSM
1. Tell the AE the numbers and dates in an internal note. {{topic}} is filled from the win facts: the two dated readings, copied as written, with their dates.
2. Internal capacity planning with the AE is allowed even when the growth conversation is closed: it is a planning note, not a pitch. Any customer contact about the {{licence_word}} waits until the growth gate opens and the AE agrees.
3. For partner-led, distributor or unknown channels, align with the partner named in the fact sheet first, before any customer contact. If no partner is named and the channel is unknown, ask the AE who sells and supports this account before anything else.
4. When the gate is open and the AE agrees, ask the customer only about their plans for new {{units}}.
5. State no price, quantity or discount.

## Internal tasks
- Timeline entry.
- CTA for the AE: 'Plan capacity', due in 7 days.
- Who is told: the AE; the partner first where the channel is partner-led, distributor or unknown (internal note, audience ae).
- The CSM logs: who was told and when, the CTA.

## Draft template
An internal note, never sent to the customer. Use only facts from the fact sheet; leave out any line you cannot evidence.

```text
Subject: Capacity planning: {{account_name}}

For the AE: {{activated}} {{units}} are {{live_word}} against {{licensed}} licensed. {{topic}}

The readings are dated on the fact sheet. This is a heads-up so capacity is planned before the account goes over its {{licence_word}}. It is a planning note only: nothing about cost or quantity is proposed.

Channel: check the fact sheet; if partner-led, distributor or unknown, the partner named in the fact sheet hears first.

{{csm_name}}
```

## Do not
- Never state a price, quantity or discount.
- Never contact the customer about the {{licence_word}} before the AE and partner are aligned, or while the growth conversation is closed.
- Do not treat a rise in the percentage alone as a reason to act.

## Exit condition
The AE has taken it, or {{live_noun}} has stopped approaching the licensed count.

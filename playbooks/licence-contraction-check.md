# licence-contraction-check: Licensed count fell

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
T-07 risk

## Goal
Establish whether the licensed count fell for a known reason and tell the AE.

## Check first
- The two dated licensed counts on the fact sheet, and whether the {{live_word}} count also fell.
- A planned retirement, merger or restated export that explains it.
- Renewal date and channel model.

## Steps for the CSM
1. Tell the AE the two dated counts and ask for the reason.
2. For partner-led, distributor or unknown channels, align with the partner named in the fact sheet first.
3. If {{units}} are still {{live_word}} above the new licensed count, follow licence-true-up.

## Internal tasks
- Timeline entry.
- CTA 'Licence contraction' for the AE, due in 7 days.
- Who is told: the AE; the partner first where the channel needs it (internal note, audience ae).
- The CSM logs: the counts, the reason when known, the CTA.

## Draft template
An internal note, never sent to the customer. Use only facts from the fact sheet; leave out any line you cannot evidence.

```text
Subject: Licensed count fell: {{account_name}}

For the AE: the licensed count for {{account_name}} fell from {{licensed}} to the later reading on the fact sheet, dated {{date}}. {{topic}}

Do you know the reason? I am not assuming one.

{{csm_name}}
```

## Do not
- Do not assume the reason or tell the customer.
- No price, quantity or discount.
- Do not treat a restated export as a contraction.

## Exit condition
The reason is recorded and the AE has the numbers.

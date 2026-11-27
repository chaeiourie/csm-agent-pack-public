# licence-true-up: {{#volume}}{{Volume_unit}}{{/volume}}{{^volume}}{{Live_word}}{{/volume}} over {{licence_word}}

| | |
|---|---|
| Message type | commercial |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
E-01

## Goal
Make the AE aware; help the customer plan capacity.

## Check first
{{#volume}}
- A launch, a seasonal peak or a one-off batch behind the rise in {{volume_unit}}?
{{/volume}}
{{^volume}}
- A hiring wave, or {{units}} awaiting removal?
{{/volume}}
- Channel model and partner.
- Renewal date.

## Steps for the CSM
1. Tell the AE with the numbers.
2. For partner-led, distributor or unknown channels: align with the partner named in the fact sheet first.
3. If the customer raises it, explain the options without pricing.

## Internal tasks
- Timeline entry.
- CTA for the AE.

## Drafting guidance
None, on purpose. A conversation about going over {{licence_word}} touches cost, so it is the AE's. The CSM tells the AE in an internal note; anything the customer receives is written by the CSM and the AE together, never from a template.
## Do not
- Never sent automatically, for any account.
- No price.

## Exit condition
{{#volume}}The AE has taken it, or {{volume_unit}} are back within what the customer committed to.{{/volume}}{{^volume}}The AE has taken it, or the count is back within {{licence_word}}.{{/volume}}

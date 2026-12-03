# adoption-ae-note: Tell the AE about an adoption drop before the customer hears from us

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
An adoption drop or shortfall (A-03, A-04, A-05) on an account whose renewal is inside 90 days. The adoption play that would normally email the customer is replaced by this note to the AE.

## Goal
Make sure the AE and the CSM agree what the drop is and who raises it, before the customer receives a cold message about {{unit}} numbers that hands them a case to buy less at renewal.

## Check first
- The adoption signal, its dates and figures in the fact sheet, and whether anything on record explains it (a call, a ticket, a champion who left).
- Renewal date, whether a renewal opportunity exists and whether the renewal renews on its own, from the account record.
- Any open budget or exit signal (R-03, R-10) on the account: if one is open, the exit-risk-response or budget-defence play leads.
- Channel model: direct, partner-led, distributor or unknown; for the last three, align with the partner named in the fact sheet first.

## Steps for the CSM
1. Tell the AE the drop and its dates in an internal note: the figures come from the fact sheet, copied as written.
2. Agree who speaks to the customer, in which conversation, and whether the drop is raised at all before the renewal talk.
3. If the AE and CSM decide to contact the customer, the CSM writes that message after the agreement; none is drafted from this play.

## Internal tasks
- Timeline entry (internal).
- CTA for the AE: agree the route for the adoption drop, due in 3 days.
- The CSM logs: who was told, the date, the agreed route.

## Drafting guidance
There is no wording to copy here. Write the note fresh, in your own words, from the fact sheet, after weighing this guidance against your own read of the account. Where your read points somewhere else, follow it and say why in the plan.

A note to the AE: the account's use fell, the renewal is close, and a cold email about it could prompt a smaller renewal. State the dated figures, say what is and is not known about the reason, and ask how the AE wants to handle it. Propose nothing about cost or terms.
## Do not
- Never state or promise a price, discount, contract term or renewal outcome.
- Never send this to the customer or to the customer's contacts.
- Do not present the drop as a cause of anything: say what the numbers show and what is not known.

## Exit condition
The AE has taken it and the route is agreed, or the drop has recovered.

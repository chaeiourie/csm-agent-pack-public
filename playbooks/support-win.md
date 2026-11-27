# support-win: Fewer support tickets

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
W-03

## Goal
Note that tickets have fallen, and ask what changed so it can be kept.

## Check first
- A win is held when the account has an open P1 ticket, a confirmed risk of medium or higher today, or an orange or red risk band ("resolve the risk first; keep this for the conversation"), or when the person it would go to has an open P1 or P2 ticket they raised (held until it is resolved: good news to someone waiting on a fix reads badly).
- The W-03 ticket counts per period and their dates on the fact sheet (customer-safe); check that the last period is not simply a holiday or an export gap.

## Steps for the CSM
1. State the fall with the dated counts. The customer's own ticket counts are theirs to see: quote the W-03 win facts ("Support tickets opened: <n> in the <k>-day period to <date>"), one per period, copied as written. General ticket trend facts (kind trend, tickets_opened) stay internal: do not quote them.
2. {{topic}} is filled from those win facts: the per-period counts with their end dates, copied as written.
3. Ask one question: what changed on their side, such as a new process or a clean-up of settings.
4. Do not offer a reason yourself, and never claim {{core_product}} caused the fall.

## Internal tasks
- Timeline entry.
- The CSM logs: the counts used, their answer when it arrives, the date.

## Drafting guidance
There is no wording to copy here. Write the message fresh, in your own words, from this account's facts, after weighing this guidance against your own read of the account (its internal signals, the weekly brief, the public profile). Where your read points somewhere else, follow it and say why in the plan.

State the ticket counts as the fact sheet gives them, with end dates, and do not read meaning into them. Ask one open question about whether anything changed on their side that they would like to keep doing.
## Do not
- Do not claim {{core_product}}, a release or a fix caused the fall.
- Do not send while the win is held (open P1 ticket, confirmed risk of medium or higher, orange or red band, or an open P1 or P2 ticket raised by the recipient).
- Do not read meaning into the counts and do not thank anyone for the change.
- Do not use it as a lead-in to a sales message.

## Exit condition
The customer has answered, or the question is recorded as unanswered after one follow-up.

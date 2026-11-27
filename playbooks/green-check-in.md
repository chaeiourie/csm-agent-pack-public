# green-check-in: A value check-in on a green account

| | |
|---|---|
| Message type | service |
| Automatic sending | never sent automatically: a watch check-in is held as a draft for the CSM |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
Green, on watch (Q-01 to Q-12, reviewed by the risk-sentinel). Use it as the lead play (neither Q-02 nor Q-09 is present), or as an `also_plays` entry when the lead play is multi-thread and the watch entry has a `check_in_to` person: then the AE note and this check-in go together.

## Goal
Ask the champion (else the admin) what is planned for next year, with an offer of a short call. A value check-in, one ask, nothing more.

## Check first
- The account is green or green + expansion and the watch is confirmed. The recipient is `check_in_to` in the watch entry of actions/queue.json (Champion, else Admin, else the first active contact), never `raise_with` when that is the AE (multi-thread). When `check_in_to` is null, write an internal note to the CSM (audience self), not a customer email.
- The success plan and the last contact on the fact sheet: ask about something on record, not in general.
- Any open P1 or P2 ticket the recipient raised: wait until it is resolved.
- Cooldown: the watch entry's `cooldown_until` date; no watch message to this account before it.

## Steps for the CSM
1. Write a short, warm note to the recipient. {{topic}} is one thing from the fact sheet that is on record (a product they use, a goal in the success plan), copied as written.
2. Ask what is planned for {{core_product}} next year, and offer a short call. One ask only: a reply.
3. Log who replied and who was named.

## Internal tasks
- Timeline entry.
- If the recipient names a new contact, add the contact to the record (the reply may name one; the note does not ask).
- The CSM logs: who was asked, the date, what came back.

## Drafting guidance
There is no wording to copy here. Write the message fresh, in your own words, from this account's facts, after weighing this guidance against your own read of the account (its internal signals, the weekly brief, the public profile). Where your read points somewhere else, follow it and say why in the plan.

Open a conversation about the year ahead with a customer whose account looks healthy. Pick one specific, evidenced thing from the watch facts to raise. The customer never hears about risk, churn, silence, a score or the watch. One open question, and an offer of a short call. Address it to the check-in contact in the watch facts.
## Do not
- Do not mention risk, churn, silence, quiet, a score or that the account is on a watch list. The customer hears a value check-in, nothing else.
- Do not state a figure that is not on the fact sheet, and no price, discount or term.
- Do not copy the indicators into the message: the reasons are for the CSM.
- Do not send to anyone but the `check_in_to` contact.

## Exit condition
The recipient has replied, or a second active contact is on record, or the CSM has recorded why no contact is needed.

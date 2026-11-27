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

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: Planning next year with {{account_name}}

Hi {{first_name}},

I was thinking about {{topic}} and wanted to ask how the plans for next year are shaping up on your side.

I would be glad to talk it through on a short call if that is useful.

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not mention risk, churn, silence, quiet, a score or that the account is on a watch list. The customer hears a value check-in, nothing else.
- Do not state a figure that is not on the fact sheet, and no price, discount or term.
- Do not copy the indicators into the message: the reasons are for the CSM.
- Do not send to anyone but the `check_in_to` contact.

## Exit condition
The recipient has replied, or a second active contact is on record, or the CSM has recorded why no contact is needed.

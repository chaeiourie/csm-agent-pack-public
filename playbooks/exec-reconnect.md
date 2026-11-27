# exec-reconnect: Plan a sponsor meeting

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
Green, on watch (reviewed) with Q-02 as a reason: no Economic Buyer or Executive Sponsor in touch inside the sponsor window.

## Goal
Give the CSM a short plan for a meeting with the sponsor: who, what to bring, what to ask. Used with multi-thread, which tells the AE.

## Check first
- The sponsor or buyer on record, their last activity, and any role change in csm_notes (a named successor is the person to meet).
- The success plan outcomes and dated results on the fact sheet: bring what is on record, nothing else.
- Whether the AE is already in contact with the same person.

## Steps for the CSM
1. Write down who to meet and why now, using the dated reasons. {{topic}} is the dated reasons, copied from the watch entry.
2. Choose the ask: a short business review, or a question about next year's priorities.
3. Agree the route with the AE and the champion before any contact.
4. Draft the invitation as a draft only; the CSM sends it from their own mailbox.

## Internal tasks
- Timeline entry.
- Calendar: a hold for the CSM only; an event with any other attendee is never created by the system.
- The CSM logs: the meeting asked for, the date, the outcome.

## Draft template
An internal note to the CSM, never sent to the customer. Use only facts from the fact sheet; leave out any line you cannot evidence.

```text
Subject: Sponsor meeting plan: {{account_name}}

Plan for the CSM: {{topic}}

Who to meet, what to bring from the success plan, and the one question to ask are for you to fill in from the fact sheet. Agree the route with the AE first.

{{csm_name}}
```

## Do not
- Never promise a price, discount, contract term or roadmap date.
- Never create a calendar event with an attendee other than the CSM.
- Do not contact the sponsor before the AE and the champion are aligned.
- Do not mention a watch list or a score to anyone outside the team.

## Exit condition
A sponsor meeting has been held or declined, or the reasons have cleared.

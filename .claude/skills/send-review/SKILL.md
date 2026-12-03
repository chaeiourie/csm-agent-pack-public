---
name: send-review
user-invocable: false
description: The send-gatekeeper's R, C, P, V, B and L checks, which are done by script and which by judgement, with one passing and one failing example of each judgement check. Used by send-gatekeeper.
---
# Send review

Naming: the ids below (R1, P1, ...) are the ids in the files. Whatever the CSM reads is written `S-P1 (recipient allowed)` (see the glossary skill; `plain.send_label()` and `plain.send_reason()`), so a send check is never mistaken for a risk trigger (R-09) or a ticket priority (P1).

A scale message may go out unseen only if it is clean on every check below, its class has been graduated by the CSM, legal has signed `config/compliance.json`, and it is a service message. Everything else is held for the CSM. The bias is to hold.

## Done by `python3 scripts/send_checks.py --batch <folder>` (final; you cannot clear a flag)

| Check | Flags when |
|---|---|
| R1 | A merge field, `[CONFIRM]`, template comment or markdown symbol would show as raw text |
| R2 | The greeting does not use the recipient's first name as on the record |
| R3 | The subject is empty, over 60 characters or carries a `[DRAFT` or `[AI` tag |
| R4 | A link is not in `config/resources.json` or on the customer's site, or not written in full |
| R5 | Over the class length; no signature naming the CSM |
| R6 | A table, or a paragraph too long to read on a phone |
| R7 | A deck or attachment is present (decks are never sent automatically) |
| C1 | No verifier pass, or the request differs from what was verified |
| C4 | Banned or pressure wording (reject); a competitor named (flag) |
| P1 | Recipient is not an active contact, is on do-not-contact, or the account is white glove (reject) |
| P2 | The play's message type is not `service`, or the play is never automatic (commercial, defensive) |
| P3 | The recipient's country is missing from the record or from the compliance file |
| P4 | Another individual's name, an email address, or another customer's data in the body (reject) |
| P8 | The recipient is not on this account's confirmed list (`confirm_recipients.py`); not applicable when the exports carry no contact email. Mechanical: a flag, so the message is held |
| P6, P7 | Sender not identified; a required AI disclosure line missing |
| V2 | An open P1, a risk band of orange or red or changed today, a renewal inside 60 days |
| V3 | A public holiday or quiet period there today; a date in the message already past; a seasonal note on the account |
| V5 | The same contact was written to in the last 14 days |
| V7 | The channel is partner-led, distributor or unknown and the message touches licences, renewal or money |
| B1 | Two requests in the batch go to the same person |
| B2 | More than a third of the batch shares one fault: hold the whole batch; the fault is upstream |

## Yours to judge (ok or flag, one line each)

| Check | Passes | Flags |
|---|---|---|
| C2 Tone | "Could you let me know once it is renewed, or if you would like a hand?" | "This is extremely urgent and must be actioned immediately!" |
| C3 One person to one person | Names something specific to them, such as an expiry date on their record | "As a valued customer, we wanted to reach out with some exciting resources." |
| C5 One easy ask | One question with a yes or no answer | Three requests: book a call, fill a survey and forward to your manager |
| P5 Nothing from a call | "Your team has asked about audit evidence several times" (tickets) | "You mentioned on our call that your regulator visits in February" |
| V1 Relevant | A token expiry on a product they own | A tip about an add-on to an account that does not own it |
| V4 Role fits | Renewal of an expiring connection to the Service Manager | Renewal of an expiring connection to the Managing Director |
| V6 Business claims | "Your site mentions regional expansion" and the saved profile says so | "Congratulations on your IPO" with nothing in the profile |
| L1 Lessons | Every matching lesson in `config/send_review_lessons.md` applied | A lesson says "no sends to education accounts in December" and this is one |

## Recording

```bash
python3 scripts/write_review.py <folder>/<file>.send_request.json '{"checks": [{"id": "C2", "result": "ok", "reason": "plain, no pressure"}, {"id": "C3", "result": "ok", "reason": "names a specific item and its date"}, {"id": "C5", "result": "ok", "reason": "one question"}, {"id": "P5", "result": "ok", "reason": "nothing from a call"}, {"id": "V1", "result": "ok", "reason": "product owned"}, {"id": "V4", "result": "ok", "reason": "the account admin, an admin task"}, {"id": "V6", "result": "ok", "reason": "no business claim"}, {"id": "L1", "result": "ok", "reason": "no lessons on file for this class"}], "reject": null}'
```
The script prints the gatekeeper verdict and what `release.py` recorded. With no graduated class every message is recorded as a hold; a clean one is recorded as "class ... has not been graduated by the CSM yet".

The three most likely mistakes:
1. Clearing a small flag because the message is otherwise good. Any flag holds.
2. Flagging a clean message on taste. A hold costs the CSM time; flag what breaks a check.
3. Editing the message to fix it. You never edit; you hold and say why.

## Repeat check (judgement)
Read the "said before" lines in `python3 scripts/history_pack.py --account <id> --for verifier`. Flag (hold) a message whose subject or ask repeats one filed or sent in the last 30 days; say which date. Pass a message about a different matter, or one sent more than 30 days ago. Passing example: last message 12 October, this one 14 November about a different matter. Failing example: the same renewal-reminder subject filed 3 days ago.

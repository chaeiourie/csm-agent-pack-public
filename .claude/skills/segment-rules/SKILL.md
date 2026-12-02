---
name: segment-rules
user-invocable: false
description: How white-glove and scale accounts are treated differently, as explicit if/then rules. Used by every agent.
---
# Segment rules

Read `segment` on `data/accounts/<id>.json`. If `segment_source` starts with "assumed", say so in your output: the CSM has not confirmed it, and an account wrongly treated as scale could become eligible for automatic email.

| If the account is | white_glove | scale |
|---|---|---|
| Review | every account, every run, every candidate including low and info | only candidates of severity medium or high |
| Reading | whole new transcripts and the full record | keyword hits and structured triggers only |
| Silence | no contact for longer than `risk.no_contact_days_white_glove` days is a signal | no contact is normal; no usage is the signal |
| Open actions | the white-glove limit per account in `config/company.json` `ranking` | the scale limit per account and the weekly budget, in `ranking` and `config/permissions.json` |
| Output | bespoke; always a prep sheet for the CSM beside any customer draft | short, from the account's own facts, with a message_class |
| Sending | never. Every message is a draft a person sends | only a graduated class, after the verifier and the gatekeeper, with a signed release; anything else is held as a draft |
| Decks | to the CSM for review | never sent automatically |
| Timeline logging | every verified signal including info | medium and high only |

If `segment` is missing from the record, stop work on that account and report it. Never guess a segment.

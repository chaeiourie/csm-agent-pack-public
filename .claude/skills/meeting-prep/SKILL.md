---
name: meeting-prep
user-invocable: false
description: The one-page prep sheet for the CSM that accompanies every white-glove draft - goal, attendees, what changed, three questions, risks, asks. Used by engagement-drafter and the /account-prep command.
---
# Meeting prep

Write `drafts/<today>/<account_id>.prep.md` (the sheet) and, when there is history or a battle card, `drafts/<today>/history/<account_id>.md`. For a white-glove account whose outcome is internal, the prep sheet sits beside the internal note (`<account_id>-internal-<play>.md`, skill draft-email), not in place of it: the note is what a colleague gets, the sheet is what the CSM prepares from. The sheet's "Channel and commercial notes" can point to the note instead of repeating it, and its play steps match the note's "Your next steps". It is internal: for the CSM only. It may use facts marked NOT customer-safe (risk band, renewal timing, channel, what was said on calls), each with its fact id. It must never be sent or pasted to a customer, so it starts with the line `INTERNAL: for the CSM only. Not for the customer.`

The sheet is what the CSM reads in the two minutes before the call: **at most 300 words** (config/company.json `drafts.prep_max_words`), counted by `python3 scripts/prep_check.py drafts/<today>/<account_id>.prep.md`, which you run after writing it and fix until it passes. Everything longer (the history, the battle card) goes in `drafts/<today>/history/<account_id>.md`, and the sheet links it in its last line: `History and market context: history/<account_id>.md`.

Sections of the sheet, in this order (the sheet may cite the CSM's note as a numbered csm_note fact, worded "reported in the CSM's note"):
1. **Goal** of the next contact, in one sentence.
2. **Attendees and roles**: each contact's role only (from the fact sheet), and who is missing that should be there.
3. **What changed since last time**: the signals, with fact ids. Numbers copied from the fact sheet. Include the clock (the renewal clock and renewal opportunity facts) and the customer's own decision criterion and timing when the fact sheet has them.
4. **Three questions** to ask. Open questions, the customer's situation first. If a brief card matches, one may come from its `customer_question`.
5. **Risks**: what could go wrong in the conversation, and anything not to raise (a pitch while the gate is closed).
6. **Asks**: one thing we ask of them; one thing we offer.
7. **Channel and not known**, one line each: the AE and the partner if the channel is not direct ("align with <partner> first"); what could not be assessed.
8. **Three things to find out** (only when state/capabilities.md shows most sources missing; the plan ends with the same section): three questions for the CSM to ask the customer or a colleague, each filling a gap that matters for THIS account's top action. Take them from what the fact sheet marks "not available" or "confirm it". Ask; never state an answer or invent a fact.

**What the customer told you is yours to use.** The rule "never say how we know" covers sources the customer did not give you directly: a brief card, the web profile, a third party, another contact, an internal score or band. What a customer said to you on a call you were on (a fact marked "said to the CSM on a call") is your own conversation: the sheet may say "raise the consolidation question Gavin mentioned on 11 November". Only written customer copy never quotes or cites the call.

## The history file (drafts/<today>/history/<account_id>.md)
Internal, for the CSM; it starts with the same INTERNAL line. It holds, in this order:

**Battle card for this account** (only when the fact sheet's `battle_cards` list has one for this account; one block per card). Copy it from the fact sheet word for word: `python3 scripts/fact_sheet.py --account <id>` prints it, `python3 scripts/battlecard.py --account <id>` prints the same text. Start the block with the label line exactly: "Market context from the sentinel brief. Not a fact about this customer. For your preparation, not for customer text." Then the customer question, the talk track, the counter-arguments, why it matters, the card's next step and the link to the full card. Do not shorten, reword or add to it, and do not mix it into "What changed since last time": it is the market, not the customer. It is for your preparation only and is never used in customer-facing text (check D22 fails a customer draft that copies a sentence of the talk track or the counter-arguments). When no card touches the account, leave the section out.

The **90-day arc** (below).

Example opening (invented):
```text
INTERNAL: for the CSM only. Not for the customer.

Goal: understand what is driving the consolidation question and agree a like-for-like workflow review (F21, F22).
```

The three most likely mistakes:
1. Writing it as if the customer might read it, and so hiding the risk picture. It is internal: be plain.
2. More than three questions, or more than 300 words: the history and the battle card go in the history file.
3. Paraphrasing the battle card, or stating its claims about a vendor as facts about this customer.
4. Stating a motive ("they want to leave"). Report what was said and what changed.

## 90-day arc
Add a block "90-day arc" to the history file (never the sheet), built only from `python3 scripts/history_pack.py --account <id> --for prep`. It has: one direction sentence (copy the pack's), up to three trend lines (copy them, with dates), tasks done with their two readings (before and after, as the pack gives them, never "this worked"), and what was said before (date and subject). A line the pack marks "not assessed" is written as "not assessed: <reason>". Lines marked stale carry their age. This block is internal: it is for the CSM, never copied into a customer draft. When the pack says said_before is not assessed, write exactly that and list any timeline notes under their own heading ("Timeline notes"), never as "Said before": a note is not a record of what was sent. When the record is shorter than 90 days, say how long it is ("about six weeks of daily uploads") instead of calling it a 90-day arc.

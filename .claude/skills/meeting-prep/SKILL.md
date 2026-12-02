---
name: meeting-prep
user-invocable: false
description: The one-page prep sheet for the CSM that accompanies every white-glove draft - goal, attendees, what changed, three questions, risks, asks. Used by engagement-drafter and the /account-prep command.
---
# Meeting prep

Write `drafts/<today>/<account_id>.prep.md`. For a white-glove account whose outcome is internal, the prep sheet sits beside the internal note (`<account_id>-internal-<play>.md`, skill draft-email), not in place of it: the note is what a colleague gets, the sheet is what the CSM prepares from. The sheet's "Channel and commercial notes" can point to the note instead of repeating it, and its play steps match the note's "Your next steps". It is internal: for the CSM only. It may use facts marked NOT customer-safe (risk band, renewal timing, channel, what was said on calls), each with its fact id. It must never be sent or pasted to a customer, so it starts with the line `INTERNAL: for the CSM only. Not for the customer.`

Sections, in this order, one page at most (the sheet may cite the CSM's note as a numbered csm_note fact, worded "reported in the CSM's note"):
1. **Goal** of the next contact, in one sentence.
2. **Attendees and roles**: each contact's role only (from the fact sheet), and who is missing that should be there.
3. **What changed since last time**: the signals, with fact ids. Numbers copied from the fact sheet.
4. **Three questions** to ask. Open questions, the customer's situation first. If a brief card matches, one may come from its `customer_question`.
5. **Risks**: what could go wrong in the conversation, and anything not to raise (a pitch while the gate is closed).
6. **Asks**: one thing we ask of them; one thing we offer.
7. **Channel and commercial notes**: the AE, the partner if the channel is not direct ("align with <partner> first"), the renewal gate.
8. **Not known**: what could not be assessed (copy from state/capabilities.md and the plan).

9. **Battle card for this account** (only when the fact sheet's `battle_cards` list has one for this account; one block per card). Copy it from the fact sheet word for word: `python3 scripts/fact_sheet.py --account <id>` prints it, `python3 scripts/battlecard.py --account <id>` prints the same text. Start the block with the label line exactly: "Market context from the sentinel brief. Not a fact about this customer. For your preparation, not for customer text." Then the customer question, the talk track, the counter-arguments, why it matters, the card's next step and the link to the full card. Do not shorten, reword or add to it, and do not mix it into "What changed since last time": it is the market, not the customer. It is for your preparation only and is never used in customer-facing text (check D22 fails a customer draft that copies a sentence of the talk track or the counter-arguments). When no card touches the account, leave the section out.
10. **Three things to find out** (only when state/capabilities.md shows most sources missing; the plan ends with the same section): three questions for the CSM to ask the customer or a colleague, each filling a gap that matters for THIS account's top action (is this renewal date the end of the term; who is the account executive; who replaces the sponsor). Take them from what the fact sheet marks "not available" or "confirm it". Ask; never state an answer or invent a fact.

Example opening (invented):
```text
INTERNAL: for the CSM only. Not for the customer.

Goal: understand what is driving the consolidation question and agree a like-for-like workflow review (F21, F22).
```

The three most likely mistakes:
1. Writing it as if the customer might read it, and so hiding the risk picture. It is internal: be plain.
2. More than three questions.
3. Paraphrasing the battle card, or stating its claims about a vendor as facts about this customer.
4. Stating a motive ("they want to leave"). Report what was said and what changed.

## 90-day arc
Add a block "90-day arc" to the prep sheet, built only from `python3 scripts/history_pack.py --account <id> --for prep`. It has: one direction sentence (copy the pack's), up to three trend lines (copy them, with dates), tasks done with their two readings (before and after, as the pack gives them, never "this worked"), and what was said before (date and subject). A line the pack marks "not assessed" is written as "not assessed: <reason>". Lines marked stale carry their age. This block is internal: it is for the CSM, never copied into a customer draft. When the pack says said_before is not assessed, write exactly that and list any timeline notes under their own heading ("Timeline notes"), never as "Said before": a note is not a record of what was sent. When the record is shorter than 90 days, say how long it is ("about six weeks of daily uploads") instead of calling it a 90-day arc.

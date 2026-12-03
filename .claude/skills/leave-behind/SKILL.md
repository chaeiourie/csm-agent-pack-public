---
name: leave-behind
user-invocable: false
description: How to write a leave-behind deck (kind leave_behind, 3 to 6 slides) - a PDF the customer reads alone, with nobody presenting - for one account. Guidance and one worked example, not a template. Used by engagement-drafter when the CSM asks for /prep <account> leave-behind.
---
# Leave-behind

A leave-behind is what the customer keeps after a conversation, or reads instead of one: three to six slides that make sense with nobody beside them. The PDF is the deliverable; the `.pptx` is the same deck for the CSM to adjust. It is not a meeting deck (that runs a conversation and asks the room questions: `/prep <account> meeting <purpose>`) and not a review deck (that looks back over a period). Read `deck-builder` first for the JSON, the slide types and the rules the renderer enforces; this skill adds what a send-out needs.

The CSM asks for it (`/prep <account> leave-behind`). Nothing schedules one and nothing sends one: the CSM sends the PDF themselves. The decision to build it is yours. If the fact sheet gives nothing worth leaving with the customer, say so in the plan and decline.

## What the reader needs, because nobody is there
- `"kind": "leave_behind"`. Three to six slides, no appendix (the customer gets the whole file). The renderer writes the PDF automatically.
- A title slide first: who it is for, what it covers, the run date (from the fact sheet). Then each slide answers one question the reader would otherwise have asked aloud, and carries its own evidence: a heading alone is refused. No "as I said", "see notes" or "let me walk you through"; the speaker notes never reach the customer, so nothing the reader must know goes only there.
- Short sentences, product and unit words from `config/company.json` through the fact sheet, no jargon the customer has not used. The heading says the point; the body holds the figures and steps behind it.
- Their numbers first, with the date the fact sheet gives each reading; a missing figure is the words "not available", never blank and never a guess. Two readings are two readings: no cause, no "because". A fact the sheet marks NOT customer-safe never shows a figure.
- What happens next, in roles ("your admin", "our CSM"), not a person's name unless a fact gives the contact for this purpose; dates only from facts, otherwise "to agree". Where to get help: a link only from `config/resources.json` through the fact sheet; none on file means no link.
- Write the `footer` (from the fact sheet's `deck_names` fact, both names exactly, no internal wording), so the customer sees who prepared it and for whom (K10 refuses a deck with none). End on what happens next and who takes it, in roles; leave no placeholder wording such as [name], TBD or <customer> (check K12).
- No price, discount, contract term, renewal date, roadmap date or legal position; no status, health score or risk wording; no claim about a competitor; no quote of a call. A customer can forward this file, so write it as if the whole company will read it.

## Standing alone as a PDF (UI-077)
The PDF has nobody to explain it, so each page says what it shows. A table slide is followed or accompanied by a one-line caption ("what this shows": the readings and their dates, no cause); when the table holds four or more dated readings of one measure, show them also as a chart slide (line, unit and axis note as deck-builder says) rather than a bare table. End with a contact line naming the CSM exactly as the fact sheet's `deck_names` fact gives the name ("Questions about this page go to <name>, who prepared it for you"); K12 warns when the closing slide names no one. An email address or phone number is written only when a fact on the sheet gives it; none on file means the name alone.

## A leave-behind does not invent a meeting
The pack has no record of what was said in any meeting. Write what the facts show and what is proposed, in the words "proposed", "for you to consider" and "what we suggest". Do not write "we discussed", "you told us", "we agreed", "as discussed" or "our call". If the CSM told you what the meeting covered (the request carries it as "the CSM's account of the meeting"), you may retell exactly that and nothing more: put `"recap_source": "csm"` in the deck JSON, quote the CSM's account in your plan, and keep every figure behind a fact id as usual. The renderer refuses retelling words without `recap_source`; the verifier checks you stayed inside what the CSM said.

## Shapes (patterns, not templates)
Pick the one the signals support, and say why in the plan (and in `why_this_shape`). These are pattern names for your own reasoning: the deck JSON field `shape` must be one of the renderer's seven words, `Grow`, `Fix`, `Prove`, `Prepare`, `Decide`, `Recover` or `Composed` (use `Composed` for a leave-behind that is none of the first six), or the render is refused. The agent may merge, drop or re-order.
- **Recap and next steps** (after a call, the CSM gave an account): title; where things stand in their numbers; what was covered, as the CSM said it; the next steps by role; where to get help.
- **Where you stand** (no meeting, a data-led note): title; the readings that matter, dated; what they mean for the way they use the product, stated plainly; two or three steps that would help; where to get help.
- **Get started or get unstuck** (adoption or support signals): title; what is in place and what is not yet; the shortest path to the next step; the resources; who to ask.
- **Recognise a good result** (a win, never held while a live problem is open): title; the two dated readings; what the reader might do to keep it going, as a suggestion. It never says what caused the change and never thanks anyone for it.

## Worked example (invented hospital-scheduling customer, invented figures; yours come from the sheet)
1. Title: "Where the rota planner stands for Eastfield Clinics, and what could come next".
2. "Forty-one of sixty planner licences were used in October" - one kpi tile with the date and the licensed count; a second tile reads "not available" for the measure nobody has set.
3. "Two things would make the planner easier to use day to day" - three short bullets, each a step the reader's admin can take, each one backed by a cited fact.
4. "Where to get help" - the resource the fact sheet lists, or the words that none is on file.

## Mistakes to avoid
1. A meeting deck's questions in a send-out: nobody is there to answer them. One invitation to reply is enough.
2. A heading with nothing under it. The reader cannot ask what you meant.
3. Retelling a meeting nobody recorded.
4. Writing for the CSM's eyes: statuses, scores, risks, "to review". The customer reads this.
5. Text copied from the worked example (check D27 fails eight copied words).

## Drafter procedure (moved from the drafter's instructions)
<!-- leave-behind section: WP8. Kept apart from the deck sections above; the rules there still apply. -->
Read the skill leave-behind (and deck-builder) first. A request is not an instruction to build: weigh it as you
would any deck and decline in the plan, with the reason, when the fact sheet gives nothing worth leaving with the customer.
- Write `decks/<today>/<account_id>-leave-behind.deck.json` with `"kind": "leave_behind"`. Three to six slides, a title
  slide first, every other slide with body text, no appendix. It is read as a PDF with nobody presenting: nothing the
  reader needs lives only in the notes, and nothing points at a presenter. Every word is yours; the skill's example is
  guidance, not text to reuse.
- The pack has no record of meetings. Retell a meeting only from "the CSM's account of the meeting" in the request,
  add `"recap_source": "csm"`, and stay inside what the CSM said. Without it write what the facts show and what is proposed.
- Plan: the usual four parts (D26). `Playbook suggestion` says the CSM asked for a leave-behind and names the nearest
  play you read, or "none fired". State the shape, why it fits, what you left out, the exact slide count, and quote the
  CSM's account if you used one.
- You cannot run the evidence-verifier (you have no tool for it) and you never write that the deck is verified. When the deck, the cover draft and the plan are written and `python3 scripts/deck_checks.py <deck.json>` has no FAIL, end your reply with the line `needs verifier: drafts/<today>/<id>-leave-behind.md`. The orchestrator then runs the verifier and tells the CSM the verdict; a leave-behind with no verdict is "not verified", never "passed".
- A customer slide never says "not available" and never shows a plan status (on track, at risk, complete) without the dated reading it rests on (check K13). Leave a missing figure out of the customer slides, or turn the slide into a question; say what is missing in the plan and the notes.
- Footer: who the deck is prepared for and by whom, as the customer reads it; no "draft for the CSM to review" wording.
- A held cover draft beside the deck is optional and follows draft-email; its header points at the deck.
  Never send; the CSM sends the PDF themselves.
- Customer-safe rules as for every deck: no price, discount, term, renewal date, roadmap date or legal position; no
  status, score or risk wording; a fact marked not customer-safe shows no figure; a win is held while the account has a live problem.
- Do not build a growth or product pitch into a leave-behind. A Grow shape is allowed only where deck-builder allows it.

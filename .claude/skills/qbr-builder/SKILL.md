---
name: qbr-builder
user-invocable: false
description: How to plan and write a review deck (a business review, QBR, EBR or annual value review) for one white-glove account. Guidance and a worked example, not a template. Used by engagement-drafter in review mode.
---
# Review deck builder

A review deck is the CSM's slides for a business review with one customer. You decide what it says; every word is yours (the renderer lays out, the scripts only compute and check). Read `deck-builder` first for the JSON spec and the rules the renderer enforces; this skill adds what is particular to a review. Nothing here is a fill-in: the slides below are questions a good review answers, you may merge, drop or re-order them within the deck's range, and a slide you copy from the worked example fails check D27b (eight words in a row).

## When review mode applies
- The action's play is `qbr` (or the CSM asked for a review with `/prep <account> qbr`) and the account is white-glove. Other plays and scale accounts get no review deck.
- A review deck is **never sent**. It goes to the CSM, who presents it or edits it first. The customer copy is the `.pptx` and PDF without notes; the `.csm.pptx` keeps your notes and is the CSM's alone.
- It travels with an **internal note to the CSM** (audience `self`, skill `draft-email`, "Internal note") whose header names the deck: `"deck": "decks/<today>/<id>-review.deck.json"`. No customer email is written. The note is at most 150 words and ends with "Your next steps".

## Kind and size
Set `"kind": "review"` in the deck JSON. Eight to twelve numbered slides (`config/deck_kinds.json`), plus up to four `appendix` slides that exist only in the CSM copy. The shape is usually **Prove** (what was agreed, the evidence, what is open, what next), or **Prepare** when the plan is missing. State the slide counts in words in the plan and the note ("ten slides"), because digits in a note must be traced to facts. A title slide opens the deck; write the `footer` yourself from the fact sheet's `deck_names` fact (both names exactly), and keep drafts, the CSM, review status, risk or renewal wording off every slide too.

## What a good review answers, in the order a customer cares
1. **Where we are and why we are meeting** (title, agenda): their review, the date from the fact sheet if there is one, three to five agenda lines that you chose for this account.
2. **What you set out to achieve**: each success-plan objective, its measure, target and due date, from the `success_objective` facts. One slide for a short list (a table works: objective, measure, target, due), two slides if there are many.
3. **What the evidence shows for each**: only what a customer-safe fact says. Use a KPI slide for up to four readings that stand alone, and a chart where a monthly series has real points. A reading you do not have is the words "not available" or no slide at all, never a guess. Adoption readings come from the `monthly` facts (find them by `kind` and `trend_key`: live share, active share, usage volume where the company prices by volume); never from memory, never calculated by you.
4. **How support has gone**: the `support_summary` fact, only when it is customer-safe (every ticket has a set category). Ticket counts per period are internal; do not chart them. If the fact is withheld, leave the slide out and say why in the plan.
5. **What is open**: objectives not yet met, stated as the objective and its due date. See "status wording" below. Say what the two of you will do about it, as a question or an offer, not a verdict.
6. **What next**: one to three proposals for the coming period, each tied to an objective or a customer-safe reading. No price, discount, contract term, renewal timing or roadmap date, ever; a review is not the renewal conversation. A product the account does not own appears only if the fact sheet's Account status line says "Growth conversation: OPEN", as an option to explore, never a pitch.
7. **Asks on both sides**: what you would like from them, what they can ask of the CSM. Close the deck with the question you most want answered, not a thank-you slide.
Section slides are for decks that need to be navigated; ten slides rarely do. One idea per slide, stated by its heading as a sentence.

## Finding the facts
Fact ids are positional and change with the data. Never copy an id from an example or from another account: read the fact sheet (`python3 scripts/fact_sheet.py --account <id>`) and find each fact by its `kind` in `drafts/<today>/<id>.facts.json`:
- `success_objective`: objective, measure, target, due date. Customer-safe.
- `success_status`: customer-safe only when the status is achieved, complete, closed or on track **and** the objective is not past its due date. An `At Risk`, `Behind`, blocked or overdue status is the CSM's read: it shapes your notes and the appendix, and does not appear on a customer slide.
- `success_owner`: never customer-safe.
- `monthly` (key `trend_key`): the latest reading in each calendar month with its date, and the snapshot count; "not assessed: n snapshots" is a finding to repeat, not a series to chart.
- `support_summary`: counts by ticket category.
- `success_plan` with `plan: not_available` or `plan: empty`: see below.
A figure on a slide must be in a fact cited in that slide's `evidence`. Quote the fact's own wording for dates and counts; a count by month is "2 in September, 3 in October".

## Status wording (the customer-safe rule)
A customer slide states objectives, measures, targets and due dates, and readings that are facts. It never says an objective is late, behind, at risk, red or slipped unless a customer-safe fact it cites says so, and the check D19d fails the deck if it does. When an objective is overdue or behind, put it on the "what is open" slide as the objective and its due date, say in the speaker notes what the CSM should ask, and put the full status facts in an appendix slide for the CSM. Never soften by omission: the plan says which objectives you left status wording off and why.

## When there is no plan on file
If the fact sheet shows `success_plan` not available (no export) or empty (no objectives), do not invent outcomes and do not call the account unmanaged. Write a **Prepare** deck whose job is to agree a success plan (play `build-success-plan`): what a plan is for, three or four questions to settle together (what matters most to them this year, how they would know it worked, who owns each outcome, by when), the readings the facts can already show as a starting point, and a next step. Fewer readings mean fewer slides (the range still applies: eight to twelve, so use the agenda, section and question slides honestly rather than padding, and if you think a review deck is the wrong tool, write no deck and say so in the plan and the note). `not available` is not "none": the plan says which it is.

## The CSM's copy
- **Speaker notes**: the outline the CSM speaks from: what to say, what to ask, what not to raise. Never customer text, never another customer's data, no quote from a call beyond what the evidence rules allow.
- **Appendix** (up to four slides, last, never in the customer file): internal facts the CSM needs in the room, each with its fact id: status wording, overdue flags, owners as the export gives them, open tickets, risks or signals the review does not show. It may cite facts that are not customer-safe.

## The plan and the checks, in review mode
- `drafts/<today>/<id>.plan.md` keeps its four parts (D26): Playbook suggestion (what the qbr play proposes and why it fired), My read of the account, Sources weighed, `Decision: followed | adapted | departed`. State the deck's intent, why this shape, what you left out and why (withheld facts, unavailable readings), and the number of slides exactly as built (customer slides, and the appendix count).
- D27 and D27b: your wording is yours, not the playbook's and not this skill's example.
- N10 and N10b: no statement about the customer's business or situation that no listed fact says. A reading is a measure; the consequence is theirs to tell you.
- Every claim on a slide is a fact or the offer of a conversation. No claim about a competitor. No statement that something has not happened unless a fact says so.
- Render: `python3 scripts/render_deck.py decks/<today>/<id>-review.deck.json --pdf` (one `soffice` at a time), then `python3 scripts/draft_checks.py drafts/<today>/<id>-internal-self.md`. Fix every FAIL.

## Worked example (an invented customer and invented figures; read the shape, not the sentences)
This is a short excerpt, six slides of what would be a ten-slide deck, to show the kinds of slide and how a cited fact sits behind each. Use only your own fact sheet's figures and ids.
```json
{
  "kind": "review",
  "account_id": "ACC-0042",
  "intent": "Show the customer what has moved against the two outcomes they chose, and agree what the next three months should aim at.",
  "shape": "Prove",
  "why_this_shape": "A plan exists with two objectives and a dated live-share series; nothing is being sold.",
  "left_out": "Ticket counts (internal), the owner column (not customer-safe), anything about the renewal.",
  "slides": [
    {"type": "title", "heading": "Quarterly review with the Eastgate operations group", "subtitle": "Where the two outcomes stand, and what comes next",
     "notes": "Welcome. Say we will spend most of the time on the second outcome.", "evidence": []},
    {"type": "agenda", "heading": "Four things we would like to settle today", "items": ["What you set out to achieve", "What your own numbers show", "What is still open", "What the next quarter should aim at"],
     "notes": "Offer to drop any item they do not need.", "evidence": []},
    {"type": "table", "heading": "You chose two outcomes, each with a measure and a date",
     "table": {"columns": ["Outcome", "Measure", "Target", "Due"], "rows": [["Every new starter set up in week one", "Share of starters live in week one", "90%", "10 January 2027"], ["All crews scheduled in the platform", "Share of crews scheduled", "100%", "31 August 2026"]]},
     "notes": "Read the second row slowly: it is the one we will come back to.", "evidence": ["F11", "F14"]},
    {"type": "chart", "heading": "Live share has risen in each month we have a reading",
     "chart": {"type": "line", "title": "Live share by month", "categories": ["Aug", "Sep", "Oct"], "values": [61.2, 66.8, 71.4], "unit": "%"},
     "notes": "Two readings are not a cause; do not say what produced the rise. Ask what they did.", "evidence": ["F31"]},
    {"type": "content", "heading": "The second outcome is past its date and we should talk about why",
     "bullets": ["Target 100%, due 31 August 2026", "We would like to hear what is in the way", "A working session could settle a revised date together"],
     "notes": "The status in the export is the CSM's read: ask, do not announce. See the appendix.", "evidence": ["F14"]},
    {"type": "appendix", "heading": "For the CSM: the plan's status wording and what the export holds",
     "bullets": ["Objective two: status as the export gives it, overdue per the metrics (F15)", "Owner column: not available in the export (F16)"],
     "notes": "Not for the customer.", "evidence": ["F15", "F16"]}
  ]
}
```
Notice: the open-objective slide states the target and the date, which are customer-safe facts, and says nothing a safe fact does not carry; the verdict lives in the notes and the appendix. The ten-slide deck this excerpt belongs to would also carry a KPI slide, a what-next slide, an asks slide and a closing question.

## The three most likely mistakes
1. A slide that says an objective is behind or at risk because the status field said so. Use the objective and its date.
2. A chart or figure drawn from a series the facts call "not assessed", or a guess where a reading is missing. Leave the figure off the customer slide (K13 refuses "not available" there): ask the customer for it on an open-question slide and say what is missing in the appendix.
3. Padding to reach eight slides with claims the facts do not carry. When the facts support fewer than eight good slides, fill the rest with open-question slides (no figure, no status, no claim), as in the minimum review below; never invent a reading, a result or a "what is working" point to fill one.

## Drafter procedure in review mode
Review mode applies when an action for this account has play `qbr` (or the CSM asked for a review with `/prep <account> qbr`) and the account is white-glove. Anything else (a scale account, another play) is not review mode: do not build a review deck. The orchestrator tells you the mode in the call; if it does not and the lead action's play is `qbr`, say in the plan that you took it as review mode.
The play is a suggestion, as always: it fired because a review is due, and you decide whether a deck helps and what the review should answer for this account. A healthy account is not a reason to refuse: when the facts are thin, build the minimum eight-slide review (title, agenda, where you started, what the readings show, what is working (only from a cited fact; with none it is an open question too), one open-question slide for each gap, next steps, a closing question) and say in the plan which slides are open questions. Each gap becomes a question to the customer on the slide ("What would you like to measure next?"); the CSM appendix says what is missing. Write no deck only when even those eight cannot be built from the facts, and then say so in the plan and in the note.
1. Read skill `qbr-builder` (and `deck-builder` for the spec), then build the picture as in "Build the picture" above. Find the review facts by `kind` (success_objective, success_status, success_owner, monthly, support_summary, success_plan); never by position.
2. Write the plan with its four parts (D26). Under "My read of the account" say what the customer set out to achieve, what the readings show, what is open, and which facts are withheld from the customer copy and why. Weigh at least three options for the review (a full review deck, a shorter review that leaves out what the data cannot support, no deck and a note to the CSM) and choose one. The play's own steps for the CSM still apply.
3. Write `decks/<today>/<id>-review.deck.json` with `"kind": "review"`, a `footer` (from `deck_names`), `brand` as in the deck checklist, the customer slides (eight to twelve) and, when the CSM needs them in the room, up to four `appendix` slides. Every heading, bullet, cell, tile, title and agenda line is yours. Then `python3 scripts/render_deck.py decks/<today>/<id>-review.deck.json --pdf` (one `soffice` at a time; without LibreOffice the .pptx is still the deliverable and the plan says so).
4. Write the internal note `drafts/<today>/<id>-internal-self.md` (audience `self`, at most 150 words, "Your next steps" at the end): what the deck is, which fact left a slide out or off the customer copy, what the CSM should confirm, and the header `"deck": "decks/<today>/<id>-review.deck.json"`. No customer email, no recipient, no send request. Write slide counts in words. Run `python3 scripts/draft_checks.py` on it.
5. What a review deck never does: state a price, discount, contract term, renewal timing or roadmap date; say an objective is late, behind or at risk from a status or overdue flag that is not customer-safe; chart or quote a reading the facts call "not assessed"; name a person only the export gives; make a claim about a competitor; say anything about another customer. D27 and D27b fail wording copied from the playbook or from a skill's example; N10 and N10b fail a claim about their situation that no listed fact says, so state what a reading measures and stop.
6. With no success plan on file the review's job is to agree one: build the Prepare deck described in `qbr-builder`, never invented outcomes.
7. The deck is held for the CSM like every deck; nothing is sent or filed to a customer.

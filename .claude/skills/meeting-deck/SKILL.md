---
name: meeting-deck
user-invocable: false
description: How to write a customer-meeting deck (kind meeting, 5 to 8 slides) for one of five purposes - kickoff, success-plan review, renewal-prep conversation, exec reconnect, onboarding check - each as questions the deck answers, with one worked example. Used by engagement-drafter when the CSM asks for /prep <account> meeting <purpose>.
---
# Meeting deck

A meeting deck is what the CSM puts on the screen during a call or visit with the customer. It is not a review deck (that looks back over a period: `/prep <account> qbr`) and not an email with slides. It exists to run one conversation: it shows the customer their own situation, and it asks more than it states. Read `deck-builder` first for the JSON, the slide types and the rules the renderer enforces; this skill only adds what a meeting needs.

The CSM asks for it by naming the purpose (`/prep <account> meeting <purpose>`). Nothing schedules one and nothing sends one. The decision to build it is yours: if the fact sheet cannot support the purpose (no success plan on file for a success-plan review, no adoption figures for an onboarding check), say so in the plan and build the deck the facts do support, or none.

## What every meeting deck does
- `"kind": "meeting"` and `"purpose"`, one of `kickoff`, `success_plan_review`, `renewal_prep`, `exec_reconnect`, `onboarding_check` (the five below; the CSM types them with hyphens) in the deck JSON. Five to eight slides, no appendix. A title slide first. An agenda is optional; a two-line agenda is better than none when more than one person attends.
- Every slide answers a question the customer would ask in that room. The heading says the point as a sentence; the slide holds only what the point needs.
- At least one slide is a question put to the customer, not a finding: what we would like to hear from them. The last content slide is what happens after the call and who does it, in roles ("your admin", "our CSM"), never a person's name.
- Their situation and their words first, our product second. Use their numbers, with the dated readings the fact sheet gives (`monthly`, `trend`, adoption or usage facts). Never say a number caused a change; two readings are two readings.
- Find a fact by its `kind` (ids are positional and shift): `success_objective`, `success_status`, `monthly` (its `trend_key`), `support_summary`, `contact`, `entitlement`. A fact the sheet marks NOT customer-safe never shows a figure on a slide. A figure that is missing is the words "not available" in the cell or line, never a guess and never a blank.
- Write the `footer` from the fact sheet's `deck_names` fact (both names exactly, no internal wording); K10 refuses a deck with none.
- Notes are for the CSM: the talk track, the question behind a question, what not to raise. The customer copy has none.
- No price, discount, contract term, roadmap date or legal position, ever (CLAUDE.md, Never 5). No health score, risk band or status wording. No claim about a competitor. No quote of a call.
- Your own words. The worked examples show what a good slide answers; they are not text to reuse (check D27 fails eight copied words).
- The plan (check D26) has its four parts as for any draft. Where no play fired because the CSM asked for the meeting, `Playbook suggestion` says that and names the nearest play you read; `My read of the account` says why this purpose fits what the signals show. Check N10 applies to the slides: no claim about the customer's situation that no listed fact says.
- A short cover note may accompany the deck as a held draft (what to expect from the call); it follows draft-email and goes to the CSM, never out.

## The five purposes

### kickoff
Questions the deck answers: What did they buy this to achieve, in their words? (success-plan objectives where on file; otherwise a question for the room, and "not available" on the slide.) Who should be in this work and who is missing? What do the first 90 days look like and who does what? How will we both know it is working: which measure, which target, by when? What do we need from them first?
Facts to look for: `success_objective` (objective, measure, target, due date), contacts by role, what they own and how many units, first usage readings.
Shape: Prepare. Typical slides: title; the goals as we understand them (table: goal, how we would measure it, when); who is involved by role; the first 90 days (table: step, who, when); the two things we need from them; the questions we want to leave with.

Worked example (invented logistics-software customer, invented figures; yours come from the sheet):
1. Title: "Getting the first 90 days right at Northgate Haulage".
2. "You told us three things would make this worth it" - table: goal / measure / by when, from the objective facts; one row says "not available" for the measure nobody has set yet.
3. "Four roles need to be in this work" - bullets by role; the missing role is a question: who looks after the shipment records day to day?
4. "The first month is about getting every depot sending data" - the licensed count and the live count today, nothing more.
5. "These are the questions we would like to leave with" - three open questions.
6. "What happens after today" - steps and roles, one date proposed.

### success-plan review
Questions: Which outcomes did we agree? Where does each stand, in their numbers, over time? What changed in their business that the plan should now reflect? What do we keep, drop or add? What is blocking an outcome that either side can unblock?
Facts: `success_objective`, `success_status` (shown only as the sheet allows: achieved, complete, closed or on track and not overdue), `monthly` series for the measure, `support_summary` only when the sheet marks it safe. The owner of an objective is never shown. With no success plan on file, do not build this deck: say so in the plan; a kickoff-style deck that agrees a plan is the honest alternative.
Shape: Prove or Prepare. Typical slides: title; the outcomes we agreed; one slide per outcome that has a series (chart with the dated readings, axis from zero or the agent's own axis note); what is still open; what we should change; the next 30 days.

Worked example (invented analytics customer):
1. Title.
2. "Two of the three outcomes we agreed have a reading" - kpi tiles, one fact each, the third tile reading "not available".
3. "Weekly active teams rose from 6 to 9 between August and October" - line chart of the monthly readings; the notes say two readings, not a cause.
4. "The reporting outcome has no measure yet" - what would count as done, asked as a question.
5. "What we would change in the plan" - two proposals, each marked as a proposal.
6. "Next 30 days" - steps by role.

### renewal-prep conversation (no commercial terms)
Questions: How did the year look in their numbers? What worked, what did not, in their words? What will they need from the product over the next year, not what we would like to sell? Who else has a view on whether it is working, and what do they care about? What would make the next year easier?
This deck never touches price, discount, contract, term, quote or the renewal date: the renewal timing facts are not customer-safe and the commercial conversation belongs to the account executive and the partner where the channel is not direct. Say that in the notes, with who joins that conversation. The renderer refuses these words in a renewal_prep deck. Do not announce "renewal" to the room unless the CSM would; "looking ahead to next year" carries the purpose. If the numbers show a drop or a gap, show it plainly, dated, and put the question under it; never soften it, never explain it.
Facts: usage or adoption readings and trends, the `monthly` series, what they own, adoption of features they have licensed, success objectives where on file.
Shape: Prove, Fix or Prepare, whichever the signals support. Typical slides: title; the year in their numbers; what has moved and what has not (two dated readings); what they have told us matters next year (a question slide); what would help in the next year; after the call.

Worked example (invented per-unit-priced customer, invented figures):
1. Title: "Looking back at the year and ahead to next, with Larkfield Cabs".
2. "Most of your licensed units were live by midsummer" - the live and licensed counts, dated.
3. "Reporting fell between October and November" - two dated readings in a bar chart; the note says only the two readings.
4. "What do you need the system to do for you next year?" - three open questions, no product named.
5. "Who else should be part of the next conversation?" - a question about roles, not names.
6. "What happens after today" - one working session proposed, one follow-up from us.

### exec reconnect
Questions: What matters to this executive this year, in their terms (ask; do not assume)? What has the product done, in one or two numbers they would recognise? What is one thing we would like their help with (a sponsor, a decision, an introduction)? What do they want from us that they are not getting? Keep it short: five slides, ten minutes.
Do not mention that contact has been thin, that the sponsor changed, or why this meeting is happening now: that is internal. Open with their business and one number.
Facts: the headline adoption or usage figure with its date, an objective if on file, what they own.
Shape: Prove or Prepare. Typical slides: title; what we have heard matters to you (as questions if unknown); one number and what it means for them without a cause claimed; one thing we would like your help with; what you can expect from us over the next quarter.

Worked example (invented usage-priced customer):
1. Title.
2. "We want to hear what this year is for" - the question slide first, nothing stated about their priorities.
3. "Your teams made 41,000 calls in October" - one kpi tile with its date.
4. "One decision would speed up what your teams are doing" - the single ask, framed as a question.
5. "What you can expect from us until the next quarter" - three concrete commitments the CSM can keep, no dates beyond the sheet's.

### onboarding check
Questions: Are they live: how much of what they licensed is in use, as of when? What is not yet working, and what is the smallest step to fix it? What is blocking them that we can see (tickets, only when every ticket has a set category)? What will the next 30 days look like and who does what? Where do they go for help?
Facts: licensed against live or active counts, `monthly` series, `support_summary` when safe, first features in use.
Shape: Prepare or Fix. Typical slides: title; where you are against what you licensed; what is working; what is not yet working (table: item, status, next step; unknown statuses read "not available"); the next 30 days; where to get help (links only from config/resources.json; where none exists, no link).

Worked example (invented licence-priced customer):
1. Title.
2. "Fifty-two of your eighty licences are in use after eight weeks" - kpi tile with the dated reading.
3. "Two features are live and two are not yet" - table with "not available" where no reading exists.
4. "Setting up the shared reports is the smallest step to the next gain" - three bullets of steps.
5. "The next 30 days" - steps by role.
6. "Where to get help" - the resource the sheet lists, or the words that none is on file.

## Mistakes to avoid
1. A review deck in meeting clothes: eight slides of history. A meeting deck asks.
2. A finding the room did not ask for. A figure goes on a slide because it answers the slide's question.
3. Commercial wording in a renewal-prep deck, even in the notes of a slide the customer sees (notes are never customer copy, but keep them clean).
4. Naming a person who attended a call or a ticket, or the role of someone who left.
5. A purpose the facts cannot support. Declining a deck, in the plan, with the reason, is a result.

## Drafter procedure (moved from the drafter's instructions)
<!-- meeting-deck section: WP5. Kept apart from the deck sections above; the rules there still apply. -->
The CSM names a purpose: kickoff, success_plan_review, renewal_prep, exec_reconnect or onboarding_check.
Read the skill meeting-deck (and deck-builder) first. A request is not an instruction to build: weigh it as you
would any deck and decline in the plan, with the reason, when the fact sheet cannot support the purpose.
- Write `decks/<today>/<account_id>-meeting-<purpose with hyphens>.deck.json` with `"kind": "meeting"` and
  `"purpose"`. Five to eight slides, a title slide first, no appendix. Every word is yours; the skill's examples
  are guidance, not text to reuse. At least one slide is a question for the customer.
- Plan: the usual four parts (D26). `Playbook suggestion` says the CSM asked for this meeting and names the nearest
  play you read, or "none fired". State the purpose, why this deck serves it, what you left out and the exact slide count.
- Footer: who the deck is prepared for and by whom, as the customer reads it; no "draft for the CSM to review" wording.
- A held cover draft beside the deck is optional and follows draft-email; its header points at the deck.
  Never send; a meeting deck is for the CSM to present or send themselves.
- renewal_prep: no price, discount, contract, term, quote, renewal date or currency anywhere on a slide
  (the renderer refuses them). Renewal timing is not customer-safe. Say in the notes that the commercial
  conversation is the account executive's, and the partner's first where the channel is not direct.
- Customer-safe rules as for every deck: success objective facts (objective, measure, target, due date) may
  show; a success status only when the fact allows; an owner never; ticket counts per period never; the support
  summary only when the sheet marks it customer-safe.
- Do not build a growth or product pitch into a meeting deck. A Grow shape is allowed only where deck-builder allows it.

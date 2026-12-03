---
name: draft-email
user-invocable: false
description: The draft file format (json header, separator, body), the internal-note variant for internal plays, the fact-sheet rule for every figure, length limits, the voice, and the banned list. Used by engagement-drafter; read by evidence-verifier and send-gatekeeper.
---
# Draft email

Inputs: `drafts/<today>/<id>.facts.json` (run `python3 scripts/fact_sheet.py --account <id>` first), `config/voice.md`, the playbook for the play (read it with `scripts/render_playbook.py <play>`).

1. Get the file's path from the lead action's id with `python3 scripts/draft_name.py <action_id>` (an internal note: `--internal <audience>`; a deck: `--deck`); never choose a name yourself: the same action always gets the same name (WI-14). Write the file `drafts/<today>/<account_id>-<slug>.md` (the path the script printed) in exactly this shape: a fenced json header, a line of three dashes, then the body as it would be sent. The play's wording comes from `python3 scripts/render_playbook.py <play>`, which fills in the company's own words. Example (invented company "Ourco"; every name and figure below is made up, use only the fact sheet's). It shows the file format only: never reuse its sentences or its shape of message. Every subject and body is written fresh for the account in front of you, and check D27 fails a run of eight words copied from it or from the playbook's guidance:

````text
```json
{
  "to": "avery.lindqvist@customer-a.example",
  "cc": [],
  "subject": "Getting your first units into Ourco Core",
  "account_id": "ACC-0001",
  "action_ids": ["act-ACC-0001-A-01-2026-01-15"],
  "segment": "scale",
  "play": "onboarding-stall",
  "message_class": "onboarding-stall/v1/en",
  "deck": null,
  "facts_used": ["F1", "F3", "F9"],
  "web_facts": [],
  "assumptions": [],
  "csm_must_check": ["Confirm Avery owns the rollout on the customer's side."]
}
```
---
Hi Avery,

I noticed no units are live in Ourco Core yet for Customer A. If the rollout is planned for a later date, just tell me when and I will plan around it.

If you would like to start now, I can set up a short working session to get the first unit live with your team. Would a time next week suit?

Jo Example
Customer Success, Ourco
````

2. Header rules. `to` is one active contact on this account, chosen for the ask. `facts_used` lists the id of every fact whose figure, date or name appears in the subject or body. `web_facts` is a list of `{"claim": "...", "url": "<page url from the saved profile>"}` for anything about their business. `assumptions` lists anything assumed. `csm_must_check` lists what a person should confirm first. `deck` is the path of a deck spec or `null`.
3. Body rules. Plain text only: no markdown, no bullet symbols, no tables. Greeting `Hi <first name>,` using the name as on the fact sheet. Two to four short paragraphs. One ask. Sign off with the sender exactly as on the fact sheet: name, then `Customer Success, <company>`. Length limits are `drafts.email_max_words` (scale and white_glove) and `drafts.subject_max_chars` in `config/company.json`; the subject is specific.
3a. Subject line: a human topic in the customer's words, the thing they would search their inbox for ("Getting new starters set up in their first week", "The connection that expires next month"). Not a metric, not a count of their tickets, not two figures and two dates ("Active users: 3666 on 16 October, 3139 on 13 November" is wrong). A date belongs in a subject only when it is the deadline the email is about. A scale pitch never opens the body with the customer's own support-ticket count either: lead with the problem in their words, then the evidence.
3b. Dates: write the date itself ("on 23 November 2026"), never "in 9 days", "today" or "this week": the draft may wait days before it is read. The fact sheet's "Run date" line says which weekday the run date is.
4. Every number and date in the subject and body is copied word for word from a fact you listed. Spell a duration in words if it is not on the fact sheet ("about ten minutes"), or leave it out. Never calculate, convert or round.
5. Never use a fact marked NOT customer-safe: risk and health scores, renewal timing, channel, ROI figures below the minimum, anything learned on a call that you would have to attribute.
6. Banned in any customer text: every phrase in `drafts.banned_phrases`, `drafts.promise_phrases` and `drafts.pressure_phrases` in `config/company.json` (the one list; this file does not repeat it, and check D11 reads it from there), any claim about a competitor, and any mention of AI, monitoring or an internal score.
7. Links: only a resource URL from the fact sheet, or a page on the customer's own site, written out in full.
8. Scale only: `python3 scripts/make_send_request.py <draft.md>` writes the exact message that would be sent. Never write that file by hand.
9. Check: `python3 scripts/draft_checks.py <draft.md>`. Fix every FAIL.

10. Words that sound harmless and still fail verification, because nothing you may cite supports them: "As your team plans for next year"; "Thank you for your time this week"; "the workflows you rely on, such as ..."; "this will save your team raising tickets". Offers, questions and courtesies about us ("I would be glad to", "Would a short session help?") are fine. Statements about them need a fact.

## Writing in another language (beta)

Customer languages are in beta (docs/LANGUAGES.md). Supported: Traditional Chinese as written in Taiwan (`zh-TW`) and Japanese (`ja`). A draft is in another language only when the recipient's contact fact says "language on record" with that language: the CSM's export records it per contact and the CSM confirms it. Never guess a language from the country, the name or the domain. When the fact is absent, write in English and put a line in `csm_must_check` saying the language is not on record.

1. Read `docs/languages/<code>.md` first. It is guidance on register and wording, not text to copy; check D27c fails twelve or more characters in a row copied from its examples.
2. Write the subject and body directly in the language, fresh for this account, from the fact sheet (which stays in English). Do not write English and translate it. Figures, dates and ids are copied from the facts: Arabic digits, no calculating, no kanji or Chinese numerals for numbers.
3. Header: add `"language": "zh-TW"` or `"ja"`, and end `message_class` with `/zh-TW` or `/ja` (for example `onboarding-stall/v1/ja`). Greeting and sign-off follow the language guide; the sign-off still names the sender and `Customer Success, <company>` as on the fact sheet.
4. Length is counted in characters (`drafts.languages.<code>.max_chars` in `config/company.json`) and the subject cap is the language's own. The banned and pressure lists are the language's own plus the English ones.
5. The CSM's draft view (`languages.draft_view` in `config/company.json`, asked at set-up): `with_english_check` (the default) means the plan gets a section headed `English check version`: the draft's meaning in English for the CSM to read, never part of the email and never filed. `language_only` means no English version. `bilingual` means the email itself carries the customer's language first and the same message in English below it.
6. No deck, leave-behind or internal note in another language yet (D30). Internal notes, the plan and the CSM's prep stay in English.
7. In `csm_must_check` say the language is in beta and what a native reader should confirm (for ja, the family name and how it is written, whenever the export gives a name in Latin letters).

## Internal note

When the outcome is an internal action (the playbook's message type is internal, or you chose "internal action only"), write `drafts/<today>/<account_id>-internal-<audience>.md` as well as the plan (the older name `<account_id>-internal-<play>.md` is still read everywhere). Same family as a draft (fenced json header, a line of three dashes, body) with `"kind": "internal_note"`. It is for a colleague or the CSM's own task list. It has no `to`, no `cc` and no `message_class`: it is never a send request, never a Gmail draft, never a customer email.

Example (invented):

````text
```json
{
  "kind": "internal_note",
  "audience": "ae",
  "subject": "Competitive risk at Customer B",
  "account_id": "ACC-0002",
  "action_ids": ["act-ACC-0002-R-01-2026-01-15"],
  "segment": "scale",
  "play": "competitive-defence",
  "facts_used": ["F1", "F12", "F19", "F20"],
  "csm_must_check": ["Confirm the outage count against the incident record."]
}
```
---
Alex, a heads-up on Customer B.

What happened: on a call on 2026-01-10 (call-0001) the champion said "This outage is the third this quarter" and that their director asks about Rivalco. A P1 ticket, 1001, has been open since 2026-01-05.

Why it matters now: the renewal date is 17 August 2026, 214 days away.

Ask: please find time to talk this through before I contact the customer, and say who should own the P1 with support.

By when: today; the playbook says to tell the AE the same day.

Your next steps
- [ ] Add a timeline entry (internal) for the competitive risk.
- [ ] Open the CTA 'Competitive risk', owner you, due in 3 days.
- [ ] Tell the AE today.
- [ ] Ask the discovery question and listen before defending.
````

Renewal inside 90 days (play renewal-t120): when the fact sheet has "Playbook renewal-t120, renewal inside 90 days" facts, the internal note to the AE leads with "renewal in N days, not yet in motion", lists the blockers on file (open P1, champion who left, competitor mention, each from a fact), and carries the same-day and this-week steps from those playbook facts, which go in `facts_used`. When the "inside 30 days" fact is there, add the escalation line. When there is no opportunities source (the one-CSV weekly path) the same facts arrive prefixed "if the renewal is not yet in motion (no renewal record in this file): " with the first step "confirm with the AE whether the renewal is in motion"; say "renewal in N days, motion unknown", not "not yet in motion". No expansion, no new products, no price, term or discount.

One note per audience: when an account has several open internal actions, write ONE note for each audience (`ae`, `support`, `self`), led by the most pressing item, the others as short lines under it ("Also:"), and one ask. A support escalation stays its own note, for support. `draft_checks.py` warns (N7) when two internal notes for the same account share an audience.

The CSM's note is a fact: the fact sheet lists it (kind `csm_note`, source `csm_note`, record id and date). A short quote from it is allowed under the 40-word limit, but it must sit next to the words "reported in the CSM's note" (or the label "not a customer quote") and is never attributed to the customer (check N8).

Rules:
1. `audience` is `ae`, `support`, `marketing` (same rules as `ae`) or `self`, as the playbook says (see its "Internal tasks": who is told). Commercial play on a partner-led, distributor or unknown channel: the note or the checklist says to align with the partner first.
2. The note (everything above "Your next steps") is 150 words at most: what happened with the evidence record id and date; why it matters now (renewal date and days to renewal from the fact sheet, when relevant); the one ask; "By when:" line only if the playbook or fact sheet gives a date or timing; when none is available, leave the "By when" line out entirely and never write "no date given" (draft_checks warns N6 if the phrase appears). Plain text. Quote a customer at most 40 words.
3. "Your next steps" is a checklist of three to five lines, from the playbook's internal tasks and steps for the CSM. It follows the note in the same file and is for the CSM, not the colleague: the CSM's ready page (scripts/ready_view.py) shows it apart, under "Your checklist", and the CSM forwards only the note. So the note itself is written TO the colleague ("Dana, ...") and asks them for one thing; it holds no checklist box and no pack code (A-11, act-..., check N11 fails both), and never gives the colleague a task that is the CSM's ("open the CTA, owner you" belongs in the checklist, worded for the CSM). Each checklist line says whose task it is when it is not obviously the CSM's ("Ask Dana to ...").
4. The fact-sheet rule stands: every figure, date, ticket number and record id comes from a fact in `facts_used` (a signal fact carries its record ids and dates) or, in the checklist only, from the playbook. Facts marked NOT customer-safe may be used here, since the reader is internal; list each by id.
5. Never promise price, discount, term or roadmap date to the customer, and never imply one. The promise-word check (`drafts.promise_phrases` in `config/company.json`) is a FAIL in a customer draft, exactly as above. In an internal note it is a WARN (D11) that the verifier judges, because a note to a colleague may need to say that no price was discussed. The verifier fails an internal note that proposes or implies a promise of price, discount, term or roadmap date to the customer. Still banned in a note: any claim about or criticism of a competitor, another customer's name.
5c. Customer copy uses absolute dates ("by 22 Mar 2027"), never a relative day count ("in 128 days"): a relative count goes stale while the draft waits to be read or sent. Day counts stay in internal notes and the prep sheet, copied from the fact sheet.
5b. Never state that something has NOT happened ("no price, term or discount has been discussed", "nothing agreed") unless a fact-sheet fact says so. Otherwise write it as a point for the CSM to confirm, or leave it out. draft_checks warns (N9) on "no price|discount|term ... discussed|agreed|promised" in any draft or note, and the verifier fails an unsupported one. For a renewal play, pick the playbook step by the days to renewal on the fact sheet; when a step's date has already passed (a T-90 step with 31 days left) say it is already due, never that it is upcoming.
5a. Facts the sheet may carry for a note: the id and date of a call a signal cites (kind call), the timeline record behind a bounced-email or champion-left signal (kind timeline), the chosen play's internal-task timings as "playbook" facts (e.g. "CTA due in 7 days"), and "Renewal term type" (final year, or a contract anniversary that is not the end of term, or "not available"). State only what these say. Never call a date "the renewal" or "end of term" unless the Renewal term type fact says it is; when it says "not available", say so and ask the CSM to confirm.
5b. A person named in a note (the AE, a contact, the contact who left) comes from a fact on the sheet, and that fact is listed in `facts_used` (check D21). A name that is on no fact fails. Use the AE fact when you address the AE by name.
5c. A competitive-defence note to the AE includes, when the fact sheet has them, the open support pain (the open ticket facts: id, opened date, subject) and the discovery question the playbook gives (the "Discovery question for the CSM" fact). A support-escalation note names each open P1 or P2 ticket with its opened date and subject. A note about a contact who left gives the last-activity date as the last-activity date; the date they were marked as left only if the fact sheet has it, otherwise "not available".
6. `python3 scripts/draft_checks.py <note.md>` runs the checks that still make sense and lists the customer-only ones it skipped. Fix every FAIL. Do not run make_send_request on it.

## Your next steps in the plan

Every plan file, whatever its outcome (customer draft, internal note, no contact), opens with three lines: "Recommendation:", "Why:" and "What you do now:" (one sentence each), and ends with "Your next steps": three to five lines for the CSM from the playbook's "Steps for the CSM" and "Internal tasks". Mark every internal-only line "[internal]" the same way.

The three most likely mistakes:
1. A number in the body that is not on the fact sheet, or is on it but whose fact id is missing from `facts_used`.
2. Writing to the most senior contact when the ask is an admin task.
3. Filling space. If there is one true, useful thing to say, say it in 80 words and stop. If there is none, write no draft.

## Trend facts
When a trend file exists the fact sheet ends with facts of kind `trend`, each with both dates written out, for example (invented figures) "Live share was 90.1% on 21 August 2026 and 78.0% on 13 November 2026 (13 snapshots)." Health score and ticket-count trends are not customer-safe. A trend word ("steadily", "consistently", "trend", "month over month", "has been falling") is allowed only when a trend fact is listed in `facts_used`; check D21 fails the draft otherwise. Without a trend fact, state today's figure and nothing about direction. Never say what a closed task achieved.

When a confirmed win exists for the account the fact sheet also carries facts of kind `win` (after the trend facts), one per figure with dates written out, for example "The low was 67.8% on 19 September 2026." They are the figures to quote for good news; live share and unit counts are customer-safe, and so are the W-03 ticket counts per period (the customer's own counts, each with its end date); NPS, general ticket trend facts and anything about a task are internal. When the account has no open tickets the sheet says "Open tickets: none on record (as of <date>)"; with no ticket export it says "Open tickets: not available (no ticket export)": never write "none" for the second. Open tickets appear as not-customer-safe facts (priority, opened date, subject, contact role): read them before writing. A win is held when the account has an open P1 ticket, a confirmed risk of medium or higher today, or an orange or red risk band. A win fact also satisfies a trend word (D23).

## Wins
A win message (plays momentum-recognise, deployment-milestone, support-win) states the dated readings from the fact sheet, may say it is good to see, and may ask what helped. It does not thank anyone for the change and does not say who or what caused it: no "thank you to your team", "because of", "thanks to the company", "fixed" or "led to". A thank-you for something the customer did that is on record (a reply, a meeting) is fine. The two readings are facts; the cause is not. Hold a win when the account has an open P1 ticket, a confirmed risk of medium or higher today, or an orange or red risk band; hold the unit wins (W-01, W-02, W-06) also while an open adoption action of medium or higher is open on the account; hold any win while its `raise_with` contact has an open P1 or P2 ticket they raised (good news to someone waiting on a fix reads badly); hold W-04 when the renewal is 0 to 90 days away. State the reading, never "fully live" or "full": "Live share in the core product has reached 96.0%". When the win has a `follow_up`, also write that internal note to the AE. For W-04 the NPS comment is a fact too ("NPS comment on record (<date>): ...", "NPS comment: none on record" or "NPS comment: not available (the export has no comment field)"): never write that no comment exists unless the sheet says "none on record". The advocacy-ask play is commercial and never automatic: a person sends it, after the AE and marketing know. The recipient of a win is `raise_with` in actions/queue.json; when it is null (with a `recipient_note`) there is no contact on record, so write an internal note to the CSM (audience `self`), not a customer email. The success-story, headroom-plan and qbr-win-story plays are internal notes; headroom-plan never carries a price, quantity or discount.

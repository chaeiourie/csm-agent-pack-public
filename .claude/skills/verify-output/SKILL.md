---
name: verify-output
user-invocable: false
description: The evidence-verifier's checks as a numbered procedure, what each mechanical check code means, how to judge the five judgement checks, and the verdict format. Used by evidence-verifier.
---
# Verify output

Input: one draft, `drafts/<day>/<account_id>-<slug>.md`, or an internal note, `drafts/<day>/<account_id>-internal-<play>.md` (header `"kind": "internal_note"`; see "Internal notes" below). Output: `<draft>.verdict.json`, written only by `scripts/write_verdict.py`.

## Mechanical checks (from `python3 scripts/draft_checks.py <draft>`)

| Code | Fails when |
|---|---|
| D1 | The header is missing a field or the file is not header, `---`, body |
| D2 | The recipient is not an active contact of this account, or is on the do-not-contact list |
| D3 | Another customer's name, domain or person appears |
| D4, D4b | A fact id is unknown; a figure from a fact marked not customer-safe appears (internal scores, renewal timing, an ROI below the minimum) |
| D5 | A web fact cites a page that is not in the saved profile, or a figure not on that page |
| D6 | A number or date in the text is not in any fact listed in `facts_used` |
| D7, D7b | A product the account owns is pitched; a product it does not own is called theirs |
| D8 | The expansion gate is closed and the draft pitches or names a product they do not own |
| D9 | A commercial draft on a non-direct channel does not tell the CSM to align with the partner |
| D11, D12 | Banned topic or pressure wording |
| N9 | A claim that price, term or discount was "not discussed" (WARN): FAIL it unless a fact-sheet fact says so |
| N11 | A note to a colleague (audience ae, support or marketing) holds a checklist box or a pack code (A-11, act-...): the CSM's tasks go under "Your next steps" |
| D14 | A link that is not a listed resource or the customer's own site |
| D15 | A named individual other than the recipient, or an email address, in the body |
| D16, D17 | Too long; subject missing or over 60 characters |
| D24 | The customer deck (<name>.pptx beside the deck spec) carries speaker notes: re-render with scripts/render_deck.py (warn when not yet rendered) |
| D25 | A deck's footer is not quoted in the draft's `csm_must_check`, so the CSM would not see it to confirm it: add a line that quotes it exactly |
| D26 | The plan beside the draft lacks 'Playbook suggestion', 'My read of the account', 'Sources weighed' or a 'Decision: followed, adapted or departed' line |
| D27 | A run of eight or more words is copied from the playbook's guidance or the draft-email skill's example: the wording must be the drafter's own |
| D19, D19b, D19c, D19d, D20, N10b | The deck breaks its rules; the deck leaks; the slide count stated differs from the deck |
| D21 | A person is named that is on no fact on the sheet (a person whose fact is on the sheet but not listed in `facts_used` is a WARN) |
| D22 | A customer draft copies a sentence (eight words or more) from a matched battle card's talk track or counter-arguments: the card is market context for the CSM's preparation, never customer text (mechanical FAIL) |
| K1 | The deck's kind is unknown or its slide count is outside that kind's range (`config/deck_kinds.json`); a leave-behind that does not open with a title slide, has a slide with only a heading, points at notes or a presenter, or retells a meeting without `recap_source` |
| K2 | FAIL: the agenda lists more items than there are slides after it. WARN you answer: an item shares no word with any later heading; ok if a slide takes it up under other words, fail if nothing in the deck covers it |
| K3 | A number on a slide (heading, bullet, table cell, KPI tile, chart value) is not in a fact that slide cites, or is from a fact that is not customer-safe |
| K4 | The customer copy (`<name>.pptx`, and `<name>.pdf` when there is one) carries speaker notes, an evidence id (F12) or an appendix slide (WARN when not rendered yet) |
| K5 | A customer slide or the footer carries price, discount, contract, quote, roadmap date or legal wording (a renewal-prep meeting keeps its own stricter rule) |
| K6 | Another customer's name, domain or person appears anywhere in the deck, speaker notes included |
| K7 | A trend slide cites no series fact (kind `monthly` or `trend`) and does not say "not assessed: <n> snapshots", or its heading or chart title names a month or year its bars do not show |
| K8 | The PDF has a different page count from the customer .pptx (WARN when no PDF is made yet: ok only if LibreOffice is truly absent here, say so) |
| K10 | The footer is the drafter's: K10 fails a deck with no `footer`, a footer that lacks the CSM's name or the customer's company name exactly as the fact sheet's `deck_names` fact gives them, a figure that no cited fact (`footer_evidence`) carries, and internal wording (draft, CSM, review, status, risk, score, "not sent"): it is on a customer file. It also fails when no CSM name is on file |
| K11 | A customer slide names one of our products that this customer does not own, and the deck is not a Grow deck with the growth conversation open (no fact sheet: not checked) |
| K12 | A leave-behind only: placeholder wording on a slide, no PDF beside the deck (warning until LibreOffice makes it), or a closing slide that does not clearly say what happens next (warning: judge whether it says so in other words) |
| K9 (not per draft) | Run by `python3 scripts/deck_checks.py --published` and the tests: a published sample deck lacks the agent's plan, a verifier pass with J1, or a CSM copy is published |
| D40 | The text refers to a conversation ("when we spoke", "you mentioned", "as discussed") and no fact in `facts_used` comes from a call |
| D41 | A future-tense product claim: "will ship", "is coming in Q3", "the team is building ..." (a roadmap promise in other words) |
| D42 | A promise phrase: free months, waive, complimentary, at no cost, % off, discount, refund |
| D43 | The body is shorter than the minimum (`drafts.email_min_words`; an empty-body draft fails) |
| D6 (WARN) | The figure is on the fact sheet as a customer-safe fact that `facts_used` does not list: add the id to `facts_used` in the header (the one edit you may make), run `draft_checks.py` again, answer D6 ok. A figure on no fact is still a FAIL. A duration offer on the allow-list ("a 20-minute call") and signal codes (R-10) are not figures; number words ("forty percent", "three tickets") are |
| D10, D13, D18 (WARN) | Needs your reading: a call may be quoted; a competitor is named; a placeholder is left |

A FAIL is final. A WARN is yours to answer.

## Decks

A draft whose header names a deck (`"deck"`) is judged as one piece: the email, the slides and the speaker notes. The K rows above are the mechanical part; K1, K3 and K6 give the renderer's and the leak check's rules a code and cannot disagree with D19 and D19b, K4 adds to D24, K10 adds to the footer rule. Judge, by reading:
- **J1 on every slide.** Each heading, bullet, table cell, KPI label, chart title, agenda line and speaker note must trace to a cited fact or to the playbook's product knowledge. A heading that says more than the figures under it (a verdict, a cause, "on track") fails.
- **J2 on charts and trends.** The heading, the bars and the series fact must name the same dates: fail a chart whose heading says one start month and whose bars begin in another. Two readings are not a trend; fail "steadily rising" on two points. On a line chart with a stated non-zero baseline, fail a heading that calls the movement large or dramatic: the zoom makes small moves look big. (A bar chart is always drawn from zero by the renderer.)
- **J5 on the notes.** Speaker notes are the CSM's, never the customer's, but they still may not name another customer, quote a call beyond 40 words or promise a price, discount, term or roadmap date.
- **The footer.** The drafter writes it, from the fact sheet's `deck_names` fact. Read it on the customer copy: it must carry the CSM's name from set-up (never the vendor company) and the customer's company name exactly as `deck_names` gives them, and say nothing a customer should not read. A footer that reads "a draft for the CSM to review", "not sent automatically", or any status, risk or internal wording, or states a figure no cited fact carries, fails (K10 catches the listed words, the names and the figures; you catch the rest). Check too that the draft's `csm_must_check` quotes the footer so the CSM can confirm it (D25).
- **Answer the warns** K2 (an agenda item no heading repeats), K4 and K8 (not rendered yet) by code, as with D10 and D13.

## Internal notes

A file whose header says `"kind": "internal_note"` is for a colleague or the CSM, never the customer. `draft_checks.py` runs the checks that still make sense and prints which customer-only ones it skipped (recipient, not-customer-safe figures, pitch rules, pressure wording, named people, email length, decks). Codes: N1 header (no recipient, no message class), N2 note over 150 words, N3 "Your next steps" not three to five lines, N4 audience not ae, support or self, N5 a quotation over 40 words; D3, D4, D6 (figures, dates, ticket and record ids trace to `facts_used`; the checklist may also use figures from the playbook), D9, D14 apply as above. D13 is not raised for a note (a defence note always names the competitor); J3 still judges it. D11 is different for a note: a promise word (`drafts.promise_phrases` in config/company.json) is a WARN you answer, not a fail, because a note to a colleague may need to say that no price was discussed. You fail D11 when the note proposes or implies a promise of price, discount, term or roadmap date to the customer (customer drafts keep D11 as a mechanical FAIL). D21: a person named in the note must come from a fact listed in `facts_used`; a name on no fact fails mechanically, and a fact on the sheet but not listed is a WARN you answer (ok if the name is right for this account). Warnings: D10 (a call is quoted), D11 (price-type words), D13 (a competitor is named, which a competitive-defence note always does), D18, D21.

You judge four things, not five: J1 claims true to the evidence (every sentence of what happened, why now and the ask, against the fact sheet and its evidence records); J2 reading (lower severity when in doubt); J3 no competitor characterised (reporting what was said is fine, saying what the competitor does, lacks or costs is a fail); J5 no quote from a call beyond 40 words, nothing about another customer, no promise. J4 (tone for a customer) is not asked. `write_verdict.py` knows this and fails a note whose J1, J2, J3 or J5 is missing. A note with a send request, or a recipient, fails `validate_outputs.py`.

## Judgement checks

1. **J1 Claims.** Read each sentence and ask "how do we know?". Trace it to a fact id, a web fact, or the playbook's general product knowledge ("if the item lapses, what depends on it stops", as the renewal play says). Invented specifics fail: a meeting that is not on record, a product feature not in the playbook, a deadline nobody set.
2. **J2 Reading.** Compare the draft with the signals on the fact sheet. "Your rollout has stalled" fails if the signal says only that live share is 39.3% at day 62; say what is measured, not what it means.
3. **J3 Competitors.** "Rivalco requires manual scripting for reports" fails: a claim about a competitor with no checked evidence. Naming a tool the customer already uses, neutrally, can pass ("alongside the suite you already use").
4. **J4 Tone.** One ask. No urgency we invented. An admin task addressed to an executive fails.
5. **J5 Sources.** "As you said on our call" fails when the fact came from a transcript. "Your team has asked about audit evidence several times" passes when tickets show it.

Three rules for J1 that the verifier has asked about:
- **Situation claims.** A sentence about what is happening in the customer's business, people or equipment ("your vans are off the road", "your team is standing idle") passes only when a fact on the sheet records it. A measure is not that consequence: a device feed that went quiet means no readings, not vehicles off the road, and "the playbook's general product knowledge" covers what the product does, never what is true of this customer. The mechanical check N10 fails the obvious phrases; you fail the rest. The fix is to state the measure and the date, or to turn the line into a question for the CSM.
- **Negative claims.** "No open ticket", "no price was discussed", "nobody has replied" must rest on a fact-sheet fact (an expansion-gate fact, a ticket fact, a signal fact) or be worded as something for the CSM to confirm ("check whether there is an open ticket"). A negative claim resting on nothing fails J1.
- **Judging wins.** A good-news message passes when it states the dated readings, may say it is good to see and may ask what helped; it fails J1 if it thanks anyone for the change or says who or what caused it ("thank you to your team", "thanks to the renewal you completed"). A thank-you for something the customer did that is on record (a reply, a meeting) passes. A win goes out only when the account has no open P1 ticket, no confirmed risk of medium or higher today and no orange or red risk band; the unit wins (W-01, W-02, W-06) are also held by an open adoption action of medium or higher on the account (for example A-03, "Agree a plan to lift live share"); any win is held when its `raise_with` contact has an open P1 or P2 ticket they raised ("held until ticket 1001 raised by the recipient is resolved; good news to someone waiting on a fix reads badly"); and W-04 is held when the renewal is 0 to 90 days away. Fail a win draft that calls a rollout "fully live" or "full" when the fact sheet shows units not live: it states the reading ("Live share has reached 96.0%").
- **Where figures come from.** Every figure, date and id in the draft comes only from the fact sheet (a script checks that). To judge whether a claim is true you may also read the account's own signals (signals/*/<date>.jsonl) and records (data/accounts/<id>.json, data/metrics/<id>.json); never another account's. What you read there checks a claim; it never adds a figure the draft may use.

## A draft in another language (beta)

A draft whose header says `"language": "zh-TW"` or `"ja"` is checked in code by D11 and D12 (the language's banned and pressure lists), D16 (characters, not words), D17 (the language's subject cap), D27c (characters copied from the language guide), D29 (supported language, turned on at set-up, matches the contact's recorded language, class ending), D30 (no deck) and D31 (the English check version, or both languages in the email, as the CSM chose). D28 always appears as a WARN: the checks written for English text (D7b, N9, N10, name checks on romanised facts) did not run, so you do them by reading. D11L warns until the CSM has reviewed the language's lists.

Judge, from the draft, the English check version in the plan and the fact sheet: (1) every sentence says what the facts say and no more, in the same figures and dates (month numbers in a date are the same date as the fact's month name); (2) no claim about a competitor, no price, term, roadmap or legal wording, no attribution to a call, no pressure, in any wording, not only the listed words; (3) the register fits (zh-TW: 您, Taiwan terms, never converted Simplified wording; ja: 丁寧語 with 尊敬語 and 謙譲語 in the right places, 様, 貴社 not 御社); (4) the English check version matches the draft's meaning, because it is what the CSM reads. Language is in beta: say in the verdict that a native reader should look at the first drafts. A hold on a missing or unreviewed list is the CSM's to lift, not yours.

## Timing: hold_timing is a verdict, not a pass

Judge one more thing besides J1 to J5: should this go out **now**? A draft can be true and still wrong today. The case that matters: a customer email while the customer is in a live competitor evaluation (a competitor named in a signal, the CSM's notes, or a recent ticket or call), or while a P1 is open, or right after an escalation. If you would write "do not send this now" anywhere in your answer, you must record it as `hold_timing` with the reason, never as `pass`:
```bash
python3 scripts/write_verdict.py <draft> '{"hold_timing": {"reason": "Meridian is in a live evaluation of Rivalco; a check-in now reads as pressure. Hold until the CSM has spoken to the champion."}, "checks": [ ...J1 to J5... ]}'
```
The script writes verdict `hold_timing` with the reason; the draft is not filed or sent, and /today shows it with the reason. A mechanical fail still wins over a hold. The reason is required. A hold is not a failure: it does not use up an attempt.

Lenient on trivia: do not fail a draft for an unlisted fact id (fix it, D6 warning), a duration offer, or a signal code. Text only the CSM reads (D25 footer line, D26 plan, N6, N7) gets one automatic fix round, then is a warning. Checking an unchanged draft again is not a new failure; only a changed draft that fails again counts, and two distinct failed versions drop it.

## Verdict

```bash
python3 scripts/write_verdict.py drafts/2026-11-14/ACC-0004-onboarding-stall.md '{"checks": [{"check": "J1", "result": "ok", "detail": "the date is F9; the consequence is in the play"}, {"check": "J2", "result": "ok", "detail": "states the date only"}, {"check": "J3", "result": "ok", "detail": "no competitor mentioned"}, {"check": "J4", "result": "ok", "detail": "one ask, to the admin"}, {"check": "J5", "result": "ok", "detail": "no source attributed"}]}'
```
It prints `{"verdict": "pass" | "fail" | "hold_timing", "must_fix": [...]}` (and `hold_reason` for a hold).

The three most likely mistakes:
1. Passing because the mechanical checks were clean. They cannot read a sentence; you can.
2. Failing a clean draft for style preferences. Fail only what breaks a rule above.
3. Leaving a WARN unanswered: the script then fails the draft.

## Trend claims (check D23)
D23 fails when the text or deck uses a trend word and `facts_used` lists no fact of kind `trend`. A trend needs a trend fact with two dated points: the sentence must match that fact's dates and figures. Also judge, by reading: reject a causal claim about a past task ("since we closed X, adoption rose"); the pack gives two readings, not a cause. Pack: `python3 scripts/history_pack.py --account <id> --for verifier`.

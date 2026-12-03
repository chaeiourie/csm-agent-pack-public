---
name: risk-triggers
user-invocable: false
description: What each risk trigger means, how the score is built, and the context classes for keyword hits with worked examples of each. Read before reviewing risk candidates.
---
# Risk triggers

Points, decay and bands live in `config/company.json` under `risk`. `scripts/compute_risk.py` applies them. You never add points; you classify and confirm.

Every number below (points, decay, windows, bands) is read from `config/company.json`, not from this file. Where a row names a window or a share, the key is in brackets; read the value there and use it in your wording.

| ID | Fires when | Points | What can explain it |
|---|---|---|---|
| R-01 | A competitor is named by the customer as something they are evaluating or moving to | `risk.triggers.R-01.points` | Named by us; named as something they left; a feature question |
| R-02 | Bundling or consolidation pressure (a named suite, "already included", "single vendor") | `risk.triggers.R-02.points` | A passing mention with no decision attached |
| R-03 | Budget pressure stated by the customer | `risk.triggers.R-03.points` | A general remark about the economy |
| R-04 | Champion or executive sponsor marked as left, or their email bounces | `risk.triggers.R-04.points` | A CSM note naming the successor |
| R-05 | White glove: no contact for longer than `risk.no_contact_days_white_glove` days. Scale: active share of live units under `risk.scale_silent_active_pct` | `risk.triggers.R-05.points` | Seasonality note; a planned pause in csm_notes |
| R-06 | One or more open high-severity adoption signals (flat, however many) | `risk.triggers.R-06.points` | Nothing: it mirrors the adoption file |
| R-07 | `risk.p1_count_90d` or more P1 tickets in 90 days, an open P1, or a ticket open over `risk.ticket_open_days` days | `risk.triggers.R-07.points` | A note that the ticket is parked at the customer's request |
| R-08 | Latest NPS in the detractor range (`risk.nps_detractor_max` or below) | `risk.triggers.R-08.points` | An old response already followed up in the timeline |
| R-09 | Final renewal inside `risk.renewal_window_days` days with no renewal opportunity or conversation on record | `risk.triggers.R-09.points` | A note that the AE is handling it outside the system |
| R-10 | Customer asked for a contract copy, termination terms, a data export or a true-down | `risk.triggers.R-10.points` | An audit or procurement routine stated in the request itself |
| R-11 | The customer is being acquired, is merging, or has a new senior owner of the area the product serves | `risk.triggers.R-11.points` | The customer is the acquirer (that is growth: expansion-scout's E-05) |
| R-12 | A brief item with test replace or reduce names a competitor on the account, and that competitor competes with a product the account owns | `risk.triggers.R-12.points` | General vendor news rather than a competing capability: downgrade. If the account owns nothing the vendor competes with, the script marks it market context and it scores nothing |
| R-13 | A change at our company or on a platform we build on affects a product the account owns | `risk.triggers.R-13.points` | Nothing |

Status follows the class: evaluating and replacing are confirmed; coexisting is confirmed for R-02 only; unclear is downgraded; migrated_from, mentioned_by_us, negated, platform_capability_question and growth_event are dismissed.

Bands are in `risk.bands`. A band changes only after `risk.band_confirm_runs` consecutive runs in the new band. Linked signals (`related`) score once, at the highest member. One anniversary of a multi-year deal is not a renewal; the script reports it as a note, not as R-09.

## Context classes for keyword hits

| Class | Meaning | Scores |
|---|---|---|
| evaluating | The customer is weighing the alternative, or says someone is asking them to | full |
| replacing | The customer has decided to move | full |
| coexisting | Both tools stay; the question is how they work together | R-02 only |
| migrated_from | The competitor is something they left | nothing (good news) |
| mentioned_by_us | Only one of our own staff said the word | nothing |
| negated | The customer says they are not doing it | nothing |
| platform_capability_question | A question about what the platform's own features do | nothing; education |
| name_clash | The word is the same as a watched name but is not the vendor: a place, a person, a product feature, a common phrase | nothing; dismiss it |
| growth_event | R-11 only: the customer is the acquirer, or is opening or expanding | nothing; the expansion-scout picks it up as E-05 |
| unclear | You cannot tell | a reduced share (`risk.context_class_factor`); flagged for the CSM |

Example (invented): the company is "Ourco", it sells a work-management product "Ourco Core" with an add-on "Ourco Extra", and its watched vendors are "Rivalco" and "Otherco". Your own names are in `config/company.json`; never use these in a real signal. Each line is what was said, then the class.

- "We already pay for a big suite, so we're looking at whether Rivalco can just do this too." evaluating
- "My director is asking why we don't just use Rivalco like the other department." evaluating (pressure from above counts)
- "Finance asked why we are paying twice. I'm putting a comparison together." evaluating
- "The board approved the move to a single vendor; we go live in April." replacing
- "We've signed with them for this from next quarter." replacing
- "Procurement has given notice on the scheduling tool." replacing
- "Rivalco stays for the other team. Can Ourco Core send job status to it?" coexisting
- "We use Otherco on everything; how does that sit alongside Ourco Extra?" coexisting
- "The other department is on the suite and that isn't changing; our team stays with you." coexisting
- "We moved off Rivalco in June and haven't looked back." migrated_from
- "We used to use Otherco before the merger." migrated_from
- "Back when we were on Rivalco this took a week." migrated_from
- Sales Engineer (Ourco): "Some customers compare this with Rivalco." mentioned_by_us
- CSM (Ourco): "Is anyone pushing consolidation on you?" (customer: "No.") mentioned_by_us for the keyword, and the answer is negated
- CSM (Ourco): "Unlike Otherco, this works offline." mentioned_by_us
- "We're not looking at anything else." negated
- "There's no budget cut on our side, thankfully." negated
- "Nobody here is talking about consolidating." negated
- "I read that our CRM now has this built in. Does that mean we wouldn't need Ourco Extra?" platform_capability_question
- "Does the platform's own automation replace Ourco automation rules?" platform_capability_question
- "Is that built into the platform now or do we still need the connector?" platform_capability_question
- "We closed the acquisition of a building maintenance contractor last month." growth_event (they are the buyer)
- "We were bought by a larger group in September." evaluating for R-11 (they are the one acquired: a real change)
- "The Rivalco Hill office is closing at the end of the month." name_clash (a place; the script may hint it when a place word such as Hill, Street, Road or Park follows the name)
- "Our new meeting room on Otherco Street has no projector." name_clash
- "Take the Rivalco exit on the ring road and turn left." name_clash (a road sign, not the vendor)
- "Rivalco from procurement joined the call." name_clash only when the record shows it is a person's name; with no such sign take unclear
- "Ha, maybe we should just give everyone a paper form." unclear (a joke)
- "If Rivalco ever got good at offline work, who knows." unclear (hypothetical)
- "Someone mentioned Otherco at a conference." unclear (no intent stated)

The three most likely mistakes:
1. Scoring a word instead of a sentence. Read the lines either side before choosing.
2. Treating "mentioned by us" as customer interest because the customer replied. Classify what the customer said, not what we said.
3. Choosing `evaluating` when unsure. When two classes genuinely fit, take the one that scores less and say why in `judgement_reason`. This is for ambiguous wording only.
   It never applies to an explicit exit, notice-period, data-export, contract-copy or budget-cut statement ("the termination notice period", "how we export our data
   if we leave", "cash is tight and we may cut our user count by half" are `evaluating`, not `unclear`), nor when the doubt comes from text flagged X-INJECTION
   (hold the pre-review severity and ask the CSM to confirm with the customer). The worked counter-example (CLAUDE.md, Always 6): a customer asking for the notice period and a data export; five reviews proposed Yellow by this rule; the
   correct reading is an exit request, at least Orange. The score has a floor for it (an R-10 that names a notice period, a data export or a contract copy is never below Orange)
   and an open R-03 or R-10 gates expansion on the account whatever its band.

## Further rules

1. **A brief item never scores alone.** An R-12 adds points only on an account that also has a scoring R-01, R-02, R-03 or R-10: something the customer said. Otherwise the scorer withholds it and says so in the band line. Still review it: confirm, downgrade or leave it as context. You do not need to work out whether it will score.
2. **A downgraded signal scores at the downgraded factor, a confirmed one in full** (`risk.context_class_factor`), for every non-keyword trigger including R-12. Only a candidate the script marked "Market context only" (`scores: false`) is never scored.
3. **"We are evaluating dropping <a product we own>"** is class `evaluating`, even when no replacement is bought yet: the competitor already in place is the replacement. "Replacing" is for a decision already taken.
4. **Renewal urgency is the script's job.** Customer words (R-01, R-02, R-03, R-10) weigh more when the final renewal is inside the window (`risk.renewal_urgency`). Do not raise severity yourself for a close renewal.
5. **`brief_support` on an R-01 or R-02 candidate** lists this week's brief items about the vendor the customer named, including cards with no tests. Keep the field. It is preparation for the CSM and adds no points. If the same account has an R-12 on that vendor, link the two with `related`.
6. A vendor whose name is an ordinary word is matched with its capital letter only (a coined name such as "Rivalco" is matched in any case; a name that is also an ordinary word, such as "Junction", is matched only as written, so "junction table" does not hit). The names to match this way are `exact_case_aliases` in `config/company.json`. If a hit on such a word is plainly the ordinary word, class it `negated`.
7. One customer statement about evaluating a competitor stays visible for a while as its points decay (`decay_days`); do not re-confirm it to keep it alive.
8. **A brief item that corroborates the customer's own words** (an R-12 linked by `related` to a scoring R-01, R-02, R-03 or R-10) adds a share of its points (`risk.brief_corroboration_factor`) on top of the linked group. The script does this. Link only when the brief item is about the vendor or pressure the customer actually named.
9. **Downgrade an R-12 when the customer's own words limit the vendor to something else** ("Rivalco runs the warehouse team, our team stays"; "Otherco is for back-office only"): the vendor is present but not competing for what they own. General vendor news is the other reason to downgrade.
10. **"X is the incumbent and the roadmap assumes a single vendor"** is R-02 class `evaluating` when the customer owns a product X competes with: consolidation pressure aimed at something they bought from us.
11. **Candidates from the CSM's note** (`evidence.source = csm_note`, label "reported in the CSM's note, not a customer quote") cover R-01 to R-04, R-07, R-10 and R-11. They run on the use-case fallback ("from the CSM's notes only", with a reduced confidence), are always read by the standard analyst, and keep the trigger's normal severity: the weaker evidence shows in the label and the confidence cap, not in a lower severity. Downgrade one only when the note is ambiguous. Class them as you would a transcript hit, and say in the reason that the source is the CSM's report. A CRM note (`evidence.source = crm_note`, a deal description written by our own colleagues) is handled the same way, with its own label.
12. **A renewal candidate with no opportunities in the file** (R-09, "no renewal record in this file: confirm the renewal conversation has started") is raised at the existing renewal gates, severity low, never scored. It asks the CSM to confirm; it never claims a renewal motion is missing.
14. **R-04 from text** (a ticket, timeline entry, call, CSM note or CRM note says the champion or sponsor left): the row carries the source label. Keep it high and confirmed when the text says they left; downgrade only with a doubt you state. A contact list that still shows them as active does not make the text wrong. Contact status words are compared without case or spaces ("active" is active).
15. **R-07 when the ticket export has no status column**: the row says "open or closed: not available". Do not write "open" or "still open" about those tickets.
13. **"Market context only" R-12 rows** are brief cards that relate to the account but have no test that fits a risk. They are info, never scored, and the script confirms them.
14. **A note-review row (`X-NOTE`)** is a CSM note that matched no keyword, raised so a reader sees it. Short notes are often the ones that matter ("Quiet since August.", "Mentioned a promotion from a rival." on an account listing a watched vendor). Read it with `account_context`, then re-file it under the trigger it shows (new row, that trigger's normal severity, the reduced confidence the script sets for notes, label "reported in the CSM's note, not a customer quote", `from_candidate` = the X-NOTE signal id, context class for keyword triggers) or dismiss it with the reason "no risk language in the note". Unsure between two readings: the lower severity, doubt recorded. It is never scored itself and never confirmed as it stands.
15. **A re-filed row scores as its new trigger.** The X-NOTE row carries `"scores": false` because the note itself is never scored. The new row you write when you re-file it carries no `scores` field. `validate.py` rejects one that does; the scorer ignores the flag on a row with `from_candidate`, as a second guard.

## History and trends
A trend candidate is **shadow**: context for you, not scored, and it never changes a score, a band or a severity. Read it only in the pack: `python3 scripts/history_pack.py --account <id> --for risk`.

| Id | Fires when |
|---|---|
| T-04 | Divergence: the health score is rising or flat while live share or active share is falling |
| T-05 | Ticket rate rising across each of the last 3 buckets |
| T-06 | Touch gaps widening across the last 3 gaps |
| T-07 | Licence step: licensed count fell (risk) or rose (expansion) between two snapshots |
| T-09 | Deal slipping: a close date pushed later twice or more, or a stage moved backward |

Use one as supporting evidence only in a signal you already have reason to write. Example (illustration): R-03 fires on a ticket pattern and the pack shows T-05; add both dated points as evidence and say "the ticket rate also rose in each of the last 3 periods". Severity unchanged.
Leave one alone when nothing else fires. Example: T-06 shows widening touch gaps and no R-trigger fired. Write no signal; list it under "trend context" in your summary.
Recurrence is a reason to keep severity, never to lower it.

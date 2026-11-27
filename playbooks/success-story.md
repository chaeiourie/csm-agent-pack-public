# success-story: A closed task that paid off

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
W-05

## Goal
Give the CSM and marketing a short story with dates and the two readings, without a cause.

## Check first
- The task, its close date, and the two readings (at close, about eight weeks later) on the fact sheet.
- Whether the customer has said anything about it in their own words; quote only what the record holds, within 40 words.
- Whether this customer has a policy on being named; marketing needs it.

## Steps for the CSM
1. Write the story in five lines: the task, who did it, the close date, the two readings, what is next. What fills {{topic}}: the win facts' readings, with dates, copied as written.
2. Say "two readings, not a cause" in the note.
3. Send it to the CSM's own queue and, as an internal note with audience marketing, to marketing; offer the customer only a thank-you for something on record that they did (a reply, a meeting), never for the change.

## Internal tasks
- Timeline entry.
- Internal note to marketing (audience marketing; the same rules as an AE note: facts from the fact sheet, no customer-facing promise).
- The CSM logs: the readings, the date, who received the story.

## Draft template
An internal note, never sent to the customer. Use only facts from the fact sheet; leave out any line you cannot evidence.

```text
Subject: Success story: {{account_name}}

What happened: {{topic}}

Readings: {{live_noun}} on {{date}} was {{pct}}. The second dated reading is on the fact sheet.

Two readings, not a cause. Nothing here says what produced the change, and it must not be told that way.

Customer permission to use the story: not available until the CSM confirms.

{{csm_name}}
```

## Do not
- Do not claim the task, a feature or {{core_product}} caused the change.
- Do not name the customer outside this note without their permission.
- Do not add figures that are not on the fact sheet.

## Exit condition
The story is with the CSM and marketing, or the win is recorded as not usable with a reason.

# qbr-win-story: Wins in a business review

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
W-01, W-02, W-03, W-05 (as confirmed wins)

## Goal
Put confirmed wins into a business review as dated readings, what the customer did, and what is next.

## Check first
- Only confirmed wins on the account: each has two dated readings or a dated record.
- A win is held when the account has an open P1 ticket, a confirmed risk of medium or higher today, or an orange or red risk band ("resolve the risk first; keep this for the conversation"), or when the person it would go to has an open P1 or P2 ticket they raised (held until it is resolved: good news to someone waiting on a fix reads badly).
- The success-plan outcomes the win relates to.

## Steps for the CSM
1. For each win, write the two dated readings.
2. Write what the customer did, in their words from the record, within 40 words.
3. Write what is next, as a question for the customer.
4. Use the Prove shape from the deck-builder, with the two readings on one slide.

## Internal tasks
- Timeline entry after the meeting.
- The CSM logs: which wins were shown and the customer's reaction.

## Draft template
An internal note, never sent to the customer. Use only facts from the fact sheet; leave out any line you cannot evidence.

```text
Subject: Wins for the review: {{account_name}}

For the CSM: for each confirmed win, give the two dated readings (for example {{date}}: {{pct}}), and what is next.

{{topic}}

Two readings, not a cause: say what changed, never what produced it.

{{csm_name}}
```

## Do not
- Do not claim {{core_product}}, a product change or a task caused a win.
- Do not show a win that is held (open P1 ticket, confirmed risk of medium or higher, orange or red band, or an open P1 or P2 ticket raised by the recipient).
- No renewal pricing in a value review.

## Exit condition
The review is held with the wins shown, or the wins are held back with a reason.

# access-pitch: A ticket pattern ({{pattern}}) without {{addon}}

| | |
|---|---|
| Message type | promotional |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
E-02

## Goal
Show the customer the pattern in their own tickets and offer to explore a fix.

## Check first
- Expansion gate clear (no risk, no open P1, owned products deployed)?
- Is it a pattern, not one incident or one user?
- Is the ROI figure large enough for customer copy (roi.use_in_customer_copy)?

## Steps for the CSM
1. Lead with the pattern, not the product.
2. Offer a short session on how {{addon}} handles it.
3. Tell the AE before any commercial follow-up.

## Internal tasks
- Timeline entry.
- Opportunity note for the AE.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: A pattern in your {{pattern}} tickets

Hi {{first_name}},

Your team raised {{count}} tickets about {{pattern}} over the last three months. I wondered whether that matches what you see day to day.

If it does, I can show you how {{addon}} takes that work off a team. Would a short session be useful?

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Promotional: never sent automatically.
- No price.
- No assumed figure presented as theirs.

## Exit condition
The customer accepts or declines the conversation.

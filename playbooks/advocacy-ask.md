# advocacy-ask: Reference or case-study ask

| | |
|---|---|
| Message type | commercial |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
W-04

## Goal
Ask, with permission only. With a confirmed win in the last 90 days: whether the customer would act as a reference or share a short case study, anchored on that win's dated readings. Without one: a smaller ask only, a short feedback conversation, or permission to quote their own NPS comment if the fact sheet says one is on record. Never a case study without a recent win.

## Check first
- No open risk signal of medium severity or higher on the account.
- The ask is held (not dismissed) when the renewal is 0 to 90 days away: the queue says "renewal in <n> days: check the ask against the renewal first". It is also held by an open P1 or P2 ticket raised by the person it would go to (held until that ticket is resolved: good news to someone waiting on a fix reads badly). Wait for release_when.
- The window is the account's NPS readings of the last 12 months. The latest is not a detractor, and none in the window is. Fewer than two readings in the window: "not assessed: fewer than two NPS readings", and keep to the smaller ask.
- The customer's own policy on references and case studies (a contract clause, a procurement or legal rule), where we know it.
- The AE has been told first and said yes to the approach. Marketing is reached through the AE, never directly: the system has no marketing contact.
- Which tier applies: a confirmed win (W-01, W-02, W-03 or W-05) dated in the last 90 days on the fact sheet is tier 1 (reference or case study). None: tier 2 (the smaller ask). A promoter with no recent win is tier 2.

## Steps for the CSM
1. Today's output is the AE note only. Tell the AE the account, the NPS readings and, for tier 1, the win and its dates; ask the AE to bring in marketing if a case study is wanted. Wait for the AE's reply. When the AE agrees, the CSM logs a timeline note in the CS platform whose subject starts "AE agreed to the advocacy ask" (the next run reads timeline notes, so the drafter sees it in the history pack), then asks for the customer draft with /prep.
2. Check the customer's own policy; if it forbids references, stop and record that.
3. Tier 1: {{topic}} is filled from the win facts on the fact sheet: the two dated readings, copied as written, with their dates. Ask once about a reference or a short written story, easy to decline.
4. Tier 2: no win line. Ask for a short feedback conversation, or, only if the fact sheet has the fact "NPS comment on record (<date>): ...", for permission to quote it. If it says "NPS comment: none on record" or "not available", do not offer to quote. Keep the quote to its recorded words and date; never ask for a case study.
5. A person sends it; nothing here is sent automatically.

## Internal tasks
- Timeline entry.
- Internal note to the AE before any customer contact (audience ae); for tier 1 it asks the AE to bring in marketing. This note is the only output until the AE's yes is logged as a timeline note (subject starting "AE agreed to the advocacy ask"); the customer draft comes on a later /prep run.
- The CSM logs: the tier, who was told and when, the answer, the policy checked, the date of the ask.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: A small ask from {{company}}

Hi {{first_name}},

Option A, with a confirmed win: {{topic}}

Would you be open to talking about a reference or a short written story? It is entirely your choice, and a no is fine. If yes, your own team would approve every word first.

Option B, with no recent win: replace the two lines above with one of the next two, and keep one.

Would you be open to a short conversation about how {{core_product}} is working for {{account_name}}? It is entirely your choice, and a no is fine.

You left a comment in your last survey. May I quote it, in your words, with your team's approval first? A no is fine.

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Never sent automatically, for any account.
- Do not promise anything in return: no discount, credit, gift, term or early access.
- Do not ask while a medium or higher risk is open or the NPS is a detractor.
- Do not ask before the AE knows.
- Do not ask for a case study without a confirmed win in the last 90 days.
- Do not praise the team beyond a fact on the fact sheet, and do not thank anyone for the change.

## Exit condition
The customer says yes or no, or a reason not to ask is recorded.

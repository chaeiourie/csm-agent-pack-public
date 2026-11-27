# score-usage-mismatch: Score rising while usage falls

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
T-04 context, used by an analyst who already has a signal

## Goal
Check the score inputs before trusting either the score or the usage.

## Check first
- The dated score and usage readings on the fact sheet (shadow context only).
- What feeds the score: which inputs are stale, manual or missing.
- Whether usage fell for a known reason such as a seasonal return of {{units}}.

## Steps for the CSM
1. List the score inputs and their dates.
2. Compare each with the usage readings; note which one is out of date.
3. Report the doubt and take the lower severity; do not change a status.

## Internal tasks
- Timeline entry.
- The CSM logs: the inputs checked, which looks stale, the date.

## Draft template
An internal note, never sent to the customer. Use only facts from the fact sheet; leave out any line you cannot evidence.

```text
Subject: Score and usage disagree: {{account_name}}

For the CSM: the score on the fact sheet rose while usage fell, with dates {{date}}. {{topic}}

Before trusting either, check the inputs and their dates. Doubt: the score may be stale or manually set. Nothing here changes a status.

{{csm_name}}
```

## Do not
- Do not change a status or write a signal from this trend alone.
- Never show the score to the customer.
- Do not pick one reading as right without checking the inputs.

## Exit condition
The inputs are checked and the mismatch is explained or recorded as unexplained.

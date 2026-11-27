---
description: Business review outline for one account with evidence for each success-plan outcome. On demand.
argument-hint: <account id or name>
---
Account: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so. Find the account id as in /account-prep.
2. `python3 scripts/fact_sheet.py --account <id>`. Run `python3 scripts/render_playbook.py qbr` and read the account's success_plan.
3. Write drafts/<today>/<id>.qbr.md: outcomes agreed (from success_plan); the evidence for each, or "not available"; adoption trend (live share and active figures from the fact sheet); support summary (ticket counts from data/metrics/<id>.json); what is next; asks on both sides. Every figure carries its fact id. No renewal pricing.
4. If the account has no success plan on file, say so at the top: the review's first job is to agree one (play build-success-plan).
Internal document for the CSM. Create no customer draft.

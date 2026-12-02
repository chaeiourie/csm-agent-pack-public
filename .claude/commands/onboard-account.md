---
description: First look at a newly added account - run ingest and list the gaps in its record for the CSM to fill. On demand.
argument-hint: <account id>
---
Account: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so.
2. The account must already be in the account export (data/inbox/salesforce/accounts.csv or the configured source). If it is not, say so and stop: accounts are added in the system of record, not here.
3. `python3 scripts/ingest.py`, `python3 scripts/compute_metrics.py`.
4. Read data/accounts/<id>.json and data/metrics/<id>.json. List every gap: null sections, values whose *_source says assumed, estimated, derived or minimum, no champion or executive sponsor among contacts, no country, channel "unknown", no success plan, no seasonality note, empty csm_notes.
5. Say which use cases cannot run for this account because of those gaps (state/capabilities.md and the not_available block in the metrics file).
6. Remind the CSM: confirm the segment before anything else. An account wrongly treated as scale could become eligible for automatic email.
7. Offer the onboarding plan: `/prep <account> onboard plan` (.claude/commands/onboarding-plan.md) records milestones, owners, dates, success criteria and the time-to-value target.

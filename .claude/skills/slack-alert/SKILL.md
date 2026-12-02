---
name: slack-alert
user-invocable: false
description: The alert template, the one allowed channel and the daily digest format. Used by systems-scribe.
---
# Slack alert

`python3 scripts/scribe.py` writes every alert and the digest; you post only what is listed under `connector_calls`, to the one channel in `config/permissions.json` (`limits.alert_channel_id`). In `outbox` mode the files are parked under `outbox/slack/<today>/` and you post nothing.

Alert, one per new high-severity action. The headline is a plain verb phrase for the play, never a trigger code; the code is only a small tag at the end. Example (invented customer; the words for units and "live" are the company's own):
```text
:warning: Customer A | Help get the rollout moving
Day 62: the live share is 39.3%, under the share expected by day 60.
Renewal: 13 September 2027, in 303 days. ARR band: 2 of 5. Segment: scale.
Check first: What do the open tickets and notes say is holding the first units back? ...
Evidence: telemetry ACC-0005 2026-11-13. [A-02]
```

Digest (`outbox/slack/<today>/digest.md`), in this order: top actions within the budget, each as a plain verb phrase, the account, the signal's own sentence, the renewal date and days to renewal, and its evidence reference (the trigger code is a tag at the end of the line, never the main text; no decimal scores); risk band changes and pending moves; drafts waiting, with the verifier's verdict, the gatekeeper's flags and what the CSM must check; plans that recommend no contact; notices (possible injected instructions, hypotheses); drafts older than a week; what was not assessed; the count of writes.

Rules:
1. One channel only. A post anywhere else is blocked by the guard; do not retry.
2. Alerts name accounts: the channel must be private to the CSM.
3. An alert already raised this week for the same account and trigger is not repeated (the script skips it).
4. Never paste a draft's body, a transcript quote longer than the evidence line, or a customer's email address into Slack beyond what the digest already contains.

The three most likely mistakes:
1. Posting the digest twice after a rerun. Check the plan: if nothing is listed, post nothing.
2. Adding commentary of your own to an alert.
3. Posting to a channel a customer can see.

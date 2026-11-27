# provisioning-troubleshooting: {{Live_noun}} below 50% at day 60

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-02

## Goal
Find what is blocking {{live_noun}} and remove it.

## Check first
- What do the open tickets, the timeline and csm_notes say is holding the first {{units}} back? Start from what is on record for this account, not from a general list.
- Is there a step on the customer's side that must happen before a {{unit}} can be {{live_word}} (access, invitations, assignments, an integration, an approval)? Ask the admin; do not assume which one.
- Does the company track any expiring item for this account (an A-14 to A-16 signal)? Check whether one lapsed or is about to.
- Did the customer buy {{units}} ahead of a hiring wave or a phased rollout? That is a valid reason, not a problem.

## Steps for the CSM
1. Check for a linked expiry signal (A-14 to A-16), if the company tracks any.
2. Ask the admin which step is holding {{live_noun}} back, using only what the fact sheet and the tickets show, and offer a working session.
3. If a ticket is open on it, add yourself as a follower rather than starting a second thread.

## Internal tasks
- Timeline entry with the checks listed.
- CTA '{{Live_noun}} under 50% at day 60', due in 7 days.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: A quick check on {{unit}} {{live_noun}}

Hi {{first_name}},

{{activated}} of your {{licensed}} licensed {{units}} are {{live_word}} in {{core_product}} so far. If that matches your rollout plan, no action is needed and I would be glad to know the dates.

If it is lower than you expected, I can go through what is holding it back with your team in a short call. Would that help?

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not say what they 'did wrong'. List what to check.
- Do not quote a number that is not in the metrics file.

## Exit condition
{{Live_noun}} passes the day-60 threshold, or a phased plan is recorded.

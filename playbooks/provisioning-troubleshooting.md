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

## Drafting guidance
There is no wording to copy here. Write the message fresh, in your own words, from this account's facts, after weighing this guidance against your own read of the account (its internal signals, the weekly brief, the public profile). Where your read points somewhere else, follow it and say why in the plan.

State how many licensed {{units}} are {{live_word}} from the fact sheet. Give the customer an easy way to say that matches their plan, and offer to look at what is holding it back if it does not. Do not guess the reason.
## Do not
- Do not say what they 'did wrong'. List what to check.
- Do not quote a number that is not in the metrics file.

## Exit condition
{{Live_noun}} passes the day-60 threshold, or a phased plan is recorded.

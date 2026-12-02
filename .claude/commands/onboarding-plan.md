---
description: Onboarding plan record for a new account - milestones, owners, dates, success criteria, time-to-value target - and the board of accounts inside their onboarding window.
argument-hint: <account> [create|show|done <milestone>] | board
---
Input: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so.
2. `python3 scripts/onboarding_plan.py board` lists the accounts inside their onboarding window and whether each has a plan. `show "<account>"` prints the plan; `create "<account>" --start <date> [--milestone "name|owner|date"] [--criterion "text"] [--owner "<CSM>"]` records one; `done "<account>" "<milestone>"` closes a milestone.
3. Owners and success criteria are the CSM words. Ask for them; never invent them. Dates are worked out by the script.
4. After `/prep <account> onboard` shows the gaps, offer to create the plan.

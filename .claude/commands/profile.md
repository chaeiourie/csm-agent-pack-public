---
description: Choose how deep a scan goes and set a spending cap. Shows what each costs.
disable-model-invocation: true
argument-hint: [compare | lite | standard | full | cap | confirm ask | confirm bill-at-end]
---
Input: $ARGUMENTS

You run scripts and explain their output; you judge no account and do no arithmetic. The choice is the CSM's: never pick a profile or a cap for them.

0. If state/KILL_SWITCH exists, stop and say so.
1. Show where they are: `python3 scripts/run_profile.py show`. With no accounts yet (`scan_plan.py` says STOP), say the plan needs a first ingest (/start) and show only `python3 scripts/run_profile.py compare`.
2. Show the choice and what it costs on their accounts: `python3 scripts/run_profile.py compare`, then `python3 scripts/scan_plan.py --all`. Say in your own words, from that output only: what each profile runs and skips, its trade-off, and that every token figure is an estimate until `python3 scripts/run_cost.py summary` shows a real run. Do not add a figure the output does not print, and do not turn tokens into money.
2b. Say the cost lines of that output (one scan and one week, dollars estimated; prices are assumed and the CSM's plan may differ). The week figure is the one to quote.
3. Ask which they want. On their answer run `python3 scripts/run_profile.py set <lite|standard|full>` and show its before and after lines. It changes config values only; nothing is sent.
4. Offer a spending cap if they will run unattended: `python3 scripts/run_profile.py cap --tokens <n> --calls <n> --usd <n>` with the numbers they give (you never propose one), then `python3 scripts/scan_plan.py --command` for the exact `claude -p` line. Say what each limit does: tokens and calls are checked after every agent call from what the run recorded, the dollar figure is Claude Code's own `--max-budget-usd` for a `claude -p` run. Everything is billed to their own Claude account.
4b. Offer, once, the cost question: `python3 scripts/run_profile.py confirm` shows it. `confirm ask` (default) asks before every scan; `confirm bill-at-end` runs without pausing and the bill comes when the run finishes (`python3 scripts/run_cost.py bill`). It is accepted only while a spending cap is set; if it refuses, say so and go back to step 4. The estimate is still shown before every scan, pause and the kill switch still stop it, and the choice is the CSM's: never set it for them.
5. `python3 scripts/run_profile.py clear` returns to the default (standard, or lite for a book over 100 accounts); `cap --clear` removes the cap.

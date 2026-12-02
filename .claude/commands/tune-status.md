---
description: Show how well the account-status lines agree with the CSM's own calls, list every account a change would move, and apply it after one confirmation.
disable-model-invocation: true
argument-hint: [account <red|yellow|green|green_expansion|agree> why]
---
Status tuning: $ARGUMENTS

1. If the CSM gave a call for an account, record exactly what they said, never an inference:
   `python3 scripts/status_feedback.py "<account>" <red|yellow|green|green_expansion|agree> <their reason>`
2. Run `python3 scripts/tune_status.py` and show its output unchanged: the agreement, each account that differs, the proposal if there is one, and the list "WOULD CHANGE n account(s)". Point out in plain words every line marked CONTRADICTS (it moves an account against a call the CSM recorded) and every line marked KEPT (the CSM's own call stays; only the computed status moves). Nothing has been changed yet.
3. To apply, ask the CSM ONE question, naming the number of accounts and the contradictions: "Apply this? It moves n accounts, k against your own calls. Why do you want it?" Only after the CSM says yes, and gives their reason in their own words, run the single command
   `python3 scripts/tune_status.py --apply --confirmed --reason "<their reason, exactly>"`
   It records who applied it, that it was confirmed in chat, why, and which accounts moved; it rebuilds risk, status and the board itself. Print its output. Never add `--confirmed` without the CSM's yes to the list you showed, never invent the reason, and never apply when there is no proposal.
4. If the CSM wants a state called something else ("At risk", "Watch", "Healthy", "Ready to grow"), give them: `python3 scripts/tune_status.py --rename <state> "<term>"` (a terminal only; it never runs in chat).
5. Never edit config/status_profile.json or config/company.json yourself to change a threshold.

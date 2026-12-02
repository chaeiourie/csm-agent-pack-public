---
description: Show how well the account-status lines agree with the CSM's own calls and propose better ones. Proposes only; a person applies.
disable-model-invocation: true
argument-hint: [account <red|yellow|green|green_expansion|agree> why]
---
Status tuning: $ARGUMENTS

1. If the CSM gave a call for an account, record exactly what they said, never an inference:
   `python3 scripts/feedback_text.py "<their words>" --propose`, show the "I will record" line, and only after they say yes `python3 scripts/feedback_text.py --confirm <n>`
   (the direct route, `python3 scripts/status_feedback.py "<account>" <red|yellow|green|green_expansion|agree> <their reason> --confirm`, is for a call the CSM has already confirmed)
2. Run `python3 scripts/tune_status.py` and show its output unchanged: the agreement, each account that differs, the proposal if there is one, and every call no line can explain.
3. Do not run it with `--apply` or `--rename`. Those are the CSM's to run in a terminal; the script refuses anyone else. Tell the CSM the exact command.
4. If the CSM wants a state called something else ("At risk", "Watch", "Healthy", "Ready to grow"), give them: `python3 scripts/tune_status.py --rename <state> "<term>"`.
5. Never edit config/status_profile.json or config/company.json yourself to change a threshold.

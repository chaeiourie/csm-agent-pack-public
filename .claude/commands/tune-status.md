---
description: (advanced) Preview status-line fixes against your calls; apply in a terminal.
disable-model-invocation: true
argument-hint: [account <red|yellow|green|green_expansion|agree> why]
---
Status tuning: $ARGUMENTS

1. If the CSM gave a call for an account, record exactly what they said, never an inference:
   `python3 scripts/feedback_text.py "<their words>" --propose`, show the "I will record" line, and only after they say yes `python3 scripts/feedback_text.py --confirm <n>`
   (the direct route, `python3 scripts/status_feedback.py "<account>" <red|yellow|green|green_expansion|agree> <their reason> [--until YYYY-MM-DD] --confirm`, is for a call the CSM has already confirmed)
2. Run `python3 scripts/tune_status.py` and show its output unchanged: the agreement, each account that differs, the proposal if there is one, the list "WOULD CHANGE n accounts" and its "List code". Say in plain words which accounts are marked CONTRADICTS (they move against a call the CSM recorded: the computed status moves, their call stays shown beside it). Nothing has been changed.
3. Applying is the CSM's, in their own terminal window with a one-time code (scripts/person_gate.py; the script refuses anyone else), and it is ONE command (it also rebuilds risk, status and the board). Give them the exact line the script printed, with their reason in it: `python3 scripts/tune_status.py --apply --reason "<why>" --list <List code>`, plus `--over-my-calls` when the list has CONTRADICTS lines (the script refuses without it). The list code makes their approval cover exactly the list you showed; if the list has changed by then, the script refuses and they run the preview again. Never run `--apply` or `--rename` yourself; the script refuses anyone but a person at a terminal.
4. If the CSM wants a state called something else ("At risk", "Watch", "Healthy", "Ready to grow"), give them: `python3 scripts/tune_status.py --rename <state> "<term>"`.
5. Never edit config/status_profile.json or config/company.json yourself to change a threshold.

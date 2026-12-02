---
description: Explain why an account has its status, and how to tell the pack you disagree.
argument-hint: <account id or name>
---
Account: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so.
2. Run `python3 scripts/why.py "$ARGUMENTS"` and then paste the script's whole output into your reply, word for word, inside one fenced block (three backticks before and after), so the CSM can read it: the tool block that ran the script is collapsed in the app and the CSM does not see it. Never write 'the output is above', never retype or summarise it, and add no date of your own; the run date is the one the script prints. If it says the status file is missing, run `python3 scripts/health_status.py` first and try once more. If it then says no account has that name, the account records may not exist yet (a fresh copy has none until the first ingest): run /start (it asks where the history is kept first), then try once more. If the name matches more than one account, show the list and ask which one.
3. Add nothing of your own after the fenced block: no extra reasons, no numbers, no advice. Every figure in the answer comes from the script.
4. If the CSM then disagrees, record their own words with /feedback (for example `/feedback <account name> is red because they asked for a contract copy`). Never record a call they did not make.

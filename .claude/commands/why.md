---
description: Explain in plain words why an account has its status - the reasons, the signals and evidence behind it, what was set aside, what would change it, and how to disagree.
argument-hint: <account id or name>
---
Account: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so.
2. Run `python3 scripts/why.py "$ARGUMENTS"` and show its output unchanged. If it says the status file is missing, run `python3 scripts/health_status.py` first and try once more. If it then says no account has that name, the account records may not exist yet (a fresh copy has none until the first ingest): run /start (it asks where the history is kept first), then try once more. If the name matches more than one account, show the list and ask which one.
3. Add nothing of your own: no extra reasons, no numbers, no advice. Every figure in the answer comes from the script.
4. If the CSM then disagrees, record their own words with /feedback (for example `/feedback <account name> is red because they asked for a contract copy`). Never record a call they did not make.

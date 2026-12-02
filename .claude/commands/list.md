---
description: Filter the book and export recipients to a CSV - for example accounts with no active seats in 30 days. No model; nothing sent.
argument-hint: <what you want in words>
---
Input: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so.
2. Turn the request into filters for `python3 scripts/list_accounts.py` (segment, status, band, renewal-within, no-active-30d, no-touch-days, min-arr, max-arr, country, csm). If it names something the filters cannot express, say which part and stop; never guess.
3. Run it without --csv first and show the count. "No login in 30 days": there is no login data in the exports, so use --no-active-30d and say it is active seats.
4. If the CSM wants the recipients: add `--csv state/lists/<short-name>.csv`. Say how many rows were skipped (no recipient, do-not-contact) and where the file is.
5. Nothing is sent or drafted by /list. To write to the list, use /batch-draft.

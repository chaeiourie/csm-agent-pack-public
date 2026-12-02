---
description: Prepare per-account draft requests from ONE approved template and a list. Drafts only; nothing is sent.
argument-hint: <template file> <list csv from /list>
---
Input: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so.
2. The template must carry an `approved: <who>, <date>` line written by the CSM. Never add or write that line yourself. See scripts/batch_draft.py --help for the file shape.
3. `python3 scripts/batch_draft.py plan --template <file> --list <csv>`. If it refuses the template, show the reasons and stop. Show the plan: how many planned and why others were skipped (white glove, Red or open P1, no recipient, do-not-contact).
4. Only after the CSM says go: for each line of state/batch/<run date>/<batch id>/requests.jsonl call the engagement-drafter with that one request: it writes a draft in the draft-email format from the approved text, using that account facts only. Then the evidence-verifier and the send-gatekeeper as for any scale draft. Never put one account name or data in another account draft. Never send, never reply, never forward.
5. Report the drafts made and held, and the batch plan path.

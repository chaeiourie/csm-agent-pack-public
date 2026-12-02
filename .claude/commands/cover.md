---
description: Cover for a colleague - list their accounts and note "covering for <name>". No model; nothing sent; the sending identity is not changed.
argument-hint: <csm name> | off
---
Input: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so.
2. `python3 scripts/cover.py "<csm name>"` (or `--off` when the CSM says the cover is over). Show its output. When it says the CSM owner is not available, say that the Gainsight export needs a CSM column and stop.
3. For any account the CSM wants to pick up, use `/prep <account> handover`. Every draft written while covering starts with the line "Covering for <name>" in the CSM prep note, never in a customer email unless the CSM adds it.
4. config/csm_identity.json (the guard identity) is never touched.

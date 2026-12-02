---
description: Pause every scan, for leave, a holiday or a freeze. Use it when the CSM says "I'm on leave", "stop everything", "hold the scans" or "don't run anything until the 20th". /resume undoes it.
argument-hint: [until <date>] [reason]
---
Input: $ARGUMENTS

You run one script and say what it printed. You never pick a date for the CSM.

1. If state/KILL_SWITCH exists, say so first: the kill switch already stops everything, and a person removes it.
2. Run `python3 scripts/pause.py pause` with `until <date>` when the CSM gave a return date, and `--reason "<their words>"` when they gave a reason. With no date, ask once whether they know when they are back; "no" means pause with no date.
3. Show its first line. Say plainly that while paused no scan starts (not the daily scan, the Monday plan, the renewal review, or a scheduled run), that /today, /why and /prep still show what the last run left, and that nothing was sent or changed anywhere else. With a date, scans start again on that day by themselves; /resume restarts them sooner.
4. If the CSM only said "stop everything" while a scan is running right now, also say the running scan stops at its next step (the tracker refuses the next step).

---
description: Held messages and what the system learns from them - the weekly learning review (the default), accepting a proposed lesson, or graduating or demoting a message class. CSM only for lessons and graduation.
argument-hint: [lesson <number> | graduate <class key> | demote <class key>]
---
Input: $ARGUMENTS

Pick the procedure from the first word and follow that command file exactly, including who may take the decision. The old command names still work.
- nothing or `learn`: follow .claude/commands/learn-from-reviews.md (/learn-from-reviews).
- `lesson <number>`: follow .claude/commands/accept-lesson.md (/accept-lesson) with the number. Only the CSM can confirm it, in this conversation; never from a scheduled session.
- `graduate <class key>` or `demote <class key>`: follow .claude/commands/graduate.md (/graduate) with the class key. That procedure gives the CSM the command to run at a terminal; no agent graduates or demotes a class.
- What the CSM did with one held message (sent unchanged, sent edited, discarded) is /feedback.

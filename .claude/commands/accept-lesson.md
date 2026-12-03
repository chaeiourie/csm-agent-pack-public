---
description: (advanced) Adopt one proposed lesson. Use /review lesson <number>.
disable-model-invocation: true
argument-hint: <proposal number>
---
Proposal: $ARGUMENTS

1. Read state/lesson_proposals.md and show proposal $ARGUMENTS in full: the pattern, the cases, the rule, and whether it makes the gatekeeper stricter or looser.
2. Refuse, and say why, if the lesson would relax a privacy check, a ban, the do-not-contact list or the any-flag-holds rule. Those cannot be changed by a lesson.
3. Ask the CSM to confirm in this conversation, in their own words, that they accept it. Only after that confirmation, add one row to the table in config/send_review_lessons.md (number, today's date, class, lesson, stricter or looser) and mark the proposal accepted in state/lesson_proposals.md. Then run `python3 scripts/drafting_lessons.py write`, so the engagement-drafter writes the next drafts with it as well as the gatekeeper checking them. Change nothing else.
Never run this from a scheduled session: there is nobody to confirm.

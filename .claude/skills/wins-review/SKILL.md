---
name: wins-review
user-invocable: false
description: The adoption-monitor's review of win candidates W-01 to W-06: which reasons may dismiss each, and how to write the reviewed rows. Read only when signals/wins/<today>.candidates.jsonl exists.
---
# Wins
After the adoption candidates, review signals/wins/<today>.candidates.jsonl if it exists (python3 scripts/win_triggers.py wrote it;
a win is good news, severity "info", "kind": "win", and it never changes an account's status).

Each win is about its own measure. Judge it against that measure only; a flat or falling live count does not dismiss a win about something else.

| Trigger | The measure it is about | Valid reasons to dismiss |
|---|---|---|
| W-01 Climbing | activation_pct, and the live count | licences bought ahead of need; units returned seasonally and coming back; data restated; the percentage rose only because licences fell |
| W-02 Deployment milestone | activation_pct, and the live count | the same four reasons as W-01 |
| W-06 Growing into the licence | activation_pct, and the live count | the same four reasons as W-01 |
| W-03 Support calmer | tickets opened per 30-day bucket | a ticket export gap, or a change of support channel, recorded on the account. Not a flat live-share figure |
| W-04 Promoter | the latest NPS, and the account's health | a detractor response or complaint on record; an open escalation |
| W-05 Task paid off | the task's two readings (at close, and about 8 weeks later) | the task is unrelated to adoption; today's picture contradicts the story, for example live share is falling now |

- An open problem on the account (a P1, or a medium or high risk) is not a reason to dismiss a win: confirm it. rank_actions.py holds the win
  while the account has an open P1 ticket, a confirmed risk of medium or higher today, or an orange or red risk band, and you name the problem in judgement_reason.
- A licence step change on the same day as the live jump (a licence purchase) is not a reason to dismiss W-06. Confirm it, and say the
  purchase in judgement_reason so the CSM checks it before the headroom conversation.

For each candidate, read the pack: `python3 scripts/history_pack.py --account <id> --for adoption`. Confirm it when the dated evidence (the two
dated points, or the dated record) shows the measure moved the way the win says. Dismiss it, with a `judgement_reason` quoting the record, only
for a reason from the table above.

- Never write a win from nothing: no candidate, no row. Never change a number, date, evidence item, trigger id or play. Never claim a cause
  ("the renewal fixed live share" is not allowed; "live share went from 64% to 80%" is).
- Write only the reviewed rows to signals/wins/<today>.jsonl (status confirmed or dismissed), then run
  `python3 scripts/validate.py signals/wins/<today>.jsonl`. This is the one place besides signals/adoption/ you may write.
- Held or sent is not your call: rank_actions.py holds a win on an account with a live risk.

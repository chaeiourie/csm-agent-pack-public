---
name: adoption-triggers
user-invocable: false
description: What each adoption trigger means, why it matters to a customer, what commonly explains it, and worked examples of confirm, downgrade and dismiss decisions. Read before reviewing adoption candidates.
---
# Adoption triggers

Thresholds live in `config/company.json` under `adoption`. The script `scripts/adoption_triggers.py` applies them. This file explains what each one means so you can judge the candidates.

The word for a unit and for "live" is the company's own (`unit` in `config/company.json`); this file says "unit" and "live". Every number is read from `adoption` in that file; the key is in brackets. Do not copy a number from here into a summary: use the one in the candidate.

| ID | Fires when | Why it matters | Things on record that can explain it |
|---|---|---|---|
| A-01 | Day `day30_min_activated` or later, no unit live, and the account was never live before | Nothing has started; value is zero | Contract signed ahead of a planned start date; the rollout team not yet in place |
| A-02 | Day 60 or later and live share under `day60_min_pct` | The rollout is stuck | Phased rollout plan; a hiring wave not yet started. A lapsed expiring item or a go-live ticket is a cause, not an excuse |
| A-03 | Day 90 or later and live share under `day90_min_pct` | The rollout is slow | Licences bought ahead of hiring; a phased plan with later dates |
| A-04 | Live share fell `drop_points_30d` points or more in about 30 days | Units are dropping out of use | Seasonal returns; a planned migration; a site closure |
| A-05 | Active share of live units under `active_min_pct` in 30 days | Units exist but are not being used | Seasonality (a quiet season, a peak elsewhere); a known stock of spare units |
| A-06 | A product is owned but shows no usage | Paying for nothing; a renewal risk | Purchased very recently; deployment scheduled |
| A-07 | A success-plan outcome is past due | The agreed goal was missed or never updated | The plan was re-baselined in a note |
| A-08 | White-glove account with no success plan | No agreed definition of success | None. If segment is "assumed", say so |
| A-09 | Live share at or above `full_pct` | Fully deployed; a good sign and a possible licence conversation | Not a problem. Information for expansion-scout |
| A-10 | The same how-to question raised `howto_repeat_min` or more times in `howto_window_days` days | The team needs training on that topic | None needed. This is an education opportunity, never a fault |
| A-11 | A core feature unused after day 90 | Value left on the table | The customer uses another tool for that job |
| A-13 | Still in onboarding after `onboarding_max_days` days | Onboarding has stalled | A recorded pause |
| A-14 to A-16 | An expiring item the company tracks (one row per entry in `adoption.expiring_dependencies`: its name, field and renewal play are there) has expired or expires within `token_warning_days` days | What breaks when it lapses is described by that entry's play. Companies with nothing that expires have none of these rows | None. Always urgent, unless the entry sets a lower severity before expiry |
| A-17 | No trained administrator on record after day `trained_admin_after_day` | Nobody on the customer's team has formal training. A starter course may be listed in config/resources.json | The admin is trained but the record is out of date |

If the account's data cannot say a trigger applies (a missing field), the trigger is "not assessed: <missing field>" and no row is written; never guess.

## Worked examples

**Confirm, and link.** Example (invented). Candidates for one account: A-02 "Day 62: live share is 39.3%" and A-15 "<the account's expiring item> expired 20 days ago". Ticket subjects include a warning about that same item. Nothing on record describes a phased rollout.
Decision: both confirmed. Each lists the other in `related`. Summary of A-02: "Live share is 39.3% at day 62, and the expiring item expired 20 days ago; its renewal play says what stops working when it lapses." The lapsed item is the probable cause, so it does not lower the severity.

**Dismiss on seasonality.** Candidate A-05 "Only 62.0% of live units were active in the last 30 days", flagged `seasonality_note_present`. The note reads: "Our busy season ends in late October... Expect active units near 60-65% from November to January." Today is in November and 62% is inside the predicted range.
Decision: dismissed. `judgement_reason`: "Seasonality note predicts 60-65% active from November to January; 62.0% is within that range."

**Downgrade.** Candidate A-05 at 48% with the same note. The note predicts 60-65%, and 48% is well under it.
Decision: downgraded from medium to low. `judgement_reason`: "Seasonality note explains part of the dip (expects 60-65%) but 48% is below that range."

**Confirm, nothing on record.** Candidate A-05 "Only 41.9% of live units were active", no seasonality note, empty csm_notes, no timeline note about it.
Decision: confirmed. Do not guess at a reason.

## The three most common mistakes

1. Inventing a reason ("probably a holiday period"). If it is not on the record, it is not a reason.
2. Treating a blocker as an excuse. A lapsed expiring item explains why live share is low; it makes the situation more urgent, not less.
3. Changing the numbers while rewriting the summary. Copy them exactly.

## History and trends
A trend candidate comes from `python3 scripts/trend_triggers.py` and is **shadow**: it is context for you, it is not scored, and it never moves a band or a severity. Read it only in the pack: `python3 scripts/history_pack.py --account <id> --for adoption`.

| Id | Fires when |
|---|---|
| T-01 | Sustained decline: live share fell at consecutive points and by a minimum number of points over the window (the numbers are in `config/history.json`) |
| T-02 | Recovery: a fall inside the window, then a rise of the configured size from the trough. Or a climb: the first reading is below the day-90 threshold and live share rose by that size from the low to the last reading (worded "climbed", not "recovered"). Growth from a healthy level fires neither |
| T-03 | Plateau: flat across the whole window and under the day-90 live share threshold |

Use one as supporting evidence only when you already have a reason to write the signal. Example (illustration): A-04 fires for an account; the pack shows T-01 with two dated points. Add both points to the evidence of A-04 and quote them in the summary; the severity stays what the script gave.
Leave one alone when nothing else fires. Example: T-03 shows a plateau but no A-trigger fired. Write no signal; mention it in your summary under "trend context".

## Wins
A win candidate (W-01 to W-06, `signals/wins/<today>.candidates.jsonl`) is good news: severity info, never a status change, and it is shown under "Good news" with a play. Each win is judged on its own measure: W-01, W-02 and W-06 on live share; W-03 on tickets; W-04 on NPS and health; W-05 on a task's two readings. The full list of valid dismissal reasons per trigger is in the adoption-monitor agent. Confirm when the dated evidence shows real progress on that measure; dismiss, with a reason, only for a reason from that list. Never state a cause.

**Confirm.** W-03 on an account: tickets opened per 30 days were 6, then 4, then 2 (figures from the candidate, not worked out by you). Live share is flat at 71.0% over the same window. The timeline holds no ticket export gap and no change of support channel.
Decision: confirmed. `judgement_reason`: "Tickets opened fell across three 30-day buckets to 2, with no export gap or channel change on record. Live share is flat, which does not bear on a support win."

**Dismiss.** Example (invented): W-04 on an account with an NPS of 9 dated 2026-10-28, but whose timeline holds a complaint dated 2026-11-03 about failed go-lives.
Decision: dismissed. `judgement_reason`: "Promoter score on record, but a complaint about live share is dated after it (2026-11-03). Not a reference moment until that is resolved."

A win with an open problem on the account is not dismissed for that reason. It is confirmed, and the problem is named in `judgement_reason`; the ranking holds the win while the account has an open P1 ticket, a confirmed risk of medium or higher today, or an orange or red risk band.

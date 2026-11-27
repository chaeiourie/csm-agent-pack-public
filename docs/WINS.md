# Wins: good news as a signal, with playbooks

A customer climbing should be a sign, a good sign, with playbooks. Most triggers react to a problem or a sale. A CSM also needs to notice momentum, thank the people
behind it, turn it into a reference or a business-review story, and plan ahead before growth runs into the licence.

## 1. Rules

1. A win is a script-computed signal with its own definition and evidence (two dated points or a dated record). It is not
   a shadow trend candidate, so CLAUDE.md "Always 7" does not stop it; it may cite a trend candidate as supporting evidence.
2. A win never changes red / yellow / green. The board and digest show it in its own "Good news" place.
3. One hold rule everywhere: a win is held when the account has an open P1 ticket (data/metrics `p1_open`, or the account's
   own tickets), a confirmed risk of medium or higher today, or an orange or red risk band (the bands in config/company.json
   expansion gate; this is what rank_actions does). The seat wins (W-01, W-02, W-06) are also held by an open adoption action
   of medium or higher on the account (for example A-03, "Agree a plan to lift activation"): good news is not sent to the admin
   who is being asked to fix the same thing. The held win's `state_reason` names each item, for example "held until the open P1
   ticket 99686388 is closed and the support pain risk (R-07) is resolved; mention the climb in that conversation", and
   `release_when` says in one plain sentence what lets it go. Good news is not sent into a live problem. A low risk alone does
   not hold a win. Two more holds: a win is held when its `raise_with` contact has an open P1 or P2 ticket they raised (the
   contact email is on the ticket), with the reason naming the ticket ("held until ticket 70875 raised by Quentin Mori is resolved;
   good news to someone waiting on a fix reads badly") and `release_when`; and W-04 is held (not dismissed) when the renewal is 0 to 90
   days away ("renewal in 9 days: check the ask against the renewal first").
4. A win is never a cause claim and never a thank-you for the change. A good-news message states the dated readings, may say it
   is good to see, and may ask what helped. It does not thank anyone for the change and does not say who or what caused it.
   "Activation went from 64% to 80%" is fine; "thank you to your team" and "the token renewal fixed your activation" are not.
   A thank-you for something the customer did that is on record (a reply, a meeting) is fine.
5. A percentage that rose only because the licensed count fell is not a win (W-01 needs the activated count to rise; W-02 and
   W-06 also need the licensed count not to fall between the first and last reading; W-05 needs the activated count to rise and the
   licensed count not to fall between its two readings, from the store's telemetry). Over 100% is an over-licence matter (E-01),
   not a win: W-02 needs the last reading at most 100%.
6. Wins have their own lane: at most `wins.per_day` (default 3) in the digest, never counted against the scale action
   budget, one lead win per account (chosen in the order W-02, W-01, W-06, W-05, W-03, W-04; the other confirmed wins ride on it as `also` in actions/queue.json), 30-day cooldown per account and trigger (W-04: `wins.advocacy_cooldown_days`, default 180).
7. Advocacy asks (a reference, a case study, a review) are commercial and scarce: never sent automatically, only when no risk
   signal of medium or higher is open on the account and the NPS is sustained at the promoter line, at most
   `wins.advocacy_max_per_run` candidates per run, and a 180-day cooldown per account. Promoters left out by the cap are not
   lost: they become eligible on a later day as the strongest are confirmed.

## 2. Triggers (scripts/win_triggers.py -> signals/wins/<date>.candidates.jsonl)

| Id | Name | Fires when | Play |
|---|---|---|---|
| W-01 | Climbing | activation rose at least `recovery_min_points` over the trend window (either T-02 form) AND the activated count rose | momentum-recognise |
| W-02 | Deployment milestone | activation crossed `adoption.full_pct` inside the window (first reading below, last at or above and at most 100%), the activated count rose and the licensed count did not fall | deployment-milestone |
| W-03 | Support calmer | tickets opened fell across the last `ticket_buckets` buckets, the last bucket is at most half the first, and the first bucket is at least `wins.support_min_first_bucket` (default 4; so 3, 2, 1 does not fire and 6, 4, 2 does) | support-win |
| W-04 | Promoter | latest NPS at or above `wins.promoter_min` (default 9) no risk signal of medium or higher open, sustained (when the NPS series is assessed every reading in the window is at or above `wins.promoter_min`; otherwise the latest reading alone), trend direction not "worsening", activation at or above `adoption.day90_min_pct` when known, and no W-04 confirmed in the last `wins.advocacy_cooldown_days` (default 180); at most `wins.advocacy_max_per_run` (default 3) per run, strongest first (higher NPS, then activation, then ARR), and the summary line says how many were left out | advocacy-ask |
| W-05 | Task paid off | the account's trend direction is not "worsening", and a task whose name, type or reason matches adoption work (`wins.task_words`: activate, onboard, deploy, token, certificate, migrat, patch and so on), closed within `wins.task_recent_days` (default 180) of the run date, has two readings that show activation up by at least `recovery_min_points` (one per account: the most recent such task); the two readings are at close and about 8 weeks later | success-story |
| W-06 | Growing into the licence | T-08 (activation rising, within 5 points of full) the activated count rose and the licensed count did not fall | headroom-plan |

W-01's summary uses one start point: the seat counts and dates are at the low (recovery form) or the first reading (climb form,
where the low is the first reading) and at the last reading; the window's readings count and span are left out. W-04 says
"NPS 9 (response date not in the export)" when the export has no NPS response date; the export date is then the record date only, and the
summary says "the <n> NPS readings in the exports of the last 91 days were all at or above 9; response dates are not in the export" instead of
naming a series window. W-02 states the reading ("Activation went from 90.0% to 96.0%, crossing the 95% mark") and never says "fully activated":
template subjects say "Activation in Tallyroot Dispatch has reached {{pct}}".

Candidate fields: the signal shape every analyst uses, agent `win-script`, severity `info`, `"kind": "win"`, a
`recommended_play`, two dated evidence entries (W-04 and W-05: the dated record), confidence 1.0, status candidate.
The adoption-monitor reviews them (confirm, or dismiss with a reason such as "licences bought ahead of a refresh",
"seasonal return of seats", "data restated") and writes `signals/wins/<date>.jsonl`.

## 3. Playbooks (playbooks/, the fixed format checked by scripts/check_playbooks.py)

New, for wins: momentum-recognise (service), deployment-milestone (service), support-win (service), advocacy-ask
(commercial, never sent automatically), success-story (internal: for the CSM and marketing, a story with dates and two
readings, no cause claim), headroom-plan (internal: to the AE, plan capacity before over-licence; never a price).

New, for gaps: renewal-date-passed (internal: confirm the renewal closed, update the CRM), deal-slip-check (internal: a
renewal close date pushed twice), licence-contraction-check (internal: licensed count fell), support-surge (service:
tickets rising), score-usage-mismatch (internal: health rising while usage falls), qbr-win-story (internal: how to put
wins into a business review).

Fields rank_actions adds to each win in actions/queue.json: `state_reason` and `release_when` (held wins), `raise_with`
({name, role, email} of the hands-on admin: contact role Admin, else Champion, else the first active contact; null with
`recipient_note` when no contact has an email on record, and the drafter then writes an internal note to the CSM). A lead W-02
that carries W-06 gets a closing sentence on small headroom and the AE; an `also` W-05 reads "Separate record, no link
established: ...". Each win also carries `headline` (one short clause with the figures and dates in short form, built from the summary's values, for example
"activation 64.5% to 81.0% (12 Oct to 14 Nov 2026)", "NPS 10 (undated)"), `listed` (true for every open or held win the digest lists) beside `in_digest`
(shown in full, at most `wins.per_day`), and, on a lead that carries W-06 in `also`, `follow_up` (an internal note to the AE, play headroom-plan).
A licence-true-up action carries `plain_step` ("Tell the AE (<name>) about the licence true-up"). The success-story note to marketing is an internal note with audience `marketing` (same rules as `ae`).

## 4. Where it shows

rank_actions: a `wins` list in actions/queue.json beside the actions. health_status: a `wins` field per account (the
band is untouched). Board and digest: a "Good news" section. Fact sheet: win facts reuse trend facts. Prep sheet: wins
under "What changed". Daily scan: win_triggers.py runs after trend_triggers.py; the adoption-monitor reviews wins.

## 5. Testing

How it is tested: the named edge cases (evals/edge_cases/run_edges.py), randomised portfolios with seeded wins
and data faults (evals/edge_cases/fuzz.py, invariants I13 to I16), and agent threads on Sonnet or Haiku (the
adoption-monitor reviewing wins, the engagement-drafter writing from a win playbook, the evidence-verifier checking it).

- I13 seeded wins are detected on accounts no fault touched
- I14 no win action is open on an account with an open high risk or a gated band
- I15 every win action names a playbook that exists
- I16 wins change no account's state

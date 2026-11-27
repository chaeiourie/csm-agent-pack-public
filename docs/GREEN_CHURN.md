# Green churn: a quiet-risk watch on green accounts

Some green customers churn as well. This watch addresses that with the data the system already has.

A green account churns when the status rules look at problems that shout (P1 tickets, a named competitor, a falling activation)
and the account goes quiet instead: one person still talks to us, the buyer has not been seen for months, the product is used
shallowly, nobody answers the survey, the health score drifts down but stays above the line. Each of these alone is common and
harmless. Several of them together, from different parts of the relationship, is the pattern this watch looks for.

## 1. Rules

1. The watch never changes red / yellow / green / green_expansion. It adds an overlay, "Green, on watch", with its own reasons.
   Only an account whose state is `green` or `green_expansion` can be watched. A yellow or red account already has attention.
2. Every indicator (Q-xx) is computed by a script from data/ and the history store, with dated evidence (source, record id,
   date, short quote). No indicator is inferred by a model. A missing field is "not assessed: <field>", never a fire.
3. An indicator alone never puts an account on watch. Watch needs at least `quiet.min_points` points from at least
   `quiet.min_families` families (default 6 points, 2 families). A family counts at most `quiet.family_cap` points (default 4), so
   one family alone never reaches the line, and a family with three or more indicators gains nothing from the extras. The line stays at 6 because
   a tableau extract has no contacts or commercial data: a real churner there shows only engagement 2 + usage 4 = 6 (a trial at 7 missed two
   seeded churners, so 6 was kept). Raise `min_points` to 7 where contacts are in the export. This keeps "a small company with one admin" off the list.
   One fact is one indicator: with one contact or none on record, Q-02 (and so Q-09) does not fire on top of Q-01.
4. An account younger than `quiet.min_account_days` (default 120 days since contract start) is never watched: onboarding
   has its own plays and its silence means something else.
5. Indicators are candidates, reviewed by the risk-sentinel (confirm, or dismiss with a reason such as "single-threaded by
   design: 40-person company", "buyer changed role, successor named in csm_notes", "quiet by agreement until the refresh").
   Reviewed indicators go to `signals/quiet/<date>.jsonl`. They never enter the risk score or band.
   Reviewer output (risk-sentinel): each reviewed row keeps the candidate's fields and adds `status` (confirmed or dismissed),
   `judgement_reason` (a short reason for either decision; required when dismissed or downgraded, written for a confirm too) and an
   optional `doubt` (a string: what the reviewer could not settle, so the CSM sees it; CLAUDE.md "Always" 6). `validate.py` accepts
   both on Q rows and refuses a non-string `doubt`.
6. The watch's message to the customer never mentions risk, churn, silence or a score. It is a value check-in: what is
   planned for next year, who else should be in the loop. The internal note to the AE may name the reasons.
7. At most `quiet.per_day` (default 3) watched accounts in the digest, strongest first (points, then days to renewal
   ascending, then ARR). The rest are listed by name on the board. Cooldown `quiet.cooldown_days` (default 45) per account.
8. Contacts are deduplicated by email (case-insensitive; the newest `last_activity` wins) before anything is counted, and roles are
   read with spacing collapsed and case ignored ("economic  BUYER" is an Economic Buyer). The summary file lists the contacts it
   used with the normalised `role`, `last_activity`, `days_ago` and `after_run_date`, and `contacts_merged_by_email`. A contact whose
   `last_activity` is after the run date is not counted; the Q-01 summary says so ("1 contact's date is after the run date and was
   not counted"). A future date is bad data, not silence: for Q-01, Q-02 and Q-06, if counting the future-dated contact(s) as recently
   active would stop the indicator from firing, it is "not assessed: contact date after the run date (<name>)" (in `not_assessed`)
   instead of a fire; if it would fire either way, it fires and the summary keeps the note.
9. Evidence dates are never in the future. Q-02's evidence date is the silent contact's last activity, and its summary says "last in
   touch on <date> (<n> days ago)", so six-month-old evidence is not read as recent. Q-09's evidence is dated by the export that
   shows the absence of a renewal opportunity (the metrics `as_of`); the renewal date is in the summary text.
10. Calm support is not silent support. Q-04 (support stopped) is set aside, not fired, when usage is climbing on the account (a seat win
    W-01, W-02 or W-06 today, or a T-02 or T-08 trend candidate today) or when W-03 (support calmer) fired: quiet support while usage
    climbs reads as settled. The summary file says so in `set_aside` ("Q-04 set aside: usage climbing (W-01)"). Reviewed win rows
    are used when `signals/wins/<date>.jsonl` exists, else the candidates (dismissed rows never count). win_triggers.py and
    trend_triggers.py therefore run before quiet_risk.py. An account growing into its licence (W-06) was once watched on Q-04, Q-08
    and Q-12 (2+2+2); with this rule Q-04 drops out and it is not watched.
11. Q-08 duplicates the open adoption action A-11 (core features not in use). It still fires, and its candidate carries
    `"also_open": ["A-11"]` (or A-06) when such a signal is open for the account today, so the display can say "same as the open
    adoption action". The summary file repeats it in `also_open`.
12. A trend candidate (T-xx) may be cited as supporting evidence; it never fires an indicator alone (CLAUDE.md "Always 7"). Its one use here is to set Q-04 aside (rule 10), which lowers severity.

## 2. Indicators (scripts/quiet_risk.py -> signals/quiet/<date>.candidates.jsonl)

| Id | Family | Points | Fires when |
|---|---|---|---|
| Q-01 | relationship | 3 | Single-threaded: at most one Active contact with `last_activity` inside `contact_recent_days` (90). With one contact on record the summary says so, and that no buyer or sponsor is on record; Q-02 is then not counted separately |
| Q-02 | relationship | 3 | Senior silence: no Economic Buyer or Executive Sponsor with `last_activity` inside `sponsor_quiet_days` (120), including none on record. Not counted when only one contact is on record (that is Q-01's fact); several contacts with a silent or missing buyer or sponsor still fire it |
| Q-03 | relationship | 2 | No trained admin on record (`trained_admins` 0) and no Active contact with role Admin |
| Q-04 | engagement | 2 | Support gone quiet: no ticket in the last 90 days, at least `support_prior_min` (3) tickets in days 91 to 365. Set aside while usage climbs or W-03 fired (rule 10) |
| Q-05 | engagement | 2 | Survey silence: no NPS response, or the latest NPS dated more than `nps_stale_days` (365) before the run date. Not assessed when the account has no Gainsight record (a Salesforce-only pair) or an NPS has no response date |
| Q-06 | engagement | 2 | Two-way silence: the newest `last_activity` across all contacts is more than `two_way_quiet_days` (60) old |
| Q-07 | usage | 3 | Depth falling: active share of activated seats fell at least `active_fall_points` (10) over the window while activation moved less than `flat_within`. The summary carries the figures: "92.8% on 15 August 2026 to 79.7% on 14 November 2026" |
| Q-08 | usage | 2 | Shelfware: a product owned is not used (`products_owned_not_used`), or `core_features_not_in_use` has at least `core_unused_min` (2). Carries `also_open` when A-11 or A-06 is open (rule 11) |
| Q-09 | commercial | 3 | Early renewal silence: renewal 121 to `renewal_lead_days` (240) days away, no renewal opportunity, and Q-02 fired |
| Q-10 | commercial | 2 | Health sliding: the CS-platform health score fell at least `health_slide_points` (10) from its highest stored reading in `health_window_days` (120) |
| Q-11 | commercial | 1 | Plan neglected: no success-plan objective on record, or an objective overdue |
| Q-12 | commercial | 2 | Competitor on site: `competitors_present` is not empty (never fires on brief news alone) |

Seat count: below `quiet.min_licensed_units` (default 10 activated seats, licensed when activated is not known) Q-01, Q-02, Q-03 and Q-08 are
"not assessed: under N seats" (a 3-seat company is single-threaded by size); Q-07 has its own `active_min_seats` (20). An unknown account size
blocks nothing. Q-11 is 1 point because a missing success plan is common (the dummy data keeps plans for white-glove accounts only), and Q-08 and
Q-12 are common too; none of the three is a reason on its own.

Every threshold is in `config/history.json` under `quiet`. Points are defaults for the CSM to tune; `tune_status.py` reports
how watched accounts were later called (status_feedback) so the weights can be checked against the CSM's own judgement.

Candidate shape: the signal shape every analyst uses, agent `quiet-script`, `"kind": "watch"`, severity `info`, `family`,
`points`, `recommended_play`, evidence entries, confidence 1.0, status candidate. The fact sheet (`scripts/fact_sheet.py`, `draft_lib.fact_sheet`) carries the dated evidence of each indicator the risk-sentinel confirmed
(before review: the candidates; a dismissed row adds nothing), copied from `data/metrics/quiet/<account>.json` `watch_facts`, where the
script has computed every days figure. Fact kinds, all internal and not customer-safe except `watch_usage`: `watch` (the overlay: `indicators`, `points`,
`families`, `would_watch`), `watch_contact` (who is silent: `name`, `role`, `last_activity`, `days_ago`; `indicator` Q-01, Q-02 or Q-06), `watch_support`
(`last_ticket_date`, `prior_count`), `watch_renewal` (`renewal_date`, `days_to_renewal`; "no renewal opportunity on record"), `watch_indicator` (every other
indicator, the set-aside notice and merged duplicates; `indicator`), and `watch_usage` (Q-07's two readings with dates: `first_date`, `first_share`,
`last_date`, `last_share`, `fall_points`; customer-safe only when the activation fact is). They come after every other fact, so no earlier id changes.

Per account, one summary line in
`data/metrics/quiet/<account>.json`: points, families, indicators fired, indicators not assessed (with the field), watched
(true / false) and why not (younger than the minimum, not green, one family only, under the points).

## 3. Plays

- `green-check-in` (service, to the champion or admin): a value check-in about next year's plans and who else should join.
  No figures except those on the fact sheet, no risk words, no score.
- `multi-thread` (internal, to the AE): reach the economic buyer or sponsor before the renewal; names the reasons.
- `exec-reconnect` (internal, to the CSM): plan a sponsor meeting; used when Q-02 is the lead indicator.

The lead play: Q-02 or Q-09 present -> `multi-thread`; else Q-01 or Q-06 -> `green-check-in`; else `green-check-in`.

## 4. Where it shows

health_status: a `watch` field per account (`{points, families, indicators, play}` or null); the state is untouched.
rank_actions: a `watch` list in actions/queue.json beside `actions` and `wins`. Board: a "Green, on watch" marker, a section, and "green: 37 (2 on watch)" in the counts.
Digest: "Green, on watch" (at most `quiet.per_day`), led by one line "N accounts on watch (green, several quiet signs)"; each account lists up to three signs as short dated clauses, then "and N more (see why)", and one next step. No email address appears in it. Watch signs that could not be assessed are one line in "Not assessed" (accounts per reason).
Each watch entry in actions/queue.json carries `step` (one owner, one task: "Ask the AE (<name>) to set up a call with the person who signs off on the renewal (<name>, <title>) before <date>", or "Send a check-in to <name> about next year's plans"), `check_in_to` (champion, else admin, else first active contact), `buyer`, `talk_by` (renewal date minus the R-09 window), `cooldown_until`, `renewal_date` and `also_plays` (green-check-in rides along a multi-thread lead). A Q-08 sign that an open adoption action (A-11, A-06) already covers says "same as the open adoption action" and is not a second task. A past-dated fact is shown with its date; a date after the run date is never shown as evidence. why.py: "Green, on watch because ...". Daily scan: quiet_risk.py
runs after health_status.py's first pass; the risk-sentinel reviews; health_status.py and rank_actions.py run again.

## 5. Testing (evals/green_churn/)

Randomised portfolios from `generate_history_pack.py` with seeded quiet churners (green by the status rules, three or more
families quiet), noisy healthy controls (one family quiet, for example a small single-threaded company), and outlier
accounts (a 3-seat account, a 200,000-seat account, a 30-day-old account, no contacts at all, no tickets ever, no NPS, a
renewal date already passed, contacts with blank roles, a future `last_activity`). Invariants:

- G1 every seeded quiet churner is watched
- G2 no noisy healthy control is watched
- G3 no account's state changes because of the watch
- G4 only green or green_expansion accounts are watched
- G5 every candidate validates and carries evidence with source, record id and date
- G6 an outlier never crashes a script; a missing field is "not assessed", never a fire
- G7 an account younger than the minimum is never watched
- G8 a seeded churner is watched while its renewal is more than 120 days away (lead time before R-09)
- G9 every watch names a playbook that exists and passes check_playbooks.py
- G10 the digest shows at most `quiet.per_day` watched accounts and no customer copy contains a risk word
- G11 rerunning the same day gives the same watch list
- G12 no steady control or outlier is watched unless three or more families are quiet (precision)

The green-churn harness (`evals/green_churn/`) checks these invariants on random portfolios; the edge cases and fuzz runs are the regression.

## 6. What the data cannot see

Some signals other teams use are not in typical exports: invoices paid late, sponsors who left (seen only in a bounced email),
seats that stop signing in, admins who stop changing anything. Section 7 adds five of them as shadow indicators that run only
when the export carries the field.

## 7. Five candidate indicators (shadow) and the replay on past renewals

The replay runs the watch on past renewals and sample data to check whether it predicts green churn, including the five
shadow indicators below. The five are computed in **shadow**: recorded in
`data/metrics/quiet/<id>.json` under `shadow_fired`, never counted in the watch weight, until the replay on the CSM's own past
renewals shows they help (section 7.3). Each needs a field today's exports do not carry; without it the indicator is
"not assessed: <field>".

| Id | Area | Weight | Fires when | Field (optional; data_contract alias list) |
|---|---|---|---|---|
| Q-13 | relationship | 3 | Sponsor departed: an Economic Buyer or Executive Sponsor is marked Left / Inactive or their email bounced (`email_bounced` true) in the last `sponsor_left_days` (180), no other Active contact holds the same role, and no R-04 is open for that contact | contact.status, contact.email_bounced |
| Q-14 | usage | 3 | Seats going quiet: share of activated seats that logged in within 7 days (`active_7d`) fell at least `active_7d_fall_points` (10) over the window, or the share on a current app version (`current_version_pct`) is under `current_version_min` (60) and fell at least 10 points | telemetry.active_7d, telemetry.current_version_pct |
| Q-15 | usage | 2 | Admins stopped changing things: `admin_changes_30d` (configuration edits from the product's change log) is at most `admin_drop_ratio` (0.3) of its level 90 days earlier, which was at least `admin_prior_min` (5) | telemetry.admin_changes_30d |
| Q-16 | commercial | 3 | Paying late: an invoice unpaid more than `invoice_overdue_days` (30) past due, or two of the last three paid more than 15 days late | new source `invoice` (finance AR export): account_id, invoice_id, due_date, paid_date, amount, status |
| Q-17 | commercial | 1 | Contract exposure (a modifier, never alone): auto-renew off, final term year and a one-year term, counted only when another area already has a sign | subscription / renewal auto_renew, term_months, contract_year |

Built (shadow): `scripts/quiet_risk.py` computes Q-13 to Q-17 with dated evidence. A sign that fires is written to
`data/metrics/quiet/<id>.json` under `shadow_fired` and `shadow_signals` (candidate-shaped rows marked `"shadow": true`); a missing field is in
`shadow_not_assessed` with the field name. Shadow signs are not in `signals/quiet/<date>.candidates.jsonl` and not in points, families or
`would_watch`. `quiet_risk.py --count-shadow Q-13,Q-14` (or `all`) counts the named signs as if promoted: they are then written as candidates and
counted (the replay uses it). Q-17 never fires alone: it needs a counted sign from an area other than commercial (a shadow Q-17 looks at every sign).
Thresholds and points are in `config/history.json` under `quiet`; a sign removed from `quiet.shadow` is counted. Fields: `data_contract.json`
(`contact.email_bounced`, `telemetry.active_7d`, `current_version_pct`, `admin_changes_30d`, source `invoice` from `finance/invoices.csv`), all
optional; the use case "Watch extras" (id Q-13) is degraded until they are there, never inactive.

### 7.1 The replay (scripts/backtest_watch.py)

Input: dated export folders (the exports as they looked on each date; the daily shape already is this) and an outcomes file
`outcomes.csv` (account_id, renewal_date, outcome: renewed | churned | downsized; downsized counts as churn for recall).
For each account with an outcome and each cutoff of 240, 180 and 120 days before its renewal, the replay ingests only the
exports dated on or before the cutoff into a throwaway copy, runs the pipeline to the watch (simulated review: every
candidate confirmed), and records: status, watched or not, weight, areas, signs, and the shadow signs. Nothing later than the
cutoff is ever read. It never writes to data/ or the history store of the real copy.

Variants scored: `current` (Q-01..Q-12), `current+Q-13` .. `current+Q-17` (each shadow sign counted as if promoted), `all`.

### 7.2 What it reports (backtest report, script-computed)

Per variant and cutoff: green churners at the cutoff (the base: churners whose status was green), watched among them (recall),
watched accounts that renewed (false watches), precision, lift over the base rate, median lead time (days from first watch to
renewal), and the calibration table (watch weight bucket -> accounts, churned, rate) with counts. Agreement with the CSM's own
calls (`status_feedback`) when any exist. Small numbers are printed as counts, never only as rates.

### 7.3 Promotion rule

A shadow sign joins the watch only if, on the later half of the CSM's own past renewals (split by renewal date, an account in
one half only), it raises recall at the same or better precision, and the CSM agrees with what it caught. Sample (fictional)
data can test the machinery and show how the report reads; it cannot show that a sign predicts real churn, because the
sample world's churn rates are assumptions written into `evals/green_churn/backtest_world.json`. So no sign is promoted on
sample data alone.

## CSM wording and history

CSM-facing text calls the watch figure "watch weight" (JSON keeps `points`), says what the watch is under the digest heading, names the step's date
as `talk_by` ("by <talk_by> (renewal <date>)"), and writes the step as the CSM's own task ("Your task: ask the AE (name) to ..."). A Top-N action on a
watched account says "(also on watch, see below)"; the watch line says the open adoption action covers the unused features. Q-10 names the green line
(`quiet.health_green_line` in config/history.json; the claim is made only when the last reading is at or above it). Q-09's evidence quote is "no renewal
opportunity on record as of <as_of>". `state/health/history.json` records the watch per day ({points, indicators}); each watch entry has `since` (first
date of the unbroken run), `days_on_watch` (worked out by health_status.py) and `change` (new, up from <w>, down from <w>, same). The board's trajectory
marker reads "Trend (context only)".

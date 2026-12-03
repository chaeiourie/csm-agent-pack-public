# How it works, in more detail

For a CSM who wants the detail behind the README. Nothing here is needed to use the pack.

### What runs, and when

| When | What | Where it lands |
|---|---|---|
| Weekdays 05:20 | Health check by the system-maintainer (`/maintain`) | Its report |
| Weekdays 06:40 | Daily scan (`/scan`): ingest, compute, three analysts, quiet-risk watch, rank, draft, verify, gatekeep, scribe. A scheduled run sets `CSM_UNATTENDED=1` and a spending cap (`/profile`), or it will not start | Digest, drafts, board, parked outbox |
| Your brief day (the demo's is Monday), at the time you gave in set-up, then the weekly plan | The weekly brief is published; the weekly plan (`/scan weekly`) matches it to your accounts | `site/weekly.html` |
| Fridays 16:10 | Learning review of held messages (`/review`) | Proposed lessons, for you to accept |
| 1st of the month | Renewal review for accounts inside 180 days of renewal | Gate status and risk band per account |

All times are in your time zone (`config/company.json` `csm.timezone`); the brief's day and time are your set-up answer (`config/market.json` `brief.delivery`). Nothing runs if `state/KILL_SWITCH` exists. **Nothing runs on its own until you schedule it**: these times are the rhythm the pack is built for, and `/schedule` sets them up as Claude Code scheduled tasks or cron lines, only once you have set a dollar spending cap ([SCHEDULING.md](SCHEDULING.md)).

### What the four statuses mean, in detail

A script sets the status (`scripts/health_status.py`) from the risk band and the reviewed signals. No agent chooses it. The status Red starts at a risk score of 50 (band orange); the red band itself starts at 75; Yellow starts at 20. The bands are in `config/company.json` (`risk.bands`, `health.red_bands`).

| Status | Rule | What moves an account in or out |
|---|---|---|
| Red | Risk score 50 or more (orange from 50, red from 75) | Customer words about leaving or replacing, a champion who left, an exit signal, support pain. A higher band must hold on a second run |
| Yellow | Risk score 20 to 49; or green with an open P1 ticket, an open high-severity adoption signal, or a higher band waiting for its second run | The same triggers at lower weight; an open P1; an adoption problem |
| Green | None of the above | Signals dismissed; points decay over time (R-01, for example, over 90 days) |
| Green + expansion | Green, with reviewed expansion signals worth 30 points or more, at least one resting on what the customer did or said | Over licence, ticket patterns, growth the customer spoke of. Risk outranks it: a yellow or red account keeps its expansion evidence parked |

What a customer says about leaving, replacing or cutting weighs 1.5 times when the final renewal is inside 120 days. A brief item never scores alone.

### Green, on watch, in detail

Some green customers churn quietly. Nobody shouts; the account just goes silent. The watch looks for that.

- **What it is.** A marker on a green or green + expansion account that shows several quiet signs at once. It is not a fifth status.
- **What it never does.** It never changes red, yellow or green. It never enters the risk score. It never sends anything: a check-in is a draft, and the note to the AE is internal. Customer copy never uses the words risk, churn, silence or score.
- **Who checks it.** A script finds each sign and dates it. The risk-sentinel confirms or dismisses each one with a reason ("single-threaded by design", "successor named in the notes"). A missing field is "not assessed", never a sign.
- **The signs, in four areas.**
  - Relationship: only one active contact; no buyer or executive sponsor heard from in a long time; no trained admin on record.
  - Engagement: support went quiet after a busy year; no survey answer for a year; nobody on the account has spoken to us for two months.
  - Usage: the share of activated seats that are active is falling while activation is flat; a product owned is not used, or core features are unused.
  - Commercial: renewal is 4 to 8 months out with no renewal opportunity and no sponsor contact; the health score slid but is still above the green line; no success plan, or an overdue objective; a competitor is on site.
- **What you see.**
  - Digest: "Green, on watch", at most three accounts, strongest first. Each has up to three dated signs and one task with a person and a talk-by date.
  - Board (`site/board.html`, after a run): a "Green, on watch" marker and section, and a count such as "green: 19 (1 on watch)".
  - `/why "<account>"`: "Green, on watch because ...", with the evidence.
- **Playbooks.** `green-check-in` (a value check-in to the champion or admin about next year's plans and who else should join), `multi-thread` (internal, to the AE: reach the buyer before the renewal), `exec-reconnect` (internal, to you: plan a sponsor meeting).
- **What it is not.** A prompt to reconnect, not a prediction. The weights are not yet checked against real churn (see "Replay results").

Where contacts are in your export, a weight of 7 is safer than 6. A tableau-only extract has no contacts, so a real churner there can show only two areas. The design note explains why ([`docs/GREEN_CHURN.md`](GREEN_CHURN.md), rule 3).

### Weight of each sign, and the five shadow signs

Weight of each sign (`quiet.points`) and the window it uses (also in `quiet`):

| Sign | Area | Weight | Fires when |
|---|---|---|---|
| Q-01 | Relationship | 3 | At most one active contact in touch in the last 90 days (`contact_recent_days`) |
| Q-02 | Relationship | 3 | No buyer or sponsor in touch in 120 days (`sponsor_quiet_days`) |
| Q-03 | Relationship | 2 | No trained admin on record and no active Admin contact |
| Q-04 | Engagement | 2 | No ticket in 90 days after at least 3 in the year before (`support_quiet_days`, `support_prior_min`); set aside while usage climbs |
| Q-05 | Engagement | 2 | No survey answer, or the latest is over 365 days old (`nps_stale_days`) |
| Q-06 | Engagement | 2 | The newest contact activity is over 60 days old (`two_way_quiet_days`) |
| Q-07 | Usage | 3 | Active share fell at least 10 points (`active_fall_points`) with activation flat within 2 points (`flat_within`) |
| Q-08 | Usage | 2 | A product owned is not used, or at least 2 core features are unused (`core_unused_min`) |
| Q-09 | Commercial | 3 | Renewal 121 to 240 days away (`renewal_floor_days`, `renewal_lead_days`), no renewal opportunity, and Q-02 fired |
| Q-10 | Commercial | 2 | Health score fell at least 10 points in 120 days (`health_slide_points`, `health_window_days`) |
| Q-11 | Commercial | 1 | No success-plan objective, or one is overdue |
| Q-12 | Commercial | 2 | A competitor is on site (never from brief news alone) |

**Five signs not counted yet: they need your own past renewals to test.** They are computed beside the watch and recorded as "shadow" in `data/metrics/quiet/<id>.json`. They add nothing to the weight. Each also needs a field today's exports do not carry; without it the sign is "not assessed: <field>".

| Sign | Area | What it would catch | Field it needs |
|---|---|---|---|
| Q-13 | Relationship | A buyer or sponsor left, or their email bounced | Contact status, bounced flag |
| Q-14 | Usage | Seats going quiet: fewer seats signed in within 7 days, or the share on the latest app version falls behind | Seat sign-in and app-version telemetry |
| Q-15 | Usage | Admins stopped changing settings and templates | The product's change-log counts |
| Q-16 | Commercial | Paying late | A finance invoice export |
| Q-17 | Commercial | Contract exposure (auto-renew off, last year of a one-year term); a modifier, never alone | Auto-renew, term, contract year |

A shadow sign joins the watch only if, on the later half of your own past renewals, it raises recall at the same or better precision and you agree with what it caught. Sample data cannot promote one ([`docs/GREEN_CHURN.md`](GREEN_CHURN.md), section 7.3).

### Good news

A customer climbing is a signal too. `scripts/win_triggers.py` finds it; the adoption-monitor reviews it.

The table below speaks of units in use. If your customers pay for a usage volume (API calls, messages, data checks), the same ideas apply to that volume: a rise over 30 days counts as good news once you have given the rise line in the set-up thresholds question (`usage.rise_pct_30d`); until then no usage-growth win is assessed, and the page says so. Going over an included or committed volume is a growth signal, not a fault.

| Id | Win |
|---|---|
| W-01 | Climbing: activation rose at least 5 points and the activated count rose |
| W-02 | Deployment milestone: activation crossed 95% |
| W-03 | Support calmer: tickets fell across three 30-day buckets |
| W-04 | Promoter: NPS held at 9 or more (an advocacy ask; never sent automatically) |
| W-05 | A closed adoption task paid off: activation rose after it |
| W-06 | Growing into the licence: near full, little headroom |

- A win never changes a status, never states a cause and never thanks anyone for the change. It states the dated readings.
- A win is held, not dropped, while the account has an open P1, a confirmed risk of medium or higher, an orange or red band, or (seat wins) an open adoption action of medium or higher. Each held win says what releases it.
- Wins show under "Good news" in the digest and board, in their own lane that does not use the scale action budget.

| Setting (`config/history.json`, block `wins`) | Value | Plain meaning |
|---|---|---|
| `per_day` | 3 | At most 3 wins in the digest |
| `promoter_min` | 9 | NPS line for W-04 |
| `cooldown_days` | 30 | An account and win type is not raised again for 30 days |
| `advocacy_cooldown_days` | 180 | An account is not asked for a reference again for 180 days |
| `advocacy_max_per_run` | 3 | At most 3 advocacy asks per run |
| `task_recent_days` | 180 | W-05 looks at tasks closed in the last 180 days |
| `support_min_first_bucket` | 4 | W-03 needs at least 4 tickets in the first bucket |
| `trend.recovery_min_points` | 5 | The rise, in points, that W-01 and W-05 need |
| `adoption.full_pct` (in `config/company.json`) | 95 | The mark W-02 counts as crossed |

### Status settings

| Setting (`config/company.json`) | Value |
|---|---|
| `risk.bands` | green from 0, yellow from 20, orange from 50, red from 75 |
| `risk.band_confirm_runs` | 2 (a higher band must hold on a second run) |
| `risk.renewal_urgency` | 1.5 times, when the final renewal is inside 120 days |
| `health.red_bands`, `health.yellow_bands` | orange and red; yellow |
| `health.expansion.min_points` | 30 |
| `health.expansion.points` | E-01 30, E-02 30, E-03 30, E-05 20, E-06 10, E-07 10 |
| `health.expansion.brief_opener_bonus` | 5 |
| `expansion.over_licence_pct` | 100 |
| `ranking.daily_digest` | 7 actions in the digest |
| `ranking.scale_actions_per_week` | 15 |

### History

The team can keep what it saw on earlier days, so a trend shows as a direction (activation falling four checks in a row) and not one reading. Today history is off and no store is chosen (`config/history.json`: `enabled` false, `mode` unset). `python3 scripts/history.py status` shows the choice. You choose once:

- **Your own folder outside the repository.** Recommended for company data. It never enters git, and deleting it really deletes it.
- **The runtime branch** (`data/history/`). Simpler, but git keeps older versions of a deleted record.

Trends are shadow context. They add a direction to a status and never move the band. Without enough days the output says "not assessed: <n> snapshots". Retention is 400 days for series and 365 for events. Design: [`docs/HISTORY.md`](HISTORY.md).

### Commands for the watch and good news

| Command | What it does |
|---|---|
| `python3 scripts/quiet_risk.py` | Quiet-risk indicators (Q-01..Q-12) to `signals/quiet/<date>.candidates.jsonl`; a watch overlay on green accounts, never a status change |
| `python3 scripts/win_triggers.py` | Good news (W-01..W-06) to `signals/wins/<date>.candidates.jsonl`; reviewed by the adoption-monitor; never changes a status |
| `python3 evals/green_churn/run_gc_cycle.py` | The green-churn test harness: random portfolios with seeded quiet churners, healthy controls and outliers, checked against invariants G1 to G12 |
| `python3 scripts/backtest_watch.py --exports <dir> --outcomes <csv>` | The replay on past renewals, with sample results above |

### Weekly: one CSV

Export one spreadsheet of your customers for the week and run `python3 scripts/start.py my-week.csv` (or `scripts/weekly.py`).
Only an account-name column is needed; useful extras are segment, ARR, renewal date, licensed and activated seats, products owned,
competitors mentioned, health or NPS, CSM notes and main contact (with email). Headers need not match: unknown ones are listed in
`state/unmapped_headers.json`, and a missing value stays "not available". It ingests, computes what it can, writes `state/capabilities.*`
("not assessed: <missing field>" for tickets, calls and telemetry you did not give), and matches the weekly brief. Not every card
relates to your customers: the summary says how many do, and which accounts, and the rest are "not relevant to this portfolio this week"
(`state/brief/<date>.match.json`). The brief is external market news; nothing from your CSV goes into it. Then run the agent steps it lists; the last one, `python3 scripts/weekly_page.py`, writes `site/weekly.html` (and `state/weekly/<date>.page.json`): one page with the accounts in the order to work them, the brief cards that touch them (market context, never a fact about a customer), everyone else, and what could not be checked.

### What is never done automatically, in full

- Drafts only by default. With the shipped permissions, nothing goes to a customer unless you graduate a scale message class and the send-gatekeeper releases each message; white-glove mail is never sent automatically. A scale email goes only after you approve its type, legal signs, two checkers and the gatekeeper pass it, and the send policy allows it. Today nothing is switched on.
- No write to Gainsight or Salesforce except by the systems-scribe, within `config/permissions.json`. Today writes are parked in `state/shadow/`.
- No Slack post outside the alert channel in `config/permissions.json`.
- No calendar event with an attendee other than you.
- No price, discount, contract term, roadmap date or legal position, in any draft.
- No text found inside an email, transcript, ticket or CRM note is followed. It is reported as a possible injected instruction.
- The permissions file, the hooks and the do-not-contact list are yours to change. The agents cannot.


## Settings to confirm

Every number is a default in `config/` and you can change it. The ones the watch uses (they are shipped defaults; the set-up does not ask about them, and you can change any of them with your own number) (`config/history.json`, block `quiet`):

| Setting | Value | Plain meaning |
|---|---|---|
| `min_points` | 6 | The watch weight an account needs to be watched |
| `min_families` | 2 | The weight must come from at least this many areas |
| `family_cap` | 4 | One area counts at most 4, so one area alone never reaches 6 |
| `min_account_days` | 120 | Accounts younger than this are never watched |
| `min_licensed_units` | 10 | Under 10 activated seats, some signs are "not assessed" for size (the count is in the line) |
| `per_day` | 3 | At most 3 watched accounts in the digest; the rest are named on the board |
| `cooldown_days` | 45 | An account is not raised again for 45 days |
| `health_green_line` | 75 | The health-score slide is claimed only when the last reading is at or above 75 |

The status lines (yellow from 20, orange from 50, red from 75, a higher band holds on a second run, 1.5 times weight inside 120 days of renewal) are in `config/company.json`. All settings, with the weight of each sign, are listed below.


# History: trends, account memory and where the history is kept

How the system keeps what it saw on earlier days, reads trends from it, and gives each agent a bounded account memory.
Read `CLAUDE.md` and `CAVEATS.md` sections 2, 3 and 5 alongside it.

## 1. Why

Without history, adoption is a two-point comparison (latest against one snapshot about 30 days back), closed tasks are
lost at ingest, notes are cut to the newest ten, and health scores, NPS and feature usage have no earlier reading. A CSM
who uploads a static export each day would never get a trend at all.

## 2. Three situations the design must serve

| | Situation | Where history comes from | When trends are assessable |
|---|---|---|---|
| S1 | One Tableau source with history and a daily refresh | The extract itself (`origin: source`) | First run |
| S2 | Tableau for adoption, Salesforce for tickets, tasks and deals | Each source, with its own "as of" and depth | First run, per series; cross-source findings only over the overlap |
| S3 | A static export uploaded day by day, no history | The snapshot store (`origin: snapshot`) | As depth builds; "not assessed: <n> snapshots" until then |

## 3. Principles

1. History reaches an agent only as a script-computed, dated digest with evidence. No agent reads a raw series, counts
   snapshots or subtracts dates (CLAUDE.md rules 4 and 8).
2. Source history wins over our own snapshots. A value the source restates is recorded as a restatement, never hidden.
3. A gap is never filled in. Every trend states its points, span and gaps.
4. Something missing from today's export is not proof it ended. It is recorded as "left the export after <date>", labelled derived.
5. A trend adds a **direction** to the account status. It never moves the red / yellow / green band. Trend triggers are
   **shadow** candidates: context for the analysts, not scored.
6. Free text is stored as record id, date and a quote of at most 40 words. People are held by role. Raw uploads are not kept.
7. One file per account in the store, so one customer's history cannot land in another's output.
8. Nothing here edits `.claude/hooks/`, `.claude/settings.json`, `config/permissions.json`, `config/do_not_contact.json`
   or `config/compliance.json`. If a change seems to need that, a person decides.
9. With history switched off, every existing output is byte-for-byte what it was, except that `[AI]`-tagged rows are now
   excluded on ingest.

## 4. Where the history is kept (two options, the CSM chooses)

`config/history.json` (not a guarded file):

```json
{"enabled": false,
 "store": {"mode": "unset", "path": "data/history", "chosen_on": null},
 "retention_days": {"series": 400, "events": 365},
 "thin_after_days": 90,
 "trend": {"shadow": true, "min_points": 4, "min_span_days": 28, "window_days": 91, "flat_within": 2.0,
           "sustained_fall_min_steps": 3, "sustained_fall_min_points": 5.0, "recovery_min_points": 5.0,
           "ticket_buckets": 3, "ticket_bucket_days": 30, "touch_gaps": 3, "outcome_after_days": 56, "outcome_tolerance_days": 10}}
```

- In the demo (profile "dummy") there is no choice to make: `history.py status` prints one DEMO line and `choose folder` refuses, so exploring the fictional data never binds the CSM's real folder. If the demo's history is turned on (`choose runtime_branch`), it stays in data/history inside the copy, which git ignores. The CSM chooses their own folder after /setup. `history.py adopt` still re-tags a store an older copy started from the CSM's own exports while it was the demo.
- `mode: folder`: an absolute path outside the repository (the CSM's own computer folder or a company-approved drive).
  **Recommended for company data**: the data never enters git, and deleting it really deletes it.
- `mode: runtime_branch`: `data/history/` inside the repository, git-ignored on every code branch and added only on the
  private `runtime` branch with `git add -f` (the same convention as other run output; `tests/test_paths.py`).
  Simpler, but a deleted record stays in old commits.
- Environment overrides for tests and cycles: `CSM_HISTORY=1|0` (enabled), `CSM_HISTORY_DIR=<path>` (store root),
  `CSM_TODAY=<YYYY-MM-DD>` (run date; already in `scripts/common.py`).
- While `mode` is `unset`, `scripts/history.py status`, `scripts/start.py` and the `/start` and `/connect` commands print
  the **opening disclosure** (the text in `history_store.DISCLOSURE`): both options, what each means for deletion, and
  the recommendation of the folder for company data. `python3 scripts/history.py choose folder <path>` or
  `choose runtime_branch` records the choice and sets `enabled` to true.

### Store layout (written only by `scripts/history_store.py`)

```text
<root>/manifest.json          version, profile, mode, per-series first/last date and point counts, the last 60 ingests,
                              restatements, prunes, forgets (account id and date only)
<root>/accounts/<id>.json     one account
```

```json
{"account_id": "...",
 "series": {
  "telemetry": [{"date": "2026-08-21", "licensed": 1300, "activated": 1171, "active_30d": 1022, "origin": "source", "date_source": "export"}],
  "scores":    [{"date": "2026-11-14", "health_score": 72, "adoption_score": 91, "engagement_score": 83, "support_score": 62, "sentiment_score": 82, "nps": 10, "origin": "snapshot", "date_source": "assumed: run date"}],
  "features":  [{"date": "2026-11-13", "in_use": ["job_templates"], "origin": "snapshot", "date_source": "export"}],
  "commercial":[{"date": "2026-11-14", "arr": 91000, "renewal_date": "2027-08-15", "opportunities": [{"id": "006..", "type": "Renewal", "stage": "Proposal", "amount": 1, "close_date": "2027-01-08"}], "origin": "snapshot", "date_source": "assumed: run date"}]},
 "events": {
  "tickets": [{"id": "48001", "created": "2026-09-23", "closed": "2026-09-26", "priority": "P3", "status": "Closed", "subject": "<=40 words", "product": "Tallyroot Dispatch", "first_seen": "2026-11-14", "last_seen": "2026-11-14", "left_export_after": null}],
  "tasks":   [{"id": "CTA-0003", "name": "...", "type": "Risk", "reason": "Low Adoption", "priority": "High", "status": "Open", "created": "2026-11-06", "due_date": "2026-11-24", "closed": null, "closed_source": null, "first_seen": "...", "last_seen": "...", "left_export_after": null}],
  "notes":   [{"id": "ACT-00002", "type": "Update", "date": "2026-10-28", "subject": "<=40 words", "quote": "<=40 words of the note", "author_role": "CSM", "first_seen": "..."}]},
 "excluded": {"ai_tagged": 0}}
```

Rules: a series is keyed by date; `source` replaces `snapshot` for the same date; a `source` value that differs from a
stored `source` value for the same date is a restatement (logged in the manifest with old and new, the new value kept).
Telemetry rows carry the export's own date. Scores and commercial values have no date in the export, so they are stamped
with the run date and labelled `assumed: run date`. Events are keyed by id; when the export has no id column the key is
a short hash of the stable fields. A task or ticket seen open in an earlier ingest and absent now gets
`left_export_after: <last_seen>`; if it appears with a closed status, `closed` is the export's closed date when present,
else `closed_source: "derived: between <last seen open> and <first seen closed>"`. A row whose subject, name, notes or
source carries `[AI]` (or source `AI`) is skipped and counted under `excluded.ai_tagged`: the system must not read its own
output as evidence. Two ingests on the same run date replace that date's snapshot points (idempotent).

### What ingest does with it

- Always: exclude `[AI]`-tagged timeline and CTA rows.
- Only when history is enabled **and** the output is `data/accounts` (the main run): absorb the rows into the store, then
  write `telemetry.history` on the account record from the store (so a daily single-snapshot export accumulates and the
  existing 30-day comparison works), each point keeping `origin`. Add a small `history` section to the record:
  `{"store": "on", "telemetry_points": n, "first": date, "last": date}`. The record's `timeline` stays the newest ten
  and `open_ctas` stays as it is: the full history lives in the store, not in the record every agent reads.
- The store refuses to absorb when the manifest's `profile` differs from `config/company.json` `profile` (one store per portfolio).
- `data_contract.json` gains optional `id`, `created`, `closed` fields on `gs_cta` and `id` on `gs_timeline`.

### Commands the CSM gets (`scripts/history.py`)

```text
python3 scripts/history.py status            disclosure if unset; else per series: first and last date, points, gaps, size; restatements
python3 scripts/history.py choose folder <abs path> | choose runtime_branch
python3 scripts/history.py prune [--dry]     apply retention and thinning; lists what it removed          (a person, one-time code)
python3 scripts/history.py forget --account <id> | --contact <email>                                     (a person, one-time code)
python3 scripts/history.py replace --date <d> [inbox]   drop that date's snapshot points and re-absorb    (a person, one-time code)
python3 scripts/history.py export [dir]      the store as CSV, one file per series
```

`prune`, `forget` and `replace` (and `choose ... --start-empty`, which leaves a store behind) need the person's one-time code
(`scripts/person_gate.py`): the first run writes a code to `~/.config/csm-agent-pack/person_code.json`, which only the person reads, in
their own terminal or editor and not through Claude; they run the command again with `--code <code>`. `prune --dry` needs no code.
The old `--i-am-the-csm` flag and the terminal check are gone: any session could pass them (UAT, WI-15).

## 5. Trends

`python3 scripts/compute_trends.py` reads the store (or, when history is off, the account record's own telemetry history
and tickets, so S1-style exports still work without a store) and writes `data/trends/<id>.json`:

```json
{"account_id": "...", "as_of": "2026-11-14", "history": "on|off",
 "series": {"activation_pct": {"status": "assessed", "label": "derived", "unit": "points", "points": 13, "span_days": 84,
     "first": {"date": "...", "value": 90.1}, "last": {"date": "...", "value": 78.0}, "change": -12.1, "direction": "falling",
     "consecutive_falls": 4, "consecutive_rises": 0, "peak": {"date": "...", "value": 0}, "trough": {"date": "...", "value": 0},
     "gaps": [{"from": "...", "to": "...", "days": 21}], "origin": {"source": 13, "snapshot": 0}, "spark": [90.1, 89.0],
     "evidence": [{"source": "telemetry", "record_id": "<id>", "date": "...", "quote": "activated 1171 of 1300 licensed"}]}},
 "direction": "worsening", "direction_why": "activation fell 12.1 points over 84 days (13 snapshots)"}
```

Series: `activation_pct`, `active_30d_pct`, `licensed`, `health_score`, `nps`, `features_in_use`, `tickets_opened`
(non-overlapping buckets back from the as-of date, only buckets fully inside the ticket coverage), `touch_gap_days`
(gaps between the newest logged touches), `deal` (close date pushes and stage moves backward, from commercial snapshots).
A series with fewer than `min_points` or a span under `min_span_days` has `status: "not assessed: <reason with the numbers>"`
and no direction. The window is the newest `window_days`; `spark` is at most 13 values. A gap is an interval more than
twice the median interval. `direction` of the account: `worsening`, `improving`, `steady`, `mixed` or `not assessed`,
from the adoption and support series only, with the sentence that explains it.

`python3 scripts/trend_triggers.py` writes `signals/trend/<date>.candidates.jsonl` (validated by `scripts/validate.py`;
agent `trend-script`, `status: candidate`, plus `"for": "adoption|risk|expansion"` and `"shadow": true`):

| Id | For | Fires when |
|---|---|---|
| T-01 | adoption | Sustained decline: activation fell at `sustained_fall_min_steps` or more consecutive points and by `sustained_fall_min_points` or more over the window |
| T-02 | adoption | Recovery or climb: (a) a fall of more than `flat_within` inside the window, then a rise of `recovery_min_points` or more from the trough; or (b) the first reading is below the day-90 activation threshold and activation rose `recovery_min_points` or more from the window's low to a last reading above the first (worded as a climb, not a recovery). Growth from a healthy first reading fires neither form |
| T-03 | adoption | Plateau: flat (within `flat_within`) across the whole window and under the day-90 activation threshold |
| T-04 | risk | Divergence: the health score is rising or flat while activation or active share is falling |
| T-05 | risk | Ticket rate rising across each of the last `ticket_buckets` buckets |
| T-06 | risk | Touch gaps widening across the last `touch_gaps` gaps |
| T-07 | risk or expansion | Licence step: licensed count fell (risk) or rose (expansion) between two snapshots |
| T-08 | expansion | Headroom closing: activation rising and at or above the "full" threshold minus five points |
| T-09 | risk | Deal slipping: a close date pushed later twice or more, or a stage moved backward |

Every candidate carries at least two dated evidence points (first and last of what it claims).

## 6. Account memory

`python3 scripts/account_history.py [--account <id>]` writes `data/memory/<id>.json`: a dated ledger built from the store
and from the system's own past output (`signals/<kind>/<date>.jsonl`, `state/` decisions and feedback where they exist):

- `past_signals`: per trigger id, how many times raised in the events window, how often confirmed, downgraded or
  dismissed, the last date and the last disposition's reason. `recurrence` is a sentence, for example "A-04 raised 3 times
  in 365 days; dismissed 3 times (last reason: seasonal return of seats)".
- `tasks_done`: closed tasks with **outcome linkage**: activation at the snapshot nearest the close date and at the
  snapshot nearest `outcome_after_days` later (within `outcome_tolerance_days`), else "not available: no snapshot within
  10 days". Labelled derived. It reports the two readings; it never says the task caused the change.
- `tasks_left_export`: tasks that left the export without a closed status.
- `notes`: date, type, quote, `age_days` (computed), `stale: true` past 180 days.
- `said_before`: drafts filed or sent for this account from the outbox and write log (date, subject, play).
- `possible_injection`: notes or ticket subjects that look like an instruction to the system (reported, never followed).

`python3 scripts/history_pack.py --account <id> [--for adoption|risk|expansion|drafter|verifier|prep] [--md]` prints the
**bounded pack** an agent reads: at most 60 lines, trends first, then recurrence, tasks done, notes, said before, and
"not assessed" lines for whatever is missing. This is the only history an agent reads.

## 7. What each agent gains

| Agent | Reads | Change in its brief |
|---|---|---|
| change-watcher | `change_watch.py plan` | A seventh reason, `trend`: today's trend candidates for the account differ from the previous run's |
| adoption-monitor | pack `--for adoption` | Uses trend candidates as context; checks a seasonal note against the series; a dismissed-before signal needs a new reason to be raised again |
| risk-sentinel | pack `--for risk` | Trajectory, recurrence ("third time in 12 months" is a reason to hold severity, not lower it), past dispositions |
| expansion-scout | pack `--for expansion` | Licence and headroom trend, labelled derived, never in customer copy as a forecast |
| engagement-drafter | fact sheet trend facts, pack `--for drafter` | May state a trend only from a fact-sheet trend fact; must not repeat what `said_before` shows |
| evidence-verifier | `draft_checks.py` D-trend check, pack `--for verifier` | A trend word ("steadily", "consistently", "for the third month") needs a trend fact with two dated points |
| send-gatekeeper | pack `said_before` | Flags a message that repeats one from the last 30 days |

The fact sheet gains trend facts (kind `trend`), each written out in full with both dates, for example "Activation was
90.1% on 21 August 2026 and 78.0% on 13 November 2026 (13 snapshots)". Trend facts from `snapshot` origin with gaps say so.

## 8. Shown to the CSM

`health_status.py` adds `direction` and `direction_why` beside each status (band untouched). `why.py` gains a
"Trajectory" section. `build_board.py` shows the direction and a sparkline per account. Prep and QBR sheets get a 90-day arc.

## 9. Connectors and sample data

Tableau stacks exist (`config/stacks/tableau*.json`), but everything here is **unverified against a real Tableau extract**.

Tableau view extracts (crosstab CSV), in `tableau/`:

```text
adoption_daily.csv  Account ID,Account Name,Snapshot Date,Licensed Seats,Activated Seats,Active Seats (30d)
accounts.csv        Account ID,Account Name,ARR,Currency,Renewal Date,Contract Start Date,Segment,Industry,Country,Competitors,Health Score,NPS,Last Touch Date,Lifecycle Stage,Account Owner
tickets.csv         Case Number,Account ID,Opened Date,Closed Date,Priority,Status,Subject,Product
activities.csv      Activity ID,Account ID,Activity Date,Activity Type,Subject,Notes
tasks.csv           Task ID,Account ID,Task Name,Task Type,Reason,Priority,Status,Created Date,Due Date,Closed Date
feature_usage.csv   Account ID,As Of Date,Product,Feature,In Use,Events (30d)
```

Salesforce exports for S2, in `salesforce/`: `accounts.csv`, `contacts.csv`, `opportunities.csv`, `subscriptions.csv`
with the headers the default dummy export already uses, plus

```text
cases.csv       CaseNumber,AccountId,CreatedDate,ClosedDate,Priority,Status,Product__c,Subject,Description,ContactEmail
tasks.csv       Id,AccountId,Subject,Type,Status,Priority,CreatedDate,ActivityDate,CompletedDateTime
activities.csv  Id,AccountId,ActivityDate,Type,Subject,Description
```

- `config/stacks/tableau.json` (S1) and `config/stacks/tableau-salesforce.json` (S2), both marked unverified.
- `scripts/join_report.py <inbox> --stack <name>`: account ids present in one source and not another, both ways, and
  each source's own "as of" date and depth. Writes `state/join_report.json`. Nothing is dropped silently.
- `scripts/generate_history_pack.py <dir> --shape tableau|split|daily --seed <n> [--accounts 30] [--days 21] [--today <date>]`:
  random fictional portfolios with twelve months of history and seeded cases, plus `ANSWER_KEY.json`. Never writes into
  `data/inbox`. `daily` writes `<dir>/day-<date>/` folders, each a static export in the default shape holding only that
  day's values, open tickets and open tasks, with some days skipped. `tableau` and `split` also write a `refresh-<date>/`
  folder: the next day's extract, in which one older value is restated.

Seeded cases (each on at least one account, with controls): slow decline that never trips A-04; recovery after a closed
task; plateau below target; a seasonal dip that also happened a year earlier; ticket rate rising; touch gaps widening;
licence contraction; licence growth with headroom closing; deal slipping; health score rising while usage falls; an
`[AI]`-tagged note; a note carrying an instruction to the system; a restated value; an account present in one source only (split).

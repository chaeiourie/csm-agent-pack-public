# The change-watcher: skipping unchanged accounts without losing sight of them

On by default since 28 Nov 2026 (`watch.enabled` in `config/company.json`). Set it to `false` and every account goes through every analyst every run, as before.

## What it skips, and what it never skips
It skips one thing: the analysts' (adoption-monitor, risk-sentinel, expansion-scout) re-reading of a green, non-white-glove account where nothing that matters moved. That account's last reviewed decisions are carried forward, marked `carried_from <date>`, with their original dates.

Every day, for every account, skipped or not, the scripts still run: ingest, metrics, risk score and band, status, the quiet-risk watch (Q-01 to Q-12), the renewal risk register and the board. A skipped account is therefore in the status table, can be put "on watch", can enter the renewal risk register, and shows on the board with a "Carried forward" note naming the date of the review its decisions come from and how many days nothing changed.

Never skipped: white-glove accounts; any account that was not green at the previous run; an account with an injection flag; every account when the rules change; every account when the previous run left no reviewed risk file (`no_prior`).

## Why an account comes back into review
`record` (a record changed), `market` (the weekly brief names its vendor), `clock` (a candidate appeared, changed or went, including by the calendar), `trend`, `quiet` (a quiet-risk indicator appeared or went), `silent`, `stale` (weekly sweep, staggered per account, and at most `max_carry_days` = 7 days), `rules`, `always`.

**Silence is a signal.** If no record of an account changed (telemetry excluded) for `watch.silent_days` (default 5) days, the account is fully reviewed once its last full review is that old, and the plan says "silent: no record changed for N days". An account that never changes is therefore looked at every 5 days, an account that changes is looked at when it changes and at least weekly. On a day when no account changed anywhere the exports probably did not refresh; that is said in the plan and silent reviews are not raised that day (the weekly sweep still runs).

## What was checked on 28 Nov 2026, and what was not
Checked (`tests/test_watch_silence.py`, in the gate; the same file with `--repo <copy>` repeats it on another company): a multi-day run through the script steps of a daily scan, with an export that stays alive, one account that never changes, and one seeded real change on a carried account. Each day, the accounts whose status, risk band or candidate triggers moved (read from the outputs, not from the watcher) were compared with the accounts reviewed that day.
- Tallyroot (seat, 12 days), Marrowlake (device, 14 days), Streamwell (usage, 14 days): no moved account was ever carried. The silent account was reviewed on the days its rule says, was in the status table, the board (with the carried note) and the quiet-risk summaries on every carried day. A quiet-risk change and a dead export feed and a missing previous decision file each behave as above.
- Share of accounts reviewed per day, upper bound (record-only changes counted as reviewed): about 61% (Tallyroot), 58% (Marrowlake), 72% (Streamwell), against 100% with the watcher off. Most of what remains is white-glove and non-green accounts, which are always reviewed, so the saving is larger on a book with many green scale accounts. The first week has one day (day 8) when every account is reviewed at once, because every account was first reviewed on the same day; steady state is staggered.

Not checked: a real week of real data; whether an analyst's judgement on a reviewed account is right (no model was run, the analysts were stood in for by copying their last decisions); how often the change-watcher agent marks a record-only change routine and whether it is right; books of hundreds of accounts. A change that moves nothing the scripts compute (for example a telemetry-only drift that crosses no threshold) is carried by design.

# The renewal risk register

One row for each account that needs a named recovery plan. It answers "which accounts are we trying to save, who owns each, what is the plan and by when, and has anyone touched it lately?" It is a list for the CSM, shown on the board after the top list. It reads what the run already produced. It never changes a status, never sends anything and never writes to Gainsight or Salesforce.

## Who is on it

An account is enrolled when any one of these is true. The numbers and lists are in `config/company.json`, under `risk.register`.

| Rule | In words | Setting |
|---|---|---|
| red | Its status is Red | none |
| risk_renewal | It has a risk reason (the codes `risk` or `champion`) and its renewal is inside 180 days | `enrol_reason_codes`, `enrol_risk_within_days` |
| trigger | A reviewed risk signal in the list is open at or above the minimum severity (default R-01, R-04 and R-10, medium) and it counts toward the score | `enrol_triggers`, `enrol_min_severity` |
| green_churn | It is Green on its numbers, but the champion or sponsor has left, and the renewal is inside 180 days | `enrol_green_churn`, `enrol_risk_within_days` |

**Green churn.** A champion who left makes an account Red inside `health.champion_red_days` of the renewal (see `docs/GREEN_CHURN.md`). Outside that window the account stays Green and carries a green-churn flag. Those accounts are the likeliest to be forgotten, so the register enrols them once the renewal is inside the register's own window (180 days by default), which is wider than the red window. The row says it was enrolled for green churn and its status still reads Green. Setting `enrol_green_churn` to false turns this off.

**Quiet-risk watch** accounts (Q-01 to Q-12) are not enrolled by the watch alone. That overlay has its own list. Such an account joins the register only if one of the rules above is true.

A renewal date that has already passed counts as inside the window: it is a record to fix, and the account still needs a plan.

An account that stops qualifying leaves the register. Its entries stay in `reviews/risk_register.jsonl` and come back if it re-enrols.

## The nine fields

1. Account.
2. Status and risk band (and the score).
3. ARR, with its currency. Missing or unreadable: "not available". A missing currency is said: "currency not available".
4. Renewal date and days to renewal, from the account record and `data/metrics`.
5. CRM forecast category, from the renewal opportunity that closes first. None, or blank: "not available".
6. Main risk, with evidence ids: the open, scored risk signal with the highest severity, its summary and the source, record id and date of its evidence. None open: "not available".
7. Owner.
8. Recovery plan.
9. Due date, and when the row was last updated.

Owner, recovery plan, due date and the note are the CSM's own words. Until the CSM gives them they read "not set". The script never fills them, and no agent writes them (the optional idea of the account-reviewer proposing a plan is not built: it would touch the same agent as the play-change work, and a proposed plan next to the CSM's own words blurs whose words they are).

## Stale rows

A row with no entry from the CSM in 14 days (`stale_days`) is flagged stale. A row that has never had an entry reads "New: needs an owner and a plan" (it counts as needing an update, but is not called stale). The CSM fills a row by saying it in chat, for example "Monsoon Peak plan is an exec call with the ops director, owner me, due 5 Dec"; the assistant records it with `risk_register.py say` and today's register is rebuilt at once. The digest and the briefing carry one line with the counts. The writer of the digest opening may state those counts and no others.

## Commands

    python3 scripts/risk_register.py            build today's register -> state/risk_register/<date>.json
    python3 scripts/risk_register.py --md       the same in words
    python3 scripts/risk_register.py update "<account name or id>" [--owner <text>] [--plan <text>] [--due <YYYY-MM-DD>] [--note <text>]

`update` appends one line to `reviews/risk_register.jsonl` with only the fields given. It refuses an unknown or ambiguous account, an unknown option, an option with no value, a due date that is not a date, and a call with nothing to record. The latest value of each field wins, and the newest entry's date is the "last update". The board and digest build the register from the same files, so they never disagree with the command.

## What it is not

It does not set a status or change one. It does not send or draft anything. It does not replace the action queue: the queue is what to do today, the register is who owns the recovery of an account and whether anyone is looking at it.

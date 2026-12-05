---
name: command-reference
user-invocable: false
description: Every script and evals command in the pack with its arguments and what it does. Read it when you need to know whether a script exists or how to call it; never guess a script name.
---
# Command reference

One line per script, as it was in CLAUDE.md. A script that is not on this list does not exist: do not invent one.

Run one `python3 scripts/<name>.py ...` per Bash call: no pipes, chains (; &&), cd, cat, ls, echo or heredoc Python, which stop an unattended run on a permission prompt. Read files with Read, Grep and Glob.

```
python3 scripts/generate_dummy_data.py     rebuild the fictional exports (the demo profile only: it refuses in a copy set up for a real company)
python3 scripts/fetch_brief.py [--check]   check the weekly brief's store (apps/sentinel) and copy the week
python3 scripts/mirror_brief.py [--check]   mirror the published CSM brief pages into site/brief/ (never manager pages); says when a week was not published
python3 scripts/no_trace.py count|check <file>|scan   the owner's no-trace terms (config/no_trace_terms.local.txt, never committed): how many, does a file or the repository carry one (by place, never the term)
python3 scripts/sync_competitors.py --check | --add-pillar-vendors [--dry-run]  the sentinel's live registry (sentinel-state branch, else the seed) against the competitor list, both ways; --check writes nothing; --add-pillar-vendors (monthly, the orchestrator's or a person's) appends new pillar vendors to config/company.json, skipping community-only and excluded_vendors
python3 scripts/compare_briefs.py <a> <b>    two week.json files: same week, vendors and tests?
python3 apps/sentinel/run.py --check-only [--offline | --live] [--force-refresh]   the sentinel copy: build and check, never deploy
python3 scripts/setup_stack.py <folder> --name <n>   work out a stack file from any exports
python3 scripts/api_pull.py config/api_sources/<n>.json [--since <date|last>]   any REST API -> inbox CSV; --since merges only what changed
python3 scripts/ingest.py [inbox] [--allow-fewer-sources]   exports -> data/accounts/ (built aside, swapped in whole), state/capabilities.*; STOPs when the same portfolio from the same inbox lost sources the last ingest read (the flag is the CSM's call)
python3 scripts/accept_data.py pack | status | check | confirm <id> | reject <id>   new or renamed columns: conflicts to decide, rule matches (proposals, NOT used until the CSM confirms), what waits for the data-mapper, what was withheld (docs/NEW_COLUMNS.md)
python3 scripts/accept_data.py move <account id>   confirm a white-glove-to-scale move the ingest held (the account stays white glove, nothing sent, until you do; the next ingest applies it)
python3 scripts/history.py status | choose folder <path> | choose runtime_branch | export   where the history is kept (the CSM chooses once; own folder recommended for company data)
python3 scripts/commit_run.py [--owner-asked] [-m "<message>"]   daily-scan step 9: git add -f and commit only the run-output paths (never state/writes.jsonl; data/history only on the runtime-branch choice) on `runtime`; STOP off `runtime` or in the demo without --owner-asked; never pushes
python3 scripts/history.py prune | forget --account <id> | replace --date <d>   a person's, with a one-time code (person_gate.py); never an agent's
python3 scripts/compute_trends.py, then python3 scripts/trend_triggers.py   -> data/trends/, signals/trend/<date>.candidates.jsonl (shadow: context only, never a status change)
python3 scripts/account_history.py, then python3 scripts/history_pack.py --account <id> [--for <role>]   account memory; the pack is the only history an agent reads
python3 scripts/win_triggers.py            -> signals/wins/<date>.candidates.jsonl: good news (W-01..W-06), reviewed by the adoption-monitor; never changes a status
python3 scripts/quiet_risk.py   -> signals/quiet/<date>.candidates.jsonl: quiet-risk indicators (Q-01..Q-12, docs/GREEN_CHURN.md); a watch overlay on green accounts, never a status change
python3 scripts/backtest_watch.py --exports <dir> --outcomes <csv> [--cutoffs 240,180,120] [--variants ...] [--out <json>]   replay the green-churn watch on past renewals (never reads past the cutoff)
python3 scripts/generate_backtest_pack.py <dir> --seed <n> [--accounts 80], then python3 evals/green_churn/run_backtest.py --seed <n> [--save]   fictional cohort with outcomes, and its replay report
python3 scripts/join_report.py <inbox> --stack <n>   accounts in one source and not another, both ways; each source's "as of" and depth
python3 scripts/generate_history_pack.py <dir> --shape tableau|split|daily --seed <n>   random fictional portfolios with history and an answer key (never data/inbox)
python3 scripts/run_date.py [--date | --days-to YYYY-MM-DD | --json]   the run date (the one "today": the demo's pinned date, or today in csm.timezone) and day counts against it; use it for every dated path and "in N days"
python3 scripts/compute_metrics.py --renewal-check   lists every renewal date to confirm with the AE (an anniversary, a date that fits neither the term end nor an anniversary, or a term conflict), from data/metrics; recomputes nothing
python3 scripts/compute_metrics.py         data/accounts/ -> data/metrics/
python3 scripts/adoption_triggers.py       -> signals/adoption/<date>.candidates.jsonl
python3 scripts/compute_risk.py candidates | score
python3 scripts/cluster_tickets.py prelabel, then python3 scripts/expansion_triggers.py
python3 scripts/llm_read.py plan | show --account <id> | record ... | done --account <id> | status   the LLM read of new calls and tickets beyond keywords (transcript-reader); findings at half weight
python3 scripts/account_review.py plan | context --account <id> | record --account <id> <file> | show   the whole-account review (account-reviewer): a proposed status, never a set one; may add one action where none is open
python3 scripts/briefing.py context | write <file> | show   the digest's plain-words opening and bounded re-order (briefing-writer); refuses an added or dropped action, an unknown number, a promise
python3 scripts/feedback_text.py --interpret "<sentence>" --json '{...}' | --confirm <n> | --cancel <n>   the assistant proposes a feedback record from the CSM's words; only a confirm records it
python3 scripts/rank_actions.py            reviewed signals -> actions/queue.json
python3 scripts/rank_actions.py release <account>   the CSM lets customer-facing adoption plays through on an account with an open exit or high competitor signal (state/adoption_release.json)
python3 scripts/confirm_rates.py [--min-rows N] [--line PCT]   per indicator: how often the reviewer confirmed it; names any confirmed almost every time (rubber-stamp check, read-only)
python3 scripts/health_status.py [--md]     red / yellow / green / green + expansion, from the band and reviewed signals
python3 scripts/status_feedback.py <account> <state|agree|withdraw> [why] [--until YYYY-MM-DD] --confirm   the CSM's own call on an account's status (without --confirm: says what it would record, writes nothing; amber = yellow); a call that differs from the computed status is shown beside it everywhere (scripts/status_override.py) until the computed status changes or the date
python3 scripts/feedback.py <action_id> <done|dismissed|wrong|snoozed|sent_unchanged|sent_edited|withdrawn> [note] [--until YYYY-MM-DD] [--follow-up YYYY-MM-DD]   what the CSM did with a ranked action -> actions/history.jsonl (the latest row per action counts)
python3 scripts/record_decision.py <ticket> <sent_unchanged|sent_edited|discarded|withdrawn> [note] [--addressed <check,...>|none]   what the CSM did with a held message (full ticket; refuses an empty or shared prefix; a changed decision says what it replaces); --addressed names the held checks her edit fixed (none: it fixed none)
python3 scripts/daily_loop.py   the CSM's decisions that still count today (ranking closes an action the CSM decided until the signal clears and refires, the evidence changes, the severity rises, or the parked date comes)
python3 scripts/portfolio_changes.py   accounts that arrived, left, were renamed or changed segment since the last run -> state/portfolio_changes/<date>.json (rank_actions.py writes it every run)
python3 scripts/account_links.py   which earlier account id is the same customer as an account today (the same name under a new id, or config accounts.same_as from "<A> and <B> are the same customer"): decisions, parked dates and status calls follow the account; "<A> and <B> are different customers" undoes a link
python3 scripts/tune_status.py              proposes status lines from those calls, lists every account it would move and prints a list code; --apply --reason "<why>" --list <code> [--over-my-calls] applies it (a person, with a one-time code) and rebuilds the board; --rename needs the code too
python3 scripts/why.py "<account>"          why an account has its status, and what would change it (no model)
python3 scripts/feedback_text.py "<text>" --propose [--about x] [--digest YYYY-MM-DD]   the CSM's own words -> "I will record: ..." (names echoed), recorded by --confirm <n> only; "undo" / "cancel" / "take back" withdraw; records nothing when unsure
python3 scripts/start.py <one.csv>         the weekly path: one CSV of customer information -> accounts, what can be assessed, brief cards relevant / not relevant
python3 scripts/start.py [folder]          first day: stack, ingest, metrics, candidates, then the agent steps to run
python3 scripts/build_board.py              today's status, movement and evidence -> site/board.html
python3 scripts/renewals_ahead.py     renewals in the next 30, 60 and 90 days whatever the status, each with its open action or "no action" (the block /today, the weekly page and the renewal review show); read only, no model
python3 scripts/renewal_review.py [--account <id or name>] [--print]   the monthly renewal review table from today's state/risk file (gates, band, drivers, auto-renew, channel, open action) -> state/renewal_review/<date>.md; re-runs nothing, opens no run tracker
python3 scripts/risk_register.py [--md]      the renewal risk register: accounts that need a named recovery plan, stale rows flagged (docs/RISK_REGISTER.md); read only, never changes a status
python3 scripts/risk_register.py update "<account>" [--owner] [--plan] [--due] [--note] [--milestone "<step> by <date>"]   the CSM's own words -> reviews/risk_register.jsonl, only the fields given; rebuilds today's register
python3 scripts/risk_register.py say "<the CSM's sentence>" [--dry]   the assistant records a save plan, recovery plan or escalation the CSM stated in chat (owner, plan, due, note, milestone)
python3 scripts/change_watch.py plan | show | mark | carry   which accounts need review today (six reasons); carry the rest forward
python3 scripts/presettle.py <kind> | merge <kind>   settle clear-cut candidates by rule, tier the rest small or standard
python3 scripts/run_cost.py record ... | summary [--run daily|weekly] | check     tokens and minutes per agent (no money); check stops a run at the CSM's spending cap
python3 scripts/run_profile.py confirm [ask|bill-at-end]   no argument shows it; bill-at-end runs a scan without the cost question and bills at the end, and is refused without a cap
python3 scripts/run_cost.py bill [--run daily|weekly] [--day <date>]   the bill at the end of a run: calls, tokens, minutes, estimated dollars, the preview's range, the cap
python3 scripts/run_profile.py show | compare | set <lite|standard|full> | clear | cap   run profiles: how deep a scan goes; the choice and cap are the CSM's own, in config/run_profile.local.json
python3 scripts/pause.py pause [until <date>] [--reason "..."] | resume | status | check   pause every scan (/pause, /resume); scans, doctor.py, selfcheck.py and /today report it
python3 scripts/scan_plan.py [--accounts N --white-glove M] [--gate [--unattended]] [--all] [--brief] [--command]   the agent calls and tokens a scan would ask for on your accounts before a first run (estimates until a run is recorded); the claude -p line with your cap
python3 scripts/schedule.py [show] | cron | task | write | preflight <run> | last   the scheduled rhythm in your time zone and the recipe to schedule it (Claude Code scheduled tasks or cron); refuses without a dollar cap; installs nothing; last = when the last daily scan finished
python3 scripts/unattended.py   the unattended allow-list (WI-13): which of Bash(python3 scripts/*), Bash(python3 tests/*) and, for /maintain, Bash(python3 evals/*) .claude/settings.json lacks, and the exact line a person adds (a guarded file; it only reads it)
python3 scripts/run_tracker.py start <daily|weekly> | begin|done|skip <step> | next | status | reuse | monthly   the run tracker: refuses a daily or weekly step taken out of order and names the next one; reuse = may the weekly reuse today's daily scan (REUSE/FRESH); monthly = is the weekly's monthly sweep due (RUN/SKIP); scribe.py stops while an earlier step is open (state/run_tracker/)
python3 scripts/csm_notes.py log "<account>" <text> [--kind note|call] | contact add "<account>" --name "<n>" [--title --role --email --note] | handover "<account>" <text> [--from <n>] | list ["<account>"] | crm [gainsight|salesforce|both|none]   what the CSM learns, kept in data/notes/<id>.jsonl (never committed); the next ingest merges it as source "CSM, <date>"; the drafter cites it as CSM-reported only; text that reads like an instruction is held and never followed; crm shows or sets crm.log_to, the CRM the scribe plans each logged entry for (Gainsight timeline entry, Salesforce Task, both or none; Gong is read only)
python3 scripts/portfolio.py status <red|yellow|green|green_expansion|all> | counts | renewals --before <date> [--after <date>] | tickets "<account>" | accounts   list and count answers with the as-of date, from state/health, data/accounts and data/metrics; no model; the only source for "which accounts", "how many", "renewals before"
python3 scripts/week.py [--days N] [--no-write]   /week: what you did and what is coming, from actions/history.jsonl, reviews/status_feedback.jsonl, state/review_ledger.jsonl, drafts, status moves, register updates and your logged notes, plus renewals in the next 7 days -> state/week/<date>.md; never the commit log; no model
python3 scripts/run_tracker.py say <step> [--accounts <n>] [--mode <m>]   the one plain line the CSM sees before a scan step ("Step 7 of 21: reviewing risk on 9 accounts"); changes nothing
python3 scripts/run_status.py [--json]   what failed, went stale or stopped (ingest, brief, analyst merge, scribe, unfinished or missed runs): the lines /today, the board and deliver.py lead with (state/run_status/)
python3 scripts/today.py [--no-write]   the morning view: one page, in the order to look, of what the last run left that needs the CSM (stops, since your last run, waiting on you or due today, Red and Yellow accounts, renewals in the next 30, 60 and 90 days, actions, drafts to review, held messages, risk register rows, good news, injected text, what could not be checked) -> state/today/<date>.md; reads only, no model
python3 scripts/drafting_lessons.py write | show [--play <p>]   the CSM's accepted lessons and counts of drafts sent after edits (her per-account notes are never copied) -> state/drafting_lessons.md, which the engagement-drafter reads; names replaced, injected text left out
python3 scripts/trigger_outcomes.py [--since <date>]   the CSM's action decisions per trigger and play: wrong and dismissed rates with her reasons; proposes trigger or threshold reviews, changes nothing
python3 scripts/review_outcomes.py   held messages: what the CSM did, graduation and demotion proposals, false alarms per check (sent past without fixing the flag)
python3 scripts/forecast.py [--renewals|--summary|--json|--no-write]   the renewal forecast (renewals by month with ARR, ARR by status and band, ARR at risk, change since last week or "not available"); --renewals is the ONE renewal list (inside 30 days first) the weekly plan and the renewal review copy; --summary is five lines for a VP update; no model
python3 scripts/queue_view.py [--next 10] [--skip N] [--segment s]   the next open actions behind today's digest, ten at a time
python3 scripts/list_accounts.py [filters] [--csv path]   /list: filter the book (segment, status, band, renewal-within, no-active-30d, ...) and export recipients to CSV; nothing sent
python3 scripts/batch_draft.py plan --template f --list csv | show   /batch-draft: per-account draft requests from ONE approved template; drafts only, never sends
python3 scripts/autosend_readiness.py [--owners]   the auto-send checklist (CAVEATS section 10) with an owner per step; reads only
python3 scripts/generate_dummy_data.py --accounts N [--noise] [--out dir]   a larger fictional book in its own folder (default data/inbox_scale); the demo is untouched
python3 scripts/handover.py "<account>" [--to "<name>"]   the account handover pack (never reads evals/ or showcase/) -> state/handover/<date>/<id>.md; no model
python3 scripts/owners.py [--csm "<name>"]   accounts by CSM from an optional CSM column; "not available" without one
python3 scripts/cover.py "<csm>" | --off   note "covering for <name>" and list that CSM's accounts; never changes the sending identity
python3 scripts/renewal_plan.py "<account>" | check "<account>"   facts for /prep <account> renewal plan; check that every figure in the written plan is in the facts
python3 scripts/onboarding_plan.py create|show|done|board   the onboarding plan record and the board of accounts inside their onboarding window
python3 scripts/ae_handoff.py create|show|export "<account>"   the AE hand-off record and the copy-for-AE text; refuses price or discount wording
python3 scripts/edit_capture.py status | snapshot | collect | compare <draft> --final <file> | summary | suggest   edit capture: OPTIONAL, off by default (config/company.json edit_capture.enabled); how the CSM changed each draft, kept under state/edit_capture/ as evidence for the learning review; never records a decision, never edits permissions
python3 scripts/setup_interview.py greet | choose | status | next | answer <id> <value> | reopen <id|stage> | summary | apply [--check] | reset [--yes] | restore-demo [--yes]   the /setup interview (resumable; state/setup/answers.json; reopen changes one answer later, then apply again; restore-demo undoes set-up and puts the demo back, moving your own files aside)
python3 scripts/research_market.py prompt [--product "<line>"] [--site <url>] [--out <file>] | check [<file>] | show [<file>] | accept [<file>] --keep 1,3-5   set-up stage c: what to research for competitors, aliases and feeds, validate the proposal file (sources, aliases), show it to confirm one by one, and print the set-up commands for only the lines the CSM kept; stores nothing itself
python3 scripts/optional_fields.py [inbox] [--md|--json]   optional data fields your exports lack: where each could come from, which checks it would switch on (read-only, never required)
python3 scripts/setup_guide.py [--check]   docs/SETUP_GUIDE.md, generated from the interview, the data contract and the settings code
python3 scripts/confirm_csm_email.py [address] [--code <c>]   the CSM's own address for the guard; a person's, with a one-time code (writes config/csm_identity.local.json, one per person; agents cannot write it); a customer contact's address or a customer's domain is refused
python3 scripts/connector_lines.py <server|mcp__server__tool|--stack n>   the exact lines a person pastes into config/permissions.json so the guard lets a connector's read tools run (default deny); prints only, writes nothing
python3 scripts/confirm_recipients.py propose|status [<account>] | confirm <account> | revoke <account>   the recipients the CSM confirmed for ONE account (state/confirmed_recipients.json); contacts in the exports are only proposed, a person confirms at a terminal; send check P8 holds a draft to anyone else; no contact data in the exports means P8 is not applicable
python3 scripts/held_help.py [<draft.md>]   read-only: for each draft that was held or not filed, the check's own words, what the CSM can add, and the command to re-run
python3 scripts/held.py [--all] [--every-day] [--json]   read-only: the one held list the board, /today and held_help.py read: each held message by account and subject, each problem in plain words with who fixes it and what to do (a hand edit or a listed command); the digest, /today and the board count the same list
python3 scripts/allowlist.py propose | confirm [--code <c>]   who automatic sends may go to: a script proposes (read-only), a person confirms with a one-time code; agents cannot write state/send_allowlist.json
python3 scripts/setup_interview.py is-demo ; sandbox -- <cmd>   is this the demo profile; run the checks on the demo in a throwaway copy
python3 scripts/setup_company.py <answers.json> [--check]   your company's products, competitors and categories -> config, plus a pitch playbook per add-on and a renewal playbook per expiring item (the scripted alternative to /setup)
python3 scripts/render_playbook.py <play> | --list   a playbook with the company's words filled in (the only way an agent reads a play)
python3 scripts/check_playbooks.py          every play named in config has a file, and every file has the same headings
python3 scripts/check_links.py <draft.md> [--account <id>]   a link in a draft must be in config/resources.json (an entry with no link yet is not offered)
python3 scripts/guard_check.py [--live]   are the guards active HERE: wiring, hooks on canned calls, and with --live one short real session (own account) that tries a blocked write from a subagent; NOT ACTIVE means do not run the scan in this session
python3 scripts/guard_proof.py [--minutes <n>]   has a guard hook run in this folder in the last 10 minutes (state/guard_heartbeat.json); the scribe of a real run asks the same; STOP means open the folder in Claude Code and accept trust, or install the plugin
python3 scripts/clone_manifest.py [--write]   is config/guard_manifest.json (the pinned hook hashes, tool_map and write words clone_check compares against) current; --write is a person's, after a deliberate change
python3 scripts/person_gate.py   (a module, not a command) the one-time code behind every person-only step: allowlist/confirm_recipients/confirm_csm_email/graduate/gatekeeper_keygen/history prune|forget|replace/tune_status --apply; the person runs the command in their own terminal window, the code is shown there only (a Claude session gets none), and reruns with --code <code>
python3 scripts/clone_check.py [--list] [--target <folder>]   read before you trust a clone or fork: hooks, permissions, connectors, dependency files and workflows against what the pack ships; read-only, offline; exit 1 lists what to read
python3 scripts/plugin_install.py init|update|status --into <folder> [--guards]   plugin route: copy the pack from the installed plugin into the CSM's own folder, then bring it up to date; never replaces a file the CSM changed; /csm-agent-pack:init and /csm-agent-pack:update call it
python3 scripts/generate_brief_pack.py [dir]   base inbox + 24 fictional accounts built around a stored brief (never data/inbox)
python3 scripts/fact_sheet.py --account <id>   the only source of figures for a draft
python3 scripts/prep_check.py <drafts/<day>/<id>.prep.md>   the prep sheet is at most drafts.prep_max_words words (300), starts INTERNAL, and keeps its history and battle card in history/<id>.md
python3 scripts/draft_checks.py <draft.md> ; write_verdict.py ; send_checks.py ; write_review.py
python3 scripts/prepare_account.py --account <id or name> [--refresh]   one account ready for a draft without a full scan: ingest and metrics when it is not on file yet, then its fact sheet (no model)
python3 scripts/ready_view.py [--account <id>] [--day <date>]   one readable page per draft in drafts/<day>/ready/ (to, subject, body, what to check, the verdict in plain words; INTERNAL banner on notes) and an index; write_verdict.py rebuilds a draft's page
python3 scripts/scribe.py [--dry | --plan | --weekly]  park outward writes; write the digest; --plan shows write counts against the limit; one run at a time (state/scribe.lock); each connector write is logged pending and never listed again
python3 scripts/scribe.py --done <key> [--record-id <id>]   the systems-scribe marks one connector write done after the call succeeded
python3 scripts/summarise_signals.py <file>   counts for a summary (never count yourself)
python3 scripts/brief_age.py sites ["<competitor>" ...]   set-up: likely websites for each competitor name (names given, else the configured competitors), printed as unconfirmed proposals for the CSM to keep, change or drop; a guess from the name, nothing fetched or stored
python3 scripts/brief_match.py [--by-vendor]  this week's brief joined to the portfolio; says which cards relate to no account; writes state/brief/<date>.match.json
python3 scripts/validate.py <file>         check a signals file (--require-model: every reviewed row must carry "model"; the daily scan uses it)
python3 scripts/account_records.py --account <id> [--kind adoption|risk|expansion|wins|quiet] [--section <f>,<f>]   one account's notes, record, metrics and today's rows of a kind, in one read (read only)
python3 scripts/append_rows.py <your signals file: signals/KIND/TODAY.jsonl or .partX.jsonl> state/scratch/<rows>.jsonl   add reviewed rows and validate; puts the file back when it does not validate
python3 scripts/review_check.py <adoption|risk|expansion|wins> [--reason "..."] | status   after each analyst: did it write its file? NOT RUN / PARTIAL are shown on the board as "review not run"
python3 scripts/models.py get <role> | check | stamp <signals.jsonl>   the model each role is pinned to (config/models.json); check the agent files match; record "model" on reviewed rows
python3 scripts/second_review.py plan | compare risk | compare-verdict <draft.md> | show   two independent reviews for R-10, high R-01 and white-glove verifier passes; a disagreement keeps the higher reading or holds the draft, one line on /today
python3 scripts/draft_name.py <action_id> [--deck | --internal <audience>] ; draft_name.py check <draft.md>   the file name of a draft, deck or internal note, from the play and the action id (never chosen by the drafter)
python3 scripts/write_verdict.py --second <draft.md> '<judgement JSON>'   the second, independent verifier's verdict on a white-glove customer draft; compares with the first
python3 scripts/validate_outputs.py        check everything a run produced
python3 evals/run.py [--only <suite,suite>] [--keep-copy]   scorecard: every test, every agent eval and the edge cases, run in a throwaway copy (evals/isolate.py) so run state in this folder never changes a result
python3 evals/check_stability_run.py [folder] ; check_stability_run.py store <case> <run-label> <account_id>   same data, same answer: three stored runs of one account must give the same band, status and deliverables
python3 evals/edge_cases/run_edges.py [--only <ids>] [--save]   edge cases (odd data, steps out of order) in throwaway copies
python3 evals/playbook_cycles/run_pb_cycle.py --cycle <n> --runs <k> --seed <s> [--keep <dir>]   random portfolios with seeded wins and traps, checked against fixed invariants
python3 evals/edge_cases/fuzz.py --runs <n> --seed <n> --days <n> [--save]   random mixes of bad data and skipped steps, checked against fixed invariants
./run_tests.sh                              every check
python3 scripts/doctor.py                      is this machine ready: Python 3.11+, the two packages, a time zone database, a writable folder, the shell; changes nothing
python3 scripts/update_pack.py [--check|--yes]   update a set-up clone: backup, newest version, saved answers applied again, own edits kept (/update); --check changes nothing
python3 scripts/personal_set.py --name N [--email E] [--timezone Z] | show   save your own name, address, zone in config/personal.local.json (/setup personal); outputs sign with it
python3 scripts/selfcheck.py [inbox]         a read-only check of YOUR set-up on YOUR exports: files, dates, what runs and why, what to fix next
```

## Unattended runs (a scheduled scan, or agents running as background tasks)

Every Bash call an agent or the orchestrator makes is one `python3 scripts/<name>.py ...` (the system-maintainer also runs `python3 tests/...`
and `python3 evals/...`). Files are read with Read, Grep and Glob, never with a shell command. So the allow list an unattended run needs, in
`permissions.allow` of .claude/settings.json, is exactly:

    "Bash(python3 scripts/*)", "Bash(python3 tests/*)"

plus, for the maintainer's health check, "Bash(python3 evals/*)". The commit step on the runtime branch runs `python3 scripts/commit_run.py`,
so no `git add` or `git commit` rule is needed (only `git status` and `git diff` are allowed). Nothing else is needed, and nothing wider (no `Bash(python3 *)`, no `cat`, `ls` or `grep`) should be added. `python3 scripts/doctor.py`
says whether the first line is there; `python3 scripts/unattended.py` (and `/schedule`) says which of all three lines are missing. The schedule
recipe grants the same rules: scripts for every run, tests and evals for the scheduled /maintain only. .claude/settings.json is a guarded file: a person edits it, after reading CLAUDE.md "Always 8".
If an agent still stops, `python3 scripts/review_check.py status` names the step that did not run.

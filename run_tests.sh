#!/usr/bin/env bash
# Every automated check, in the order a session should run them. Exits non-zero on any failure.
# Usage: ./run_tests.sh            (from the project root)
set -euo pipefail
cd "$(dirname "$0")"
# A copy set up for a real company (/setup) keeps its own config; the checks then run on the shipped demo in a
# throwaway copy, so they test the shipped behaviour and never touch your config or data (scripts/setup_interview.py).
if ! python3 scripts/setup_interview.py is-demo; then exec python3 scripts/setup_interview.py sandbox -- ./run_tests.sh "$@"; fi
# A suite's own "all passed" is about that suite only: say plainly when a later step stops the run.
# No check may depend on one person's config/personal.local.json (scripts/common.py personal())
export CSM_IGNORE_PERSONAL=1
# One-time codes for person-only steps (scripts/person_gate.py) go to a throwaway folder during the checks, never the real ~/.config/csm-agent-pack
export CSM_PERSON_DIR="${CSM_PERSON_DIR:-$(mktemp -d)}"
trap 'echo "run_tests.sh: STOPPED, this step failed: $BASH_COMMAND" >&2' ERR
python3 tests/test_harness.py
python3 tests/test_rehearsal_fixes.py
python3 tests/test_final_rehearsal.py
python3 tests/test_adoption.py          # regenerates the dummy exports, ingests, computes metrics
python3 tests/test_global_use.py          # names in any script, UTF-8 everywhere, day-first against month-first dates, a demo spread over regions
python3 tests/test_languages.py           # customer languages (beta): zh-TW and ja drafts, language-aware checks, set-up questions
python3 tests/test_doctor_today.py        # first-run check (doctor.py) and the one-line-per-ticket morning view
python3 scripts/bootstrap_state.py      # a fresh checkout has no run state: rebuild state/risk from the stored signals
python3 tests/test_fictional.py
python3 tests/test_paths.py
python3 tests/test_guard_default_deny.py
python3 tests/test_path_guard.py
python3 tests/test_path_guard_bash.py
python3 tests/test_path_guard_allowlist.py  # control files closed to agents; reader agents write only their own folders
python3 tests/test_verifier_timing.py     # WI-33: hold_timing, D6 durations and number words, D40 to D43, leak-check gaps, one fix round
python3 tests/test_link_gaps.py            # draft link check: outside links, images and web addresses in any spelling
python3 tests/test_guard_proof.py          # hook-health gate: the path guard stamps, the scribe of a real run needs a fresh stamp
python3 tests/test_person_only.py          # WI-15: person-only steps need a one-time code; no pty wrapper, no reading the person folder; keygen, history, clone_check --target, kill switch
python3 tests/test_identity_local.py        # WI-45: the guard's trusted address is per person (config/csm_identity.local.json, git-ignored)
python3 tests/test_send_path.py           # WI-16: read patterns vetoed on write words, draft DNC, calendar update = invite, send-time compliance, pinned release key, scribe lock/pending/--done
python3 tests/test_clone_check.py          # clone_check.py: a fresh clone or fork is read for hooks, permissions, connectors, dependencies, workflows
python3 tests/test_guard_check.py       # guard_check.py: wiring, canned hook calls, live-probe verdict (no model session)
python3 tests/test_connector_lines.py
python3 tests/test_market_research.py   # set-up research proposals: sources, aliases, show
python3 tests/test_skills_split.py        # skills that load only when used: the moved content is all there, every pointer resolves
python3 tests/test_menu.py                # slash menu: entry points first, advanced and used-by-scan marks, short descriptions, internal skills hidden
python3 tests/test_errors.py              # error messages: require() and JSON STOPs, no tracebacks in the named scripts, /why suggestions, demo history way out, troubleshooting coverage
python3 tests/test_showcase.py
python3 tests/test_showcase_pages.py     # WI-53: brief and showcase pages as finished pages
python3 tests/test_updates_page.py       # Newest updates: docs/UPDATES.md, the README section and the site's Updates page say the same
python3 tests/test_showcase_tour.py       # the clickable walkthrough, swimlane, sample thumbnails: quotes still match the samples
python3 tests/test_showcase_example.py   # WI-53: the showcase example runs finish and their works-cards appear
python3 tests/test_demo_video.py          # the onboarding demo video on the site: controls, no autoplay, captions, transcript, size
python3 tests/test_deck_samples.py
python3 tests/test_render_deck_kinds.py
python3 tests/test_meeting_deck.py        # meeting decks: skill, /prep meeting <purpose>, drafter section, purpose rules
python3 tests/test_agent_limits.py        # every agent has a turn ceiling; verifier and gatekeeper stay on opus
python3 tests/test_same_answer.py         # WI-14: pinned models per role, model on every row and verdict, two reviews on status decisions, script-made draft names, stability eval
python3 tests/test_cost_hook.py          # the SubagentStop hook writes one cost row per pack agent from its transcript, and never blocks
python3 tests/test_greet_hook.py          # WI-26: the first-message greeting comes from a UserPromptSubmit hook, once per session, never in agents
python3 tests/test_leave_behind.py        # leave-behind decks: skill, /prep leave-behind, drafter section, readable-alone rules, the published sample
python3 tests/test_run_profiles.py        # run profiles, the scan plan and the spending cap
python3 tests/test_bill_at_end.py            # run without pausing, bill at the end
python3 tests/test_cost_pause.py          # WI-27: cost question before a scan, dollars, pause and resume, zero-token rows, scribe cap
python3 tests/test_risk.py
python3 tests/test_expansion.py
python3 tests/test_ranking.py
python3 tests/test_drafts.py
python3 tests/test_held_help_p8.py       # held-draft help, filing gates, per-account recipients (P8), the derived label on the green-churn share
python3 tests/test_people_surname.py   # D21 does not read a surname as another customer's first name
python3 tests/test_review_numbers.py    # review number check: P1-P4 are labels, and the refusal says what to do
python3 tests/test_deck_fact_ids.py      # K3 does not read a fact id (F50) as a number
python3 tests/test_help_flags.py         # --help on make_send_request.py; briefing knock-on wording
python3 tests/test_uat_wi17_stable_ids.py  # WI-17: ids from names are stable, non-Latin names do not collapse, duplicate names stop
python3 tests/test_uat_wi21_no_data_loss.py  # WI-21: parallel answers kept, damaged answers file refused, killed apply detected, adoption file guarded, --help runs nothing
python3 tests/test_polish_wording.py       # WI-55: --help on plugin_install and held_help, plurals, 'today' not 'in 0 days', board file:// link, history off, must-check heading, contact company
python3 tests/test_review_facts.py     # review-deck facts: success plan, monthly series, support summary
python3 tests/test_qbr_decks.py        # review decks: qbr-builder, review mode, the checks on the note that carries the deck
python3 tests/test_deck_checks.py       # deck checks K1 to K10: each with a case that fails when it breaks, every published sample, the verifier guidance
python3 tests/test_deck_layout.py       # customer decks a CSM can show: no "not available", measured text boxes, floors, INTERNAL banner (WI-34)
python3 tests/test_scribe.py
python3 tests/test_stacks.py
python3 tests/test_health.py
python3 tests/test_watch.py
python3 tests/test_watch_silence.py
python3 tests/test_api_since.py
python3 tests/test_presettle.py
python3 tests/test_presettle_audit.py
python3 tests/test_flex_rules.py
python3 tests/test_accept_data.py
python3 tests/test_summary_rewrite.py
python3 tests/test_run_cost.py
python3 tests/test_run_tracker.py         # the run tracker refuses a daily or weekly step taken out of order
python3 tests/test_today.py                # the morning view: one page, in the order to look
python3 tests/test_portfolio_week.py      # list and count answers from scripts, and /week from logged decisions only
python3 tests/test_csm_notes.py            # /log, contact add, handover: local CSM notes merged by ingest as CSM-reported, injection held
python3 tests/test_csm_notes_today.py      # a held CSM note shows in /today in chat words; the scribe plans logged notes as [AI] timeline entries (WI-22)
python3 tests/test_crm_logging.py         # what the CSM logs goes to their CRM (crm.log_to): Gainsight timeline entries, Salesforce Tasks (shadow), never another object
python3 tests/test_uat_wi05_run_date.py      # WI-05: one run date for every script, path and answer, in the CSM's time zone; GMT+N stored the right way round
python3 tests/test_uat_wi04_renewal_date.py   # WI-04: one renewal date, worked out from dates and the open Renewal opportunity, same words on every surface
python3 tests/test_daily_loop.py           # the daily loop closes: decisions carry to the next day in ranking and /today (WI-07)
python3 tests/test_account_links.py         # a renamed or re-keyed account keeps its decisions, parked dates and status calls (WI-07, WI-17 ids)
python3 tests/test_schedule.py             # the scheduled rhythm: /schedule, the cap before any unattended run, the last-scan line
python3 tests/test_settings_scope.py       # WI-43/56 (approved 3 Dec 2026): Read of evals/ and showcase/ denied; python3 evals/* allowed for the scheduled /maintain
python3 tests/test_commit_run.py           # step 9 commits run output only through scripts/commit_run.py (runtime branch, run-output paths only, never writes.jsonl); git add/commit no longer allowed
python3 tests/test_uat_wi01_demo_out.py       # WI-01: a quick start moves the demo aside first; no demo account reaches the CSM's views; a second list says what it replaces
python3 tests/test_uat_wi06_morning_view.py   # WI-06: unseen actions stay eligible, credential and near non-auto renewals outside the budgets, renewals block
python3 tests/test_uat_wi02_not_assessed.py   # WI-02: no Green without a risk band, a stale source never moves towards Green, nothing ingested stops
python3 tests/test_uat_wi03_run_status.py     # WI-03: failed, interrupted or stale steps lead /today, the board and deliver; a missing analyst batch never drops a risk
python3 tests/test_edit_capture.py       # edit capture: optional, off by default, never records a decision
python3 tests/test_learning_loop.py      # the Friday review: lessons reach the drafter, wrong rate per trigger, sent-past checks are false alarms
python3 tests/test_setup_edit_capture.py # the optional set-up question for edit capture, off by default
python3 tests/test_fetch_brief_branch.py
python3 tests/test_why.py
python3 tests/test_tune_apply.py          # a status tuning lists what it will move, needs a reason, rebuilds the board
python3 tests/test_status_override.py     # the CSM's own status call, shown beside the computed status everywhere
python3 tests/test_plural_literals.py     # WI-55: no (s) plural literals, counts and day offsets in words
python3 tests/test_product_name.py       # UI-114 (WI-55): one pack name, Stuey, never the CSM's company or product
python3 tests/test_plain_words.py        # WI-29: plain words, send-check names, one date format, customer-copy check CC1
python3 tests/test_status_honesty.py
python3 tests/test_cycle3_status.py
python3 tests/test_renewal_inside.py
python3 tests/test_exclusion_lift.py
python3 tests/test_feedback_text.py
python3 tests/test_feedback_safety.py       # feedback is safe, confirmable and undoable (WI-08)
python3 tests/test_start.py
python3 tests/test_weekly.py
python3 tests/test_uat_wi40_41_ingest.py
python3 tests/test_thin_order.py
python3 tests/test_weekly_page.py
python3 tests/test_weekly_reuse.py       # the weekly plan reuses the daily scan, writes its own digest, keeps its cost apart, leads with what only it has
python3 tests/test_brief_look.py             # brief pages and weekly page share the site look; one stylesheet, hash in MIRROR.json
python3 tests/test_deliver.py
python3 tests/test_deck_delivery.py     # decks counted by kind, ready only after the verifier, PDF offered, Canva flow places up to 12 pages and names what it left out
python3 tests/test_brief_stale.py
python3 tests/test_brief_age.py     # WI-42: brief week label, stale banner, status file, duplicate ids, unknown account, brief not active
python3 tests/test_battlecard.py
python3 tests/test_brief_safety.py       # brief text is data; platform notices; positioning reaches the prep sheet; incidents and claims stay out of customer text
python3 tests/test_fyi.py
python3 tests/test_commands.py
python3 tests/test_board.py
python3 tests/test_board_paging.py   # a 300-account book: the board shows a page of accounts with Show more / Show all; the filters reach all (WI-46)
python3 tests/test_theme.py
python3 tests/test_deck_notes.py
python3 tests/test_brand.py
python3 tests/test_setup_company.py
python3 tests/test_vocab.py
python3 tests/test_setup_interview.py
python3 tests/test_setup_questions.py
python3 tests/test_setup_e2e.py
python3 tests/test_setup_after.py      # what set-up leaves behind, and the brief after set-up
python3 tests/test_setup_c2.py        # cycle 2: override wording, quiet periods, approval, re-opening a question, plays, the 30 minutes
python3 tests/test_setup_c3h3.py      # cycle 3: add-on categories, answer parsing, quiet periods for accounts, approval storage, reopen
python3 tests/test_setup_meant.py     # WI-38: the interview records only what the CSM meant (bare yes, questions back, countries, reopen, defaults marked)
python3 tests/test_setup_finish.py    # WI-39: the end of set-up: For you now, For your admin (a file), data/inbox with a README, stages ticked, /start from anywhere
python3 tests/test_setup_restore.py   # WI-48: undo set-up: restore-demo asks first, puts the demo back, moves the CSM's files aside (never deletes); .bak copies; reset clears applied
python3 tests/test_brief_setup.py         # delivery slot reaches the weekly schedule, brief layout, real spend cap, products without customer wording
python3 tests/test_brief_setup_fixes.py   # competitor stage: wrong-list checks, remove/rename keep details, spend asked, approval names storage, feed retry, ordinary words, add-on answers, short aliases
python3 tests/test_seam3.py            # cycle 3 seams: tool names, first board order, plain missing fields, delivery, same-day reruns, duplicates in words, R-10, Red sentence, allowance words
python3 tests/test_cycle4_wording.py     # cycle 4 (i2): licence or allowance words by measure, one plural rule, list answers, Red sentence, keyword groups
python3 tests/test_cycle5_reading.py     # cycle 5 (j2): quiet-period line everywhere, tool names, play title by measure, no device words
python3 tests/test_no_trace.py        # no trace of the owner's own listed terms (config/no_trace_terms.local.txt, never committed)
python3 tests/test_plugin_install.py     # plugin route: manifest, marketplace entry, guard hooks, init and update into a folder of your own
# History, trends and account memory (docs/HISTORY.md)
python3 tests/test_history_store.py
python3 tests/test_trends.py
python3 tests/test_memory.py
python3 tests/test_direction.py
python3 tests/test_trend_facts.py
python3 tests/test_tableau_stack.py
python3 tests/test_export_shapes.py
python3 tests/test_import_c4.py      # cycle 4: usage joined through a workspace id, no silent zero join, inline call JSON, one active count end to end
python3 tests/test_import_c5.py      # cycle 5: name-keyed CS-platform files join, text R-04, typed expiry column, shared CRM id, week-start dates, money values, one guess at a time
python3 tests/test_usage_setup.py     # a usage-priced and a monthly-export company through the interview, apply and the triggers
python3 tests/test_selfcheck.py       # set-up to first run on the CSM's own exports, and the read-only self-check
python3 tests/test_start_history.py
python3 tests/test_history_pack.py
python3 tests/test_quotes_match.py   # WI-18: quotes verbatim, R-10 customer words, seasonality, same-day history, two contact sources
python3 tests/test_customer_data.py   # WI-19: no memory or outside-pack saves, identifiers kept out of records, forget leaves nothing, board makes no font request
python3 tests/test_green_churn_pack.py
python3 tests/test_edge_data.py
python3 tests/test_empty_exports.py
python3 tests/test_playbooks_wins.py
python3 tests/test_judgement.py          # drafts come from judgement, not a template: no ready-made wording, the plan weighs playbook against account, no copied runs
python3 tests/test_generic_content.py
python3 tests/test_wins.py
python3 tests/test_wins_wiring.py
python3 tests/test_quiet_risk.py
python3 tests/test_exit_budget.py          # WI-11: explicit exit floors the band, open budget or exit gates expansion and holds adoption nudges
python3 tests/test_signal_quality.py       # WI-50: fewer rubber stamps (Q-11, Q-12), wins held and capped, confirm rates, CTA contradictions
python3 tests/test_watch_extras.py
python3 tests/test_watch_facts.py
python3 tests/test_green_watch.py
python3 tests/test_backtest.py
python3 tests/test_win_facts.py
python3 tests/test_decision_facts.py     # the fact sheet carries what a CSM decides with: renewal clock, tickets, calls, caveats (WI-32)
python3 tests/test_internal_outputs.py   # prep sheet capped and checked; how-we-know scoped; AE note without the CSM checklist; weekday; one promise list (WI-35)
python3 tests/test_digest_readability.py
python3 tests/test_morning_view.py
python3 tests/test_data_checks.py
python3 tests/test_edge_commands.py
python3 tests/test_weekly_history.py
python3 tests/test_sentinel_app.py
python3 tests/test_llm_read.py
python3 tests/test_ready_view.py        # one readable page per draft, by account name and recipient; /today shows it under its action; one account without a full scan (WI-31)
python3 tests/test_planted_instructions.py   # WI-12: a planted instruction never lowers a risk; detector gaps; to/cc domains; notes and web profiles scanned
python3 tests/test_account_review.py
python3 tests/test_review_lead.py     # the review may change the play of an open action and fold same-story actions into the lead
python3 tests/test_briefing.py
python3 tests/test_risk_register.py
python3 tests/test_feedback_interpret.py
python3 tests/test_py311_syntax.py      # nothing that only Python 3.12 accepts: the pack runs on 3.11
python3 tests/test_ci_workflow.py      # the CI workflow runs ./run_tests.sh on pull requests and main, with no secrets
python3 tests/test_personal_config.py   # the CSM's own settings in a git-ignored file; never a second way to set the guard's address
python3 tests/test_setup_guide.py       # the generated set-up guide and the optional-field report cannot drift
python3 tests/test_sentinel_key_prompt.py   # the optional text step is off without a key and says so in plain words
python3 tests/test_no_secrets.py        # no key-like secret, no direct model call outside the sentinel's opt-in step: usage is on the runner's own account
python3 tests/test_forecast.py         # forecast.py: renewals by month, ARR at risk, change since last week, one renewal list, VP summary
python3 tests/test_weekly_forecast.py  # the weekly page carries the forecast: renewals by month with ARR and ARR at risk, "not available" kept (WI-44)
python3 tests/test_csm_jobs.py        # handover pack, owner column and cover, renewal-plan facts, onboarding plan record, AE hand-off, seat-overage ROI
python3 tests/test_volume.py          # working at volume: next-10 view, /list, /batch-draft, readiness checklist, progress, grouped notices, generator --accounts --noise
python3 tests/test_agent_bash.py      # agents use one python3 scripts/<name>.py per Bash call; review_check marks a step that did not run
python3 tests/test_chat_todos.py      # every /today to-do is something to say in chat; save plans reach the risk register in words
python3 tests/test_install_doc.py      # WI-36: the install block, the venv recipe and doctor's externally-managed and PATH checks
python3 tests/test_update_pack.py      # WI-37: updating a set-up clone (upstream config change, answers re-applied, own edits kept)
python3 tests/test_team_rollout.py      # WI-45: one company set-up for several CSMs (interview answers via setup_company, personal name, team cap)
python3 tests/test_doc_links.py       # WI-51: no broken relative link in README, CAVEATS, docs or the skills
python3 tests/test_docs_readable.py   # WI-51: README order and command table, one first-week guide, admin box, one sending statement, glossary, apply regenerates the set-up guide
python3 tests/test_no_conflict_markers.py   # no leftover <<<<<<< / >>>>>>> in any tracked file
python3 tests/test_company_overlay.py     # WI-37: set-up writes company settings to a git-ignored overlay every reader merges over the shipped file
python3 tests/test_help_flags.py       # WI-49: --help and -h print usage, exit 0 and write nothing, in every script with a __main__
python3 tests/test_suite_lists.py      # run_tests.sh and evals/run.py run the same suites
python3 tests/test_eval_isolation.py   # WI-54: evals/run.py scores a throwaway copy; run state left in this folder never changes a result
# Evals score the latest stored run of each agent; rerun the agent first if its inputs changed.
python3 evals/check_adoption_run.py
python3 evals/check_risk_run.py
python3 evals/check_expansion_run.py
python3 evals/check_drafter_run.py
python3 evals/check_judgement_run.py      # the drafter's judgement: D26/D27 on a run recorded with the current prompt, plus three edge cases
python3 evals/check_verifier_run.py
python3 evals/check_gatekeeper_run.py
python3 evals/check_scribe_run.py
python3 evals/check_maintainer_run.py
python3 evals/check_watcher_run.py
python3 evals/check_mapper_run.py
python3 evals/check_stability_run.py
python3 evals/edge_cases/run_edges.py   # WI-54: odd data and out-of-order steps, each in a throwaway copy (also a suite in evals/run.py)
echo "run_tests.sh: every suite ran; all passed"

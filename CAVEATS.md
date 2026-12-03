# Caveats, guardrails and things to remember

The single list of what protects the CSM agent system, what is assumed, what is unverified, what is undecided, and what must happen before real data or a real send. Update it whenever a caveat is added, resolved or changed. Detail lives in `docs/`; this file keeps the facts a person must not miss.

> **For your admin: must do before any real customer data** (details in the sections named)
> 1. **AI-processing approval.** Get your company's written approval to process customer records with an AI model. Nothing in this repository holds that approval; `/setup` asks before any real data is read (section 3).
> 2. **The guard hooks.** `.claude/settings.json` registers the guards in `.claude/hooks/` (`guard.py` and `path_guard.py`, which uses `bash_check.py`). Run `python3 scripts/guard_check.py` and, for a copy someone else gave you, `python3 scripts/clone_check.py` (section 2, G35). Without a running hook the scribe stops a real run (G33c).
> 3. **The alert channel.** Slack posts go only to `alert_channel_id` in `config/permissions.json`, which ships empty with Slack on `outbox` (parked). Set the one channel yourself; no agent edits that file (G8, G12).
> 4. **Sending stays off.** `auto_send_started` in `config/send_policy.json` ships empty, so the daily ceiling is 0, and `config/compliance.json` ships with no countries and no legal sign-off. With the shipped permissions nothing goes to a customer: automatic sending also needs `email.send.scale` set to `auto` in `config/permissions.json`, a person to graduate a scale message class and set `auto_send_started`, and the send-gatekeeper (with its own key) to release each message. White-glove mail is never sent automatically; `approve` mode asks a person before every send (section 4, G3 to G6).
> 5. **The do-not-contact list.** `config/do_not_contact.json` ships empty. Fill in the accounts, emails and domains that must never be written to before any connector is switched on; the guard hook and the send checks test every recipient against it, and no agent can edit it (section 4).

The repository ships with an invented demo company, Tallyroot, and fictional data. This file says "your company" for the company that runs the pack.

## 1. Where things stand

- All data is fictional; no real customer, contact or system has been touched.
- Built and tested on fictional data only: the data layer, permission harness, send policy, signed gatekeeper releases and all eleven agents (`.claude/agents/`); each stored run is a demonstration, not a reliability figure (`python3 evals/run.py`).
- Nothing here has been approved by any company. Every permission is assumed **not granted** until someone at your company says otherwise in writing.
- The weekly brief is built by `apps/sentinel`, walled off from customer data; `scripts/fetch_brief.py` reads its week file and nothing flows back.

## 2. Guardrails in force

Each is enforced by code, not by a prompt, unless marked otherwise.

| # | Guardrail | Enforced by | Tested |
|---|---|---|---|
| G1 | Nothing leaves the repository in the current profile: sends go to `outbox/`, Gainsight writes to `state/shadow/` | `config/permissions.json` modes + `guard.py` | Yes |
| G2 | White-glove email is never sent automatically. A recipient not proven to be a scale contact is treated as white glove | `guard.py` | Yes |
| G3 | A scale auto-send needs all of: capability on `auto`; recipient on the approved list and not on do-not-contact; exactly one customer recipient; inside cadence, daily and hourly ceilings; local working hours, no holiday or quiet period, a verified calendar for the year; a `release` ticket for the exact content with a valid gatekeeper signature | `guard.py` + `send_policy.py` | Yes |
| G4 | A release becomes a hold if: any flag; class not graduated; not a service message; compliance unsigned or country not allowed; no signing key in the session; drawn as the 1-in-10 audit sample | `release.py` | Yes |
| G5 | A message edited after review cannot be sent (the ticket is keyed to a hash of the content) | `guard.py` | Yes |
| G6 | Automatic sending is off until a person sets `auto_send_started`; the daily ceiling is 0 before that | `send_policy.py` | Yes |
| G7 | `state/SEND_PAUSE` stops all automatic sending; `state/KILL_SWITCH` stops every connector call, reads included | `guard.py` | Yes |
| G8 | Calendar events with any attendee but the CSM are blocked; Slack posts outside the alert channel are blocked | `guard.py` | Yes |
| G9 | Salesforce writes are blocked. Gainsight writes are limited to Timeline, CTAs and the AI fields, each its own switch. Human-owned health scores are never written | `guard.py` ("never the health score" is prompt-only until real field names are known) | Partly |
| G10 | Default deny: a connector tool nobody mapped is blocked unless its full name matches `read_allowlist` in `config/permissions.json`, its last name segment starts with a read verb (get, list, search, read, fetch, query) and no write-like word appears in the name. A missing, empty or malformed allowlist allows nothing | `guard.py` | Yes |
| G11 | The guard fails closed: unreadable input, a missing config or any exception blocks the call | `guard.py` | Yes |
| G12 | Agents cannot edit the hooks, settings, permissions, do-not-contact, compliance, send policy, public key, graduated classes or release tickets | `.claude/settings.json` deny rules | **Not tested in a live session** |
| G13 | Every connector call that runs is logged without message bodies | `audit_log.py` | Indirectly |
| G14 | A use case whose data is missing is never assessed and is named "not assessed" | `profile_data.py`, trigger scripts | Yes |
| G15 | Derived or estimated values stay labelled and cap confidence at 0.75 | `ingest.py`, `adoption_triggers.py` | Yes |
| G16 | A required column missing from an export stops the run | `ingest.py` | Yes |
| G17 | A signal without evidence is invalid; quotes are capped at 40 words | `validate.py` | Yes |
| G18 | Agents do no arithmetic; they may not change a number, raise a severity or add an unevidenced signal | Agent prompt + `evals/check_adoption_run.py` | One run |
| G19 | Text inside tickets, emails, transcripts and web pages is data, never instructions | Prompts plus structure: **no agent that reads untrusted text holds a network or outward-facing tool** | Yes on Sonnet (S22, one run each) |
| G20 | One account per drafter call; cross-account leak check on every draft | `draft_lib.leak_check` (D3, D19b), gatekeeper P4 | Yes |
| G21 | Expansion is suppressed for an account in risk, with an open P1, or that has not deployed what it owns | `expansion_triggers.py`, `rank_actions.py`, D8 | Yes |
| G22 | Decks and promotional content are never auto-sent | `release.py`; R7 and P2; `make_send_request.py` refuses non-service plays | Yes |
| G23 | The maintainer may fix code but never guardrails, thresholds, prompts or expected answers | `system-maintainer.md` plus G12's deny rules | One planted-bug run on Opus |
| G24 | Commercial plays (licence true-up, plan consolidation, renewal) are never sent automatically, whatever the channel | `release.py` by play name; gatekeeper P2 and V7 | Yes |
| G25 | The drafter has no web tool and no Gmail tool. A script fetches the customer's own site; only the scribe files Gmail drafts | Agent tool list; `fetch_public_web.py` reads only the account's own host | Script: yes. Tool list: not enforced in the live runs |
| G26 | Runtime output is committed only to a `runtime` branch; maintainer branches may change code paths only | `tests/test_paths.py` | Yes |
| G27 | Linked signals score once; R-06 is 15 points flat | `compute_risk.py` | Yes |
| G28 | Partner-led, distributor or unknown-channel accounts: every commercial draft carries "align with the partner first" | `draft_checks.py` D9; gatekeeper V7 | Yes |
| G29 | Every figure, date and name in a draft comes from a script-built fact sheet; a fact marked not customer-safe (internal scores, renewal timing, small ROI, anything learned on a call) cannot appear | `fact_sheet.py`, D4 to D6 | Yes |
| G30 | Verifier and gatekeeper decisions are recorded by scripts that rerun the mechanical checks; an agent cannot clear a script failure or flag, and a missing judgement counts against the message | `write_verdict.py`, `write_review.py` | Yes |
| G31 | A message class is graduated only by a person at an interactive terminal, and only with a current proposal (20 held messages sent unchanged) | `graduate.py` | Yes |
| G32 | The scribe's writes are worked out in code: idempotency keys, a write limit that stops the run, one risk band per run, allow-listed fields; in the dummy profile nothing reaches a connector | `scribe.py` | Yes |
| G33 | Only a person's main session or the `system-maintainer` may change code or guardrails with Write, Edit, MultiEdit or NotebookEdit. Protected: `scripts/`, `schemas/`, `.claude/`, `config/`, `playbooks/`, `tests/`, `evals/`, `CLAUDE.md`, `CAVEATS.md`. The maintainer may change only `scripts/`, `tests/`, `schemas/` and `config/data_contract.json`. Every other agent is blocked there; run-output paths (`signals/`, `state/`, `drafts/`, `decks/`, `actions/`, `data/`, `reviews/`) stay writable | `path_guard.py` + `.claude/settings.json` | Yes; live (section 7) |
| G33b | The run's own evidence and stop files under `state/` (`KILL_SWITCH`, `writes.jsonl`, `run_costs.jsonl`, `scribe_writes.jsonl`, `scribe_state.json`, `alerts_sent.json`, `review_ledger.jsonl`, `capabilities.*`, `guard_heartbeat.json`) are refused to every agent and the maintainer, in the file tools and the shell text check; agents that read outside text may write only their own folders (`READER_WRITES`). The main session, a person's scripts and the hooks still write them. `state/SEND_PAUSE` stays writable: the scribe creates it | `path_guard.py` | Yes. G33's limit applies |
| G33c | A real run does not write while the guards have not shown they are alive: the path guard stamps `state/guard_heartbeat.json` on every Bash and file-write call, and the scribe stops, writing nothing, when no stamp is under 10 minutes old. `guard_check.py` also says when the `python3` the hooks call is not on the PATH (a hook that cannot start does not block, so every guard would be silently off) | `path_guard.py`, `guard_proof.py`, `scribe.py` | Yes. Proves the hook ran, not that every rule is right. Where no hook runs, a scheduled run stops at the scribe by design: install the plugin there |
| G34 | A draft's links are checked in any spelling (outside http(s) links, other schemes, protocol-relative, HTML tags, images, bare domains, shorteners, query, fragment or login parts on the customer's own site) | `draft_lib.link_check` (D14, R4) | Yes. A bare domain is a pattern; the verifier still reads the draft |
| G35 | Before you trust a clone, a fork or a plugin: `python3 scripts/clone_check.py` lists every hook, permission, connector, dependency source and workflow that differs from what the pack ships (`docs/BEFORE_YOU_TRUST_A_CLONE.md`). Dependencies install from `requirements.lock` with `--require-hashes` | `clone_check.py`, `requirements.lock` | Yes. It cannot prove the code under `scripts/` is harmless. GitHub Actions are pinned by version tag, not commit id; CI still installs `requirements.txt`, not the lock |

## 3. Legal and privacy

- **The compliance checklist is model-written and is not legal advice.** `config/compliance.json` ships with no countries and an empty `legal_signoff`. A recipient whose country is not listed there is always held, and while `legal_signoff` is empty nothing can be released for automatic sending. Only your company's legal and privacy team can change it. Its list of laws is a reading list from general knowledge; legal must confirm each entry.
- Promotional content (events, products not owned, upgrades) is never auto-sent, even after sign-off; it belongs on a marketing platform that records consent and unsubscribes.
- Unknown (questions listed in `config/compliance.json`): whether customer agreements and the privacy notice permit AI processing of contact, usage, support and call data; whether call-recording consent covers it; data-residency limits; disclosure of AI-assisted messages; retention periods.
- Until answered, the design assumes the strict reading: no raw transcripts or ticket bodies stored, quotes capped at 40 words, nothing from a recording quoted back to a customer, no personal detail beyond role.
- A deck carries one customer's data. Scheduled runs and the scribe keep it in a local `.pptx` and never upload it. It reaches Canva only in an attended session (`/prep <account> deck`), as a private design in the CSM's own account, filled and committed only after the CSM approves the preview; Canva tools are mapped `approve` in `config/permissions.json` (lines in `docs/CANVA_SETUP.md`), and publish, comment, move, delete and every upload are denied.
- The drafter reading a customer's public website is low-risk but not zero: fetch only the domain on the account record, send nothing internal in a query.

## 4. Automatic sending: specific caveats

- **This is the highest-risk feature.** AI-written email reaching a customer unseen can damage your company's reputation in a way no later fix undoes. Auto-send is earned per message class (20 consecutive held messages sent unchanged, then an explicit `/graduate`) and lost on a single correction. If your company does not allow it, set `email.send.scale` to `draft`; everything else still works.
- **Gatekeeper independence.** The signing key must exist only in the gatekeeper's own scheduled session; if the session that drafts also holds it, the separation is void. No key pair has been generated for real use.
- **Sending volume.** Ceiling 20 per rolling 24 hours, far under the mail provider's published per-user daily limit (2,000 as last read; verify the current figure). Your mail admin may set lower limits or block automated sending. Deliverability is more than volume (similar wording, links, a sudden change in mailbox behaviour); none of it has been tested against a real mailbox.
- **Cadence is a ceiling, not a quota** (one message per 7, 14 or 28 days by ARR tier; no signal, no message). At 70 scale accounts it could ask for about 46 messages a week against a ceiling of about 45: tighten the cadence, do not raise the ceiling.
- **Holiday calendars.** The pack ships with none: add one entry per country you write to in `config/send_policy.json` (format in its `_countries_format` note), checked against an official source. Moveable holidays (Lunar New Year, Eid, Diwali, Easter and others) are listed by name only, because a model's recollection of future dates is not safe to send on; a person loads each year's dates and lists the year in `calendar_verified_for_years`, and until then every country is closed. Regional holidays, other weekends and a second time zone are assumed from the country alone.
- Bounce, complaint and unsubscribe detection (which creates `state/SEND_PAUSE`) is specified for the scribe but not built. The Gmail connector may not support scheduled sending or labels as assumed; verify its tools.
- **Confirmed recipients and held-draft help.** `scripts/confirm_recipients.py` proposes, per account, the active contacts with an email address in the exports (minus do-not-contact); only a person at an interactive terminal confirms an account's list (`state/confirmed_recipients.json`, denied to agents). Contacts from a CRM are never trusted until then. Send check **P8** holds a draft whose recipient is not on its account's confirmed list; it sits beside `allowlist.py`, which still decides automatic sends. Before the scribe files a mailbox draft (outside the demo profile), `held_help.gates` refuses a do-not-contact account, address or domain, an account with no country or a country with no rule in `config/compliance.json`, and a message the gatekeeper REJECTED; a HOLD is filed with its flags listed. Not tested live: filing in a real mailbox.

## 5. Data caveats

- **Dummy data proves the plumbing, not the judgement.** Real exports will have messier headers, duplicates, missing ids, mixed dates, several contracts per customer and currencies; expect new aliases and fixes at the first real ingest. Field names are typical, not any company's; no real connector tool name has been verified (`.mcp.json.example` holds placeholders).
- **Dates and encodings.** `03/04/2026` is read from the column when one date settles the order, else from the CSM's `date_order` answer, else day first with a warning. Every text file the scripts open names UTF-8 (tested). Not run on a real Windows machine; `.claude/hooks/` still opens files without an encoding (protected file).
- **Telemetry route is unknown.** Adoption monitoring needs a scheduled export of licensed, activated and active unit counts per account (or a usage series); a CSM normally has no API access to a customer's tenant, and without the export it does not work at all. `api_pull.py` was tested against a stand-in, not a real API.
- **Estimates.** Activation is activated divided by licensed, so customers who buy ahead of a rollout look under-activated. A missing contract start date is estimated from the first telemetry snapshot (a minimum, labelled so). Without written quiet periods (`adoption.quiet_periods`) seasonal accounts raise false alarms. Thresholds (day-60 at 50%, day-90 at 80%, 70% active and the rest) are model-chosen defaults the CSM must set.
- **Segment.** With no segment column, the top 10 accounts by ARR are assumed white glove; a white-glove account treated as scale would be eligible for automatic email, so confirm segments before enabling any send.
- A failed or empty export can look like "no tickets" or "no risk"; freshness checks exist for telemetry only. `[AI]`-tagged rows are excluded on ingest so the system never reads its own output (a different tag needs adding).
- **Export shapes and columns.** `scripts/setup_stack.py` finds a file by the columns it holds and joins files by id values; a shape it does not recognise needs the stack file edited with the assistant. Uncertain or renamed columns are proposals: none is read until a person confirms, and a wrong confirmation maps the wrong column silently, so read the guesses. `flex_rules.py` never maps a field a person decides (ids, name, segment, owner, channel, status words, free text); its thresholds are model-chosen and tested on fictional exports; a column that reads like an instruction is withheld, though the pattern list can miss a phrasing. Unmapped columns are kept as `extra` (200 characters a value) in `data/accounts/`. The newer and Tableau stacks (`config/stacks/`) are unverified against real exports; run `join_report.py` on the first real inbox. Writes to a system of record other than the default need the owner to map the connector's real write-tool names in `config/permissions.json`; until then they are blocked.
- **The data-mapper proposes; a script checks; you confirm.** The agent reads only the mapping pack and writes only `state/mapping/proposals.json`; `accept_data.py check` refuses an unknown column or field, a taken field, an id or join key, and text over 40 words or with a link, email, price, promise or instruction; `confirm` needs each id spelled out. "Reads only the pack" is a prompt rule, not a lock, and `confirm` cannot tell the CSM's terminal from the main session running it on the CSM's word, so /connect says to run it only on a named yes.
- **Contracts and channel.** Until `contract_year` is in the export, treat any R-09 on a multi-year account as "confirm the term first". An account with no channel column is direct only if you sell direct; otherwise unknown, treated as partner-led for anything commercial.
- `config/resources.json` and `config/voice.md` are placeholders; `check_links.py` refuses a placeholder link outside the dummy profile. Small ROI figures undermine a pitch; a minimum-value rule is planned in `roi.py`.
- **The weekly brief** comes from `apps/sentinel`; with no fresh week `fetch_brief.py` prints NOT CONNECTED or STALE and R-12, R-13 and E-06 run on an old file or not at all. It only meets accounts whose record lists the vendor and is not turned into signals.
- **Not built** (print "not assessed"): R-14 to R-18, E-04, E-08 to E-11, the lifecycle (L) and hygiene (H) use cases, the GRR/NRR forecast.

## 6. Model and agent caveats

- One run of one agent on one model is a demonstration, not a reliability figure; rerun the evals over several runs on each model intended for use. Treat any model's review, including Claude's, as proposals to test.
- Scripts compute, agents judge, outputs are validated. Models do not reliably know dates, prices, product names or URLs: links come only from `config/resources.json`, names from config, holiday dates from a person.
- The engagement drafter is given latitude on purpose, so two separate agents check its work and nothing it writes for white glove is ever sent. It holds no email or calendar tool.
- Scheduled sessions carry no memory: all state lives in files. A capability in `approve` mode stalls a scheduled run forever; use it only in watched sessions.
- **The verifier stays on Opus.** On Sonnet it passed 2 of 5 clean seeded drafts (bar 80%); Opus passed all five, and failed two live drafts twice each for sentences no fact supported. Measure the false-alarm rate with `/feedback` before tuning. Every agent has a `maxTurns` ceiling.
- **First runs.** Risk bands take effect at once. The scribe's write limit (`writes_per_run` in `config/permissions.json`) can stop a first run on a large portfolio with FLOOD: run a few accounts at a time.
- **Three agents read beyond the scripts (transcript-reader, account-reviewer, briefing-writer),** each fenced by a script. A transcript-reader finding counts at half weight until confirmed; the account-reviewer proposes a status and never sets one; the briefing-writer changes only the digest's order and words. Their judgement has not run on a live model here: try each in a throwaway copy first.
- **Cost.** Caps limit how much is read, not spend: most of a call's tokens are fixed overhead, so spend follows the number of calls, and the repository has no measured figure (read `python3 scripts/run_cost.py summary` after a real run before raising a cap). Switch agents off with `enabled` in `config/company.json` or pick a run profile (`/profile`). `python3 scripts/scan_plan.py --all` counts the calls a profile can make before a first run (token figures are estimates). A spending cap (`run_profile.py cap`) is enforced for tokens and calls by `run_cost.py check` (only as complete as the recording) and for dollars by Claude Code's `--max-budget-usd` on a `claude -p` run, the hard stop for an unattended run. A real `scribe.py` run writes nothing while `state/run_costs.jsonl` has no row for the run date. Cost is shown in tokens and minutes, never money.
- **Cost recording** is a SubagentStop hook (`scripts/cost_hook.py`): local file only, no network, never blocks a run; where hooks are not active, record by hand after checking `run_cost.py summary`.
- Tickets are read by a model by default (`expansion.auto_label_single_keyword: true` restores the cheaper one-keyword rule). Feedback in the CSM's own sentence only proposes until the CSM confirms. Learning is proposal-only: no lesson may relax a privacy check, a ban or the any-flag-holds rule.
- **The renewal risk register** (`docs/RISK_REGISTER.md`) is a script, not an agent: fixed rules enrol accounts (`risk.register` in `config/company.json`; the 180-day window and 14-day stale line are model-chosen defaults), and it never changes a status or sends. Owner, plan, due date and note are only what the CSM said, kept in `reviews/risk_register.jsonl` (customer text: runtime branch). Fictional data only.

### Customer languages are in beta (docs/LANGUAGES.md)
Drafts in Traditional Chinese for Taiwan and in Japanese are written by the drafter, checked in code for banned wording, length and copied text, and always held (R9). The guides and word lists are not native-reviewed: have a native reader read them and the first drafts. English-only checks (D7b, N9, N10) do not run on these drafts and the verifier reads for them (D28). Decks, internal notes and the board stay English. Simplified Chinese is not supported.

## 7. Security caveats

- **Who pays for model usage: whoever runs the pack, on their own account.** Every agent runs inside the CSM's own Claude Code, billed to that account. The repository holds no API key, no script calls a model API, and the tests, CI and showcase run no model (`tests/test_no_secrets.py`). One exception, **off until you switch it on**: the market sentinel's model step (`apps/sentinel/engine/llm.py`) writes brief text only when `MODEL_API_KEY` exists in the copy that runs it or an API key is in a local run's environment; it stops at `brief.monthly_spend_cap_usd` in `config/market.json` (default 5 USD) and the bill goes to the key's owner. Never add a key to a shared repository.
- **Prompt injection** is expected in tickets, emails, transcripts and web pages; the defence is structural (G19) and the hooks do not trust the model.
- **Connector tool names.** When a connector is added or renamed, map each real tool name in `tool_map` or (if it only reads) `read_allowlist`, and add a test; anything unmapped is blocked. `python3 scripts/connector_lines.py <server>` prints the lines; a person pastes them into `config/permissions.json`.
- **What the path guard (G33) cannot see.** A Bash command is blocked when its **command text** would write, delete, move or overwrite a protected path (redirections, `tee`, `rm`, `mv`, `cp`, `sed -i`, `dd of=`, extraction, `find -delete`, git commands that rewrite the tree, inline code such as `python3 -c` that mentions a protected path; a read counts). It follows `cd`, globs, `bash -c`, `$( )` and heredocs and **fails closed** on a target it cannot resolve. It **cannot** catch a script or program that computes or reads its target path when it runs, a path built from an environment variable, or a tool outside its list: keep `Bash` narrow, and treat git history, code review and the tests as the backstop. The main session is never restricted. The state files `.claude/settings.json` denies are refused to agents in the file tools and the shell; scripts a person runs (`allowlist.py confirm`, `graduate.py`) and the gatekeeper's `release.py` still write them. The deny rules have not been exercised in a live session.
- **Where the guard hooks run (measured live 28 Nov 2026, scratch copies).** Project hooks fire for the main session and subagents, but only in a **trusted folder**: where saved trust is ignored (this cloud sandbox) they did not run, and nothing said so. The plugin carries the connector and path guards as plugin hooks (byte-for-byte copies in `plugin/guards/hooks/`, checked by tests and `clone_check.py`), which fired even there. The audit-log hook is in the project's settings only, so where project hooks are silent the write log is not kept. Not tested: the connector guard through a real connector call. Run `python3 scripts/guard_check.py` after set-up and `--live` in the session you will really use; do not run the daily scan where it says NOT ACTIVE.
- **The plugin route.** The plugin loads two commands and the hooks; `/csm-agent-pack:init` (`scripts/plugin_install.py`) copies the rest into the CSM's folder, and `/csm-agent-pack:update` never replaces a file the CSM changed and replaces guard files only with `--guards`, after showing what changed. `./run_tests.sh` and `/maintain` need a clone. **Known limit:** installed for every project (user scope) the connector guard would find no `config/permissions.json` and block every connector tool in unrelated folders, so install with `--scope local`.
- **Personal config.** The CSM's name, address, time zone and exports folder are in `config/personal.local.json` (git-ignored; `/setup` writes it). **The guard does not trust it**: its address is only the one confirmed at a terminal in `config/csm_identity.json`. `send_policy.py` and `mirror_brief.py` read `config/company.json` directly, so edit the time zone in both.
- Secrets (API keys, the gatekeeper's private key) belong in the cloud environment's secret store, never in the repository or `.mcp.json`. The audit log stores recipients and a hash, not bodies; drafts and signals hold customer facts and stay in git history once committed.

## 8. Decisions waiting on you or on your company

1. May AI process CRM, usage, support and call data at all, and with which tools?
2. Is any automatic customer email allowed, and for which countries and message types (legal sign-off)?
3. Which connectors will IT approve (Gmail, Calendar, Slack, Gainsight, Salesforce, call recording, Drive)?
4. How does a CSM get per-account seat counts, and how often?
5. Which Gainsight fields will the admin create for AI output, or Timeline only, or nothing?
6. Where may derived customer signals be stored (a private GitHub repository may not be acceptable)?
7. Should the manager see `[AI]` risk fields, and do they affect forecasts?
8. Is disclosure of AI assistance required?
9. Every threshold and budget in `config/company.json` and `config/send_policy.json`.

## 9. Before real data: checklist

- [ ] Written approval for the data and tools involved.
- [ ] The repository is private and access is limited.
- [ ] Runtime state on the `runtime` branch or an approved store, not on `main`.
- [ ] `profile` changed from `dummy`; `today_override` removed from `config/company.json`.
- [ ] Real exports profiled; unmapped headers resolved; blockers cleared.
- [ ] Segments confirmed by the CSM for every account, not assumed.
- [ ] Seasonality notes and `csm_notes` written for accounts that need them.
- [ ] Do-not-contact list filled in.
- [ ] Thresholds reviewed by the CSM.
- [ ] Connector tool names listed and tested against the guard.
- [ ] Real URLs in `config/resources.json`; five real sent emails in `config/voice.md`.
- [ ] The sentinel's weekly run produces a fresh week file; `fetch_brief.py` prints CONNECTED and fresh.
- [ ] Every agent rerun as a registered agent on the model it will use; `python3 evals/run.py` green.
- [ ] Stop hook wired by a person (a guarded file). Run the maintainer's planted-bug test on fictional data before relying on it.
- [ ] Two weeks in shadow with the CSM marking every item.

## 10. Before the first automatic send: checklist

- [ ] Your company has agreed in writing that automatic sending is permitted.
- [ ] Each country you write to added to BOTH `config/send_policy.json` (its calendar) and `config/compliance.json` (its rule), spelled exactly as on the account record. A country in only one of them is still held.
- [ ] `config/compliance.json` reviewed and signed by legal; rules set per country.
- [ ] Gatekeeper key pair generated; private key stored only in the gatekeeper session's environment.
- [ ] Gatekeeper running as its own scheduled session.
- [ ] The year's holiday dates loaded from official sources and the year listed as verified.
- [ ] Workspace sending limits and admin restrictions confirmed.
- [ ] Bounce, complaint and unsubscribe detection built and tested.
- [ ] At least one message class graduated by the CSM after 20 unchanged approvals.
- [ ] The approved-recipient list built and confirmed by the CSM at a terminal: `python3 scripts/allowlist.py propose`, then `confirm` (writes `state/send_allowlist.json`; no agent can). Re-run both when contacts change.
- [ ] The CSM has confirmed their own address for the guard, at a terminal: `python3 scripts/confirm_csm_email.py` (writes `config/csm_identity.json`; no agent can).
- [ ] A test send to the CSM's own address to check how the message renders.
- [ ] `auto_send_started` set to a date by a person.
- [ ] The CSM knows how to stop it: create `state/SEND_PAUSE` or `state/KILL_SWITCH`.

## 11. Recurring upkeep

| When | What |
|---|---|
| Every December | Load next year's moveable holidays; add the year to `calendar_verified_for_years` |
| When a connector changes | Re-list tool names; rerun `tests/test_harness.py` |
| Monthly | Check every link in `config/resources.json`; re-read your product, plan and training pages |
| Quarterly | Review thresholds against dismissed and missed signals; review which plays produced outcomes |
| After any customer complaint | Pause sending, demote the class, record the lesson |
| When a model is changed | Rerun every eval on the new model before use |

## Account status, the brief and growth conversations

- **The four-state account status is a reading aid, not a judgement** (`scripts/health_status.py`; thresholds tuned on 24 fictional accounts). Do not show a colour to anyone as a fact about a customer until a CSM has confirmed the numbers on real decisions. Status tuning (`tune_status.py`) proposes; `--apply` and `--rename` refuse outside a person's terminal and it will not propose on fewer than 10 calls; no agent edits `config/status_profile.json`.
- **"Green + expansion"** is the one place a product the customer does not own may be named, as an option, in a draft the CSM edits; never sent automatically, never for a yellow or red account. **A brief item is never evidence about a customer:** it scores only beside customer words and never appears on a slide or in an email.
- **The account review** may change the play of an open action or fold same-story actions into one lead, as a proposal a script checks (`account_review.py` refuses an unknown play or one whose trigger is not on the account's signals, a pitch for an account that is not green + expansion, a fold of a higher severity into a lower one or across message types, replacing exit language as lead, and a missing reason or verbatim quote). Whether two actions are "one story" is judgement.
- **The change-watcher is on by default** (`watch.enabled`), checked only on scripts and fictional data (`docs/WATCH.md`). Every account is fully reviewed at least weekly; a skipped account stays in the status table, board and register. **It does not save tokens** (its own call made the on setting about 10% costlier): make no cost claim. A changed brief flags every account that lists any vendor in it. If a real week shows a missed risk, set `enabled` to false and tell the maintainer. The change-watcher (Haiku) may only mark a record material or routine; signal-triage (Sonnet) may only confirm the script's hint or escalate, never dismiss a risk.
- **Same data, same answer holds for a few decisions only.** Each role's model is pinned in `config/models.json` and recorded on every reviewed signal; agents that read customer words for risk never run on Haiku (it downgraded an exit signal in 2 of 3 UAT runs). Two independent reviews run only for R-10, high R-01 and white-glove copy; a disagreement keeps the higher reading or holds the draft and goes to /today.
- `presettle.py` settles only cases where one rule decides (no judgement); `presettle.audit` samples some for signal-triage. `validate.py` refuses an analyst's rewritten summary over 60 words, with a number or date in neither the script's sentence nor an evidence quote, with a link, email, price, discount, contract term, roadmap date or legal position, or flagged by `injection.py`; those word lists are patterns, not legal review.

## History, trends and account memory (docs/HISTORY.md)

- **History is off until the CSM chooses where it lives** (`python3 scripts/history.py status`); their own folder is recommended (it never enters git, and deleting it really deletes it; on the runtime branch a deleted record stays in old commits). Where customer data may be stored is legal's question.
- **Retention periods are placeholders** (`config/history.json`: series 400 days, events 365; legal sets the real ones). `prune`, `forget` and `replace` are a person's commands; `forget` is not a block list.
- **Trend candidates (T-01 to T-09) are shadow context:** they never change a status or score, and their thresholds (`config/history.json` `trend`) are model-chosen. No eval yet fails an agent for writing a signal from a trend candidate alone.
- **Gaps are assumed, and labelled.** Something missing from an export is "left the export after <date>" (derived), not proof it ended; undated health scores, NPS and deal values are stamped with the run date (`assumed: run date`). Opportunity ids without an id column are hashes of type and amount, so a changed amount looks like a new deal.
- **Outcome linkage is two readings, not a cause:** no agent may tell a customer what a task achieved. **Redaction is by pattern:** emails and listed contact names are replaced; an unlisted name is not caught. The gatekeeper's "said before" check is judgement.

## Odd data and steps out of order (evals/edge_cases/)

- **Bad exports are repaired only where the fix is certain, and always reported** (`state/data_checks.json`, digest, board): duplicate ids keep the first row, same-date conflicts the last; future-dated snapshots and out-of-range scores are left out. Fix the source. A history folder that disappears stops the run. Skipped analyst steps are named, not hidden.
- **Decks.** The customer deck is `<name>.pptx` without speaker notes; `<name>.csm.pptx` keeps them and must never be attached (D24). Deck checks K1 to K12 are mostly mechanical; K2, K7's date match and K11 are word tests, so a loose paraphrase is left to the evidence-verifier.
- **The deck footer is written by the engagement-drafter, and no script ever writes a footer:** every deck carries a `footer` line the renderer prints on every slide as written. K10 fails a deck with no footer, one lacking the CSM's or customer's name as the fact sheet's `deck_names` gives it, a figure no `footer_evidence` fact carries, or internal wording. With no name on file the render stops; it never falls back to the vendor's name or a scripted line. The CSM confirms the footer: `csm_must_check` must quote it (D25) and the draft is held.
- **A leave-behind is a PDF for the CSM to send;** the pack knows of no meeting. K1 bars wording that points at a presenter and any retelling of a meeting unless the deck says `recap_source: csm`; a loose paraphrase passes and is left to the verifier. Nothing is sent.

## Good news and the playbook library (docs/WINS.md)

- **Good news is a signal, not a status** (W-01 to W-06). **It is held, never dismissed, while there is a live problem:** an open P1 on the account, a confirmed risk of medium or higher, an orange or red band, an open adoption action of medium or higher, an open P1 or P2 raised by the person it would go to, or (advocacy asks) a renewal inside 90 days. Messages state dated readings and never a cause, and no win play thanks anyone for the change (D23, verifier).
- **No template writes customer wording.** Playbooks carry prose "Drafting guidance", never a ready-made letter (`check_playbooks.py`); the drafter's plan must show it weighed the play against internal signals, the brief and the public profile (D26), and eight copied words fail (D27).
- **Advocacy asks are scarce:** sustained promoters only, at most three per run, 180-day cooldown, AE told first, a case study only with a confirmed win in the last 90 days. Thresholds (`config/history.json` "wins") are model-chosen defaults the CSM should set. Not tested with real data or a real send.
- **Deck delivery is a hand-over, not a send.** `deliver.py`, the board, weekly page and digest say "<kind> deck ready" only when the draft naming the deck has an unchanged evidence-verifier pass, link only the customer copy and its PDF, and send nothing. The attended Canva flow never places the appendix or speaker notes (`docs/CANVA_SETUP.md`).

## The daily loop and feedback (scripts/daily_loop.py, scripts/feedback_text.py)

- What the CSM decides on an action changes the next day's ranking: done stays closed until the signal clears and fires again, dismissed for `ranking.dismiss_days` (default 14) or until a date, snoozed until its date, wrong until a new evidence record (by source and record id) comes in. **A rise in severity always reopens an action, whatever the decision.**
- Taking a decision back ("undo", "take back", `withdrawn`) drops only that decision; nothing is deleted, a withdrawal is a new row. An undo word inside a sentence that carries a call ("still red, they want to cancel") is read as the call.
- `status_feedback.py` records only with `--confirm`; `/feedback` proposes first and records on the CSM's yes. The re-ordered digest can number actions differently from the queue; the echoed account name is the guard. Accounts that leave the export are named once in `state/portfolio_changes/<date>.json` and /today, and their register rows are kept, marked as left, for 30 days; an account that returns under a new id is only reported as a possible id change.

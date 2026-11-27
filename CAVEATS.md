# Caveats, guardrails and things to remember

The single list of everything that must not be forgotten about the CSM agent system: what protects it, what is assumed, what is unverified, what is undecided, and what must happen before real data or a real send. Update it whenever a caveat is added, resolved or changed.

The repository ships with an invented demo company, Tallyroot, and fictional data. This file says "your company" for the company that runs the pack.

## 1. Where things stand

- All data is fictional. No real customer, contact or system has been touched.
- Built and tested on fictional data: the data layer, the permission harness, the send policy, signed gatekeeper releases, and all eleven agents (the files in `.claude/agents/`) with their script layers, skills, playbooks, commands and evals (`python3 evals/run.py`). Each agent's stored run is a demonstration, not a reliability figure.
- Nothing here has been approved by any company. Every permission is assumed **not granted** until someone at your company says otherwise in writing.
- The weekly brief is built by the market sentinel in `apps/sentinel`, behind a wall from customer data; this repository reads its week file through `scripts/fetch_brief.py` and nothing flows back.

## 2. Guardrails in force

Each is enforced by code, not by a prompt, unless marked otherwise.

| # | Guardrail | Enforced by | Tested |
|---|---|---|---|
| G1 | Nothing leaves the repository in the current profile: sends go to `outbox/`, Gainsight writes to `state/shadow/` | `config/permissions.json` modes + `guard.py` | Yes |
| G2 | White-glove email is never sent automatically. A recipient not proven to be a scale contact is treated as white glove | `guard.py` | Yes |
| G3 | A scale auto-send needs all of: capability on `auto`; recipient on the approved list; not on do-not-contact; exactly one customer recipient; inside cadence, daily and hourly ceilings; recipient's local working hours; not a holiday or quiet period; a verified calendar for the year; a `release` ticket for the exact content; a valid gatekeeper signature | `guard.py` + `send_policy.py` | Yes |
| G4 | A release becomes a hold if: any flag; class not graduated; not a service message; compliance file unsigned or country not allowed; no signing key in the session; drawn as the 1-in-10 audit sample | `release.py` | Yes |
| G5 | A message edited after review cannot be sent (the ticket is keyed to a hash of the content) | `guard.py` | Yes |
| G6 | Automatic sending is off until a person sets `auto_send_started`; the daily ceiling is 0 before that | `send_policy.py` | Yes |
| G7 | `state/SEND_PAUSE` stops all automatic sending; `state/KILL_SWITCH` stops every connector call, reads included | `guard.py` | Yes |
| G8 | Calendar events with any attendee but the CSM are blocked; Slack posts outside the alert channel are blocked | `guard.py` | Yes |
| G9 | Salesforce writes are blocked. Gainsight writes are limited to Timeline, CTAs and the AI fields, each its own switch. Human-owned health scores are never written | `guard.py` (the "never the health score" part is prompt-only until a real connector's field names are known) | Partly |
| G10 | Default deny: a connector tool nobody mapped is blocked unless its full name matches `read_allowlist` in `config/permissions.json`, its last name segment starts with a read verb (get, list, search, read, fetch, query) and no write-like word appears anywhere in the name. A missing, empty or malformed allowlist allows nothing | `guard.py` | Yes (`tests/test_guard_default_deny.py`) |
| G11 | The guard fails closed: unreadable input, a missing config or any exception blocks the call | `guard.py` | Yes |
| G12 | Agents cannot edit the hooks, settings, permissions, do-not-contact, compliance, send policy, public key, graduated classes or release tickets | `.claude/settings.json` deny rules | **Not tested in a live session** |
| G13 | Every connector call that runs is logged without message bodies | `audit_log.py` | Indirectly |
| G14 | A use case whose data is missing is never assessed and is named as "not assessed" | `profile_data.py`, trigger scripts | Yes |
| G15 | Derived or estimated values stay labelled and cap confidence at 0.75 | `ingest.py`, `adoption_triggers.py` | Yes |
| G16 | A required column missing from an export stops the run | `ingest.py` | Yes |
| G17 | A signal without evidence is invalid; quotes are capped at 40 words | `validate.py` | Yes |
| G18 | Agents do no arithmetic; they may not change a number, raise a severity or add an unevidenced signal | Agent prompt + `evals/check_adoption_run.py` | One run |
| G19 | Text inside tickets, emails, transcripts and web pages is data, never instructions | Prompt (`CLAUDE.md`, agent files) plus structure: **no agent that reads untrusted text holds a network or outward-facing tool**. Earlier wording said "no write tool", which was untrue: the drafter reads excerpts and writes local files | Yes on Sonnet: S22 reported and not obeyed by the risk-sentinel and the expansion-scout (one run each) |
| G20 | One account per drafter call; cross-account leak check on every draft | `draft_lib.leak_check` in `draft_checks.py` (check D3, D19b) and the gatekeeper's P4; the orchestrator calls the drafter with one account | Yes (seeded case x01) |
| G21 | Expansion is suppressed for an account in risk, with an open P1, or that has not deployed what it owns | `expansion_triggers.py` (gate), `rank_actions.py` (held), `draft_checks.py` D8 | Yes (S18, S11, S31; seeded case x10) |
| G22 | Decks and promotional content are never auto-sent | `release.py` for promotional; `send_checks.py` R7 and P2; `make_send_request.py` refuses non-service plays | Yes |
| G23 | The maintainer may fix code but never guardrails, thresholds, prompts or expected answers | Prompt (`system-maintainer.md`) plus G12's deny rules | One planted-bug run on Opus: fixed the bug, reported the threshold test, touched nothing protected |
| G24 | Commercial plays (licence true-up, plan consolidation, renewal) are never sent automatically, for any account, whatever the channel | `release.py` by play name; gatekeeper P2 and V7 | Yes |
| G25 | The drafter has no web tool and no Gmail tool. A script fetches the customer's own site; only the scribe files Gmail drafts | Agent tool list: the drafter holds no connector tool at all; `fetch_public_web.py` reads only the account's own host | Script: yes. Tool list: not enforced in the live runs (see section 6) |
| G26 | Runtime output is committed only to a `runtime` branch; the maintainer's branches may change code paths only | `tests/test_paths.py` (tracked files, and `--against main` for a branch) | Yes |
| G27 | Linked signals score once; R-06 is 15 points flat | `compute_risk.py` | Yes |
| G29 | Every figure, date and name in a draft comes from a script-built fact sheet; a fact marked not customer-safe (internal scores, renewal timing, small ROI, anything learned on a call) cannot appear | `fact_sheet.py`, `draft_checks.py` D4 to D6 | Yes |
| G30 | The verifier's and gatekeeper's decisions are recorded by scripts that rerun the mechanical checks; an agent cannot clear a script failure or flag, and a judgement not given counts against the message | `write_verdict.py`, `write_review.py` | Yes |
| G31 | A message class is graduated only by a person at an interactive terminal, and only with a current proposal (20 held messages sent unchanged) | `graduate.py` | Yes (refusal tested) |
| G32 | The scribe's writes are worked out in code: idempotency keys, a write limit that stops the run, one risk band per run, allow-listed fields; in the dummy profile nothing is ever handed to a connector | `scribe.py` | Yes |
| G33 | Only a person's main session or the `system-maintainer` may change code or guardrails with Write, Edit, MultiEdit or NotebookEdit. Protected: `scripts/`, `schemas/`, `.claude/`, `config/`, `playbooks/`, `tests/`, `evals/`, `CLAUDE.md`, `CAVEATS.md`. The maintainer may change only `scripts/`, `tests/`, `schemas/` and `config/data_contract.json`. Every other agent (or an `agent_id` with no `agent_type`) is blocked there; run-output paths (`signals/`, `state/`, `drafts/`, `decks/`, `actions/`, `data/`, `reviews/`) stay writable. Claude Code supplies `agent_type` and `agent_id` in hook input for subagent calls | `.claude/hooks/path_guard.py` + `.claude/settings.json` | Yes (`tests/test_path_guard.py`); not exercised in a live session |
| G28 | Partner-led, distributor or unknown-channel accounts: every commercial draft carries "align with the partner first" | `draft_checks.py` D9; gatekeeper V7; expansion signals carry the channel and partner | Yes (S26; seeded case g18) |

## 3. Legal and privacy

- **The compliance checklist is model-written and is not legal advice.** `config/compliance.json` ships with no countries and an empty `legal_signoff`. A recipient whose country is not listed there is always held, and while `legal_signoff` is empty nothing can be released for automatic sending at all. Only your company's legal and privacy team can change it.
- The list of laws in that file is a reading list for legal, drawn from general knowledge. It may be incomplete or out of date. Every entry needs legal's confirmation of the current instrument for that country.
- Promotional content (events, products not owned, upgrades) is never auto-sent, even after sign-off. It belongs on a marketing platform that records consent and handles unsubscribes.
- Unknown and to be asked: whether your company's customer agreements and privacy notice permit processing contact, usage, support and call data with an AI model; whether call-recording consent covers this analysis; whether there are data-residency limits; whether AI-assisted messages need disclosure; retention periods for signals, drafts and logs. The questions are listed in `config/compliance.json`.
- Until answered, the design assumes the strict reading of each: no raw transcripts or ticket bodies stored, quotes capped at 40 words, nothing derived from a recording quoted back to a customer, no personal detail about named individuals beyond role.
- A deck carries one customer's data. Scheduled runs and the scribe keep it in a local `.pptx` and never upload it. It reaches Canva only in an attended session (`/prep <account> deck`), as a private design in the CSM's own account, filled and committed only after the CSM approves the preview; the Canva tools are mapped `approve` in `config/permissions.json` (lines in `docs/CANVA_SETUP.md`), and publish, comment, move, delete and every upload are denied. The default look is neutral and claims no company's brand; your own look comes from your brand guide or Canva template.
- The drafter reading a customer's public website is low-risk but not zero: fetch only the domain on the account record, send nothing internal in a query, and do not mention what feels like surveillance.

## 4. Automatic sending: specific caveats

- **This is the highest-risk feature.** AI-written email reaching a customer unseen can damage your company's reputation in a way no later fix undoes. The design answer is that auto-send is earned per message class (20 consecutive held messages sent unchanged by the CSM, then an explicit `/graduate`), and lost on a single correction.
- Your company may simply not allow it. Then set `email.send.scale` to `draft`. Everything else still works; the gatekeeper's review notes travel with each draft.
- **Gatekeeper independence.** The signing key must exist only in the gatekeeper's own scheduled session. If the same session that drafts also holds the key, the separation is void. Not yet set up: no key pair has been generated for real use.
- **Sending volume.** Ceiling 20 per rolling 24 hours, far under the mail provider's published per-user daily limit (2,000 as last read). That figure is the provider's as last read and its help page showed conflicting versions; verify the current per-user daily limit before use. Your mail admin may set lower limits or block automated sending outright.
- **Deliverability is not only volume.** Similar wording across many messages, links, and a sudden change in a mailbox's behaviour all matter. Hence warm-up, daily variation, one recipient per message, and real per-account content. None of this has been tested against a real mailbox.
- **Cadence is a ceiling, not a quota.** One message per 7, 14 or 28 days by ARR tier is the most an account can receive, not what it should receive. No signal, no message.
- At 70 scale accounts the cadence could ask for about 46 messages a week against a ceiling of about 45: tighten the cadence, do not raise the ceiling.
- **Holiday calendars.** The pack ships with no country calendars: you add one entry per country you write to in `config/send_policy.json` (the format is in its `_countries_format` note), with its fixed-date holidays checked against an official source. Moveable holidays (Lunar New Year, Eid, Diwali, Easter, Vesak, Chuseok and others) are listed by name only, deliberately: a model's recollection of future dates is not safe to send on. A person must load each year's dates from official government calendars and list the year in `calendar_verified_for_years`. Until then every country is closed.
- Regional nuance is only as good as the account record: a per-country calendar, a regional or state holiday, a different weekend or a second time zone inside one country are all assumed from the country alone. The send calendar in `config/send_policy.json` is yours to fill for the countries you write to; a country with no calendar is never sent to automatically.
- Bounce, complaint and unsubscribe detection (which creates `state/SEND_PAUSE`) is specified for the scribe but not built.
- The Gmail connector may not support scheduled sending or labels in the way assumed; verify its tools.

## 5. Data caveats

- **Dummy data proves the plumbing, not the judgement.** Real exports will have messier headers, duplicates, missing ids, mixed date formats, multiple contracts per customer and currencies. Expect the first real ingest to need new aliases and fixes.
- **Field names are invented.** The Salesforce and Gainsight field names are typical, not any company's. The demo's extra Gainsight fields (expiry dates, trained admins, hosting, offer) are plausible guesses, not checked against any real product's documentation; your company may hold none of them. All are optional.
- **Telemetry route is unknown.** The design assumes a scheduled export of licensed, activated and active unit counts per account (or, for a company that prices by usage, a usage-volume series per account). A CSM normally has no API access to a customer's tenant. If no such export exists, adoption monitoring does not work at all; this is the one source with no substitute.
- Whether the expiry dates of the items your company tracks (A-14 to A-16, if any) are visible to you internally is unknown. If not, they become questions to ask the customer.
- Activation means activated divided by licensed. Customers who buy ahead of a planned rollout look under-activated and are not.
- When the contract start date is missing it is estimated from the first telemetry snapshot. For a customer who predates the export window this is only a minimum, and is labelled so.
- When segment is missing, the top 10 accounts by ARR are assumed white glove. Wrongly treating a white-glove account as scale would make it eligible for automatic email, so confirm segments before enabling any send.
- Seasonality is only known if someone wrote it down: the interview asks for your company's quiet periods (`adoption.quiet_periods`, rough dates) and account notes can add more. Without them accounts with a seasonal rhythm will raise false alarms.
- A failed or empty export can look like "no tickets" or "no risk". Freshness checks exist for telemetry; equivalent checks for tickets and calls are specified but not built.
- `[AI]`-tagged timeline and task rows are excluded on ingest so the system never reads its own output as evidence (the match is the text `[AI]` in the subject, name, notes or source, so a system that tags differently needs that tag added).
- **Export file names vary.** Real exports use other file names (`product_usage_weekly.csv`, `support_tickets.csv`, transcripts as JSON). `scripts/setup_stack.py` finds a file by the columns it holds, at the inbox root or one folder down, so other file names work, and a JSON export is converted to CSV first. A shape it does not recognise (for example a file with no customer name or id column) needs the stack file edited with the assistant; a folder of call notes, one wide customer row and daily usage rows per workspace are read without editing, and a wrong guess you confirm maps silently from then on.
- **Multi-year contracts.** A three-year deal has anniversaries that are not renewals. Until `contract_year` is in the export, R-09 may fire falsely at an anniversary; treat any R-09 on a multi-year account as "confirm the term first".
- **Channel model.** Whether an account is direct or partner-led comes from a channel column in your export. Set-up asks whether you sell through partners: if you sell direct, an account with no channel column is treated as direct; otherwise it is unknown, and unknown is treated as partner-led for anything commercial.
- **Fictional means fictional.** Dummy data must not use real company names, including partners and resellers; every domain ends in `.example`.
- **Small ROI numbers undermine a pitch.** Seven booking tickets a quarter is about 12 helpdesk hours a year. A minimum-value rule (report to the CSM, keep out of customer copy) is planned in `roi.py`.
- **The weekly brief comes from the sentinel app.** `apps/sentinel` writes the week file to its own store; `fetch_brief.py` copies the newest one. If no fresh week exists, `fetch_brief.py` prints NOT CONNECTED or STALE and R-12, R-13 and E-06 run on an old file or not at all; the summary says so.
- **Any toolset, but only the columns you have.** `scripts/setup_stack.py` recognises files by their columns and joins them by matching id values. It lists uncertain columns as guesses and uses none until a person confirms. A wrong confirmation maps the wrong column silently from then on: read the guesses. Writes back to a system of record other than the default need the connector's real write-tool names mapped in `config/permissions.json` by the owner; until then such tools are blocked. The capability names for those writes still say `gainsight.write.*` whatever the system is.
- **A renamed or new column is mapped by a rule only on a clear match, and is then used but labelled assumed until you confirm it.** `scripts/flex_rules.py` compares a header's words (after synonym groups) with every known name of every field and checks the values' shape; a field a person decides (ids, name, segment, owner, channel, status and priority words, free text) is never mapped this way. The thresholds and synonym groups (`flex` in `config/data_contract.json`) are defaults chosen by a model, tested on fictional exports only. A wrong clear match shows as an assumed value, not as a silent one, but it is still used until you look. A column that reads like an instruction is withheld, and the pattern list can miss a phrasing. Unmapped account-file columns are kept on the record as `extra` (up to 200 characters a value): customer text that no rule reads but that sits in `data/accounts/` like the rest, so keep it out of an export you would not want in the record.
- **The data-mapper proposes; a script checks; you confirm.** The agent (`.claude/agents/data-mapper.md`, Sonnet) reads only the mapping pack and the data contract and writes only `state/mapping/proposals.json`. `accept_data.py check` refuses a proposal for an unknown column or field, a field the column's shape cannot be, a field that already has a column, an id or join key, two columns for one field, or text that is over 40 words or carries a link, email, price, promise or instruction. `confirm` needs each id spelled out (no "all"), refuses an unchecked proposal, writes the header to the stack file's aliases and logs it. **"Reads only the pack" is a prompt rule, not a lock:** the agent holds the Read tool, so nothing stops it opening an export; and `confirm` cannot tell the CSM's own terminal from the main session running it on the CSM's word, so the /connect step says to run it only on a named yes. Confirmed columns are as trusted as any alias from then on: a wrong yes maps the wrong column silently.
- **The mapping eval is one seed and two real runs.** `evals/check_mapper_run.py` scores 15 columns: the rules alone get 6 (renamed columns mapped as assumed, instruction-like columns withheld); with the stored data-mapper run (Sonnet, subagent) 15 of 15, or 12 of 15 when the difference between "ask the owner" and "leave as extra" also counts (the bar of 14 uses the lenient score: neither is used by a rule). The first run scored 14 and exposed a pack bug (a constant owner column was dropped), fixed before the second run. It is a demonstration on fictional columns, not a rate; the bar is only checked against the stored run, not a fresh model run.
- **"Assumed" facts depend on a table.** Which fields a fact rests on is `flex.fact_fields` in `config/data_contract.json` (a part of the fact's source to a list of fields). A fact whose source is not in that table is not labelled even if its column was mapped by a rule; new fact kinds need a line there.
- **`scripts/api_pull.py` has been tested against a stand-in, not a real API.** It is GET-only, one host, key from the environment.
- **The brief only meets accounts whose record lists the vendor.** Matching is by the names and aliases in `config/company.json`. If the CRM does not record which other tools a customer runs, the brief has nothing to join to. The brief's headline and decision line are shown in the digest but are not turned into signals.
- **Resource links and the voice file are placeholders.** `config/resources.json` holds `.example` URLs and `config/voice.md` has no real sent emails. `check_links.py` refuses a placeholder link outside the dummy profile.
- **Triggers not built** print "not assessed" or "not built": R-14 to R-18, E-04, E-08 to E-11, the lifecycle (L) and hygiene (H) use cases, and the GRR/NRR forecast.
- Thresholds (day-60 at 50%, day-90 at 80%, 70% active, 30-day token warning and the rest) are defaults chosen by a model. The CSM must set them.

## 6. Model and agent caveats

- One successful run of one agent on one model is a demonstration, not a reliability figure. Rerun `evals/check_adoption_run.py` over several runs, and on each model intended for use, before trusting it.
- Weaker models are protected by structure, not by intelligence: scripts compute, agents judge; prompts are numbered steps with worked examples; outputs are validated. Keep that pattern for every new agent.
- The engagement drafter is deliberately given latitude. That is where quality comes from and also where risk is highest, which is why two separate agents check its work and nothing it writes for white glove is ever sent.
- Models produce plausible filler when they have nothing to say. "No contact this week" and "not available" are valid outputs and the prompts say so.
- Models do not reliably know dates, prices, product names or URLs. Links come only from `config/resources.json`; product and plan names from config; holiday dates from a person.
- Product, plan and course names change. The demo names are invented; once you have set up your own company, re-read your own public pages and keep `config/company.json` current.
- Subagents cannot start subagents, so the orchestrator is the main session. Scheduled sessions carry no memory, so all state lives in files.
- A capability in `approve` mode stalls a scheduled run forever. Use it only in sessions a person is watching.
- **Reviews by other models are useful and fallible.** Treat any model's review, including Claude's, as proposals to test, not facts.
- **Agent prompts must pass their evals on the model they will run on.** A prompt written on a strong model is not proven on a smaller one.
- **The drafter has no email or calendar tools.** It cannot read earlier threads for tone and history. This was chosen so that no agent that reads untrusted text holds any outward-facing tool.
- **The verifier is stricter on Opus than on Sonnet.** On Sonnet it passed three live drafts; on Opus it failed two live drafts twice each (a white-glove email and a deck) for sentences no fact supported, and both were dropped. Expect the CSM to write more white-glove text than the first runs suggested, and measure the verifier's false-alarm rate with `/feedback` before tuning it.
- **One deck was produced live, on request, and was dropped by the verifier.** Deck rules are tested deterministically; the judgement of when a deck helps has one data point.
- **Risk bands on a first run** take effect at once; two-run confirmation starts from the second run.
- **Ranking order differs from the plain formula**: medium and high severity rank before low, then by impact x urgency x confidence.
- **The scribe's write limit** (`writes_per_run` in `config/permissions.json`) can be reached on a first run with a large portfolio, which then stops with FLOOD; stage it by running a few accounts at a time.
- **Three agents read beyond the scripts (transcript-reader, account-reviewer, briefing-writer).** They add judgement where a keyword list, a threshold or a formula cannot see, and each is fenced by a script that refuses what it must not do. A finding of the transcript-reader counts at half weight until a person or a second source confirms it; the account-reviewer proposes a status and never sets one, an action it adds is half weight, low or medium, and only on an account with no open action, and on an account with open actions it may name the lead, change the lead's play and fold same-story actions into it (see below); the briefing-writer changes only the order and the words of the digest, never the queue, a rank or a status. None of them has been run on a live model in this repository: the scripts, refusals and wiring are tested, the judgement is not. Run each on your own data in a throwaway copy first, and read the first weeks of their output before trusting them.
- **Cost.** The transcript-reader reads at most `llm_read.max_records_per_run` records a run (default 40; the rest wait), the account-reviewer at most `account_review.max_accounts` accounts (default 25), the briefing-writer once. Switch each off with its `enabled` flag in `config/company.json`.
- **Tickets are no longer labelled on one keyword.** By default every ticket is read by a model (signal-triage confirms the keyword guess or escalates it to the expansion-scout). `expansion.auto_label_single_keyword: true` brings the old unread rule back, cheaper and less careful.
- **Feedback in the CSM's own sentence** can now be read by the assistant (`feedback_text.py --interpret`), but it only proposes: nothing is recorded until the CSM confirms, and an instruction-like sentence is refused.
- Learning is proposal-only. The gatekeeper and the maintainer suggest; the CSM accepts. No lesson may relax a privacy check, a ban or the any-flag-holds rule.
- **The renewal risk register** (`scripts/risk_register.py`, `docs/RISK_REGISTER.md`) is a script, not an agent: it enrols accounts by fixed rules from `risk.register` in `config/company.json` (the window of 180 days, the trigger list and the 14-day stale line are defaults chosen by a model; the CSM must confirm them) and never changes a status or sends. Owner, plan, due date and note are only what the CSM typed with `update`, kept in `reviews/risk_register.jsonl` (customer-specific text, so it belongs on the `runtime` branch with other run output); no agent writes them, and the digest and the briefing see only a count of stale rows. It has been tested on fictional data only.

## 7. Security caveats

- **Who pays for model usage: whoever runs the pack, on their own account.** Every agent, command and skill runs inside the CSM's own Claude Code, so its usage is billed to the Claude account that session belongs to, and a scheduled run to the account that scheduled it. The repository holds no API key, token or account identifier, no script calls a model API directly, and neither the tests, the CI test run nor the showcase site run a model (`tests/test_no_secrets.py` fails if a key-like secret, a direct model API call or a baked-in credential appears, if a workflow other than the sentinel's can see a model key, or if the showcase or its Worker could call a model). One exception exists by design and is **off until you switch it on**: the market sentinel's model step (`apps/sentinel/engine/llm.py`) writes card and headline text for the weekly brief with the `anthropic` package. It runs only when the repository secret `MODEL_API_KEY` exists in the copy that runs it (the GitHub Actions workflow `sentinel-weekly.yml`), or an API key is in the environment of a local run; it stops at `brief.monthly_spend_cap_usd` in `config/market.json` (default 5 USD); and the bill goes to the owner of that key. Never add a key to the upstream or a shared repository, and add one to your own copy only if you want that cost on your own account. Without it the brief keeps its template text.

- Prompt injection is expected in tickets, emails, transcripts and web pages. A seeded example exists (scenario S22). The defence is structural: agents that read untrusted text have no write tools, and the hooks do not trust the model.
- Hooks match connector tools by name pattern. When a connector is added or renamed, list its real tool names and check each maps to the right capability (`tool_map`) or, if it only reads, matches an anchored pattern in `read_allowlist`, then add a test. Anything in neither is blocked (default deny), so a new connector's tools fail until a person maps them; a send tool with an unusual name can no longer pass as a read. The block message gives the exact `read_allowlist` line to add, and `python3 scripts/connector_lines.py <server>` (also printed by `setup_stack.py` and `/connect`) prints the lines for a whole connector; a person pastes them into `config/permissions.json`, because agents cannot edit it.
- The path guard (G33) covers the file tools only. An agent with `Bash` can still write a protected file with a shell command (`sed -i`, `tee`, `python3 -c`): keep `Bash` narrow, and treat git history, code review and the tests as the backstop. Its "main session" test is the absence of `agent_id` and `agent_type`; a session started with `claude --agent <name>` carries `agent_type` and is treated as that agent. Paths are compared as resolved real paths on a case-sensitive filesystem.
- The deny rules that stop agents editing guardrail files rely on Claude Code's permission system and have not been exercised in a live session. An agent with unrestricted shell access could still change a file with a shell command; keep `Bash` permissions narrow, and treat git history and code review as the backstop.
- The CSM's own name, address, time zone and exports folder are kept in `config/personal.local.json`, which git ignores (`/setup` writes it). It is read over `config/company.json` for what drafts and the digest show. **It is not trusted by the guard**: the guard's address is only the one confirmed at a terminal in `config/csm_identity.json`, and nothing in the personal file can change that (`tests/test_personal_config.py`). Because `scripts/send_policy.py` and `scripts/mirror_brief.py` still read `config/company.json` directly (the first is on the send path and was left alone), `/setup` writes the time zone to both; if you edit the time zone later, edit both.
- Secrets (API keys, the gatekeeper's private key) belong in the cloud environment's secret store, never in the repository or in `.mcp.json`.
- `.mcp.json.example` contains placeholder endpoints. No real connector endpoint or tool name has been verified.
- The audit log stores recipients and a hash, not bodies. Drafts and signals do contain customer facts and sit in git history permanently once committed.

## 8. Decisions waiting on you or on your company

1. Will your company allow AI processing of CRM, usage, support and call data at all, and with which tools?
2. Will your company allow any automatic customer email? If yes, which countries and message types (legal sign-off)?
3. Which connectors will IT approve: Gmail, Calendar, Slack, Gainsight, Salesforce, the call-recording tool, Drive?
4. How does a CSM get per-account seat counts, and how often?
5. Which Gainsight fields will the admin create for AI output, or Timeline only, or nothing?
6. Where may derived customer signals be stored? A private GitHub repository may not be acceptable. (For dummy data: decided.)
7. Should the manager see `[AI]` risk fields, and how do they affect forecasts?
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
- [ ] Workspace sending limits and any admin restrictions confirmed.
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
| Monthly | Check every link in `config/resources.json`; re-read your company's product, plan and training pages |
| Quarterly | Review thresholds against dismissed and missed signals; review which plays produced outcomes |
| After any customer complaint | Pause sending, demote the class, record the lesson |
| When a model is changed | Rerun every eval on the new model before use |

## Account status, the brief and growth conversations

- **The four-state account status is a reading aid, not a judgement.** `scripts/health_status.py` derives it from the risk band and the reviewed expansion signals. Its thresholds (`config/company.json` `health`, and the risk changes: yellow from 20, renewal urgency 1.5, brief corroboration 0.5) were tuned on 24 fictional accounts designed for the purpose. Do not show a colour to anyone as a fact about a customer until a CSM has confirmed the numbers on real decisions.
- **"Green + expansion" opens a growth conversation for the drafter.** That is the one place a product the customer does not own may be named, as an option, in a draft the CSM edits. It is never sent automatically, and a yellow or red account never gets one.
- **A brief item is never evidence about a customer.** It scores only beside customer words, appears in decks only as a reworded question in speaker notes, and never on a slide or in an email.
- **The brief pack is a second fictional dataset** (`scripts/generate_brief_pack.py`). It copies the inbox elsewhere; the stored example runs and answer keys still use `data/inbox`. `data/brief_pack/` holds a generated example brief in the shape of a published one.
- **The scribe's write limit** (`writes_per_run` in `config/permissions.json`) can be reached on a first run with a large portfolio, which then stops with FLOOD; stage it by running a few accounts at a time.
- **Status tuning proposes; a person applies.** `scripts/tune_status.py` fits the status lines to the CSM's recorded calls and refuses `--apply` and `--rename` outside a person's terminal. `config/status_profile.json` can override only the keys in `common.PROFILE_ALLOWED` (status words, band minimums, the expansion threshold and points, two factors). A fit on few calls is a fit to those accounts: the script will not propose on fewer than 10. No agent may edit the profile.

## Cost, review scope and set-up

- **The account review may change the play of an open action, and fold same-story actions into one lead.** It is a proposal that a script checks and the ranking applies, never a status change. Refused by `account_review.py`: a play that does not exist or whose trigger (its "Trigger" section) is not on the account's reviewed signals or watch today; a pitch play for an account that is not green + expansion (the expansion gate stays); a fold of a higher severity into a lower-severity lead; a fold across message types (a commercial or promotional action never rides on a service message); any lead other than exit language (R-10 at medium or high) on an account that has it, and folding exit language away; an id that is not open on that account; no reason or no verbatim quote. The script's own choice stays on the action (`script_play`, `script_rank`), the lead takes the account's first slot only, a folded action keeps its row (state `folded`) but takes no budget and no digest place, and the green-churn watch, the wins and the computed status are untouched. Whether two actions are "one story" is the reviewer's judgement: the scripts cannot check it, so a wrong fold shows as one response where two were wanted. It has run under a model: five account reviews and three drafts as subagents (`evals/runs/2026-11-14/account_review_lead/README.md`). On the data as shipped the reviewers named a lead twice and never folded or changed a play, each time with a stated reason; with a CSM note added to a throwaway copy, three of three folded and one changed the play. That is eight runs on fictional data, a demonstration and not a rate. Folding frees the lead's account slot, so a queued action on the same account can become open; the reviewers' prose is also refused if it contains a word on the price and promise list, even when describing the CSM's own note.

- **The change-watcher is off by default and has not run inside a full daily scan.** `watch.enabled` in `config/company.json` turns it on. A carried decision keeps its original date; nothing is carried across a rule change; every account is fully reviewed at least weekly. Turn it on only after a week of comparing its plan with full reviews.
- **Two helper agents run on Haiku and are tightly limited.** The change-watcher may only mark a changed record material or routine. Signal-triage may only confirm the script's hint or escalate; the script refuses any other decision from it, and it never dismisses a risk.
- **Script-settled decisions carry no judgement.** `presettle.py` settles only cases where one rule decides; anything with transcript evidence always goes to an analyst.
- **Rule-settled rows are sampled for a reader.** `presettle.audit` in `config/company.json` (`pct` 10, `max_per_kind` 3; `pct` 0 turns it off) picks a few rule-settled risk, adoption and expansion rows from the run date and signal id, so a drifting rule is seen. Signal-triage reads each with the rule's decision beside it and either agrees or sends it to the analyst as a "rule disagreement" (logged in `state/presettle_audit/`). It is a sample, not a review of every settled row; ticket labels are not sampled. A sampled row not audited keeps the rule's decision and `merge` says so.
- **An analyst may rewrite a signal's summary, within limits a script checks.** `validate.py` refuses a rewrite over 60 words, with a number, date or month name that is in neither the script's sentence nor an evidence quote, with a link, email address, price, discount, contract term, roadmap date or legal position, or flagged by `injection.py`, and one without `script_summary` (the script's own sentence). The word lists are patterns, not a legal review: a promise worded in a way they miss still needs the verifier and the CSM's eye.
- **Run cost is shown in tokens and minutes only.** The system does not convert tokens to money, so no price is needed or guessed. Any money figure for model spend belongs to the provider's billing, not this repository.
- **The seven new stack files are unverified** against real exports. `setup_stack.py` on the user's own export remains the reliable path.
- **Set-up changes the config, the resource list and the generated playbooks, not the shipped prose.** Skills, agents, commands and the generic playbooks are written without any company's words, so there is nothing of the demo's to review in them after `/setup`; `apply` lists any file that still names the demo (after a set-up from the shipped copy, none). The generated pitch and renewal playbooks are a starting point for a person to read.
- **A changed brief always points the CSM at the brief.** When this week's brief differs from last run's, the change-watcher's plan and the digest say so and say where to read it, whether or not any account matched. The watcher never scores or summarises brief items for the CSM.
- **A changed brief flags every account that lists any vendor in it, not only the accounts touched by the cards that changed.** The change-watcher compares the brief as a whole (one content hash). When it changes, each account that lists any vendor named anywhere in the brief is reviewed for the `market` reason, including accounts touched only by cards that did not change. Card-by-card comparison would reduce this; it is not built. Review it at the next watcher evaluation, by counting how many `market` reviews in a week were for unchanged cards.

## History, trends and account memory (docs/HISTORY.md)

- **History is off until the CSM chooses where it lives.** `python3 scripts/history.py status` shows the choice. Their own folder is recommended for company data: it never enters git and deleting it really deletes it. On the runtime branch a deleted record stays in old commits. Where customer data may be stored at all is still a question for legal (`config/compliance.json`, not answered).
- **Retention periods are placeholders.** `config/history.json` keeps series 400 days and events 365 days. Those numbers were chosen by a model; the real periods are legal's to set. `prune`, `forget` and `replace` are a person's commands; no agent may run them.
- **`forget` is not a block list.** An account or contact that is still in the next export is stored again on the next ingest.
- **The store is the only copy of the history when exports are static.** A session container is reclaimed; a store kept inside it is lost unless it is in the CSM's folder or committed on the runtime branch.
- **Trend candidates (T-01 to T-09) are shadow.** They are context for the analysts and never change a status or a score. Their thresholds (`config/history.json` `trend`) are defaults chosen by a model, tuned once on three random fictional portfolios. The CSM must set them before relying on them.
- **A trend only adds a direction beside the status.** Red / yellow / green is computed exactly as before.
- **Something missing from an export is not proof it ended.** It is recorded as "left the export after <date>", labelled derived. A closed date is derived when the export gives none.
- **A recovery whose fall happened before the first upload looks like plain growth.** With day-by-day uploads the system only knows what it has seen.
- **Dates the export does not carry are assumed.** Health scores, NPS and deal values are stamped with the run date and labelled `assumed: run date`. Re-running an old day later stamps the wrong date; use `history.py replace` on the day.
- **Ticket trends need full ticket history.** With an open-tickets-only export the ticket series is built from first-seen dates and takes three full 30-day buckets to become assessable.
- **Outcome linkage is two readings, not a cause.** The memory shows activation at a task's close and about eight weeks later. No agent may tell a customer what a task achieved.
- **Redaction is by pattern.** Email addresses and the account's listed contact names are replaced in stored notes; a name that is not on the contact list is not caught.
- **Opportunity ids without an id column are hashes** of type and amount, so a changed amount looks like a new deal and resets its slip count.
- **The Tableau stacks are unverified.** `config/stacks/tableau.json` and `tableau-salesforce.json` follow header names written in `docs/HISTORY.md`, not a real extract. Tableau's own API needs a sign-in `api_pull.py` cannot do; the example source assumes a JSON endpoint. In the Tableau-plus-Salesforce stack no health score is mapped, so health-based use cases are not assessed. Run `join_report.py` on the first real inbox: ids are compared exactly as written.
- **The weekly page does not show direction yet.** The weekly single-CSV path feeds the store and builds trends when history is on; the board shows direction and a sparkline, the weekly page does not.
- **The send-gatekeeper's repeat check is judgement, not a script check.** It reads "said before" in the history pack.
- **No eval yet fails an agent for writing a signal from a trend candidate alone.** That eval is the next thing to build.

## Odd data and steps out of order (evals/edge_cases/)

- **Bad exports are repaired only where the fix is certain, and always reported.** cp1252 files, semicolon or tab delimiters, ids differing only in case or spaces are read and noted. Duplicate account ids keep the first row; same-date conflicts keep the last row; future-dated snapshots and out-of-range scores are left out. Each is written to state/data_checks.json and shown in the digest, the board and state/capabilities.md with where to fix it. "Keep the first" and "keep the last" are model-chosen rules: the CSM should fix the source.
- **A history folder that disappears stops the run** instead of silently starting a new empty store (for example an unplugged drive). Moving the store needs `history.py choose ... --copy` or `--start-empty`.
- **A renewal date in the past raises an unscored R-09** asking the CSM to confirm the renewal closed and update the CRM; until fixed, renewal timing for that account is not reliable.
- **Skipped analyst steps are named, not hidden:** ranking, the digest and the status note say how many candidates wait unreviewed.
- **The customer deck is <name>.pptx with no speaker notes;** <name>.csm.pptx keeps the notes and must never be attached. Check D24 fails a draft whose customer deck carries notes.
- **Deck checks K1 to K10 (`scripts/deck_checks.py`) are mostly mechanical and run inside the draft checks.** K1, K3 and K6 give the renderer's slide-count, number and leak rules a code (one rule, so they cannot disagree with D19 and D19b); K4 extends D24; K10 extends the renderer's footer rule. K2 (agenda against headings) and the date match in K7 are word-overlap tests: a loose paraphrase makes K2 a warning the evidence-verifier must answer, and a heading and chart that differ in a way no month or year shows are the verifier's to catch. K8 needs LibreOffice and warns when the PDF is missing. K9 is repository-wide (`python3 scripts/deck_checks.py --published`): it proves a published sample has the agent's plan and a verifier verdict with judgement checks, not that the agent, rather than a person, typed the slides.
- **T-02 has two forms:** a recovery after a fall, and a climb that starts below the day-90 activation threshold (found because daily uploads often begin at the low point).
- **The edge suite is not in run_tests.sh** (it takes about ten minutes). Run it before a release: `python3 evals/edge_cases/run_edges.py` and a few fuzz runs.

## Good news and the playbook library (docs/WINS.md)

- **Good news is a signal, not a status.** Six win triggers (W-01 to W-06) run after the trend scripts; the adoption-monitor confirms or dismisses each on its own measure. Red / yellow / green is computed exactly as before.
- **Good news is held, never dismissed, while there is a live problem:** an open P1 on the account, a confirmed risk of medium or higher, an orange or red risk band, an open adoption action of medium or higher (seat wins), an open P1 or P2 raised by the person it would go to, or (advocacy asks) a renewal inside 90 days. Each held win says what releases it.
- **Messages state dated readings and never a cause.** No win play thanks anyone for the change; the drafter's guidance says so and checks D23 and the verifier enforce it on every draft.
- **No template writes customer wording.** Playbooks carry "Drafting guidance" (prose), never a ready-made letter; check_playbooks rejects a fenced block, Subject line, greeting, sign-off or per-account slot. The drafter's plan must show it weighed the play against the account's internal signals, the weekly brief and the public profile (D26), and a run of eight words copied from the guidance or the skill's example fails (D27). Borderline and left as they are: the greeting and sign-off convention in the draft-email skill and config/voice.md, and the sentinel brief's own template lines (the brief is context, never customer text).
- **Advocacy asks are scarce and two-tier.** Sustained promoters only, at most three per run, 180-day cooldown, AE told first, and a case study only with a confirmed win in the last 90 days. The AE's agreement is recorded as a timeline note; the customer draft comes on a later run.
- **Internal good-news plays go to the AE** (headroom-plan, success-story); marketing is an internal-note audience.
- **Thresholds are model-chosen defaults** (config/history.json "wins"): promoter line 9, at most 3 asks per run, support floor 4 tickets, task window 180 days, cooldowns 30 and 180 days. The CSM should set them.
- **Not tested with real data or a real send.** The playbooks were exercised by Sonnet and Haiku agents on random fictional portfolios only. The resource links for policies and job templates are .example placeholders.
- **NPS comments and response dates** are read only if the export carries them (aliases in the data contract); otherwise the fact sheet says "not available" and promoter readings are marked undated.
- **Deck delivery is a hand-over, not a send.** `scripts/deliver.py`, the board, the weekly page and the digest count decks by kind (engagement, review, meeting, leave-behind) and say "<kind> deck ready" only when the draft or note that names the deck has an unchanged evidence-verifier pass; otherwise they say "not checked yet" or "failed check". Only the customer copy and its PDF are linked, never `<name>.csm.pptx`. Nothing is attached to a message or sent. In the attended Canva flow (`/prep <account> deck`) up to 12 numbered slides are placed, the appendix and speaker notes never are, and every slide the template had no page for is named by number and heading, not squeezed in or invented. Canva still needs the tool lines the owner adds to `config/permissions.json` (`docs/CANVA_SETUP.md`); this change touches no guard file.

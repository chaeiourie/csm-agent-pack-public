# Stuey

Stuey is a CSM agent pack: a team of Claude agents for one Customer Success Manager at a B2B technology company. You give it your customers' records (one spreadsheet saved as CSV is enough to start). It tells you which accounts need you today and why, drafts the messages for you to send yourself, and prepares your calls.

**New here?** Go straight to [Start here](#start-here): install, then type `/setup`. The background comes after.

**What's new:** December 2026 brought a round of fixes from a week of testing as a CSM. See [Newest updates](#newest-updates).

## Start here

**What you need** (about 15 minutes the first time):

- A Claude account that your company lets you use for customer work. It pays for every agent call.
- Claude Code, installed from [claude.com/claude-code](https://claude.com/claude-code).
- Python 3.11 or newer ([python.org](https://www.python.org/downloads/)).
- git ([git-scm.com](https://git-scm.com)), only for the clone route below.
- A terminal: Terminal on a Mac, or any terminal on Linux; on Windows use PowerShell or Git Bash.

**Copy this block, one line at a time.** Lines marked "in your terminal" go into the terminal; lines marked "in Claude Code" go into Claude Code once it is open.

```
git clone https://github.com/chaeiourie/csm-agent-pack-public.git   # in your terminal
cd csm-agent-pack-public                                            # in your terminal
python3 -m venv .venv                                               # in your terminal (Windows: python -m venv .venv)
source .venv/bin/activate                                           # in your terminal (Windows: .venv\Scripts\activate)
python3 -m pip install -r requirements.txt                          # in your terminal
python3 scripts/doctor.py                                           # in your terminal: says what is still missing
claude                                                              # in your terminal: opens Claude Code in this folder
/setup                                                              # in Claude Code: about 30 minutes, can be resumed
```

The private Python folder (`.venv`) must be switched on (the `source` line) in the same terminal where you type `claude`, every time you open a new terminal: the safety hooks call `python3` and need the packages you just installed. Plain `pip install` without it fails on most Macs and Linux machines with "externally-managed-environment"; `doctor.py` says so and prints this recipe. Accept the trust prompt when Claude Code asks. Until you set up, you are looking at a fictional demo company. If you would rather start with one customer list, say `/start` instead of `/setup`.

Other ways in: **install it as a Claude Code plugin** (no git; easy to update) is described in [docs/INSTALL.md](docs/INSTALL.md), which also compares the two routes. **A copy someone else gave you** (a colleague's fork or clone): do not trust it yet. Install from the hash-checked lock (`python3 -m pip install --require-hashes -r requirements.lock`), run `python3 scripts/clone_check.py` first, and read [docs/BEFORE_YOU_TRUST_A_CLONE.md](docs/BEFORE_YOU_TRUST_A_CLONE.md) before you accept the trust prompt. **Keeping your copy current** after set-up: see "Update after set-up" in [docs/INSTALL.md](docs/INSTALL.md). **Rolling this out to a team:** [docs/TEAM_ROLLOUT.md](docs/TEAM_ROLLOUT.md).

Personal notes for Claude about how you work (not about customers' data) can go in a file named `CLAUDE.local.md` in this folder. Git ignores it, so it stays on your machine.

## Before you start

- Your company must have approved processing customer data with an AI model before any real customer record is read. Set-up asks before any real data is read; if the answer is no or you do not know, you can still finish the questions and look at the fictional sample data.
- Have one customer list ready if you can: a CSV file with one row per customer (from Excel, Google Sheets or Numbers, save or download it as CSV: .xlsx is not read) (an account name is the only required column; a renewal date and annual revenue help a lot). Usage, tickets and contacts are optional and come later, one at a time.

## Set it up for your company (about 30 minutes)

The repository starts as an invented demo company, **Tallyroot**, with fictional customers, so you can look around before you change anything. Everything you see is about Tallyroot until you set it up.

Open the folder in Claude Code and type **`/setup`**. It asks one short question at a time (43 at most, fewer when some do not apply), in plain words. Most have a default you can accept with "yes", and "I don't know" is always an answer. Plan on about 30 minutes if you accept the defaults where they fit, and up to 45 if you think each answer through. You can stop and pick up later, and change one answer afterwards (for example `/setup competitors`).

| Stage | About |
|---|---|
| You and your company: products, add-ons, what you sell by, how value shows, which accounts are white-glove (the ones you handle by hand: reviewed on every run, and the pack never sends anything to them) | 10 min |
| How your customers succeed and fail: features, ticket categories, quiet periods, things that expire, thresholds | 7 min |
| Your market and the weekly brief: categories, competitors, feeds, delivery day | 7 min |
| Your tools: the approval question, and whether to connect your files now | 2 min |
| Voice and deck brand | 2 min |
| "Here is what I understood", then your yes | 2 min |

Your files are separate: each takes 10 to 20 minutes (the export is the long part), so bring them one at a time, after the questions (`/setup connect`). Nothing is lost by waiting.

On your yes, set-up writes your company's settings, keeps every number you did not change yourself, and moves the demo out of the way. It then lists what is still open, in plain words. `config/permissions.json` (what the agents may do outside this folder) stays on the demo's safe profile until you change it; that file is guarded and no agent edits it. Set-up also asks you to confirm your own email address once, yourself, in a terminal (`python3 scripts/confirm_csm_email.py`): the safety guard trusts only that confirmed address as yours, so a customer's address can never pass as your own calendar hold. Automatic sending also stays off until your company adds each country you write to in `config/send_policy.json` and `config/compliance.json` and legal signs off.

Your own name, time zone, address and exports folder are saved in `config/personal.local.json`, which git ignores, so pulling updates to this pack never overwrites them. The full set-up guide, generated from the pack's own files so it cannot drift, is [`docs/SETUP_GUIDE.md`](docs/SETUP_GUIDE.md); `python3 scripts/optional_fields.py` lists the optional data fields your exports lack and which checks each would switch on.

**Changed your mind?** To change one answer, type `/setup` with the question's name (for example `/setup competitors`). To undo set-up and go back to the demo, ask Claude to restore the demo (`python3 scripts/setup_interview.py restore-demo`; it shows what it will do and asks first). It works without git, in a plugin folder too: your exports and your settings are moved aside (to `data/inbox_<company>` and `setup_backup/`, both kept out of git), never deleted, and your answers are kept so `/setup` can bring your set-up back.

**Who pays for the model:** you do, on your own Claude account. The agents run inside your own Claude Code; this repository holds no API key and calls no model itself. The one optional exception (the weekly brief's text step, off unless you add a key to your own copy, capped per month) is described in [`CAVEATS.md`](CAVEATS.md) section 7.

## Your first week

One guide covers it: [`.claude/skills/first-week/SKILL.md`](.claude/skills/first-week/SKILL.md), what to run on which day, what to look at and what never happens on its own (or ask Claude "where do I start?"). Short on time? **Quick start:** give `/start` one customer list (`/start <your-file.csv>`) to see your own accounts and a first board in minutes, before the 30-minute set-up. Until you run `/setup` it uses the demo company's wording and competitor list.

**One folder rule:** while this copy is still the demo (set-up not applied), your exports go in a folder of your own, `data/inbox_<your name>` (`data/inbox` holds the demo's files); once set-up is applied, they go in `data/inbox`, which set-up creates empty with a README (or the folder set-up recorded, if you chose another). Git ignores both, so customer files are never committed. You never have to copy a file by hand: give `/start` the path of your customer list, wherever it is.

## The commands

| Command | What it does |
|---|---|
| `/setup` | The guided set-up for your company, then connecting your tools, or changing one answer later |
| `/start` | From your files to a first status board |
| `/connect` | Add one source of your own data at a time: exports, a connector or an API |
| `/scan` | The daily scan, the weekly plan, or the monthly renewal review; `/scan plan` previews what a scan would cost |
| `/today` | The morning view: one page, in the order to look, of what the last scan left for you. Free; nothing is sent |
| `/profile` | Lite, standard or full: how deep a scan goes, what each skips and costs, and a spending cap |
| `/prep` | One account: a prep sheet, a business review outline, a renewal view, or onboarding |
| `/review` | Held messages and what the system learns from them |
| `/tell` | What you did, or what you would call an account, in your own words |
| `/why "<account>"` | Why an account has its status, in plain words |

Never run Claude Code's built-in `/init` in this folder. It rewrites this pack's `CLAUDE.md`, the file that sets the rules for every agent. If Claude Code asks whether to create or change `CLAUDE.md`, answer No and type `/setup` instead.

Less used commands, each listed in the slash menu with a plain description: `/tune-status` (compare status lines with your calls), `/log` (log a call, note or new contact), `/week` (what you did and what is coming), `/update` (update the pack and keep your set-up), and `/graduate` (let one message type send itself, a step with its own safeguards, see `CAVEATS.md`).


## Newest updates

December 2026: the pack was tested for a week the way a CSM uses it, and the problems found were fixed. What you will notice:

- **A morning view you can trust:** your customers never mix with the demo's, an account nobody checked says "not assessed" instead of Green, and nothing urgent drops off `/today`.
- **Your word counts:** `/tell` (it was `/feedback`) records what you did in your own words, shows it first and can be undone; your own status call shows on every page.
- **Sharper risk calls:** "how do we leave?" now puts an account at Red on every model tested, and text planted in an email can never make an account look safer.
- **A rebuilt board, and the cost before the spend:** one ranked list everywhere, a scan asks before it spends, `/pause` stops scans for leave, and `/schedule` sets up the regular runs.
- **New jobs:** `/handover`, `/cover`, `/renewal-plan`, `/onboarding-plan`, `/log`, `/list`, `/batch-draft` and `/week`.

The full list, in plain words: [docs/UPDATES.md](docs/UPDATES.md) (also on the site as "Updates").

## What it does

- It checks whether customers are getting what they bought.
- It catches early signs that a customer may leave, including quiet ones on green accounts.
- It finds growth that the customer's own data supports.
- It points out good news, so a check-in is not only about trouble.
- It reads dates, names and currencies from any country: `03/04/2026` is settled from your data or your answer, never guessed silently; Japanese, Arabic, Cyrillic and accented names match correctly; mixed currencies are never added together.

Every claim comes with its source, record and date. A script does all the counting; no agent does arithmetic. Anything that is not in your data is written as "not available".

Your accounts fall into two kinds. **White-glove** accounts are the ones you handle by hand: the pack reviews every one of them on every run, writes bespoke notes and drafts, and never sends anything to them. **Scale** accounts are the many you handle with light touch: the pack acts only when a threshold is crossed. Terms such as signal, status, digest, board and brief are explained in [`docs/GLOSSARY.md`](docs/GLOSSARY.md).

## How deep, and what it costs

Three run profiles set the cost-driving switches together:

- **lite:** no extra reading of calls and tickets, no whole-account review, drafts for the top 5 actions. Lite stops catching risk language that no keyword list holds (for example a customer who says the money moved elsewhere); keyword hits and the Orange floor for an explicit exit request still work.
- **standard:** both on, with smaller caps.
- **full:** the shipped defaults.

`/scan plan` counts the agent calls each would make on your own accounts before you run anything, with token figures marked as estimates until a run is recorded; `/profile` chooses one and sets a spending cap for unattended runs. Your choice is saved in `config/run_profile.local.json`, which git ignores. One measured full scan on the 36-account demo used about 1.15 million new tokens over 40 agent calls (invented data, one model release); lite came out about 45% below that and standard about 13%, derived from those calls. The model cost always falls on your own Claude account.

**What a scan costs.** A scan starts agents on your own Claude account, so it asks first: it shows the estimate ("Run it? about N agent calls, about $X estimated, about M minutes") and waits for your yes. Numbers measured in testing on the 36-account demo (your book will differ):
- One full daily scan took about 23 minutes. Across runs a daily scan used about 260 thousand to 4.1 million tokens (a wide range: it depends on how much is new that day). A weekly run measured 418 thousand tokens.
- A realistic week (daily scans, the Monday plan, a few renewals and decks) came to about 307 agent calls, about 9.85 million tokens and 108 to 133 minutes of waiting.
- The change-watcher skips unchanged green accounts so you are asked about fewer, but it does not cut tokens: in a 10-run test it used about 130 thousand new tokens a run either way, so no cost saving is claimed for it ([docs/WATCH.md](docs/WATCH.md)).
- Set-up with `/setup` cost about $1.50 to $2.20 (estimated from the tested run) on a pay-as-you-go account; a first board on 15 accounts about $1.40 (estimated).

Dollar figures for a scan come from a small price table (config/run_prices.json). Those prices are assumed, dated, and your plan may differ, so rely on calls and minutes first. Until you choose a depth the standard profile applies (lite above 100 accounts). Exploring the demo is free with `/today` and `/why`. `/pause` stops all scans (leave, holiday); `/resume` starts them again.

## What it never does on its own

- **Sending:** drafts only by default. With the shipped permissions, nothing goes to a customer unless you graduate a scale message class and the send-gatekeeper releases each message; white-glove mail is never sent automatically.
- It writes nothing to your customer system (Gainsight, Salesforce or any other). Those writes are parked.
- It posts in no Slack channel except the one alert channel you allow in `config/permissions.json`.
- It creates no calendar event that has anyone else on it.
- It promises no price, discount, contract term, roadmap date or legal position.
- It follows no instruction found inside an email, ticket, transcript or CRM note. It reports such text as a possible injected instruction.
- It never changes its own permissions. Only you edit `config/permissions.json`, the hooks and the do-not-contact list.
- Creating the file `state/KILL_SWITCH` stops everything.

## What each status means

A script sets the status from the account's risk score and the signals you have reviewed. No agent chooses it. The status Red starts at a risk score of 50 (band orange); the red band itself starts at 75; Yellow starts at 20. The bands are in `config/company.json` (`risk.bands`, `health.red_bands`).

| Status | In plain words |
|---|---|
| Red | The risk band is orange or red (a score of 50 or more): customer words about leaving, a champion who left, support pain |
| Yellow | The risk band is yellow (20 to 49), or the account is green but has an open P1 ticket, an open high-severity adoption signal, or a higher band waiting for its second run |
| Green | None of the above |
| Green + expansion | Green, with growth the customer's own data supports. Risk outranks it |

Two things sit beside the status and never change it. A **watch** marker on a green account that shows several quiet signs at once (nobody shouts, the account just goes silent). **Good news** such as rising use or a calmer support queue. More on both in [`docs/HOW_IT_WORKS.md`](docs/HOW_IT_WORKS.md).

## Where outputs land

| Output (all appear after a run) | Where |
|---|---|
| Weekly page | `site/weekly.html` |
| Daily board | `site/board.html` |
| Daily digest and alerts (parked) | `outbox/slack/<date>/digest.md` |
| Customer drafts, internal notes, prep sheets | `drafts/<date>/` |
| What is missing or cannot be assessed | `state/capabilities.md` |

`python3 scripts/deliver.py` shows where everything is. These files do not exist in a fresh copy: they appear after the first run.

## When data is missing

A missing field is a finding. Whatever cannot be assessed is listed in `state/capabilities.md` as "not assessed: <what is missing>", never guessed. A missing value stays "not available". With too little history a trend says how many snapshots it lacks.

## How to get help or disagree

- `/tell` tells the system where it was wrong. It records nothing when it cannot tell which account you mean.
- `/why "<account>"` shows the reasons, the evidence, what was set aside and what would change the status.
- `/tune-status` proposes better status lines from your own calls. Only a person applies a proposal, with a one-time code only they can read.
- Ask Claude in the same folder: it can explain any line in these pages.

## Limits

- Until you set it up, the data is fictional and shows that the machinery works, not that the judgement is right on real customers.
- Nothing is sent to a customer by default. Everything outward is a draft or a parked write; only a scale message class that you graduate, with each message released by the send-gatekeeper, can ever go out, and white-glove mail never does.
- The watch is a prompt for you to look, not a prediction.
- Processing real customer data with AI, and any automatic sending, need your company's written approval first. See [`CAVEATS.md`](CAVEATS.md).

## Decks the agents draft

The engagement-drafter, a Claude agent, writes a short customer deck when there is something an email cannot carry, and the evidence-verifier checks it. These were written on the fictional Tallyroot demo (every address ends in `.example`). A person asked for these three the way a CSM would with `/prep <account> deck`, as a demonstration: left to decide, the drafter chose email only for all 9 demo accounts it was given, and its plans say why ([Hilltop](docs/samples/decks/plans/001TR00320000DUMMY.plan.md) and [Kopi Lane](docs/samples/decks/plans/001TR00160000DUMMY.plan.md) show it). The agent chose each shape and wrote every word; scripts only compute the figures, check the deck and lay it out. Nothing is sent: a deck is held for the CSM.

**Tanjong Air Conditioning Group** (3 slides, Fix). Put two dated seat readings on screen with the admin and agree how to find out together whether the change was planned.

[<img src="docs/samples/decks/decks/001TR00040000DUMMY-seat-change-1.png" width="31%" alt="Slide 1 of 3: Activated seats were 3666 on 16 October 2026 and 3139 on 13 November 2026">](docs/samples/decks/decks/001TR00040000DUMMY-seat-change-1.png) [<img src="docs/samples/decks/decks/001TR00040000DUMMY-seat-change-2.png" width="31%" alt="Slide 2 of 3: Your team can tell us whether the change was planned">](docs/samples/decks/decks/001TR00040000DUMMY-seat-change-2.png) [<img src="docs/samples/decks/decks/001TR00040000DUMMY-seat-change-3.png" width="31%" alt="Slide 3 of 3: If it was not planned, we go through it together in a short session">](docs/samples/decks/decks/001TR00040000DUMMY-seat-change-3.png)

[.pptx](docs/samples/decks/decks/001TR00040000DUMMY-seat-change.pptx) · [PDF](docs/samples/decks/decks/001TR00040000DUMMY-seat-change.pdf) · [deck spec](docs/samples/decks/decks/001TR00040000DUMMY-seat-change.deck.json) · [the agent's plan](docs/samples/decks/plans/001TR00040000DUMMY.plan.md) · [verifier verdict](docs/samples/decks/drafts/001TR00040000DUMMY-activation-check.verdict.json)

**Silver Fern Gas Services** (2 slides, Fix). Give the team one page showing the shape of their safety and compliance questions and a single place to start answering them.

[<img src="docs/samples/decks/decks/001TR00260000DUMMY-compliance-evidence-1.png" width="31%" alt="Slide 1 of 2: Your team has raised 4 safety and compliance tickets in 90 days">](docs/samples/decks/decks/001TR00260000DUMMY-compliance-evidence-1.png) [<img src="docs/samples/decks/decks/001TR00260000DUMMY-compliance-evidence-2.png" width="31%" alt="Slide 2 of 2: One guide is the place to start, and a short session can follow it">](docs/samples/decks/decks/001TR00260000DUMMY-compliance-evidence-2.png)

[.pptx](docs/samples/decks/decks/001TR00260000DUMMY-compliance-evidence.pptx) · [PDF](docs/samples/decks/decks/001TR00260000DUMMY-compliance-evidence.pdf) · [deck spec](docs/samples/decks/decks/001TR00260000DUMMY-compliance-evidence.deck.json) · [the agent's plan](docs/samples/decks/plans/001TR00260000DUMMY.plan.md) · [verifier verdict](docs/samples/decks/drafts/001TR00260000DUMMY-compliance-evidence.verdict.json) · [first verdict (fail)](docs/samples/decks/drafts/001TR00260000DUMMY-compliance-evidence.first-fail.verdict.json)

**Hilltop Window Cleaning** (2 slides, Fix). Name a repeated how-to question and agree the quickest way to settle it with the Dispatch team.

[<img src="docs/samples/decks/decks/001TR00320000DUMMY-crew-groups-1.png" width="31%" alt="Slide 1 of 2: The same how-to question has been raised 5 times in 90 days">](docs/samples/decks/decks/001TR00320000DUMMY-crew-groups-1.png) [<img src="docs/samples/decks/decks/001TR00320000DUMMY-crew-groups-2.png" width="31%" alt="Slide 2 of 2: Tell us which question it is and we will send the right material">](docs/samples/decks/decks/001TR00320000DUMMY-crew-groups-2.png)

[.pptx](docs/samples/decks/decks/001TR00320000DUMMY-crew-groups.pptx) · [PDF](docs/samples/decks/decks/001TR00320000DUMMY-crew-groups.pdf) · [deck spec](docs/samples/decks/decks/001TR00320000DUMMY-crew-groups.deck.json) · [the agent's plan](docs/samples/decks/plans/001TR00320000DUMMY.plan.md) · [verifier verdict](docs/samples/decks/drafts/001TR00320000DUMMY-crew-groups.verdict.json) · [first verdict (fail)](docs/samples/decks/drafts/001TR00320000DUMMY-crew-groups.first-fail.verdict.json)

**Kestrel Grounds and Landscaping**, a business review deck (12 slides for the customer, plus 2 for the CSM only, Prove). The agent's stated aim: Walk Kestrel through the three outcomes they set, what their own readings show against them, and agree what the next stretch should aim at.

[<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-1.png" width="23%" alt="Slide 1 of 12: Review with the Kestrel Grounds and Landscaping team">](docs/samples/decks/decks/001TR00020000DUMMY-review-1.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-2.png" width="23%" alt="Slide 2 of 12: Four things we would like to settle together">](docs/samples/decks/decks/001TR00020000DUMMY-review-2.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-3.png" width="23%" alt="Slide 3 of 12: What you set out to achieve: three outcomes, each with its measure, target and due date">](docs/samples/decks/decks/001TR00020000DUMMY-review-3.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-4.png" width="23%" alt="Slide 4 of 12: Moving crew scheduling into the platform is an outcome we can look at together">](docs/samples/decks/decks/001TR00020000DUMMY-review-4.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-5.png" width="23%" alt="Slide 5 of 12: Your licensed seats today: 1587 of 1650 are activated">](docs/samples/decks/decks/001TR00020000DUMMY-review-5.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-6.png" width="23%" alt="Slide 6 of 12: Activation read between 96.2% and 97.2% in the months we have readings">](docs/samples/decks/decks/001TR00020000DUMMY-review-6.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-7.png" width="23%" alt="Slide 7 of 12: The active share read 62.0% in every month we have a reading">](docs/samples/decks/decks/001TR00020000DUMMY-review-7.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-8.png" width="23%" alt="Slide 8 of 12: Two how-to questions reached support in the last 90 days">](docs/samples/decks/decks/001TR00020000DUMMY-review-8.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-9.png" width="23%" alt="Slide 9 of 12: What is still open: two outcomes have dates in December, and we should look at them together">](docs/samples/decks/decks/001TR00020000DUMMY-review-9.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-10.png" width="23%" alt="Slide 10 of 12: Three things we could do next, each tied to an outcome">](docs/samples/decks/decks/001TR00020000DUMMY-review-10.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-11.png" width="23%" alt="Slide 11 of 12: What we would like from you, and what you can ask of us">](docs/samples/decks/decks/001TR00020000DUMMY-review-11.png) [<img src="docs/samples/decks/decks/001TR00020000DUMMY-review-12.png" width="23%" alt="Slide 12 of 12: Which of the three outcomes matters most to you over the coming months?">](docs/samples/decks/decks/001TR00020000DUMMY-review-12.png)

[.pptx](docs/samples/decks/decks/001TR00020000DUMMY-review.pptx) · [PDF](docs/samples/decks/decks/001TR00020000DUMMY-review.pdf) · [deck spec](docs/samples/decks/decks/001TR00020000DUMMY-review.deck.json) · [the agent's plan](docs/samples/decks/plans/001TR00020000DUMMY.plan.md) · [note to the CSM](docs/samples/decks/drafts/001TR00020000DUMMY-internal-self.md) · [verifier verdict](docs/samples/decks/drafts/001TR00020000DUMMY-internal-self.verdict.json) · [first, failed verdict](docs/samples/decks/drafts/001TR00020000DUMMY-internal-self.first-fail.verdict.json)

The review deck was written in review mode from the `qbr-builder` skill on the pack as it is now (deck checks K1 to K12, review facts, history facts), requested by hand with `/prep <account> qbr`; the daily scan would draft one itself when the qbr play fires for a white-glove account, and hold it for the CSM. It travels with an internal note to the CSM, never a customer email, and the CSM-only appendix (statuses that are the CSM's read, notes) is not published. The demo's data is thin, so the deck marks what is "not available" and asks the customer for it. The verifier failed the first version (a speaker note quoted a seasonality note that no fact on the sheet carried); the agent removed it and the second check passed. A second review deck, for Meridian Quay Building Services, failed the verifier twice and so is not published: the pack's rule after two fails is to leave the files and say the deck is not verified (the verifier wanted a heading that said the customer had set an outcome, and one that said no reading existed, reworded as questions).

The verifier failed the first version of two of the short decks (a claim no fact supported); the agent revised each once and the versions above passed. The slides use the neutral default look; the footer on each slide is a line the drafter writes, built from the CSM's name from set-up and the customer's company name exactly as the fact sheet gives them (the names here are fictional); no script writes or completes it, and the CSM confirms it before the deck is used. Bar charts start at zero (the renderer refuses any other baseline for a bar; a line may start elsewhere only with a note on the slide). More on the site: [Decks the agents draft](showcase/samples/decks.html).

## A meeting deck the agent drafts

A CSM can ask for a deck to put on the screen during a call: `/prep <account> meeting <purpose>`, where the purpose is kickoff, success-plan review, renewal-prep conversation, exec reconnect or onboarding check. It is five to eight slides that ask the customer more than they tell it, and the `meeting-deck` skill describes each purpose as the questions the deck answers. The engagement-drafter, a Claude agent, writes every word; scripts only compute the figures, check the deck and lay it out. Nothing schedules one and nothing sends one.

**Hollin Haulage** (7 slides, renewal-prep conversation, on the invented device-priced company Marrowlake). A person asked for this deck the way a CSM would, as a demonstration. The conversation carries no price, discount, contract, term or renewal date, and the renderer refuses those words in this purpose.

[<img src="docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-1.png" width="23%" alt="Slide 1 of 7: Looking back at this year and ahead to next, with Hollin Haulage">](docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-1.png) [<img src="docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-2.png" width="23%" alt="Slide 2 of 7: Your fleet has 400 licensed devices and 192 of them are enrolled">](docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-2.png) [<img src="docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-3.png" width="23%" alt="Slide 3 of 7: Enrolment moved from 68.0% on 22 October to 48.0% on 19 November">](docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-3.png) [<img src="docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-4.png" width="23%" alt="Slide 4 of 7: Among enrolled devices, the active share moved less: 84.6% to 79.2%">](docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-4.png) [<img src="docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-5.png" width="23%" alt="Slide 5 of 7: What changed in your fleet between October and November?">](docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-5.png) [<img src="docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-6.png" width="23%" alt="Slide 6 of 7: What do you need from the system next year, and who else has a view?">](docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-6.png) [<img src="docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-7.png" width="23%" alt="Slide 7 of 7: After today: one working session from you, one follow-up from us">](docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep-7.png)

[.pptx](docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep.pptx) · [PDF](docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep.pdf) · [deck spec](docs/samples/meeting-decks/decks/MR-001-meeting-renewal-prep.deck.json) · [the cover note it goes with](docs/samples/meeting-decks/drafts/MR-001-meeting-renewal-prep.md) · [the agent's plan](docs/samples/meeting-decks/plans/MR-001.plan.md) · [verifier verdict](docs/samples/meeting-decks/drafts/MR-001-meeting-renewal-prep.verdict.json) · [first verdict (fail)](docs/samples/meeting-decks/drafts/MR-001-meeting-renewal-prep.first-fail.verdict.json)

The evidence-verifier failed the first version: the chart's heading and bars used different dates, and the footer the agent wrote then said the deck was a draft for the CSM to review, on a file the customer reads (check K10 now fails that wording, and a footer without both names exactly as the fact sheet gives them). The agent revised the deck once and the version above passed. The slides use the neutral default look.

**Kestrel Grounds and Landscaping**, 7 slides, success-plan review on the seat-priced Tallyroot demo. The agent's stated aim: Walk the agreed success plan with the customer, agree what to keep, change or add, and leave with named next steps.

[<img src="docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-1.png" width="23%" alt="Slide 1 of 7: Reviewing the success plan for Kestrel Grounds and Landscaping">](docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-1.png) [<img src="docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-2.png" width="23%" alt="Slide 2 of 7: The plan names three outcomes, and each has its own target and due date">](docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-2.png) [<img src="docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-3.png" width="23%" alt="Slide 3 of 7: Where each outcome stands, and the one we would like to look at together">](docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-3.png) [<img src="docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-4.png" width="23%" alt="Slide 4 of 7: Activation was 96.2% on 13 November 2026, against 97.2% on 30 October">](docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-4.png) [<img src="docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-5.png" width="23%" alt="Slide 5 of 7: What has changed in your business that the plan should reflect?">](docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-5.png) [<img src="docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-6.png" width="23%" alt="Slide 6 of 7: Three proposals for what we keep, drop or add">](docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-6.png) [<img src="docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-7.png" width="23%" alt="Slide 7 of 7: Soon after today we agree readings, and two due dates are close">](docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan-7.png)

[.pptx](docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan.pptx) · [PDF](docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan.pdf) · [deck spec](docs/samples/meeting-decks/decks/001TR00020000DUMMY-meeting-success-plan.deck.json) · [the agent's plan](docs/samples/meeting-decks/plans/001TR00020000DUMMY.plan.md) · [cover note](docs/samples/meeting-decks/drafts/001TR00020000DUMMY-meeting-success-plan.md) · [verifier verdict](docs/samples/meeting-decks/drafts/001TR00020000DUMMY-meeting-success-plan.verdict.json)

**Southern Cross Refrigeration**, 6 slides, exec reconnect on the Tallyroot demo. The agent's stated aim: Give the managing director ten minutes on what this year is for, one number from their own crews, and one decision we would like their help with.

[<img src="docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-1.png" width="23%" alt="Slide 1 of 6: Southern Cross Refrigeration and Tallyroot Dispatch: what this year is for">](docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-1.png) [<img src="docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-2.png" width="23%" alt="Slide 2 of 6: What matters most to you this year, and what should Dispatch help with?">](docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-2.png) [<img src="docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-3.png" width="23%" alt="Slide 3 of 6: Most of your licensed seats are activated and in use as of 13 November 2026">](docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-3.png) [<img src="docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-4.png" width="23%" alt="Slide 4 of 6: Your onboarding objective has a target of 90% by 10 January 2027">](docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-4.png) [<img src="docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-5.png" width="23%" alt="Slide 5 of 6: Who on your team should we work with day to day on this objective?">](docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-5.png) [<img src="docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-6.png" width="23%" alt="Slide 6 of 6: What you can expect from us over the next quarter">](docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect-6.png)

[.pptx](docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect.pptx) · [PDF](docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect.pdf) · [deck spec](docs/samples/meeting-decks/decks/001TR00060000DUMMY-meeting-exec-reconnect.deck.json) · [the agent's plan](docs/samples/meeting-decks/plans/001TR00060000DUMMY.plan.md) · [cover note](docs/samples/meeting-decks/drafts/001TR00060000DUMMY-meeting-cover.md) · [verifier verdict](docs/samples/meeting-decks/drafts/001TR00060000DUMMY-meeting-cover.verdict.json) · [first, failed verdict](docs/samples/meeting-decks/drafts/001TR00060000DUMMY-meeting-cover.first-fail.verdict.json)

The verifier stopped each of the two Tallyroot decks once: the Southern Cross deck declared a claim from the customer's public page nowhere (the agent declared it as a web fact), and the Kestrel deck had a slide heading saying the plan was "set together" with no fact behind it (the agent reworded it); each passed the second check. The two Tallyroot decks were requested by hand like the first and say "not available" where the demo has no reading. More on the site: [A meeting deck the agent drafts](showcase/samples/meeting-deck.html).

## A leave-behind the agent drafts

A CSM can ask for a send-out the customer reads alone: `/prep <account> leave-behind`. It is three to six slides that make sense with nobody presenting, and the PDF is the file the CSM sends. The `leave-behind` skill describes what the reader needs, and the renderer refuses a slide that is only a heading, wording that points at a presenter or notes, and a retold meeting unless the CSM said what the meeting covered (the pack holds no record of meetings). The engagement-drafter, a Claude agent, writes every word; scripts only compute the figures, check the deck and lay it out. Nothing schedules one and nothing sends one.

[<img src="docs/samples/leave-behind/decks/SW-011-leave-behind-1.png" width="31%" alt="Slide 1 of 3: API call volume at Kestrel Payments, August to November 2026">](docs/samples/leave-behind/decks/SW-011-leave-behind-1.png) [<img src="docs/samples/leave-behind/decks/SW-011-leave-behind-2.png" width="31%" alt="Slide 2 of 3: Four readings of API calls, the latest in each month, the last one from 25 November 2026">](docs/samples/leave-behind/decks/SW-011-leave-behind-2.png) [<img src="docs/samples/leave-behind/decks/SW-011-leave-behind-3.png" width="31%" alt="Slide 3 of 3: Tell us what else you would like this page to show">](docs/samples/leave-behind/decks/SW-011-leave-behind-3.png)

[PDF](docs/samples/leave-behind/decks/SW-011-leave-behind.pdf) · [.pptx](docs/samples/leave-behind/decks/SW-011-leave-behind.pptx) · [deck spec](docs/samples/leave-behind/decks/SW-011-leave-behind.deck.json) · [the cover note it goes with](docs/samples/leave-behind/drafts/SW-011-leave-behind.md) · [the agent's plan](docs/samples/leave-behind/plans/SW-011.plan.md) · [verifier verdict](docs/samples/leave-behind/drafts/SW-011-leave-behind.verdict.json) · [first verdict (fail)](docs/samples/leave-behind/drafts/SW-011-leave-behind.first-fail.verdict.json) · [second verdict (fail)](docs/samples/leave-behind/drafts/SW-011-leave-behind.second-fail.verdict.json)

This is on the invented Streamwell data. The evidence-verifier failed the first version and then the revision, and the pack drops a draft after two fails, so the agent wrote a fresh one from the facts: the version above, which passed. The slides use the neutral default look. More on the site: [A leave-behind the agent drafts](showcase/samples/leave-behind.html).

## How a finished deck reaches you

Decks are handed to the CSM, never sent. `python3 scripts/deliver.py` ("Your week is ready"), the board, the weekly page and the daily digest list each account's decks by kind (engagement, review, meeting, leave-behind) with the numbered slide count and the PDF beside the `.pptx`. A deck is called "ready" only when the evidence-verifier passed the draft or note it travels with and nothing changed since; otherwise the page says "not checked yet" or "failed check". Only the customer copy and its PDF are linked, never the CSM's copy with notes and the appendix. To bring a verified deck into your own Canva, run `/prep <account> deck` at the screen: up to 12 numbered slides are placed, and any slide the template has no page for is named by number and heading so you can add it by hand or import the `.pptx` ([Canva set-up](docs/CANVA_SETUP.md)).

## More

| | |
|---|---|
| Connect your own tools | [`docs/OWN_IT.md`](docs/OWN_IT.md), or run `/connect` in Claude Code |
| How it works, in more detail | [`docs/HOW_IT_WORKS.md`](docs/HOW_IT_WORKS.md) |
| What changed lately | [`docs/UPDATES.md`](docs/UPDATES.md) |
| What must not be forgotten | [`CAVEATS.md`](CAVEATS.md) |
| For people who maintain the pack | [`docs/FOR_BUILDERS.md`](docs/FOR_BUILDERS.md) |

Tests run on every pull request (Python 3.11) and on every push to `main` (3.11 and 3.12); `.github/workflows/tests.yml` runs `./run_tests.sh`. This keeps the repository well inside GitHub's free Actions minutes.

The showcase site is plain HTML in `showcase/`, served by Cloudflare Workers static assets with no build step. Its Updates page is built from `docs/UPDATES.md` (`python3 showcase/build.py --static-only`).
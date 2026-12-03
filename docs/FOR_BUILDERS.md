# For builders

Material for people who maintain or extend the pack. A CSM does not need it.


Everything below is technical detail: how the agents are wired, the weekly brief and how to set the system up on your own tools.

### Checks that exist today

`./run_tests.sh` runs every check. `python3 evals/run.py` is the scorecard for every test and every agent eval. There are 11 agent definitions in `.claude/agents/` and 43 playbooks in `playbooks/`.

### What the team achieves

A Customer Success Manager owns three things: customers reaching the value they bought, keeping the revenue (gross retention) and growing it (net retention). Most of the work behind those is reading: usage numbers, tickets, call notes, the CRM, market news. The agents do the reading, the checking and the first draft. The CSM decides and speaks.

| The agents do | The CSM keeps |
|---|---|
| Read usage, tickets, call notes, CRM records and the weekly market brief | Every white-glove message, every call, every commitment |
| Spot adoption stalls, risk and expansion, each with quoted evidence | Deciding which ranked actions to take |
| Rank what deserves attention today, inside a fixed budget | Pricing, discounts, contract terms, roadmap promises |
| Draft the email, prep sheet or short deck from checked facts only | Approving which message types may ever go out unread |
| Check their own work twice before a person sees it | Thresholds, playbooks, the voice |
| Park every outward action until a person switches it on | The off switch |

### The fifteen agents

| Agent | Its job | Model | Acts outside the repository |
|---|---|---|---|
| `adoption-monitor` | Is each customer getting what they bought: activation, activity, expiring certificates, training needs | Sonnet | No |
| `risk-sentinel` | Early signs a customer may leave or shrink, read in context, joined to the weekly market brief | Sonnet | No |
| `expansion-scout` | Needs the customer's own data shows; holds back a pitch at the wrong moment | Sonnet | No |
| `engagement-drafter` | Decides what would help one customer most and writes it | Sonnet | No: local files only |
| `evidence-verifier` | Is every claim true to the evidence? Any other customer's data? Any banned promise? | Opus | No |
| `send-gatekeeper` | May this message go out unread? Holds on any flag | Opus | No: it issues or withholds a release |
| `systems-scribe` | The only agent that may write outward, within the permission file | Sonnet | Yes, when a person switches it on |
| `system-maintainer` | Keeps the code healthy: fixes plain bugs, proposes everything else | Opus | A branch only |
| `data-mapper` | In `/connect`: proposes where each unplaced export column belongs; a script checks every proposal and you confirm | Sonnet | No |
| `transcript-reader` | Reads new call and ticket text for churn language no keyword list matches; findings carry the customer's exact words and count at half weight | Sonnet | No |
| `account-reviewer` | Reads one whole account, tells its story and proposes a status beside the computed one; may add one action where no trigger fired | Sonnet | No |
| `briefing-writer` | Writes the plain-words opening of the daily digest and may re-order its actions, each move with a reason | Sonnet | No |

Three small agents on Haiku exist as well: `market-sentinel`, `change-watcher` and `signal-triage`. The market-sentinel only reports on the weekly brief and the competitor list; it edits nothing. The change-watcher may read only the records that changed and mark each one material or routine; it may never classify a signal or change a status. Signal-triage may only confirm the script's hint on a small risk candidate or escalate it to a full analyst; it may never dismiss a risk. Both are optional.

No agent runs on a model above Opus. Scripts compute and flag; agents judge. No agent does arithmetic, and no agent that reads untrusted text (tickets, transcripts, web pages) holds an outward-facing tool.

### How a run flows

```
exports, connectors or APIs
        |
  1 data        ingest, then compute every number in code; say what cannot be assessed
  2 analysts    adoption-monitor -> risk-sentinel -> expansion-scout   (signals with evidence)
  3 rank        one action per account and trigger; cooldown; attention budget
  4 draft       engagement-drafter, one account at a time, from a script-built fact sheet
  5 verify      evidence-verifier: true to the evidence? any leak? any banned promise?
  6 gatekeeper  send-gatekeeper: any flag holds the message for the CSM
  7 scribe      park or write, by the permission file; the daily digest
```

Once a week the market brief arrives from the market sentinel in `apps/sentinel` and is matched to accounts. Once a day the maintainer runs every check.

### Use it with your own tools

You do not need the tools the demo data was shaped after, and you do not need to rename anything. Three things are enough to start: a customer list, some measure of product usage, and support tickets.

**1. Get your own copy.** Python 3.11 or later (tests run on 3.11 and 3.12 on every pull request).

```bash
git clone <your private copy of this repository> csm-agent-pack
```

```bash
cd csm-agent-pack
```

```bash
pip install -r requirements.txt
```

```bash
./run_tests.sh
```

**2. Connect your tools.** Open the folder in Claude Code and run:

```text
/connect
```

It asks which tool holds your customers, contacts, tickets, calls and usage, then gets the records by whichever route your tool offers:

| Route | When | What you do |
|---|---|---|
| Export | Every tool can export CSV or JSON | Drop the files in one folder. File names do not matter, and most column names are recognised on their own; any column the set-up is not sure about is shown to you as a guess to confirm, never used silently |
| Connector | A connector for the tool is available in your Claude environment | Nothing: the session reads through it. Tools the project has not seen are read-only by default |
| API | The tool has a REST API and you can get a key | Fill in one small file (`config/api_sources/_example.json`). The key lives in the environment's secret store, never in a file |

Or by hand:

```bash
python3 scripts/setup_stack.py data/inbox_mine --name mine
```

The setup script recognises each file by its columns, finds the customer id in every file by matching the values, lists any column it is unsure about for you to confirm, and writes one stack file. Worked examples: `config/stacks/hubspot.json`, `config/stacks/gainsight-zendesk.json`, `config/stacks/salesforce-gainsight.json`.

**3. Read what you can and cannot do.**

```bash
python3 scripts/profile_data.py data/inbox_mine
```

| Toolset (the same fictional data, reshaped) | Run in full | With limits | Not assessed |
|---|---|---|---|
| Salesforce + Gainsight + cases + call recorder | 55 | 1 | 1 |
| HubSpot CRM + Service Hub + call recorder | 49 | 5 | 3 |
| Gainsight + Zendesk + Gong, no CRM export | 40 | 10 | 7 |
| Unfamiliar tools, straight after automatic setup | 18 | 15 | 24 |
| The same, after a person confirms the guessed columns | 48 | 5 | 4 |
| Thin export: accounts, contacts, seat counts, tickets | 5 | 19 | 33 |

A use case whose data is missing is reported as "not assessed", never guessed.

**4. Tell it about your company.** Follow "Make it yours" above: `/setup` asks for your products, competitors as your customers say them, ticket categories and the weekly brief's market, writes `config/company.local.json` (your settings, laid over the shipped `config/company.json`) and `config/market.json`, and keeps every threshold you did not change. Then review `playbooks/`, `config/resources.json` (your real links), `config/market.json` (what the weekly brief watches) and `config/voice.md` (five emails you sent).

**5. Run it parked.** `/daily-scan` runs the whole team. Emails land in `outbox/email/`, the digest and alerts in `outbox/slack/`, system-of-record writes in `state/shadow/` (all after a run). Read them for two weeks; mark each with `/tell`.

**6. Turn things on, one at a time.** `config/permissions.json` has one switch per capability. You change it; the agents cannot. Digest first; drafts in your mailbox; notes in your system of record; automatic sending last, for one message type you have approved twenty times running, and only if your company and its legal team agree.

The full guide is [`docs/OWN_IT.md`](OWN_IT.md).

### History and trends

The team can now keep what it saw on earlier days: usage counts, health scores, tickets, tasks and short quotes from notes. That lets a trend show as a direction, such as activation falling for four checks in a row, instead of one reading. A trend adds a direction to an account's status; it never changes the colour band. Trend candidates are shadow context for the analysts, not scored.

History can live in two places, and you choose once. Your own folder outside the repository is recommended for company data: it never enters git, and deleting it really deletes it. The runtime branch keeps `data/history/` with the other run output, which is simpler, but git keeps older versions of a deleted record. Until you choose, nothing is kept and everything works as before. `/start` and `/connect` show the choice first.

| Command | What it does |
|---|---|
| `python3 scripts/history.py status`, `choose folder <path>`, `choose runtime_branch` | Shows the choice; records it |
| `history.py prune`, `forget`, `replace`, `export` | Retention, removing an account or contact, re-absorbing a day, CSV export (prune, forget and replace are a person's, with a one-time code) |
| `compute_trends.py`, `trend_triggers.py` | Trends per account, and shadow trend candidates |
| `account_history.py`, `history_pack.py --account <id> --for <role>` | Account memory, and the bounded pack each agent reads |
| `join_report.py <inbox> --stack <name>`, `generate_history_pack.py` | Accounts in one Tableau or Salesforce source only; fictional history for testing |

The full design, including what each agent may read, is in [`docs/HISTORY.md`](HISTORY.md).

### Safety in one paragraph

Every action that leaves the repository passes a hook that reads one permissions file and fails closed. Today nothing leaves. Every figure in a draft must come from a script-built fact sheet; a number that does not, fails the draft. Every draft is checked against every other customer's names and domains. No pitch goes to a customer with an open P1 or a high risk band. A scale email can be sent automatically only if the company allows it, legal has signed the country's rule, the message type has been approved twenty times running, two checkers pass it, the gatekeeper signs that exact text with its own key, and the send policy allows the time and the recipient. Commercial and promotional messages are never automatic. White-glove mail is never sent. `state/KILL_SWITCH` stops everything.

### Layout

```
.claude/agents/        the fifteen agent definitions
.claude/skills/        reference procedures the agents load
.claude/commands/      /daily-scan, /weekly-plan, /connect, /account-prep and more
.claude/hooks/         guard.py (before every connector call), audit_log.py
config/                permissions, send policy, compliance (on hold), data contract, company pack, stacks, API sources
config/status_profile.json  written by tune_status.py --apply; may not exist yet
playbooks/             one file per play, fixed headings (43 files today)
scripts/               data layer, risk and expansion layers, ranking, drafts and decks, verdicts, send review, scribe, setup
scripts/plugin_install.py   copies the pack from the installed plugin into the CSM's own folder (init, update, status)
scripts/backtest_watch.py  replays the watch on past renewals (docs/GREEN_CHURN.md section 7)
data/inbox/            fictional exports;  data/dummy/ the answer key
signals/               the analysts' reviewed output (one example run of each is kept)
tests/, evals/         deterministic checks; one scoring script per agent; stored runs in evals/runs/
docs/                  OWN_IT.md, GREEN_CHURN.md, WINS.md, HISTORY.md, CANVA_SETUP.md
apps/sentinel/         the market sentinel: builds the weekly brief (week.json) behind a wall from customer data
site/                  run output: board.html, weekly.html, and the brief pages under site/brief/
plugin/                the plugin's two commands (init, update) and its guard hooks; the manifests are .claude-plugin/plugin.json and marketplace.json (the plugin is this repository)
```

### What this does not show

The data is invented: it proves the plumbing and the checks, not the judgement on real customers. One live run per agent is a demonstration, not a reliability figure. No connector was called. Resource links and the voice file are placeholders. Some triggers are not built and say so when they would have run. Nothing here is approved by any company; processing real customer data with AI, and any automatic sending, need written approval first. See [`CAVEATS.md`](../CAVEATS.md).

- The change-watcher was tested on its own, not inside a full daily scan with all three analysts receiving only their lists.
- The seven new stack files are unverified: their column names have not been checked against real exports.


## Replay results

The replay (`scripts/backtest_watch.py`) asks: if the watch had run on past renewals, would it have caught the green accounts that left? It re-runs the watch at 240, 180 and 120 days before each past renewal, reading only data dated on or before that day. Nothing later is read.

**Run it on your own past renewals.** You need two things:

- A folder of dated exports, one subfolder per snapshot date (named `day-YYYY-MM-DD` or `YYYY-MM-DD`), each holding the exports as they looked that day.
- An `outcomes.csv` with three columns: `account_id`, `renewal_date` (YYYY-MM-DD) and `outcome` (`renewed`, `churned` or `downsized`). A downsize counts as churn.

```bash
python3 scripts/backtest_watch.py --exports <dir> --outcomes outcomes.csv
```

It reports, for each cutoff: green churners (the accounts that were green then and left), how many the watch caught (recall), false watches (watched accounts that renewed), precision, lead time and a table of watch weight against churn rate, with counts. Method: [`docs/GREEN_CHURN.md`](GREEN_CHURN.md), section 7.

**Sample-data results.** Three random sample portfolios (seeds 1, 2 and 3), 80 accounts each, 21 of them churned or downsized and 59 renewed in every seed. This is the `current` variant: the twelve signs the watch counts today. Source: `evals/runs/green_churn/backtest_seed1.json` to `backtest_seed3.json`.

| Seed | Cutoff (days before renewal) | Green churners at cutoff | Caught | False watches | Recall | Precision |
|---|---|---|---|---|---|---|
| 1 | 240 | 21 | 1 | 0 | 4.8% | 100.0% |
| 1 | 180 | 19 | 5 | 4 | 26.3% | 55.6% |
| 1 | 120 | 15 | 6 | 4 | 40.0% | 60.0% |
| 2 | 240 | 20 | 3 | 1 | 15.0% | 75.0% |
| 2 | 180 | 20 | 10 | 1 | 50.0% | 90.9% |
| 2 | 120 | 16 | 10 | 1 | 62.5% | 90.9% |
| 3 | 240 | 21 | 3 | 0 | 14.3% | 100.0% |
| 3 | 180 | 18 | 8 | 4 | 44.4% | 66.7% |
| 3 | 120 | 18 | 8 | 2 | 44.4% | 80.0% |

How to read it:

- **The five shadow signs.** Counted as if promoted, on the later half of each seed (39 to 40 accounts, split by renewal date), none raised recall at the 180-day cutoff in any seed. At 120 days only Q-17 and the five together raised it, and only in seed 3 (recall 36.4% to 45.5%); both lowered precision (100.0% to 83.3% and 71.4%). At 240 days a few raised recall by one or two accounts (in seed 3, Q-15 and Q-17 at the same 100.0% precision). Counts this small prove nothing either way.
- **These rates are assumptions.** The sample world's churn rates and sign patterns are written into `evals/green_churn/backtest_world.json` and labelled "assumed". This tests the machinery, not real predictive power.
- **No shadow sign is promoted** until your own past renewals show it raises recall at the same or better precision, and you agree with what it caught.
- **The watch never catches churners who show no sign.** In the sample world these are the "signless" row: 5, 2 and 4 accounts in seeds 1, 2 and 3 (the same at every cutoff), and the watch caught none of them. Real accounts carry no such label; this row shows what no sign-based watch can reach.


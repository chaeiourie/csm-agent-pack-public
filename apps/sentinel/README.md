# The weekly market brief (apps/sentinel)

The market side of the CSM agent pack. Each week it sweeps the public feeds of the vendors in your market, scores
what moved for your products, and writes `week.json` (schema `sentinel.week/1`), the one file the agent pack reads. It
also builds the brief as pages. It knows nothing about customers.

Everything it knows about your market is in **`config/market.json`**: your company, your products, the categories
to watch, the vendors and their feeds, the brief's preferences. Nothing about a company, product, pillar or vendor
is written in the engine's code, and no positioning ships with it. The repository ships a fictional demo market
(the demo company Tallyroot and invented vendors, every address ending in `.example`); replace it during set-up.

```
python3 apps/sentinel/run.py --validate [--online]          check config/market.json (with --online: every feed and page answers)
python3 apps/sentinel/discover_sources.py --vendor "<name>" --site <url> [--json]
                                                             find a vendor's feeds for you to confirm; --add <url> writes the ones you confirm
python3 apps/sentinel/run.py --check-only --offline         replay the stored sweep: no network, no model key, a frozen clock
python3 apps/sentinel/run.py --check-only --live            sweep the feeds now (and run the model step if a key is present)
python3 apps/sentinel/run.py --check-only                   rebuild the pages from the run state and run the publish check
python3 apps/sentinel/tests/run_tests.py                    the regression suite (temporary folders only)
python3 apps/sentinel/tests/build_seed.py [--check]         rebuild seed/ from the stored raw feeds (never edit seed/ by hand)
```

`week.json` lands in `apps/sentinel/state/store/week-of-<monday>.week.json` (the state folder is git-ignored);
`scripts/fetch_brief.py` reads it from there. Nothing here deploys: publishing the built pages
(`state/dist/`) is a separate, deliberate step.

## The pipeline

| Stage | Code | What it does |
|---|---|---|
| 1 collect | `engine/collect.py`, `engine/feeds.py` | reads every feed (rss, atom, dated html index pages), keeps items in the sweep window, files a publication's article under the vendor it names (or "Industry news"), groups one story told by several sources |
| 2 score and analyse | `engine/score.py`, `engine/analysis.py` | the four tests (replace, reduce, conflict, grow) with points and marker words from the market file; a vendor's own flaw is an opening, never a replace; tier weights; levels; freshness |
| 3 cards and sections | `engine/cards.py`, `engine/positioning.py`, `engine/guidance.py` | one card per vendor that moved this week; risks and wins this month; battlecards quoted and cited from your own positioning pages only; template text for every field |
| 4 model step | `engine/llm.py`, `engine/prompts.py` | model text for cards, risks, wins, the headline and battlecards, only with a key and inside the monthly spend cap; every line checked (cites its sources, no figure or vendor they lack, no promise) or the template line stays |
| 5 week.json | `engine/week_json.py`, `engine/findings_store.py` | the contract file, feed health (a feed that went empty, a pillar not watched), week over week |
| 6 pages | `src/build_site.py` | the week page, month hubs, the dashboard, the week archive in `state/store/`; a manager page only when the audience includes managers |
| 7 publish check | `src/safe_publish.py` | integrity, content, structure and target locks; the build fails on any blocking one |

`engine/run_cycle.sh` runs stages 1 to 5; `run.py` adds 6 and 7.

## config/market.json (schema `sentinel.market/1`)

```
company                  your company's name
products[]               {name, what (one line), keywords [words meaning an item touches it], short (optional)}
bundles[]                plan or bundle names (optional)
pillars[]                the market categories to watch, any number: {id, name, scope, keywords}
vendors[]                {name, aliases, exact_case_aliases (names that are also ordinary words), pillar (an id),
                          tier: primary | secondary | watch, role: competitor (default) | platform,
                          competes_with [names of your products], sources [{kind: rss | atom | html_index, url}]}
publications[]           news or review sites {name, sources}: an article is filed under the vendor it names, else "Industry news"
own_sources[]            your company's own feeds {kind, url}: your changes become conflict or grow items
positioning_sources[]    public pages of YOUR company {title, url}: the only source of battlecards (none: no battlecards, said plainly)
brief                    audience: csm | csm_and_manager; sections {headline, decision, summary, risks, wins, vendor_cards,
                          battlecards, week_over_week, feed_health, month_view: true|false}; max_cards, max_risks, max_wins;
                          delivery {day, time, timezone}; tone; models {summary, cards, battlecards, discovery};
                          model_prices_usd_per_mtok; monthly_spend_cap_usd (0: the model never runs); publish {target: none | github_pages}
scoring                  tests {replace|reduce|conflict|grow: {points, markers}}, vulnerability_bonus, flaw_markers,
                          marketing_only, movement_words, tier_weights, levels {critical, high, medium},
                          this_week_days, sweep_window_days, min_sources_answered
```

`brief` and `scoring` may be left out: the defaults in `engine/market.py` apply. `config/market.example.json` is a
blank to start from. `run.py --validate` names every problem in plain words (a vendor with no pillar, a
`competes_with` that is not one of your products, a bad feed kind or address, an unknown section).

## What the set-up interview asks

1. Your company's name, and each product you sell with one line on what it does (and the words a customer uses for it).
2. The market categories you lose or win deals in (pillars): a name, one line of scope and the words that mark them.
3. Your competitors: for each, its website, which category it belongs to, how much it matters (primary, secondary,
   watch), which of your products it competes with, other names people use for it. `discover_sources.py` then finds
   its feeds and you confirm them.
4. Platform vendors whose releases your product depends on, if any (role platform).
5. News or review sites you trust (publications), and your own company's release notes or blog (own_sources).
6. Your company's own public pages that state its positioning (positioning_sources). With none, there are no battlecards.
7. Brief preferences. Asked: who reads it (CSMs, or CSMs and their manager) and the delivery day and time; apply writes
   them into `.github/workflows/sentinel-weekly.yml` (the cron runs one hour before, in UTC). Defaults the CSM can change
   with `reopen`: `brief_layout` (most cards, sections to leave out), `brief_tone`, `brief_spend` (monthly model cap).
   Publishing the pages anywhere stays a separate, deliberate step.

## Offline replay and the seed

`seed/` holds one stored sweep of the demo market (`latest_ingest.json`, week of 16 November 2026), the previous
week's findings and feed counts, and the demo company's positioning pages as read. `tests/build_seed.py` produces it
by running the real pipeline over the stored raw feeds in `tests/fixtures/raw/` with a pinned clock, so the replay
is deterministic and the seed is never hand-made.

The seed is copied into the state folder only while `config/market.json` is the demo's market (same company). For any
other company it is never used: with no stored sweep of that company, `--offline` builds an honest empty week ("no source
answered", every count zero, the competitors with no confirmed feed named as not watched yet), and so does `--live` when no
feed is confirmed yet. Such a week fails the publish check, as it should. A state folder that holds another company's sweep
(the demo's, after set-up) is moved to `<state>/_other_company/` before anything is built. Every publish check writes
`store/week-of-<monday>.check.json` (passed or not, for which company); `scripts/fetch_brief.py` and `scripts/mirror_brief.py`
refuse a week that failed it or was built for another company than `config/company.json` names.

## Boundary

Nothing here imports from `scripts/` or opens the agent pack's `data/`, `state/`, `reviews/`, `signals/`, `drafts/`
or `actions/`; nothing in `scripts/` imports from here. The engine reads one file from outside its folder,
`config/market.json` (or `SENTINEL_MARKET`). Only `week.json` crosses to the agent pack. The contract fixtures are
described in `contract/README.md`.

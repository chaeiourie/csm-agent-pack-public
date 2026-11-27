# The contract: week.json (schema `sentinel.week/1`)

The only thing that crosses from the sentinel to the agent pack. The sentinel writes it; `scripts/fetch_brief.py`
validates it and copies it into the agent pack's inbox; `scripts/common.py` (`normalise_brief`) and
`scripts/brief_match.py` read it. Nothing about a customer flows back.

Fixtures: stored weeks of the invented Tallyroot demo market (field-team work management). Every vendor, product, link and line in them is fictional
(vendors from the demo market in `config/market.json`, links on `.example` hosts); they exist so the agent pack's tests have a realistic week to read.
They are the engine's own output for the demo market: the week of 16 November is what `python3 apps/sentinel/run.py --check-only --offline` writes,
and the week of 9 November is an earlier stored week built the same way. Neither names a real company or publication.

| File | What it is |
|---|---|
| `week-of-2026-11-16.week.json` | The newest week: 8 cards, 3 risks, 3 wins, 7 battlecards. What an offline replay reproduces (template text, no model). |
| `week-of-2026-11-09.week.json` | An earlier week (3 cards), stored so the built site and the month view hold two weeks. Also the week the brief pack's accounts are built around (`data/brief_pack/`). |
| `published/week-of-2026-11-16.week.json` | The week exactly as it was built into a page; identical to the fixture above for the demo. |

`tests/test_sentinel_app.py` checks that `fetch_brief.py` accepts both, that `brief_match.py` runs on them, that a replay (`run.py --check-only --offline`)
produces a file `compare_briefs.py` rates EQUIVALENT to the 16 November fixture, and that `site/brief/` equals the pages the engine builds from these weeks.
If the engine's shape changes, this is where it shows first: regenerate the fixtures from a run (replay, then copy `apps/sentinel/state/store/week-of-*.week.json`
here, then `python3 scripts/mirror_brief.py`), never by hand.

## Guidance fields

Every card, risk and win in a new week carries `why_it_matters`, `talk_track`, `customer_question` and `next_step`, plus `field_sources` (`{field: "model" | "model_retry" | "template"}`) and a `text_source` of `model`, `template` or `mixed`. Risks and wins also keep `line` and `line_source`, and may carry `counter_arguments` and `sources`. The text is generic by design: the sentinel never sees a CSM's accounts. All of these are optional in weeks stored earlier; `scripts/fetch_brief.py` requires only vendor, title, tests and modules on a card, so old weeks still load. The fixtures above carry them; `tests/test_sentinel_app.py` strips them from a copy to prove that a week without them still loads.


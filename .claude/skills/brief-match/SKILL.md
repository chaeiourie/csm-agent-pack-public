---
name: brief-match
user-invocable: false
description: How the weekly competitive brief (week.json) is matched to accounts and how to use a matched card in a risk or expansion signal. Used by risk-sentinel and expansion-scout.
---
# Brief match

The weekly brief is a market feed: one card per competitor move, platform release (a vendor with role "platform" in `config/market.json`) or your own company's move. It names no customers. `scripts/brief_match.py` joins it to the portfolio; you never match cards by hand.

1. The brief is built weekly by this repository's own engine (`apps/sentinel`, configured by `config/market.json`; delivery day and time are in its `brief.delivery`), into `apps/sentinel/state/store/week-of-<monday>.week.json`, and kept on the `sentinel-state` branch by the weekly workflow. `python3 scripts/fetch_brief.py` checks that the week is there and copies the newest one to `<inbox>/brief/week.json`; the orchestrator runs it before you start. If it printed NOT CONNECTED or STALE, repeat that line in your summary. If no brief file exists the scripts print "not assessed: no weekly brief" and you repeat that.
2. Run `python3 scripts/brief_match.py --account <account_id>` to see the matches for one account.
3. The rules it applies:
   - `R-12`: the card's tests include `replace` or `reduce` **and** its vendor is in the account's `competitors_present`.
   - `R-13`: a card about your own company or a platform you build on whose tests include `conflict` **and** whose modules include a product the account owns.
   - `E-06`: a card about your own company or a platform you build on whose tests include `grow` **and** whose modules include a product the account owns. A competitor's growth news is context for the digest, never an expansion signal.
   - A third-party card that only shares a module matches nobody: every customer owns the core product.
4. Matching is by vendor name, through the names and aliases in `config/company.json`, so a vendor written on a record under any of its aliases (a mis-transcription, a short name) meets the vendor's name in the brief. A vendor in `config/market.json` that is missing from `config/company.json` is never matched: `python3 scripts/sync_competitors.py --check` lists those. The brief's own "risks" lines count as test `reduce` and its "wins" lines as test `grow`. One signal per vendor per account, however many items match. When the account lists the vendor but owns nothing that vendor competes with, the R-12 is written as "Market context only" at severity info and is never scored.
5. Relevance is your judgement (`needs_judgement: ["brief_relevance"]`): confirm when an item is about a capability that competes with a product the account owns; downgrade when it is general vendor news. `python3 scripts/brief_match.py --by-vendor` shows this week's vendors, the accounts each touches and any vendor missing from the keyword list.
6. A matched item is market context, not something the customer said. Its evidence item is the card id, the publication date and the card title.
7. If the customer has also named the same competitor (an R-01 or R-02 on the account), link the brief signal to it with `related`, so the cluster scores once.
8. The card's `talk_track`, `customer_question` and `counter_arguments` are for the CSM's preparation. They are never copied into customer-facing text as facts about a competitor: the drafter may not run a competitor down, and a card is not checked evidence.

Example signal (R-12), as the script writes it (invented vendor and card):
```json
{"trigger_id": "R-12", "severity": "low", "brief_card": "brief-2026w46-01",
 "summary": "This week's brief card on Rivalco (test: replace) matches the account by vendor.",
 "evidence": [{"source": "brief", "record_id": "brief-2026w46-01", "date": "2026-11-09", "quote": "Rivalco adds a scheduling module to its suite (invented card)"}]}
```

The three most likely mistakes:
1. Treating a card as proof the customer is leaving. It says the market moved; only the customer's words say what they intend.
2. Repeating a card's claim about a competitor to a customer.
3. Matching a card to an account because the industry "seems relevant". Which account a card touches is the script's rule; whether a matched card matters is your judgement.

## Openers, support and the account status

- **`brief_openers` on an expansion candidate** (E-01 to E-05, E-07): this week's brief items about a vendor the account runs that either name the product the signal proposes or are filed as growth items. An opener helps the CSM start the conversation ("the brief's question for this vendor is ..."). It is never evidence about the customer: do not raise severity or confidence because of it, and do not quote the brief's claims about a competitor in customer copy. Keep the field when you write the final signal. Drop an opener that has nothing to do with the signal (say why in `uncertainty`).
- **When the customer's words contradict the brief's label**, the customer wins. A "win" line about a vendor the customer says it is evaluating as a replacement is a risk on that account, not an opening.
- **`brief_support`** on a risk candidate: see risk-triggers. 
- **Account status.** `python3 scripts/health_status.py` turns the risk band and the reviewed expansion signals into red, yellow, green or green with an expansion opportunity. A brief item alone never makes an opportunity: the threshold needs a signal that rests on what the customer did or said. Thresholds are in `config/company.json` under `health`.

## The battle card next to the account

- `scripts/brief_match.py` copies each relevant card's `customer_question`, `talk_track`, `counter_arguments`, `why_it_matters`, `next_step`, `link`, `sources` and `text_source` into `state/brief/<date>.match.json`, word for word (null when the card lacks a field). The weekly page, the board and the fact sheet show that text next to every account the card touches, under the label "Market context from the sentinel brief. Not a fact about this customer. For your preparation, not for customer text." You never retype or reword it: copy it.
- The card is read, never written back: the engine builds it from the market (and your own company's public pages) with no customer data, and nothing from this repository's customer data goes to the engine (nothing in `scripts/` writes under `apps/sentinel/` or to the `sentinel-state` branch).
- It is for the CSM's preparation only. It is never used in customer-facing text, and `draft_checks.py` (D22) fails a customer draft that copies a sentence of eight words or more from a matched card's talk track or counter-arguments. A card whose vendor is in `excluded_vendors` is never shown.

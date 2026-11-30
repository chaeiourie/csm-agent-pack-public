# Customer languages (BETA)

The pack can write a customer draft in Traditional Chinese as used in Taiwan (`zh-TW`) or in Japanese (`ja`), as well as English. **This is in beta.** The wording guides and the starter banned-word lists were written by the pack's maker, not by a native reviewer. Have a native reader look at the first drafts in each language before anything goes to a customer, and nothing in a language other than English is sent on its own.

## What it does and does not do

- The engagement-drafter writes the draft **directly in the customer's language** from the English fact sheet. It never translates an English draft and never fills a template. The CSM edits and sends it, exactly as with English drafts.
- Language is set **per contact**, in a `Language` column of the contacts export (for example `ja`, `zh-TW`, "Japanese", "Traditional Chinese"), and the CSM confirms it. It is never guessed from the country, the name or the domain. With no language on record the drafter writes English and tells the CSM.
- Simplified Chinese is **not** supported: Taiwan wording is written directly and never converted from mainland text.
- Not yet in another language: decks, leave-behinds, internal notes, the plan, prep sheets, the digest and the board. They stay English. A draft in another language that names a deck fails check D30.
- Arithmetic, dates and every other figure come from the fact sheet and are never calculated. In a Chinese or Japanese date, the month number is the same date as the fact's month name.

## Set-up

`/setup` asks two questions after the customer countries:

1. `customer_languages`: which languages other than English your customers read. Skip keeps English only.
2. `draft_view`: what a draft shows you, only asked when you named a language.
   - **Language only**: just the customer's language.
   - **With English** (the default): the draft plus an *English check version* in the plan for you to read. It is never part of the email, never sent and never filed as a draft.
   - **Both**: the email itself carries the customer's language first and the same message in English below it.

The answers are stored in `config/company.json` under `languages` (`customer`, `draft_view`). English is always on.

## What the code checks in another language

| Check | What it does |
|---|---|
| D11, D12 | Banned and pressure wording from `drafts.languages.<code>` plus the English lists. A phrase counts wherever it appears, because these languages have no spaces between words. |
| D11L | Fails when a language has no banned or pressure list ("not assessed"). Warns while `reviewed_by_csm` is false, which is how the lists ship. |
| D16, D17 | Length counted in characters, with the language's own caps. |
| D25, D10, D23 | The watch-play wording, attribution to a call and trend wording, from the language's lists. |
| D27c | The wording is not a run of twelve or more characters copied from the language guide's examples. The guide's "Stock phrases" section may be reused. |
| D29 | The header's language is supported, turned on at set-up, matches the contact's recorded language and ends the `message_class`. |
| D30, D31 | No deck; the English check version is present, or both languages are, as the CSM chose. |
| D28 | A warning listing the English-only checks that did not run (D7b, N9, N10, name checks on romanised facts). The verifier reads for them. |
| R9 | Any message in another language is held for the CSM, so a scale message is never released automatically. |

The verifier (Opus) reads the meaning, claims and register, using the English check version. See the skill `verify-output`, "A draft in another language".

## Before the first customer draft in a language

1. Have a native reader read `docs/languages/<code>.md` and the banned and pressure lists in `config/company.json` (`drafts.languages.<code>`), and edit them. Add your company's own banned terms.
2. Set `reviewed_by_csm` to `true` for that language when you are satisfied. Until then D11L warns on every draft.
3. Have the same reader look at the first few drafts. Classes are graduated per language (`message_class` ends `/ja` or `/zh-TW`), so a Japanese class is graduated separately from the English one, and while R9 holds every message in another language nothing is sent on its own anyway.

## Adding a language later

Add a code to `scripts/languages.py`, a block to `drafts.languages` in `config/company.json`, a guide in `docs/languages/`, and tests in `tests/test_languages.py`. Right-to-left languages and Korean need more than this (spacing, number and name rules) and are not covered.

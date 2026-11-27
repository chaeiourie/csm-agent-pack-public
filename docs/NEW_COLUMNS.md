# New or renamed columns

An export changes: a column is renamed, or a new one appears. The pack handles it in three steps, and the first two use no model.

1. **Rules** (`scripts/flex_rules.py`, run inside `profile_data.py` on every ingest). For each column no field's alias names, the rules compare its words with every known name of every field (word overlap after the synonym groups in `config/data_contract.json` `flex`) and check its values against the field's shape: a date, a number, a percentage, an email, an id that joins the account list, or a small set.
   - A column that names **one** field clearly, with no tie from another field or another column of the same file, and with values of that field's shape, is **mapped and used**, and labelled **assumed** until you confirm it. Ingest says so in its data checks.
   - A field a person decides is never mapped by a rule (`flex.never_auto`: ids, the name, the segment, the AE owner, the channel, status and priority words, free text).
   - A column whose **name or values read like an instruction** (`scripts/injection.py`) is **withheld**: not mapped, not kept, never shown to an agent, and its text is not copied into the profile or the pack (the file and the column's position say which one it is).
   - A column no rule maps stays on the account record as `extra`: context for you and the agents, read by **no** rule.
2. **The mapping pack** (`state/mapping/pack.json`, rebuilt on every ingest, `python3 scripts/accept_data.py pack`). Every column the rules could not place, with its header, how many rows have a value, what the values look like, up to three short examples (never an email address), and the fields its name might mean. Empty columns, constant columns and a row's own id are left out. A withheld column is listed by id only.
3. **The data-mapper agent** reads only the pack and `config/data_contract.json`, never the exports, and proposes one of: map it to a field, ask the owner of the export, or leave it as extra. It proposes only; a script checks each proposal mechanically, and nothing it proposes is used by a rule until you confirm it.

`python3 scripts/accept_data.py status` prints what is assumed, what waits and what was withheld.

Numbers and thresholds (`auto_min_score` 0.67, `auto_margin` 0.25, the shapes, the synonym groups) are defaults chosen by a model: set them in `config/data_contract.json` `flex`.

## Your part

- `python3 scripts/accept_data.py status` lists what is assumed, what waits and what was withheld.
- For a mapping a rule made: `confirm <source.field>` keeps it (it stops being labelled assumed); `reject <source.field>` drops it (the column stays as extra and is never proposed again).
- For columns that wait: run the data-mapper (in `/connect`), then `python3 scripts/accept_data.py check`, then `confirm <column id>` for each proposal you agree with. A confirmed map is written to the stack file's aliases, so it is read like any other column from the next ingest. An "ask the owner" proposal you confirm is recorded in `state/mapping/owner_questions.md`; "extra" records that the column is context. `reject <column id>` stops the column being proposed again.
- Nothing is confirmed for you: each id is spelled out, a refused proposal cannot be confirmed, and every confirmation is logged in `state/mapping/log.jsonl`.

## Facts, drafts and the eval

- A fact on the draft fact sheet that rests on a column a rule mapped and you have not confirmed carries the label **assumed**, says so in its text and names the column. A draft that uses it must name the column in its own words (check **D28**), and it goes in `csm_must_check`. After you confirm, the label is gone.
- `python3 scripts/generate_flex_export.py <dir> --seed <n>` builds a fictional "new data" export with fifteen columns of known truth; `python3 evals/check_mapper_run.py` scores the mapping (rules alone, then rules plus a stored data-mapper run, `evals/runs/2026-11-14/data_mapper/`). No model runs in the eval.

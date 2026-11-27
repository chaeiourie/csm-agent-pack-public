# New or renamed columns

An export changes: a column is renamed, or a new one appears. The pack handles it in three steps, and the first two use no model.

1. **Rules** (`scripts/flex_rules.py`, run inside `profile_data.py` on every ingest). For each column no field's alias names, the rules compare its words with every known name of every field (word overlap after the synonym groups in `config/data_contract.json` `flex`) and check its values against the field's shape: a date, a number, a percentage, an email, an id that joins the account list, or a small set.
   - A column that names **one** field clearly, with no tie from another field or another column of the same file, and with values of that field's shape, becomes a **rule match**: a proposal, shown to you and to the data-mapper, and **not used by anything** (no field, check, fact or draft) until you confirm it. Until then it stays on the account record as `extra`. A column whose name is exactly an alias in the data contract is not new: it keeps working with no extra step.
   - A field a person decides is never mapped by a rule (`flex.never_auto`: ids, the name, the segment, the AE owner, the channel, status and priority words, free text).
   - A column whose **name or values read like an instruction** (`scripts/injection.py`) is **withheld**: not mapped, not kept, never shown to an agent, and its text is not copied into the profile or the pack (the file and the column's position say which one it is).
   - A column no rule maps stays on the account record as `extra`: context for you and the agents, read by **no** rule.
2. **The mapping pack** (`state/mapping/pack.json`, rebuilt on every ingest, `python3 scripts/accept_data.py pack`). Every column the rules matched or could not place (a rule match carries its `rule_reading`, so the agent cross-checks it), with its header, how many rows have a value, what the values look like, up to three short examples (never an email address), and the fields its name might mean. Empty columns, constant columns and a row's own id are left out. A withheld column is listed by id only.
3. **The data-mapper agent** reads only the pack and `config/data_contract.json`, never the exports, and proposes one of: map it to a field, ask the owner of the export, or leave it as extra. It proposes only; a script checks each proposal mechanically, and nothing it proposes, and no rule match, is used until you confirm it.

`python3 scripts/accept_data.py status` prints the conflicts first, then the rule matches awaiting you, what waits for the agent and what was withheld.

Numbers and thresholds (`auto_min_score` 0.67, `auto_margin` 0.25, the shapes, the synonym groups) are defaults chosen by a model: set them in `config/data_contract.json` `flex`.

## Your part

- `python3 scripts/accept_data.py status` lists the conflicts, the rule matches, what waits and what was withheld. Each is a line that says what to run next.
- For a rule match: `confirm <column id>` (or `confirm <source.field>`) reads the column as that field from the next ingest; `reject <column id>` leaves it as extra and it is never proposed again.
- **Conflicts are shown, never settled for you.** A line starting `CONFLICT:` is one of: two columns that both look like one field; one column that fits two fields about equally; a rule's reading that the data-mapper disagrees with (a different field, an ask or an extra); a column that looks like a field you already confirmed from another column. A column in a conflict is refused by a plain `confirm <id>`: you name the choice, `confirm <id>=<source.field>`, and reject the other. Nothing is switched from an earlier confirmed mapping on its own.
- For columns that wait: run the data-mapper (in `/connect`), then `python3 scripts/accept_data.py check`, then `confirm <column id>` for each proposal you agree with. A confirmed map is written to the stack file's aliases, so it is read like any other column from the next ingest. An "ask the owner" proposal you confirm is recorded in `state/mapping/owner_questions.md`; "extra" records that the column is context. `reject <column id>` stops the column being proposed again.
- Nothing is confirmed for you: each id is spelled out, a refused proposal cannot be confirmed, and every confirmation is logged in `state/mapping/log.jsonl`.

## Facts, drafts and the eval

- Because nothing unconfirmed is read, no fact or draft ever rests on an unconfirmed column: there is no "assumed" label and no draft check for it. The old label (D28) is gone.
- `python3 scripts/generate_flex_export.py <dir> --seed <n>` builds a fictional "new data" export with fifteen columns of known truth; `python3 evals/check_mapper_run.py` scores the mapping (rules alone, then rules plus a stored data-mapper run, `evals/runs/2026-11-14/data_mapper/`). The rules alone only propose and read nothing; the score counts a rule match as a correct reading. No model runs in the eval.

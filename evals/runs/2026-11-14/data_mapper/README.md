# data-mapper on a seeded "new data" export (run date 2026-11-27, stored beside the other agent runs)

`python3 scripts/generate_flex_export.py <dir> --seed 7`, ingested, then the data-mapper agent played as a Sonnet subagent on `state/mapping/pack.json`
(17 columns). `proposals.json` is its output, `check_output.txt` the mechanical check's reading of it (17 pass, 0 refused). Scored by
`python3 evals/check_mapper_run.py` (no model runs there).

- Rules alone: 6 of 15 (4 renamed columns mapped and labelled assumed, 2 instruction-like columns withheld).
- Rules plus this run: **15 of 15** with ask and extra counted as one safe outcome; **12 of 15** strictly (it left two columns as extra where the key says
  ask the owner, and asked about one the key calls extra). It mapped segment, channel, competitors and the AE owner correctly and proposed nothing for the withheld columns.
- First run, before a fix: 14 of 15. The pack dropped a column that had one value in every row, which was the owner column (one AE). The pack now keeps a
  constant column whose name resembles a field; the run above is the second one, on the fixed pack.
- One seed, two runs, fictional data: a demonstration, not a rate. The ask-or-extra difference is judgement, and the strict score shows it.
- The agent said it read only 2,252 of the contract's 2,877 lines (it skipped the later use cases) and that it saw no export.

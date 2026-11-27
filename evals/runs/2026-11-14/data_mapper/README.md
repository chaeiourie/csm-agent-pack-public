# data-mapper on a seeded "new data" export (run date 2026-11-27, stored beside the other agent runs)

`python3 scripts/generate_flex_export.py <dir> --seed 7`, ingested, then the data-mapper agent played as a Sonnet subagent on `state/mapping/pack.json`
(22 columns, four of them carrying a rule reading). `proposals.json` is its output, `check_output.txt` the mechanical check's reading of it
(22 pass, 0 refused, one CONFLICT line). Scored by `python3 evals/check_mapper_run.py` (no model runs there).

- Rules alone: 6 of 15 (4 renamed columns read as rule matches, which nothing uses until the CSM confirms; 2 instruction-like columns withheld).
- Rules plus this run: **14 of 15** with ask and extra counted as one safe outcome; **12 of 15** strictly. It agreed with three rule readings (headcount,
  renewal date, yearly revenue) and **disagreed with one**: it asked the owner whether "Kickoff Start" is the contract start or an onboarding kickoff.
  The key says contract start, so the scorer counts it wrong, but in the pack it is a printed CONFLICT the CSM decides, not a silent mistake.
- Earlier runs (before rule matches were held back) scored 14 and 15. One seed, three runs, fictional data: a demonstration, not a rate.
- The agent read the contract up to line 2255 of 2843 (it skipped the later use cases) and saw no export. One question was refused once for the words
  "contract term" and reworded.

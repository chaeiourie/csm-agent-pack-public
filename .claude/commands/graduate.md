---
description: (advanced) Let one message type send itself. Use /review graduate <class>.
disable-model-invocation: true
argument-hint: <class key, e.g. accounting-sync-renewal/v1/en>
---
Class: $ARGUMENTS

This decision belongs to the CSM and no agent may take it. Do not run the graduation script and do not edit state/graduated_classes.json.

1. Run `python3 scripts/review_outcomes.py` and show its lines for this class: how many held messages were sent unchanged, edited or discarded, and whether it currently qualifies.
2. Tell the CSM what graduating means: clean messages of this class would be released by the gatekeeper without being read first, one in ten still held as an audit sample, and a single correction demotes the class. Nothing is sent until legal has signed config/compliance.json, a person has set auto_send_started in config/send_policy.json and the gatekeeper's own session holds its key.
3. Give the CSM the command to run themselves. It stops with a one-time code written to `~/.config/csm-agent-pack/person_code.json`; the CSM opens that file themselves (in their own terminal or editor, never through you) and runs the same command again with `--code <code>`. Never read that file, never ask for the code, and never wrap the command in `script`, `unbuffer` or `expect`: the path guard refuses all of these.

```bash
python3 scripts/graduate.py $ARGUMENTS
```

To demote: `python3 scripts/graduate.py --demote $ARGUMENTS`.

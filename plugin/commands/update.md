---
description: Stuey: bring this folder's pack files up to the installed plugin version. Never replaces a file you changed; asks before replacing the guard files.
disable-model-invocation: true
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plugin_install.py" update --into "$PWD")
---
Update the pack files in the folder Claude Code is open in. The CSM must first have updated the plugin itself (`/plugin marketplace update csm-agent-pack`, then `/reload-plugins`); say so if the version below did not change.

1. Run with Bash and show the output: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plugin_install.py" update --into "$PWD"`
   It adds missing files and replaces only files the CSM never changed. Their config, customer data and run state are never touched.
2. If it lists guard files with a newer version, do NOT run it again with `--guards` yet. Explain in plain words what those files do (the hooks and settings that decide what an agent may read, write or send), what changed (`diff` the folder's copy against the plugin's copy under `${CLAUDE_PLUGIN_ROOT}`), and the impact on data leakage, token cost and access rights. Run it with `--guards` only after the CSM says yes.
3. If it lists files the CSM changed, say they were left alone and where the new copy is; do not merge them unasked.
4. If the CSM ran /setup (the file `state/setup/answers.json` exists), say that a file they "changed" is normally one that set-up wrote, so new settings in it never arrive by themselves. Offer: "take the new version of those files and apply your saved answers again". On a yes: for each of config/company.json, config/market.json, config/voice.md, config/resources.json, config/data_contract.json and config/adapters.json that step 1 listed as left alone, save a copy beside it named `<file>.before-update`, copy the plugin's version over it from `${CLAUDE_PLUGIN_ROOT}`, then run `python3 scripts/setup_interview.py apply` and show the output. Their name, address and exports folder (config/personal.local.json) and their answers are not touched. If apply stops, put the saved copies back and report what it said.

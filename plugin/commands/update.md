---
description: Bring this folder's pack files up to the installed plugin version. Never replaces a file you changed; asks before replacing the guard files.
disable-model-invocation: true
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plugin_install.py" update --into "$PWD")
---
Update the pack files in the folder Claude Code is open in. The CSM must first have updated the plugin itself (`/plugin marketplace update csm-agent-pack`, then `/reload-plugins`); say so if the version below did not change.

1. Run with Bash and show the output: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plugin_install.py" update --into "$PWD"`
   It adds missing files and replaces only files the CSM never changed. Their config, customer data and run state are never touched.
2. If it lists guard files with a newer version, do NOT run it again with `--guards` yet. Explain in plain words what those files do (the hooks and settings that decide what an agent may read, write or send), what changed (`diff` the folder's copy against the plugin's copy under `${CLAUDE_PLUGIN_ROOT}`), and the impact on data leakage, token cost and access rights. Run it with `--guards` only after the CSM says yes.
3. If it lists files the CSM changed, say they were left alone and where the new copy is; do not merge them unasked.

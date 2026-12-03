---
description: Stuey: set up this folder as your Stuey working folder: copies the pack here (commands, agents, skills, scripts, config, demo data) so /setup and /scan work. Never overwrites a file you already have.
disable-model-invocation: true
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plugin_install.py" init --into "$PWD"), Bash(python3 scripts/doctor.py)
---
Set up the folder Claude Code is open in as the CSM's working folder.

1. Run this with Bash and show its output as it is, in plain words if it stops:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plugin_install.py" init --into "$PWD"`
   (On Windows the command is `python` or `py`.) It copies files from the plugin; nothing is downloaded or sent. If it stops because the folder already holds the pack, say so and offer /csm-agent-pack:update.
2. Run `python3 scripts/doctor.py` in the folder. It lists what the machine still needs and the one line that fixes each (usually `python3 -m pip install -r requirements.txt`). Offer to run that line; do not run it unasked.
3. Tell the CSM, in two sentences: this folder now works like a clone, so `/setup` (about 30 minutes, can be resumed) or `/start` with one customer list is the next step, and they should restart Claude Code in this folder first so it loads the commands and CLAUDE.md. Until they run /setup the folder holds the fictional demo company.

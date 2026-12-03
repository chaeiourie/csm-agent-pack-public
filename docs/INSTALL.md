# Get Stuey: clone it or install it as a plugin

Stuey comes two ways. Both end in the same place: **a folder of your own that holds the pack, your config and your customers' data**, opened in Claude Code. Pick the way that suits you.

| | Clone | Plugin |
|---|---|---|
| How you get it | Copy this repository with git | Add this repository as a Claude Code marketplace, then install the plugin |
| Where your data lives | In the folder you cloned | In a folder you open yourself; the first plugin command copies the pack into it |
| What you can do | Everything: all commands, agents, scripts, the demo, set-up, run profiles, the cost record | The same, from that folder |
| Needs git | Yes | No |
| Updating | `/update` (a plain `git pull` breaks after set-up) | Update the plugin, then `/csm-agent-pack:update` |
| Change the pack itself, run its tests, `/maintain` | Yes | No: a plugin folder holds no tests. Use a clone for that |
| Weekly brief | The scheduled GitHub job works if you push your clone to GitHub | Built on your machine by `/weekly-plan`; the optional text step stays off |
| Best for | Anyone who changes the pack, or wants it in their own repository | A CSM who wants to use it and keep it current |

**How to choose.** If you do not use git, or you just want to use Stuey and get fixes, take the plugin. If you want to change how it works, run its tests, or keep it in your own repository, clone it. You can move later: the folders are the same shape.

Needed either way: Python 3.11 or newer, and Claude Code ([claude.com/claude-code](https://claude.com/claude-code)). Your Claude account pays for every agent call. The pack holds no keys and makes no model call of its own.

## Route 1: clone

Lines marked "in your terminal" go into a terminal; lines marked "in Claude Code" go into Claude Code once it is open.

```
git clone https://github.com/chaeiourie/csm-agent-pack-public.git   # in your terminal
cd csm-agent-pack-public                                            # in your terminal
python3 -m venv .venv                                               # in your terminal (Windows: python -m venv .venv)
source .venv/bin/activate                                           # in your terminal (Windows: .venv\Scripts\activate)
python3 -m pip install -r requirements.txt                          # in your terminal
python3 scripts/doctor.py                                           # in your terminal: says what is still missing, changes nothing
claude                                                              # in your terminal: opens Claude Code in this folder
/setup                                                              # in Claude Code: about 30 minutes, can be resumed (or /start with one customer list)
```

1. **Why a venv.** On most Macs and Linux machines the system Python refuses plain `pip install` ("externally-managed-environment"). A venv is a private Python folder for the pack. It must be switched on (the `source` line) in the terminal where you start `claude`, because the safety hooks call `python3` and must find the packages. Open a new terminal later: switch it on again before `claude`.
2. `python3 scripts/doctor.py` says what is still missing and the one line that fixes it, including whether `claude` and `git` are found. It changes nothing.
3. Open the folder in Claude Code, accept the trust prompt, and say `/setup` (about 30 minutes, can be resumed) or `/start` with one customer list. Until then you are looking at a fictional demo company.

### A copy from someone else

A clone or fork you did not make yourself may carry changed hooks. Before you open it in Claude Code, install from the hash-checked lock (`python3 -m pip install --require-hashes -r requirements.lock`) and run `python3 scripts/clone_check.py`; see [BEFORE_YOU_TRUST_A_CLONE.md](BEFORE_YOU_TRUST_A_CLONE.md).

## Route 2: plugin

`<owner>/<repo>` below is the address of this repository: the part of this page's web address after `github.com/`.

1. **Make a folder of your own** for Stuey (an empty one is best) and open a terminal in it. Your customers' data will live here.
2. **Add the marketplace and install, for this folder only.** In a terminal:
   ```
   claude plugin marketplace add <owner>/<repo>
   claude plugin install csm-agent-pack@csm-agent-pack --scope local
   ```
   or, inside Claude Code, `/plugin marketplace add <owner>/<repo>` and then `/plugin install csm-agent-pack@csm-agent-pack`, choosing the option "for you, in this repository only". Install it for this folder only, not for every project: the plugin's guards need the pack's files beside them, and in a folder that has none they would block every connector.
3. **Open Claude Code in that folder** and say `/csm-agent-pack:init`. It copies the pack into the folder (commands, agents, skills, scripts, config, the demo company), never overwrites a file you already have, and runs the first-run check. Nothing is downloaded or sent: it copies files from the installed plugin.
4. Install what it asks for (usually `python3 -m pip install -r requirements.txt`), **restart Claude Code in the folder** so it loads the commands, and say `/setup` or `/start`. From here the folder works exactly like a clone, and every command is the short one (`/scan`, `/prep`, `/setup`).

**Why a second step?** Claude Code keeps an installed plugin in a cache folder that it replaces on every update, so nothing of yours can live there. The plugin therefore carries the pack and copies it into your folder once. The plugin itself loads only two commands (`/csm-agent-pack:init` and `/csm-agent-pack:update`) and the safety guards.

### Updating a plugin install

1. Update the plugin: `claude plugin marketplace update csm-agent-pack` (or `/plugin marketplace update csm-agent-pack`), then `/reload-plugins`.
2. In your folder, say `/csm-agent-pack:update`. It adds missing files and replaces only files you never changed. **A file you changed is never replaced**: it is listed, with where the new copy is. Your config, customer data and run state are never touched.
3. The guard files (`.claude/hooks/` and `.claude/settings.json`) decide what an agent may read, write or send, so they are replaced only when you say yes, after the command has shown what changed.

`python3 scripts/plugin_install.py status --into .` says which version the folder has and what an update would do, without writing anything.

### A plugin from someone else's fork

Adding a marketplace only downloads it; installing is what switches its hooks on. Between the two, run `python3 scripts/clone_check.py` from the downloaded folder (Claude Code keeps it under `~/.claude/plugins/marketplaces/`) and read what it lists: it checks the plugin's own settings as well as the hooks, permissions, connectors and dependencies.

## Update after set-up

Set-up writes your company settings to `config/company.local.json` (git ignores it, and every script reads it over the shipped `config/company.json`, which set-up no longer rewrites), but it still rewrites tracked files (five other config files, the playbooks, the weekly workflow) and moves the demo's data into `demo/`. A plain `git pull` then stops or leaves a JSON conflict. Use the update command instead.

- **Clone:** in Claude Code say `/update`. It shows what is new first and asks. On yes it saves a backup (`state/update_backup/`), takes the new shipped version of the files set-up writes, pulls, refreshes the demo archive, applies your saved answers again, puts back your own edits to other files, and shows what changed. If a step fails it puts everything back. In a terminal: `python3 scripts/update_pack.py --check`, then `--yes`.
- **Plugin:** update the plugin, then `/csm-agent-pack:update`. For the files set-up wrote it offers the same: take the new version and apply your saved answers again.
- Your name, address and exports folder live in `config/personal.local.json` (git ignores it) and your answers in `state/setup/answers.json`; neither is touched.
- Not handled yet: a clone with commits of its own (it stops and says so, changing nothing). Left for later: set-up writing a separate `config/company.local.json` over untouched shipped files, so nothing needs re-applying.

## What each route does not give you

- Neither route has any customer data in it. The demo is invented (the company is Tallyroot).
- The plugin route has no git history and no tests in the folder. If you want a repository for your own data and history, run `git init` in the folder; `.gitignore` already keeps run output out.
- Both routes run the guard hooks from the folder's `.claude/settings.json`, which Claude Code honours only in a trusted folder. The plugin also carries the same guards itself, which keep running where a folder's own hooks do not (a cloud session, some headless runs). See CAVEATS section 7 and `python3 scripts/guard_check.py`.

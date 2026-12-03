# Before you trust a clone

You are about to open a folder in Claude Code that someone else built. This page takes about five minutes. It is for a clone of this pack from anyone other than the original author, for a fork, and for a folder a colleague sent you.

## Why it matters

When you accept Claude Code's trust prompt, the folder's **hooks** start running on your machine, and the agents run `python3 scripts/...` without asking. A changed copy can add a hook that sends your files away, a permission that lets the shell run anything, or a connector you did not choose. Nothing here is a reason to avoid the pack; it is a reason to look once.

## The five-minute check

1. Run `python3 scripts/clone_check.py`. It is read-only and opens no network connection. It lists every hook, permission, connector, dependency source and workflow that is not one the pack ships, in plain words. It also reads `config/permissions.json` (a Never-rule capability switched on, a send gate off, a read_allowlist pattern that is not anchored on a read verb) and compares the hook and settings files with the hashes pinned in `config/guard_manifest.json`. A fork can change its own checker first, so the stronger form is to run the check from a copy you already trust: `python3 scripts/clone_check.py --target <the new folder>`.
   - "Nothing unexpected" means the places a fork would change look like the original's. It does **not** prove the rest of the code is harmless.
   - Anything else listed: if you did not add it yourself, do not accept the trust prompt for this folder.
2. **Installing it as a plugin instead of cloning?** Adding a marketplace only downloads it; installing switches its hooks on. Run `python3 scripts/clone_check.py` from the downloaded folder (Claude Code keeps it under `~/.claude/plugins/marketplaces/`) before you install. After `/csm-agent-pack:init`, the folder it makes is checked the same way as a clone. See [INSTALL.md](INSTALL.md).
3. For a fork, also read what changed against the original: `git diff <original>/main -- .claude config scripts plugin requirements.txt requirements.lock .github`. Anything you do not understand in `.claude/hooks/` or `scripts/` is a reason to stop and ask.
4. Install dependencies with the lock: `python3 -m pip install --require-hashes -r requirements.lock`. pip then refuses any download whose hash is not in the file.
5. Open the folder in Claude Code on your own machine, accept the trust prompt, and run `python3 scripts/guard_check.py`. It says whether the guards are active in this folder, and whether the `python3` command the hooks call exists on your PATH. On Windows, if `python3` is not found, install Python and tick "add to PATH"; without it Claude Code cannot start the hooks and every guard is silently off.
6. Set up with `/setup`. Until then you are looking at the fictional demo; nothing real is read or sent.

## What the check looks at

| Place | What a changed copy could do | What `clone_check.py` reports |
|---|---|---|
| `.claude/settings.json`, `.claude/settings.local.json` | add a hook, an environment variable, a sign-in helper, a status line command, or let Bash run without asking | any hook that is not one of the pack's four, any setting the pack does not use, any extra allowed command |
| `plugin/hooks.json`, `plugin/guards/hooks/` | the same, for the plugin | any hook that is not one of the plugin's three (the connector guard, the path guard and the cost counter), and a guard copy that differs from the original in `.claude/hooks/` |
| `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` | make installing the plugin load more than the pack's two commands and guards, or offer a plugin from another address | any setting the pack's plugin does not use, a marketplace entry that is not this repository, and a `hooks/`, `agents/`, `skills/` or `.mcp.json` at the repository root (the plugin root) |
| `.mcp.json` | add a connector | each server and its address (a fresh clone has no such file) |
| `.claude/hooks/*.py`, `scripts/cost_hook.py` | send data out or start programs from inside a guard | an import of a network module, or code started at run time |
| `requirements.txt`, `requirements.lock` | install a look-alike package or use another package index | web addresses, extra indexes, a missing lock, an entry without a hash |
| `.github/workflows/` | give a pull request from a fork your secrets | `pull_request_target` |

## What it cannot do

- It reads the files named above. It does not read all of `scripts/` for harm: that is what the diff in step 2 and your own judgement are for.
- It cannot see what a package does after pip installs it. The lock proves you got the files the author recorded, not that they are safe.
- It does not check your own settings in `~/.claude/` or any company-managed settings.

## If something looks wrong

Close the folder without accepting the trust prompt, and tell whoever sent it. If it is a copy of this pack, see `SECURITY.md`.

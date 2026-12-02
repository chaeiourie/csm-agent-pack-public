---
description: Bring this set-up copy of the pack up to the newest version without losing your set-up - takes the new shipped files, applies your saved answers again, keeps your own edits, shows what changed.
disable-model-invocation: true
---
You run one script and report it. You merge no JSON and edit no config by hand.

1. If state/KILL_SWITCH exists, stop and say so.
2. Run with Bash and show the output as it is: `python3 scripts/update_pack.py --check`. It writes nothing. If it prints STOP, give the reason in plain words and stop (a folder set up from the plugin updates with /csm-agent-pack:update instead).
3. If it says a newer version is available, say in two sentences what will happen (the files set-up writes are taken fresh from the new version, your saved answers are applied again, your own edits to other files are put back, a backup is kept) and ask: "Update now?" If the output lists SAFETY GUARD files, read each line to the CSM in plain words and ask separately whether to accept those; only then add `--guards`. Only on a clear yes, run `python3 scripts/update_pack.py --yes` (with `--guards` when listed) and show its output as it is.
4. If it prints STOP after that, everything was put back as it was; read out the reason and where the backup is. Never run version-control commands yourself to get past it.
5. Finish with the "Next" line it printed. Nothing is sent or posted by this command.

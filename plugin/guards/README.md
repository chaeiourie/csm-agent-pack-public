These three files are byte-for-byte copies of `.claude/hooks/guard.py`, `path_guard.py` and `bash_check.py` (a test fails if they differ).
They sit here, two folders below `plugin/`, so that when the plugin runs them they find no `config/permissions.json` beside them and read the
permissions of the folder Claude Code is open in (`CLAUDE_PROJECT_DIR`) instead of the plugin's own demo copy. Do not edit them: change the originals and copy.

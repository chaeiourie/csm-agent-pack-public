#!/usr/bin/env python3
"""Is this machine ready to run the pack? Run it first, after cloning. It reads and reports; it changes nothing and needs no network.

Works the same in a clone and in a folder set up from the plugin (/csm-agent-pack:init).

Usage: python3 scripts/doctor.py          (exit 0 when nothing blocks a run, 1 when something does)

Checks, each with the one line that fixes it: Python 3.11 or newer; the two packages in requirements.txt; a time zone database (Windows has none
of its own: the tzdata package); the folder is writable; the file encoding (the pack names UTF-8 itself, so this is information only); the shell
that ./run_tests.sh needs; the state of set-up. It is written to run on an old Python too, so it can say "too old" instead of crashing.
"""
import os, platform, sys, tempfile

OK, WARN, FAIL = "ok", "note", "BLOCKS"

def checks(version=None, system=None, have=None, root=None):
    """The list of (level, what, fix). Arguments exist so the checks can be tested for any machine."""
    version = version or sys.version_info[:3]; system = system or platform.system()
    have = have or (lambda mod: _importable(mod)); root = root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = []
    if tuple(version) < (3, 11):
        out.append((FAIL, "Python %d.%d.%d is too old (3.11 or newer is needed)" % tuple(version), "install Python 3.11 or newer from python.org, then run: python3 scripts/doctor.py again"))
    else:
        out.append((OK, "Python %d.%d.%d" % tuple(version), ""))
    for mod, pkg, why in (("cryptography", "cryptography", "signs and checks the gatekeeper's releases"), ("pptx", "python-pptx", "builds decks")):
        if have(mod): out.append((OK, "%s installed" % pkg, ""))
        else: out.append((FAIL, "%s is missing (%s)" % (pkg, why), "run: python3 -m pip install -r requirements.txt"))
    try:
        import zoneinfo
        zoneinfo.ZoneInfo("Europe/London")
        out.append((OK, "time zone database found", ""))
    except Exception:
        out.append((FAIL, "no time zone database (Windows ships none)", "run: python3 -m pip install tzdata"))
    try:
        fd, p = tempfile.mkstemp(dir=root, prefix=".doctor-"); os.close(fd); os.remove(p)
        out.append((OK, "this folder is writable", ""))
    except Exception:
        out.append((FAIL, "this folder is not writable (the pack writes its state, signals and drafts here)", "move the folder somewhere you can write, such as your home folder"))
    enc = (getattr(sys.stdout, "encoding", None) or "unknown")
    if enc.lower().replace("-", "") != "utf8":
        out.append((WARN, "the terminal prints %s, so some names may show as ? (files are always read and written as UTF-8)" % enc, "optional: set PYTHONUTF8=1 (Windows: setx PYTHONUTF8 1) and open a new terminal"))
    if system == "Windows":
        out.append((WARN, "Windows: ./run_tests.sh needs bash", "run the checks from WSL or Git Bash; the scripts and /commands themselves run with plain python"))
    rec = os.path.join(root, "state", "plugin_install.json"); plugin = os.path.isfile(rec)
    if plugin:
        try:
            import json
            with open(rec, encoding="utf-8") as f: v = json.load(f).get("version", "unknown")
        except Exception: v = "unknown"
        out.append((OK, "this folder was set up from the plugin (pack version %s)" % v, ""))
        out.append((WARN, "a plugin folder holds no tests, so ./run_tests.sh and /maintain have nothing to run here", "optional: use a clone of the pack for that; to update this folder run /csm-agent-pack:update"))
    cfg = os.path.join(root, "config", "company.json")
    try:
        import json
        with open(cfg, encoding="utf-8") as f: c = json.load(f)
        if c.get("profile") == "dummy":
            out.append((WARN, "this copy still holds the fictional demo company", "say /setup in Claude Code to make it yours (about 30 minutes, can be resumed), or /start with one customer list for a first board"))
        else:
            out.append((OK, "set up for %s" % (c.get("company") or "your company"), ""))
    except Exception:
        out.append((FAIL, "config/company.json is missing or not valid JSON", ("run /csm-agent-pack:update, which puts back any missing file" if plugin else "restore it from the repository: git checkout config/company.json")))
    return out

UNATTENDED_RULE = "Bash(python3 scripts/*)"

def allow_list_check(root):
    """(level, what, fix) for the one permission rule an unattended run needs: the pack's agents run only python3 scripts/<name>.py, so
    without this rule each agent call stops on a permission prompt nobody can answer. Reads .claude/settings.json; changes nothing."""
    import json
    p = os.path.join(root, ".claude", "settings.json")
    try:
        with open(p, encoding="utf-8") as f: allow = ((json.load(f).get("permissions") or {}).get("allow")) or []
    except Exception:
        return (WARN, "no readable .claude/settings.json, so a scheduled scan will stop on the first permission prompt",
                "a person adds \"%s\" to permissions.allow in .claude/settings.json (see the command-reference skill, Unattended runs)" % UNATTENDED_RULE)
    if UNATTENDED_RULE in allow: return (OK, "permissions allow the pack's scripts (%s), so agents run without prompts" % UNATTENDED_RULE, "")
    return (WARN, ".claude/settings.json does not allow %s: every agent step will stop on a permission prompt, and a scheduled scan stalls" % UNATTENDED_RULE,
            "a person adds \"%s\" to permissions.allow in .claude/settings.json (a guarded file: see the command-reference skill, Unattended runs)" % UNATTENDED_RULE)

def _importable(mod):
    try:
        __import__(mod); return True
    except Exception:
        return False

def main():
    res = checks() + [allow_list_check(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))]
    for level, what, fix in res:
        print("%-7s %s" % (level.upper() if level == FAIL else level, what))
        if fix: print("        fix: %s" % fix)
    blocked = [r for r in res if r[0] == FAIL]
    print("\n%s" % ("%d thing(s) block a run. Fix them in the order shown, then run this again." % len(blocked) if blocked
                    else "Nothing blocks a run. Next: open this folder in Claude Code and say /setup (or /start with one customer list)."))
    return 1 if blocked else 0

if __name__ == "__main__":
    sys.exit(main())

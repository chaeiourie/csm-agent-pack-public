#!/usr/bin/env python3
"""Is this machine ready to run the pack? Run it first, after cloning. It reads and reports; it changes nothing and needs no network.

Works the same in a clone and in a folder set up from the plugin (/csm-agent-pack:init).

Usage: python3 scripts/doctor.py          (exit 0 when nothing blocks a run, 1 when something does)

Checks, each with the one line that fixes it: Python 3.11 or newer; the two packages in requirements.txt; a time zone database (Windows has none
of its own: the tzdata package); the folder is writable; the file encoding (the pack names UTF-8 itself, so this is information only); the shell
that ./run_tests.sh needs; whether this Python refuses plain pip (EXTERNALLY-MANAGED: Debian, Ubuntu, Homebrew), in which case the fix is the venv recipe; whether claude and git are on PATH; the state of set-up. It is written to run on an old Python too, so it can say "too old" instead of crashing.
"""
import os, platform, shutil, sys, sysconfig, tempfile

OK, WARN, FAIL = "ok", "note", "BLOCKS"

VENV_RECIPE = ("make a private Python folder for the pack, once, in your terminal inside the pack folder: python3 -m venv .venv ; then switch it on: "
               "source .venv/bin/activate (Windows: .venv\\Scripts\\activate) ; then python3 -m pip install -r requirements.txt ; then start Claude Code (claude) from that same terminal, "
               "because the safety hooks call python3 and must find the packages")

def externally_managed():
    """True when this Python refuses pip installs outside a virtual environment (Debian, Ubuntu, Homebrew: the EXTERNALLY-MANAGED marker) and no venv is active."""
    if sys.prefix != getattr(sys, "base_prefix", sys.prefix): return False
    try: return os.path.isfile(os.path.join(sysconfig.get_path("stdlib"), "EXTERNALLY-MANAGED"))
    except Exception: return False

def pip_fix(managed):
    """The one line that installs the packages: plain pip, or the venv recipe on a Python that refuses plain pip."""
    return VENV_RECIPE if managed else "run: python3 -m pip install -r requirements.txt"

def tool_checks(which=None):
    """Notes (never blocks: the plugin route needs no git) when claude or git is not on PATH."""
    which = which or shutil.which; out = []
    for tool, why, fix in (("claude", "Claude Code", "install Claude Code from https://claude.com/claude-code, then open a new terminal"),
                           ("git", "git (needed to clone the pack and to update a clone)", "install git from https://git-scm.com, then open a new terminal; the plugin route does not need it")):
        out.append((OK, "%s found" % tool, "") if which(tool) else (WARN, "%s is not on your PATH (%s)" % (tool, why), fix))
    return out

def personal_check(root, cfg):
    """A note when a set-up copy has no personal settings: its drafts and decks would sign with the name in the shared config/company.json
    (the first CSM's, in a team roll-out). Never a block."""
    import json
    try:
        with open(os.path.join(root, "config", "personal.local.json"), encoding="utf-8") as f: mine = ((json.load(f) or {}).get("csm") or {}).get("name")
    except Exception: mine = None
    if mine: return []
    shared = (cfg.get("csm") or {}).get("name") or "not available"
    return [(WARN, "no personal settings here (config/personal.local.json): drafts, decks and the digest sign with the name in the shared company file (%s)" % shared,
             "if that is not you, say /setup personal in Claude Code (your name, address and time zone, about 2 minutes)")]

def team_cap_check(root, run=None):
    """A note when config/team_cap.json (the admin's cap) was edited in this copy: a CSM's own cap can only lower it, so a local edit is the admin's to approve."""
    import subprocess
    run = run or (lambda a: subprocess.run(a, cwd=root, capture_output=True, text=True, timeout=10))
    try:
        if run(["git", "diff", "--quiet", "HEAD", "--", "config/team_cap.json"]).returncode != 1: return []
    except Exception: return []
    return [(WARN, "config/team_cap.json differs from the version your team committed: that file is the admin's spending cap and a local edit is not a CSM's to make",
             "put it back with: git checkout config/team_cap.json (your own, lower cap goes in /profile), or ask your admin to commit the change")]

def checks(version=None, system=None, have=None, root=None, managed=None, which=None):
    """The list of (level, what, fix). Arguments exist so the checks can be tested for any machine."""
    managed = externally_managed() if managed is None else managed
    version = version or sys.version_info[:3]; system = system or platform.system()
    have = have or (lambda mod: _importable(mod)); root = root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = []
    if tuple(version) < (3, 11):
        out.append((FAIL, "Python %d.%d.%d is too old (3.11 or newer is needed)" % tuple(version), "install Python 3.11 or newer from python.org, then run: python3 scripts/doctor.py again"))
    else:
        out.append((OK, "Python %d.%d.%d" % tuple(version), ""))
    for mod, pkg, why in (("cryptography", "cryptography", "signs and checks the gatekeeper's releases"), ("pptx", "python-pptx", "builds decks")):
        if have(mod): out.append((OK, "%s installed" % pkg, ""))
        else: out.append((FAIL, "%s is missing (%s)" % (pkg, why), pip_fix(managed)))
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
    out += tool_checks(which)
    out += team_cap_check(root)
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
            out += personal_check(root, c)
    except Exception:
        out.append((FAIL, "config/company.json is missing or not valid JSON", ("run /csm-agent-pack:update, which puts back any missing file" if plugin else "restore it from the repository: git checkout config/company.json")))
    if os.path.exists(os.path.join(root, "state", "KILL_SWITCH")):
        out.append((FAIL, "the kill switch is on (state/KILL_SWITCH): nothing runs or is written", "a person removes the file state/KILL_SWITCH once the reason it was set is dealt with"))
    try:
        sys.path.insert(0, os.path.join(root, "scripts")); import pause
        pl = pause.line(root)
    except Exception: pl = None
    if pl: out.append((WARN, pl, "say /resume in Claude Code to start scans again"))
    return out

UNATTENDED_RULE = "Bash(python3 scripts/*)"      # the first rule of the unattended allow-list (scripts/unattended.py, read by the schedule recipe too)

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

def schedule_note():
    """(level, what, fix): one standing line for anyone who schedules runs. Read-only; nothing is checked on this computer."""
    return (OK, "if you schedule runs: use a current Claude Code, and check the first run after your clocks change",
            "older Claude Code versions could move a cloud scheduled task by an hour at a clock change (fixed in 2.1.336) or list a cron step over 59 minutes with the wrong interval (fixed in 2.1.334); /schedule shows your run times in your own time zone")

def _importable(mod):
    try:
        __import__(mod); return True
    except Exception:
        return False

def main():
    res = checks() + [allow_list_check(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), schedule_note()]
    for level, what, fix in res:
        print("%-7s %s" % (level.upper() if level == FAIL else level, what))
        if fix: print("        fix: %s" % fix)
    blocked = [r for r in res if r[0] == FAIL]
    paused = [r for r in res if r[0] == WARN and r[1].startswith("Scans are paused")]
    print("\n%s" % (("1 thing blocks a run. Fix it first, then run this again." if len(blocked) == 1 else f"{len(blocked)} things block a run. Fix them in the order shown, then run this again.") if blocked
                    else "No error blocks a run, but scans are paused on purpose (see above); say /resume when you want them back." if paused
                    else "Nothing blocks a run. Next: open this folder in Claude Code and say /setup (or /start with one customer list)."))
    return 1 if blocked else 0

if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Bring a set-up clone of the pack up to the newest version without breaking the CSM's set-up. No model, nothing sent.

Usage: python3 scripts/update_pack.py            what an update would do (same as --check); writes nothing but git's own fetch
       python3 scripts/update_pack.py --check    the same, said plainly
       python3 scripts/update_pack.py --yes      do it (an update that changes safety guard files also needs --guards, after you read the list)

Why this exists: set-up (`setup_interview.py apply`) rewrites tracked files (config/company.json in older copies, and five more config files, the playbooks,
the weekly workflow, and moves the demo's data to demo/). A plain `git pull` then stops, or leaves a JSON conflict nobody can read.
What --yes does, in order, and undoes if any step fails:
  1. Saves everything it is about to touch in state/update_backup/<time>/ (a patch of every local change, copies of the files set-up owns).
  2. Puts the files set-up owns back to the shipped version, so the pull is clean. Your own edits to any other tracked file are set aside
     as a patch and put back after the pull (a conflict is reported, never forced).
  3. Pulls the newest version (fast-forward only).
  4. Refreshes the demo archive in demo/ from the new version, so the "no number moved" check compares against today's demo.
  5. Runs `setup_interview.py apply` again from your saved answers (state/setup/answers.json). Your name, address and exports folder
     are in config/personal.local.json, which git ignores and this never touches.
  6. Shows what changed in the files set-up owns.
Not handled (said plainly, nothing changed): a copy with commits of its own that upstream does not have, a folder that is not a git clone
(a plugin folder updates with /csm-agent-pack:update), a pending kill switch. A copy that was never set up just pulls.
The long-term fix (set-up writing config/company.local.json over untouched shipped files, so nothing needs re-applying) is not built yet.
"""
import json, shutil, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
from common import ROOT, flag
from common import plural as count_noun

# The files `setup_interview.py apply` writes in a git clone: set-up owns them, so an update takes the shipped version and applies again.
APPLY_FILES = ["config/company.json", "config/market.json", "config/voice.md", "config/resources.json", "config/data_contract.json",
               "config/adapters.json", "config/deck_theme.json", ".github/workflows/sentinel-weekly.yml",
               "docs/SETUP_GUIDE.md"]   # apply regenerates the guide from your answers (WI-51)
APPLY_DIRS = ["playbooks"]          # generated pitch and renewal playbooks are added; the demo's own unused ones are removed

def git(*a, check=False):
    r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode: raise RuntimeError(f"git {' '.join(a)}: {(r.stderr or r.stdout).strip()[:400]}")
    return r

def owned_dirs():
    import setup_interview as si
    return APPLY_DIRS + list(si.TRACKED_DEMO)

def is_owned(path):
    return path in APPLY_FILES or any(path == d or path.startswith(d + "/") for d in owned_dirs())

GUARDED = {"config/do_not_contact.json": "who may never be contacted: a change here can allow or block outreach",
           "config/permissions.json": "what agents may do outside this folder: a change can widen access to mail, calendar or chat",
           "config/compliance.json": "country and consent rules for sending: a change can alter what may be sent where",
           "config/csm_identity.json": "the address the safety guard trusts until you confirm your own: a change can change who counts as you",
           ".claude/settings.json": "wires the safety hooks: a change can switch a guard on or off",
           "plugin/hooks.json": "wires the plugin's safety hooks: a change can switch a guard on or off"}

def guard_note(path):
    if path in GUARDED: return GUARDED[path]
    if path.startswith(".claude/hooks/") or path.startswith("plugin/guards/"): return "a safety guard script: a change alters what an agent may read, write or send"
    return None

def is_demo_data(path):
    import setup_interview as si
    return any(path == d or path.startswith(d + "/") for d in si.TRACKED_DEMO)

def local_changes():
    """[(status, path)] of tracked files that differ from HEAD (untracked files are never in the way of a pull unless upstream adds the same name)."""
    out = []
    for line in git("status", "--porcelain", "--untracked-files=no", "-z").stdout.split("\0"):
        if len(line) > 3: out.append((line[:2], line[3:]))
    return out

def upstream_ref():
    r = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if r.returncode == 0: return r.stdout.strip()
    b = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    return f"origin/{b}" if b and b != "HEAD" else None

def plan():
    """The facts an update rests on, or ('stop', plain reason)."""
    if (ROOT / "state/KILL_SWITCH").exists(): return "stop", "state/KILL_SWITCH exists. Nothing was changed."
    if git("rev-parse", "--show-toplevel").returncode or Path(git("rev-parse", "--show-toplevel").stdout.strip()).resolve() != ROOT.resolve():
        return "stop", "This folder is not a git clone of the pack, so there is nothing to pull. A folder set up from the plugin updates with /csm-agent-pack:update."
    up = upstream_ref()
    if not up: return "stop", "This copy has no upstream branch to update from (no remote is set). Nothing was changed."
    f = git("fetch", "--quiet", up.split("/")[0])
    if f.returncode: return "stop", f"Could not reach the pack's repository ({(f.stderr or f.stdout).strip()[:200]}). Check your connection and run this again. Nothing was changed."
    if git("rev-parse", "--verify", "-q", up).returncode: return "stop", f"{up} was not found after fetching. Nothing was changed."
    ahead = int(git("rev-list", "--count", f"{up}..HEAD").stdout.strip() or 0)
    behind = int(git("rev-list", "--count", f"HEAD..{up}").stdout.strip() or 0)
    if ahead:
        return "stop", (f"This copy has {count_noun(ahead, 'commit')} of its own that the pack's repository does not have, so it cannot be moved forward in one safe step. Nothing was changed. "
                        "Ask whoever looks after your copy to merge them, or keep a copy without local commits (set-up files stay uncommitted).")
    changes = local_changes()
    demo_gone = [p for s, p in changes if is_demo_data(p) and s[0] == "D" or (is_demo_data(p) and s.strip() == "D")]    # demo data set-up moved out of the working copy
    hidden = [p for p in demo_gone if not (ROOT / p).exists()]       # absent, so safe to bring back for the pull
    set_up_own = lambda p: p in APPLY_FILES or any(p.startswith(d + "/") for d in APPLY_DIRS)
    mine = [p for s, p in changes if not set_up_own(p) and p not in demo_gone]
    owned = [p for s, p in changes if set_up_own(p)]
    up_files = git("diff", "--name-only", "HEAD", up).stdout.split()
    added = git("diff", "--name-only", "--diff-filter=A", "HEAD", up).stdout.split()
    touched_demo = {p for s, p in changes if is_demo_data(p)}
    in_way = [f for f in added if (ROOT / f).exists()] + [f for f in up_files if f in touched_demo and (ROOT / f).exists() and f not in added]
    if in_way:
        return "stop", ("A file of yours is in the way of a new file in the update: " + ", ".join(in_way[:8]) + ". Nothing was changed. Rename or move your file, then run this again.")
    guards = [(f, guard_note(f)) for f in up_files if guard_note(f)]
    st = {}
    try: st = json.loads((ROOT / "state/setup/status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): pass
    answers = (ROOT / "state/setup/answers.json").is_file() and bool(st.get("applied_at"))
    return "ok", {"up": up, "behind": behind, "mine": mine, "owned": owned, "hidden": [f for f in hidden if f in up_files], "added": added, "guards": guards, "up_files": up_files, "answers": answers,
                  "log": git("log", "--oneline", "-n", "10", f"HEAD..{up}").stdout.strip().splitlines()}

def say_plan(p):
    print(f"{count_noun(p['behind'], 'newer change')} {'is' if p['behind'] == 1 else 'are'} available from {p['up']}." if p["behind"] else f"Already up to date with {p['up']}.")
    for l in p["log"]: print(f"  {l}")
    if p["behind"] > len(p["log"]): print(f"  ... and {p['behind'] - len(p['log'])} more")
    take = [f for f in p["up_files"] if is_owned(f)]
    if p["answers"]:
        print(f"Set-up was applied here. Update will take the shipped version of the files set-up writes ({len(take)} of them changed upstream) and apply your saved answers again.")
    else:
        print("Set-up was not applied here (no saved answers), so the update is a plain pull.")
    if p["mine"]: print("Your own edits to these files are kept (set aside, then put back; a conflict is reported, never forced): " + ", ".join(p["mine"][:12]) + (" ..." if len(p["mine"]) > 12 else ""))
    if p["guards"]:
        print("\nThe update changes SAFETY GUARD files. Read each line before you say yes:")
        for f, n in p["guards"]: print(f"  {f}: {n}")
        print("These files decide what an agent may read, write or send. Nothing changes them until you run --yes --guards.\n")
    print("Your name, address and exports folder (config/personal.local.json), your answers and your customers' data are not touched.")

def snapshot(stamp):
    d = ROOT / "state/update_backup" / stamp; d.mkdir(parents=True, exist_ok=True)
    (d / "all-local-changes.patch").write_text(git("diff", "--binary", "HEAD").stdout, encoding="utf-8")
    try: shutil.copy2(Path(git("rev-parse", "--path-format=absolute", "--git-path", "index").stdout.strip()), d / "index.before")
    except OSError: pass
    (d / "untracked-before.txt").write_text(git("ls-files", "--others", "--exclude-standard").stdout, encoding="utf-8")
    for rel in APPLY_FILES + ["config/company.local.json", "config/personal.local.json", "state/setup/answers.json", "state/setup/status.json", "demo/MANIFEST.json"]:
        s = ROOT / rel
        if s.is_file(): (d / "files" / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(s, d / "files" / rel)
    if (ROOT / "demo/config").is_dir(): shutil.copytree(ROOT / "demo/config", d / "demo-config-before", dirs_exist_ok=True)
    return d

def refresh_demo(sha, hide):
    """Refresh the demo archive in demo/ only, and take the demo's data files back out of the working tree: exactly the files in `hide` (files that were
    absent before the update, or are new upstream), never anything else. Nothing outside demo/ is deleted except those files."""
    import setup_interview as si
    if not (si.DEMO / "config/company.json").is_file(): return []
    man = si.rj(si.DEMO / "MANIFEST.json", {}) or {}
    shutil.rmtree(si.DEMO / "config", ignore_errors=True)
    si.export_from_commit(sha, ["config", ".gitignore"], si.DEMO)
    (si.DEMO / "config/company_answers.json").unlink(missing_ok=True)
    out = ["demo/config refreshed from the new version"]
    for f in hide:
        si.export_from_commit(sha, [f], si.DEMO)
        t = ROOT / f
        if t.is_file(): t.unlink()
        git("rm", "--cached", "--quiet", "--ignore-unmatch", "--", f)
    man["commit"] = sha; man["snapshot_on"] = si.now(); man["source"] = f"git commit {sha} (refreshed by update_pack.py)"; si.wj(si.DEMO / "MANIFEST.json", man)
    if hide: out.append(f"{count_noun(len(hide), 'demo data file')} kept in demo/ and out of your working copy; your own files in the same folders were not touched")
    return out

def rollback(old_head, backup, why, p=None):
    """Put everything back without ever overwriting the CSM's untracked files: files the update changed are checked out from the old version one by one
    (demo data files the CSM has a file for are never touched), files it added are removed, the saved index and the saved patches of the CSM's own and
    set-up's tracked changes are put back, set-up's files and the demo archive come from the backup, and only new untracked files under playbooks/,
    config/ and .github/ are removed. Run output (signals, data, site, state) is never touched."""
    p = p or {}; cur = git("rev-parse", "HEAD").stdout.strip()
    if cur != old_head:
        changed = git("diff", "--name-only", "--no-renames", old_head, cur).stdout.split()
        git("reset", "--soft", "--quiet", old_head)
        for f in changed:
            if git("cat-file", "-e", f"{old_head}:{f}").returncode:
                if (ROOT / f).is_file(): (ROOT / f).unlink()           # added by the update
            elif is_demo_data(f):
                if f in p.get("hidden", []) and (ROOT / f).is_file(): (ROOT / f).unlink()
            else: git("checkout", "--quiet", old_head, "--", f)
    for f in p.get("hidden", []):
        if (ROOT / f).is_file(): (ROOT / f).unlink()           # absent before the update, brought back only for the pull
    idx = backup / "index.before"
    if idx.is_file(): shutil.copy2(idx, Path(git("rev-parse", "--path-format=absolute", "--git-path", "index").stdout.strip()))
    bad = []
    for name in ("owned.patch", "own-edits.patch", "own-guard-edits.patch"):
        pf = backup / name
        if pf.is_file() and pf.read_text(encoding="utf-8").strip() and git("apply", "--binary", "--whitespace=nowarn", str(pf)).returncode: bad.append(name)
    before = set((backup / "untracked-before.txt").read_text(encoding="utf-8").split("\n"))
    for f in git("ls-files", "--others", "--exclude-standard").stdout.split("\n"):
        if f and f not in before and f.split("/")[0] in ("playbooks", "config", ".github") and (ROOT / f).is_file(): (ROOT / f).unlink()
    for src in sorted((backup / "files").rglob("*")):
        if src.is_file(): rel = src.relative_to(backup / "files"); (ROOT / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, ROOT / rel)
    if (backup / "demo-config-before").is_dir():
        shutil.rmtree(ROOT / "demo/config", ignore_errors=True); shutil.copytree(backup / "demo-config-before", ROOT / "demo/config")
    print(f"STOP: {why}\nEverything was put back as it was before the update" + ("" if not bad else f" EXCEPT that these saved changes did not re-apply cleanly: {', '.join(bad)} in {backup}") + f". Backup: {backup}")

def do_update(p):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"); backup = snapshot(stamp)
    old_head = git("rev-parse", "HEAD").stdout.strip(); up_sha = git("rev-parse", p["up"]).stdout.strip()
    stay = [f for f in p["mine"] if is_demo_data(f)]      # a CSM export that has a demo file's name: never checked out, never deleted; the pull refuses (and rolls back) if upstream changes it
    mine = [f for f in p["mine"] if f not in stay]
    guarded_mine = [f for f in mine if guard_note(f)]; other_mine = [f for f in mine if f not in guarded_mine]
    gpatch, mpatch = backup / "own-guard-edits.patch", backup / "own-edits.patch"
    (backup / "owned.patch").write_text(git("diff", "--binary", "HEAD", "--", *p["owned"]).stdout if p["owned"] else "", encoding="utf-8")
    gpatch.write_text(git("diff", "--binary", "HEAD", "--", *guarded_mine).stdout if guarded_mine else "", encoding="utf-8")
    mpatch.write_text(git("diff", "--binary", "HEAD", "--", *other_mine).stdout if other_mine else "", encoding="utf-8")
    # only set-up's own files, the demo data it moved out (absent now) and the CSM's edited tracked files are put at the shipped version; nothing else is checked out
    reset = [f for f in p["owned"] + p["hidden"] + mine if git("cat-file", "-e", f"HEAD:{f}").returncode == 0]
    if reset: git("checkout", "--quiet", "HEAD", "--", *reset)
    r = git("merge", "--ff-only", "--quiet", p["up"])
    if r.returncode: return rollback(old_head, backup, p=p, why=f"the pull did not go through ({(r.stderr or r.stdout).strip()[:300]})") or 1
    def put_back(patch, files):
        """Apply a saved patch of the CSM's own edits; on a conflict undo the attempt and say False (nothing half-merged is left)."""
        if git("apply", "--3way", str(patch)).returncode:
            git("reset", "--quiet", "--", *files); git("checkout", "--quiet", "--", *files); return False
        git("reset", "--quiet", "--", *files); return True
    lines = []; kept_msg = ""
    if guarded_mine and not put_back(gpatch, guarded_mine):
        return rollback(old_head, backup, p=p, why=f"your own edits to safety guard files ({', '.join(guarded_mine)}) conflict with the new version. Ask whoever owns those files to merge them, then run this again") or 1
    if other_mine and mpatch.read_text(encoding="utf-8").strip():
        if not put_back(mpatch, other_mine):
            kept_msg = f"Your own edits to {', '.join(other_mine[:6])} conflict with the new version, so they were NOT put back. They are saved in {mpatch}; nothing is lost."
        else: kept_msg = f"Your own edits to {count_noun(len(mine), 'file')} were put back."
    elif guarded_mine: kept_msg = f"Your own edits to {count_noun(len(mine), 'file')} were put back."
    if p["answers"]:
        hide = list(dict.fromkeys(p["hidden"] + [a for a in p["added"] if is_demo_data(a)]))
        try: lines += refresh_demo(up_sha, hide)
        except Exception as e: return rollback(old_head, backup, p=p, why=f"the demo archive could not be refreshed ({e})") or 1
        r = subprocess.run([sys.executable, str(ROOT / "scripts/setup_interview.py"), "apply"], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-8:])
            return rollback(old_head, backup, p=p, why="applying your saved answers to the new version stopped:\n" + tail) or 1
        lines.append("your saved answers were applied again (setup_interview.py apply)")
    print(f"Updated: {old_head[:7]} -> {up_sha[:7]} ({count_noun(p['behind'], 'change')}). Backup of everything touched: {backup}")
    for l in lines: print(f"  {l}")
    if kept_msg: print("  " + kept_msg)
    if p["guards"]: print("  Safety guard files changed by this update: " + ", ".join(f for f, n in p["guards"]) + ". Check them with python3 scripts/guard_check.py.")
    print("What changed in the files set-up owns, compared with before the update:")
    for rel in APPLY_FILES:
        b, n = backup / "files" / rel, ROOT / rel
        if not b.is_file() and not n.is_file(): continue
        same = b.is_file() and n.is_file() and b.read_bytes() == n.read_bytes()
        print(f"  {rel}: {'unchanged' if same else 'changed (new shipped settings merged with your answers)' if b.is_file() else 'new'}")
    shown = [f for f in git("diff", "--name-only", old_head, up_sha).stdout.split() if not is_owned(f)][:15]
    if shown: print("Other files the new version changed: " + ", ".join(shown))
    print("Next: python3 scripts/doctor.py, then /today. If anything looks wrong, the backup folder above holds your previous files and a patch of every local change.")
    return 0

def main(argv):
    if "--help" in argv or "-h" in argv: print(__doc__); return 0
    kind, p = plan()
    if kind == "stop": print("STOP: " + p); return 1
    say_plan(p)
    if "--yes" not in argv:
        print(("\nNothing was changed. To update: python3 scripts/update_pack.py --yes" + (" --guards" if p["guards"] else "")) if p["behind"] else "\nNothing to do.")
        return 0
    if not p["behind"]: print("\nNothing to do."); return 0
    if p["guards"] and "--guards" not in argv:
        print("STOP: this update changes safety guard files (listed above). Nothing was changed. Read the list, then run: python3 scripts/update_pack.py --yes --guards"); return 1
    print()
    return do_update(p)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

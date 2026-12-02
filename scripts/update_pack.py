#!/usr/bin/env python3
"""Bring a set-up clone of the pack up to the newest version without breaking the CSM's set-up. No model, nothing sent.

Usage: python3 scripts/update_pack.py            what an update would do (same as --check); writes nothing but git's own fetch
       python3 scripts/update_pack.py --check    the same, said plainly
       python3 scripts/update_pack.py --yes      do it

Why this exists: set-up (`setup_interview.py apply`) rewrites tracked files (config/company.json and five more config files, the playbooks,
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

# The files `setup_interview.py apply` writes in a git clone: set-up owns them, so an update takes the shipped version and applies again.
APPLY_FILES = ["config/company.json", "config/market.json", "config/voice.md", "config/resources.json", "config/data_contract.json",
               "config/adapters.json", "config/deck_theme.json", ".github/workflows/sentinel-weekly.yml"]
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
        return "stop", (f"This copy has {ahead} commit(s) of its own that the pack's repository does not have, so it cannot be moved forward in one safe step. Nothing was changed. "
                        "Ask whoever looks after your copy to merge them, or keep a copy without local commits (set-up files stay uncommitted).")
    changes = local_changes(); mine = [p for s, p in changes if not is_owned(p)]; owned = [p for s, p in changes if is_owned(p)]
    up_files = git("diff", "--name-only", "HEAD", up).stdout.split()
    st = {}
    try: st = json.loads((ROOT / "state/setup/status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): pass
    answers = (ROOT / "state/setup/answers.json").is_file() and bool(st.get("applied_at"))
    return "ok", {"up": up, "behind": behind, "mine": mine, "owned": owned, "up_files": up_files, "answers": answers,
                  "log": git("log", "--oneline", "-n", "10", f"HEAD..{up}").stdout.strip().splitlines()}

def say_plan(p):
    print(f"{p['behind']} newer change(s) are available from {p['up']}." if p["behind"] else f"Already up to date with {p['up']}.")
    for l in p["log"]: print(f"  {l}")
    if p["behind"] > len(p["log"]): print(f"  ... and {p['behind'] - len(p['log'])} more")
    take = [f for f in p["up_files"] if is_owned(f)]
    if p["answers"]:
        print(f"Set-up was applied here. Update will take the shipped version of the files set-up writes ({len(take)} of them changed upstream) and apply your saved answers again.")
    else:
        print("Set-up was not applied here (no saved answers), so the update is a plain pull.")
    if p["mine"]: print("Your own edits to these files are kept (set aside, then put back; a conflict is reported, never forced): " + ", ".join(p["mine"][:12]) + (" ..." if len(p["mine"]) > 12 else ""))
    print("Your name, address and exports folder (config/personal.local.json), your answers and your customers' data are not touched.")

def snapshot(stamp):
    d = ROOT / "state/update_backup" / stamp; d.mkdir(parents=True, exist_ok=True)
    (d / "all-local-changes.patch").write_text(git("diff", "--binary", "HEAD").stdout, encoding="utf-8")
    for rel in APPLY_FILES + ["config/personal.local.json"]:
        s = ROOT / rel
        if s.is_file(): (d / "files" / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(s, d / "files" / rel)
    for k in ("state/setup/answers.json", "state/setup/status.json", "demo/MANIFEST.json"):
        s = ROOT / k
        if s.is_file(): (d / "files" / k).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(s, d / "files" / k)
    return d

def refresh_demo(sha):
    """Put the new shipped demo in demo/ and take the demo's tracked data out of the working tree again, as set-up did the first time."""
    import setup_interview as si
    man = si.rj(si.DEMO / "MANIFEST.json", {}) or {}
    if not (si.DEMO / "config/company.json").is_file(): return []
    out = []
    shutil.rmtree(si.DEMO / "config", ignore_errors=True)
    si.export_from_commit(sha, ["config", ".gitignore"], si.DEMO)
    (si.DEMO / "config/company_answers.json").unlink(missing_ok=True)
    out.append("demo/config refreshed from the new version")
    inbox = None
    try:
        con = (si.values().get("connect") or {})
        if con.get("status") == "done" and con.get("inbox"): inbox = (Path(con["inbox"]) if Path(con["inbox"]).is_absolute() else ROOT / con["inbox"]).resolve()
    except Exception: pass
    for rel in man.get("tracked") or []:
        if rel not in si.TRACKED_DEMO: continue
        old = si.DEMO / rel
        if old.exists(): shutil.rmtree(old) if old.is_dir() else old.unlink()
        si.export_from_commit(sha, [rel], si.DEMO)
        src = ROOT / rel
        if not src.exists(): continue
        if inbox is not None and src.resolve() == inbox:
            for f in sorted(q for q in src.rglob("*") if q.is_file()):
                if si._same_file(f, si.DEMO / rel / f.relative_to(src)): f.unlink()
        else:
            shutil.rmtree(src) if src.is_dir() else src.unlink()
    man["commit"] = sha; man["snapshot_on"] = si.now(); man["source"] = f"git commit {sha} (refreshed by update_pack.py)"; si.wj(si.DEMO / "MANIFEST.json", man)
    out.append("the demo's tracked data taken out of your working copy again (kept in demo/)")
    return out

def rollback(old_head, backup, why):
    git("reset", "--hard", "--quiet", old_head)
    r = git("apply", "--binary", "--whitespace=nowarn", str(backup / "all-local-changes.patch"))
    for k in ("demo/MANIFEST.json",):
        s = backup / "files" / k
        if s.is_file(): shutil.copy2(s, ROOT / k)
    print(f"STOP: {why}\nEverything was put back as it was before the update" + ("" if r.returncode == 0 else f" EXCEPT that the saved changes did not re-apply cleanly; they are in {backup / 'all-local-changes.patch'}") + f". Backup: {backup}")

def do_update(p):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"); backup = snapshot(stamp)
    old_head = git("rev-parse", "HEAD").stdout.strip(); up_sha = git("rev-parse", p["up"]).stdout.strip()
    # your own edits, set aside as a patch; set-up's files put back to the shipped version
    mine_patch = backup / "own-edits.patch"
    mine_patch.write_text(git("diff", "--binary", "HEAD", "--", *p["mine"]).stdout if p["mine"] else "", encoding="utf-8")
    git("checkout", "--quiet", "HEAD", "--", ".")
    r = git("merge", "--ff-only", "--quiet", p["up"])
    if r.returncode: return rollback(old_head, backup, f"the pull did not go through ({(r.stderr or r.stdout).strip()[:300]})") or 1
    lines = []
    kept_msg = ""
    if p["mine"] and mine_patch.read_text(encoding="utf-8").strip():
        chk = git("apply", "--3way", "--check", str(mine_patch))
        if chk.returncode:
            kept_msg = f"Your own edits to {', '.join(p['mine'][:6])} conflict with the new version, so they were NOT put back. They are saved in {mine_patch}; nothing is lost."
        else:
            git("apply", "--3way", str(mine_patch)); git("reset", "--quiet"); kept_msg = f"Your own edits to {len(p['mine'])} file(s) were put back."
    if p["answers"]:
        try: lines += refresh_demo(up_sha)
        except Exception as e: return rollback(old_head, backup, f"the demo archive could not be refreshed ({e})") or 1
        r = subprocess.run([sys.executable, str(ROOT / "scripts/setup_interview.py"), "apply"], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-8:])
            return rollback(old_head, backup, "applying your saved answers to the new version stopped:\n" + tail) or 1
        lines.append("your saved answers were applied again (setup_interview.py apply)")
    print(f"Updated: {old_head[:7]} -> {up_sha[:7]} ({p['behind']} change(s)). Backup of everything touched: {backup}")
    for l in lines: print(f"  {l}")
    if kept_msg: print("  " + kept_msg)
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
        print("\nNothing was changed. To update: python3 scripts/update_pack.py --yes" if p["behind"] else "\nNothing to do.")
        return 0
    if not p["behind"]: print("\nNothing to do."); return 0
    print()
    return do_update(p)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

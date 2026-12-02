#!/usr/bin/env python3
"""The CSM's commands for the history store (docs/HISTORY.md section 4).

  python3 scripts/history.py status            the opening disclosure while no choice is made; else what is stored
  python3 scripts/history.py clear-demo        moves the demo's history store aside (only a store tagged with the demo profile)
  python3 scripts/history.py choose folder <abs path> | choose runtime_branch
  python3 scripts/history.py prune [--dry]     retention and thinning; lists what it removed        (a person, with a one-time code)
  python3 scripts/history.py forget --account <id> | --contact <email>                               (a person, with a one-time code)
  python3 scripts/history.py replace --date <d> [inbox]   drop that date's snapshot points and re-absorb  (a person, with a one-time code)
  python3 scripts/history.py export [dir]      the store as CSV, one file per series
  python3 scripts/history.py adopt             a store started before set-up was applied (tagged with the demo profile) and
                                               holding none of the demo's accounts: tag it with this copy's profile. Today the demo refuses
                                               choose folder, so such a store comes from an older copy or from runtime_branch.

prune, forget and replace (and choose ... --start-empty, which leaves a store behind) are a person's call: they need the person's one-time code
(scripts/person_gate.py): run the command yourself in your own terminal window (not through Claude); it shows a code there; run it again with --code <code>. prune --dry
changes nothing and needs no code. (The old --i-am-the-csm flag and the terminal check are gone: any session could pass them. UAT EC Top 2.)
"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path
from common import ROOT, today, flag, parse_date, company
from common import plural as count_noun
import history_store as hs
import person_gate

CODE = None      # the --code given on the command line (main() takes it out of the arguments)

def person_only(args, what):
    """The person's one-time code for exactly this command (its arguments), or exit with how to get one."""
    clean = [a for a in args]
    action = f"history:{what}:" + " ".join(clean)
    person_gate.require(action, f"history {what} {' '.join(clean)}".strip() + " (it changes what the history keeps)", f"python3 scripts/history.py {what} {' '.join(clean)}".strip(), CODE)

def inside_repo(p):
    p = Path(p).resolve()
    return p == ROOT or ROOT in p.parents

def write_config(update):
    f = ROOT / hs.CONFIG; cfg = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else dict(hs.DEFAULTS)
    cfg.update({k: v for k, v in update.items() if k != "store"}); cfg["store"] = {**cfg.get("store", {}), **update.get("store", {})}; cfg["store"].pop("started_on", None)   # a new choice starts a new store
    f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")

def cmd_status():
    s = hs.status()
    if hs.mode() == "unset" and demo_profile():
        print("DEMO: this copy is still the demo, so there is no history choice to make now. You choose where your own history is kept after /setup."); return
    if hs.mode() == "unset": print(hs.DISCLOSURE)
    print(f"History: {'on' if s['enabled'] else 'off'}; store mode {s['mode']}; folder {s['root']}")
    if not s["exists"]: print("Nothing stored yet. The next ingest with history on starts the store."); return
    print(f"Profile {s['profile']}; {s['accounts']} accounts; {s['ingests']} ingests logged; size {s['size_bytes']} bytes")
    for k, v in s["series"].items():
        print(f"  {k:11} first {v['first'] or 'n/a'}  last {v['last'] or 'n/a'}  points {v['points']}  gaps {v['gaps']}")
    print("  events: " + ", ".join(f"{k} {n}" for k, n in s["events"].items()) + f"; [AI] rows excluded {s['ai_tagged_excluded']}")
    print(f"  restatements logged: {s['restatements']}")
    for r in s["recent_restatements"]:
        print(f"    {r['on']} {r['account']} {r['date']} {r['field']}: {r['old']} -> {r['new']}")
    if s["prunes"]: print(f"  prunes: {len(s['prunes'])}, last on {s['prunes'][-1]['date']}")
    if s["forgets"]: print(f"  forgets: {len(s['forgets'])} (account id and date only)")

def move_check(new_root, args):
    """A change of place when the current store holds accounts: refuse unless --copy or --start-empty. Returns True when copied."""
    cur = hs.configured_root(); n, first, last = hs.store_summary(cur)
    if not n or Path(new_root).resolve() == cur.resolve(): return False
    if "--start-empty" in args:
        person_only(["--start-empty", str(new_root)], "choose")          # leaving a store behind is the person's call
        return False
    if "--copy" not in args:
        sys.exit(f"REFUSED: the current history store at {cur} holds {n} accounts, dates {first} to {last}. Changing where history lives would leave it behind. "
                 "Two ways forward: add --copy to move it (copy the store to the new place, check it, then switch; the old copy is left for you to delete), "
                 "or add --start-empty to switch and start a new empty store.")
    new_root = Path(new_root)
    if hs.store_summary(new_root)[0]: sys.exit(f"REFUSED: {new_root} already holds a history store; choose an empty place for --copy.")
    new_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(cur, new_root, dirs_exist_ok=True)
    if hs.store_summary(new_root) != (n, first, last): sys.exit(f"REFUSED: the copy at {new_root} did not match the original; nothing was switched. The old store at {cur} is untouched.")
    print(f"Copied {n} accounts ({first} to {last}) to {new_root} and checked them. The old copy at {cur} is left for you to delete.")
    return True

DEMO_REFUSAL = ("REFUSED: this copy is still the demo (the fictional {company} data), so no folder is chosen now. A folder chosen while exploring the demo fills "
                "with the demo's accounts and would then block your own history after set-up. The demo needs no choice: its history is off, or, if you turn "
                "it on with python3 scripts/history.py choose runtime_branch, it stays in data/history inside this copy, which git ignores, and you can delete "
                "it at any time. Choose your own folder after /setup has applied your company: python3 scripts/history.py choose folder <full path>.")

def demo_profile():
    return (company() or {}).get("profile") == "dummy"

def cmd_choose(args):
    what = args[0] if args else ""
    if what == "folder" and demo_profile() and "--in-demo" not in args:      # --in-demo: the checks only (tests/test_history_store.py); no prompt names it
        sys.exit(DEMO_REFUSAL.format(company=(company() or {}).get("company") or "demo"))
    args = [a for a in args if a != "--in-demo"]
    if what == "folder":
        if len(args) < 2 or not Path(args[1]).is_absolute(): sys.exit("choose folder needs a full path (absolute), for example /Users/you/CSM-history")
        p = Path(args[1])
        if inside_repo(p): sys.exit(f"REFUSED: {p} is inside the repository. A folder inside it can end up in git; choose a folder outside it, or use runtime_branch.")
        move_check(p.resolve(), args[2:])
        made = not p.exists()
        p.mkdir(parents=True, exist_ok=True)
        write_config({"enabled": True, "store": {"mode": "folder", "path": str(p.resolve()), "chosen_on": today().isoformat()}})
        print(f"History is on. Folder: {p.resolve()}" + (f" (created {p.resolve()})" if made else "") +
              "\nThe data never enters git; deleting the folder deletes it. Run python3 scripts/ingest.py to start the store.")
    elif what == "runtime_branch":
        move_check(ROOT / "data/history", args[1:])
        write_config({"enabled": True, "store": {"mode": "runtime_branch", "path": "data/history", "chosen_on": today().isoformat()}})
        print("History is on. Store: data/history/ (git-ignored on code branches; add it only on the private runtime branch with git add -f).\n"
              "Remember: a record deleted later stays in older commits of that branch.")
    else: sys.exit("usage: history.py choose folder <abs path> | choose runtime_branch")

def adopt_store(demo_ids=()):
    """A store started while this copy still had the demo profile (ingest run on the CSM's own exports before set-up was
    applied) is tagged with the profile config/company.json now has, so the next ingest does not stop. Only when it holds
    none of the demo's accounts: a store holding the demo's history is left as it is, and the way forward is said.
    Returns (True adopted | False left | None nothing to do, plain message). Deletes nothing."""
    root = hs.configured_root(); mf = root / "manifest.json"
    if not mf.is_file(): return None, "no history store yet"
    m = json.loads(mf.read_text(encoding="utf-8")); prof = (hs.company() or {}).get("profile")
    if m.get("profile") in (None, prof): return None, f"the store at {root} already belongs to profile {prof}"
    ids = {p.stem for p in (root / "accounts").glob("*.json")} if (root / "accounts").is_dir() else set()
    demo = sorted(i for i in ids if i in set(demo_ids) or i.upper().endswith("DUMMY"))
    if m.get("profile") != "dummy" or demo:
        return False, (f"the store at {root} holds {'the demo' if demo else 'profile ' + str(m.get('profile'))}'s history ({len(ids)} accounts), not yours. "
                       f"It was left as it is. Start yours in a new folder: python3 scripts/history.py choose folder <another full path> --start-empty")
    m["profile"] = prof
    m.setdefault("adoptions", []).append({"date": today().isoformat(), "from": "dummy", "to": prof, "accounts": len(ids),
                                          "why": "started from the CSM's own exports before set-up was applied"})
    hs._write(mf, m)
    return True, (f"the store at {root} was started before set-up was applied (tagged with the demo profile); it holds {len(ids)} of your own "
                  f"accounts and none of the demo's, so it now belongs to profile {prof}. Nothing was deleted.")

def cmd_prune(args):
    if "--dry" not in args: person_only(args, "prune")
    r = hs.prune(dry="--dry" in args)
    print(("Would remove" if "--dry" in args else "Removed") + f": {r['series_expired']} expired series points, {r['series_thinned']} thinned (weekly after the thin date), {r['events_expired']} expired events")
    for aid, n in sorted(r["accounts"].items()): print(f"  {aid}: {n['expired']} expired, {n['thinned']} thinned, {n['events']} events")

RUN_OUTPUT_DIRS = ("data/accounts", "data/metrics", "data/memory", "data/trends", "signals", "state", "actions", "drafts", "decks", "outbox", "site", "reviews")
TOMBSTONES = "state/forgotten_accounts.json"

def forget_run_output(aid, name):
    """After the store is cleared (WI-19): delete the run-output files whose own name carries the account id (the record, metrics, memory and
    trend files, drafts, decks, per-account state), list the shared files that still name the account (a signal file or the board holds many
    accounts), keep a tombstone (id and date only), and say whether the CSM's exports still hold it. Returns (deleted, remaining, in_exports)."""
    deleted, remaining = [], []
    idrx = re.compile(r"(?<![A-Za-z0-9])" + re.escape(aid) + r"(?![A-Za-z0-9])")      # the whole id, never a piece of a longer one ("DUMMY" is not "001TR0001DUMMY")
    for d in RUN_OUTPUT_DIRS:
        base = ROOT / d
        if not base.is_dir(): continue
        for f in sorted(base.rglob("*")):
            if not f.is_file() or f.name == "forgotten_accounts.json": continue
            rel = f.relative_to(ROOT).as_posix()
            if idrx.search(f.name):
                f.unlink(); deleted.append(rel); continue
            try: txt = f.read_text(encoding="utf-8", errors="ignore")
            except OSError: continue
            if idrx.search(txt) or (name and name in txt): remaining.append(rel)
    tf = ROOT / TOMBSTONES
    tomb = json.loads(tf.read_text(encoding="utf-8")) if tf.is_file() else {}
    tomb[aid] = {"date": today().isoformat()}
    tf.parent.mkdir(parents=True, exist_ok=True); tf.write_text(json.dumps(tomb, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    from common import default_inbox
    in_exports = []
    ib = default_inbox()
    if ib.is_dir():
        for f in sorted(ib.rglob("*")):
            if not f.is_file(): continue
            try: txt = f.read_text(encoding="utf-8", errors="ignore")
            except OSError: continue
            if idrx.search(txt) or (name and name in txt): in_exports.append(str(f.relative_to(ib)))
    return deleted, remaining, in_exports

def cmd_forget(args):
    person_only(args, "forget")
    acc, con = flag(args, "--account"), flag(args, "--contact")
    if bool(acc) == bool(con): sys.exit("usage: history.py forget --account <id> | --contact <email>")
    name = None
    if acc:
        rf = ROOT / "data/accounts" / f"{acc}.json"
        try: name = json.loads(rf.read_text(encoding="utf-8")).get("name") if rf.is_file() else None
        except ValueError: name = None
    if acc and not (ROOT / "data/accounts" / f"{acc}.json").is_file() and not hs._acct_path(acc).is_file():
        sys.exit(f"REFUSED: {acc} is not an account id in data/accounts or in the history store, so nothing was deleted. Use the full account id exactly as it appears in your exports.")
    r = hs.forget(account=acc, contact=con)
    if not r["accounts_removed"] and not r["event_rows_removed"]:
        print(f"{acc or con} is not in the store: nothing removed")
    else:
        print(f"Removed {count_noun(r['accounts_removed'], 'account file')} and {count_noun(r['event_rows_removed'], 'event row')} from the store. The manifest keeps the account id and the date only.")
    if con: print("Note: the contact is also held in the account records and exports of the CSM's own tools; this command removes only the history store's rows.")
    if acc:
        deleted, remaining, in_exports = forget_run_output(acc, name)
        print(f"Also deleted {count_noun(len(deleted), 'run-output file')} named for the account" + (": " + ", ".join(deleted[:12]) + (" ..." if len(deleted) > 12 else "") if deleted else "") + ".")
        if remaining: print(f"Still naming the account ({count_noun(len(remaining), 'shared file')}, rebuilt by the next scan or edited by hand): " + ", ".join(remaining[:12]) + (" ..." if len(remaining) > 12 else ""))
        else: print("No other run-output file names the account.")
        print(f"Tombstone kept in {TOMBSTONES} (account id and date only).")
        if in_exports: print(f"WARNING: the account is still in your exports ({', '.join(in_exports[:5])}). The next ingest would add it back: remove it from the exports first.")

def cmd_replace(args):
    person_only(args, "replace")
    day = flag(args, "--date"); d = parse_date(day)
    if not d: sys.exit("usage: history.py replace --date <YYYY-MM-DD> [inbox]")
    rest = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--date",))]
    r = hs.replace(d.isoformat())
    print(f"Dropped {r['points']} snapshot points and {r['events']} event rows seen only on {d}. Re-reading the export as of that date.")
    env = {**os.environ, "CSM_TODAY": d.isoformat()}
    p = subprocess.run([sys.executable, str(ROOT / "scripts/ingest.py"), *rest], cwd=ROOT, env=env)
    sys.exit(p.returncode)

def cmd_clear_demo():
    """Move the demo's history store aside, so a copy set up for a real company can start a clean history. Only a store tagged
    with the demo profile is moved; it is renamed, not deleted, so it can be removed by hand later."""
    m = hs.manifest(); root = hs.root()
    if not root.is_dir(): print("No history store here, so there is nothing to clear."); return
    if m.get("profile") != "dummy":
        sys.exit(f"REFUSED: the history store at {root} holds profile {m.get('profile')!r} history, not the demo's. Nothing was moved.")
    dest = root.with_name(f"{root.name}.demo-{today().isoformat()}"); n = 2
    while dest.exists(): dest = root.with_name(f"{root.name}.demo-{today().isoformat()}-{n}"); n += 1
    shutil.move(str(root), str(dest))
    write_config({"enabled": False, "store": {"mode": "unset", "chosen_on": None}})
    print(f"Moved the demo's history to {dest}. Nothing of yours was in it. You can delete that folder whenever you like.")

def main():
    global CODE
    a, CODE = person_gate.take_code(sys.argv[1:])
    if "--i-am-the-csm" in a: sys.exit("REFUSED: --i-am-the-csm is gone: any session could type it. Run the command without it; it gives a one-time code only you can read.")
    cmd, rest = (a[0] if a else "status"), a[1:]
    if cmd == "status": cmd_status()
    elif cmd == "clear-demo": cmd_clear_demo()
    elif cmd == "choose": cmd_choose(rest)
    elif cmd == "prune": cmd_prune(rest)
    elif cmd == "forget": cmd_forget(rest)
    elif cmd == "replace": cmd_replace(rest)
    elif cmd == "adopt":
        import setup_interview as si
        res, msg = adopt_store(si.demo_account_ids()); print(msg); sys.exit(1 if res is False else 0)
    elif cmd == "export":
        files = hs.export_csv(rest[0] if rest and not rest[0].startswith("--") else None)
        print("Wrote:\n  " + "\n  ".join(files))
    else: sys.exit(__doc__)

if __name__ == "__main__":
    main()

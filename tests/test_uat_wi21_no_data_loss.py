#!/usr/bin/env python3
"""WI-21: no silent data loss in set-up and scripts. Parallel `answer` calls keep every answer (lock + atomic write + .bak); a damaged answers
file is never read as "not started"; a killed apply is detected; the reviewed adoption file is not moved aside without --force and the undo
command is printed; --help and unknown flags run nothing; generate_dummy_data refuses over files it did not write. Throwaway copies only.
Run: python3 tests/test_uat_wi21_no_data_loss.py"""
import json, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox", "reviews"}
SKIP_REL = {"data/history", "data/trends", "data/memory", "apps/sentinel/state", "data/inbox_brief_pack", "evals/runs", "site/weekly.html"}
def make():
    tmp = Path(tempfile.mkdtemp(prefix="wi21-")) / "repo"
    shutil.copytree(ROOT, tmp, ignore=lambda d, names: {n for n in names if n in SKIP or (Path(d).relative_to(ROOT) / n).as_posix() in SKIP_REL})
    return tmp
def runner(tmp):
    env = {**os.environ, "CSM_TODAY": "2026-11-14"}; env.pop("SETUP_DISCOVER_FIXTURE", None)
    def run(*a, script="scripts/setup_interview.py"):
        r = subprocess.run([sys.executable, script, *map(str, a)], cwd=tmp, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
    return run
def snap(tmp): return {str(p.relative_to(tmp)): p.read_bytes() for p in tmp.rglob("*") if p.is_file() and "__pycache__" not in p.parts and ".git" not in p.parts and p.name != ".lock"}

# ---------------------------------------------------------------- RS-01: parallel answers
tmp = make(); run = runner(tmp); ANS = tmp / "state/setup/answers.json"
run("choose", "setup")
SIMPLE = [("company", "Brindlemark"), ("csm_name", "Robin Okafor"), ("csm_email", "robin.okafor@brindlemark.example"), ("timezone", "London"), ("date_order", "skip"),
          ("customer_countries", "skip"), ("customer_languages", "skip"), ("plan_tiers", "Starter, Team, Enterprise"), ("bundles", "Brindlemark Finance Cloud"),
          ("quiet_periods", "none"), ("telemetry_cadence", "skip"), ("channel", "direct"), ("speaker_marker", "yes"), ("bundling_suites", "Corlan ERP")]
rc0 = {q: run("answer", q, v)[0] for q, v in SIMPLE[:1]}
solo = {q: v for q, v in SIMPLE if run("answer", q, v)[0] == 0}
shutil.rmtree(tmp / "state/setup"); run("choose", "setup")
check("the sample answers are accepted one at a time", len(solo) >= 10, str(sorted(solo)))
SIMPLE = [(q, v) for q, v in SIMPLE if q in solo]
for rnd in range(3):      # three rounds of every answer at once, plus a status reader and a reopen in the middle
    with ThreadPoolExecutor(max_workers=len(SIMPLE) + 2) as ex:
        futs = [ex.submit(run, "answer", q, v) for q, v in SIMPLE] + [ex.submit(run, "status"), ex.submit(run, "choose", "setup")]
        res = [f.result() for f in futs]
    check(f"round {rnd + 1}: every parallel call finished without a traceback", all("Traceback" not in o for _, o in res), [o[-200:] for rc, o in res if "Traceback" in o][:1])
    kept = json.loads(ANS.read_text(encoding="utf-8"))["answers"]
    check(f"round {rnd + 1}: all {len(SIMPLE)} answers are stored, none lost", set(kept) >= {q for q, _ in SIMPLE}, sorted({q for q, _ in SIMPLE} - set(kept)))
check("a .bak copy of the answers file is kept and parses", json.loads((tmp / "state/setup/answers.json.bak").read_text(encoding="utf-8")).get("answers") is not None)
check("no temp files are left beside the answers", not [p.name for p in (tmp / "state/setup").iterdir() if p.name.endswith(".tmp")])

# ---------------------------------------------------------------- damaged answers file: never "not started"
good = ANS.read_bytes()
for label, bad in (("truncated", good[: len(good) // 2]), ("empty", b""), ("wrong shape", b"[1, 2, 3]"), ("no answers key", b'{"version": 1}')):
    ANS.write_bytes(bad)
    outs = {c: run(*c) for c in (("status",), ("answer", "csm_name", "Someone Else"), ("next",), ("greet",))}
    check(f"{label} answers file: every command stops, names the .bak, and says nothing was changed",
          all(rc != 0 and ".bak" in o and "NOT started over" in o and "Traceback" not in o for rc, o in outs.values()), str({c: o[-160:] for c, (rc, o) in outs.items()}))
    check(f"{label} answers file: it is left exactly as it was", ANS.read_bytes() == bad)
ANS.write_bytes(good)
check("restoring from the .bak works as the message says", run("status")[0] == 0)
(tmp / "state/setup/answers.json.bak").unlink(); ANS.write_bytes(b"{oops")
rc, out = run("status")
check("no .bak: the message says how to start again on purpose", rc != 0 and "mv state/setup/answers.json" in out, out)
ANS.write_bytes(good)

# ---------------------------------------------------------------- atomic write: a failed write leaves the old file whole
sys.path.insert(0, str(tmp / "scripts"))
code = ("import sys; sys.path.insert(0, 'scripts'); import setup_interview as si, json\n"
        "p = si.STATE / 'probe.json'; si.wj(p, {'a': 1})\n"
        "try: si.wj(p, {'a': object()})\n"
        "except TypeError: pass\n"
        "print(json.loads(p.read_text())['a'], sorted(x.name for x in si.STATE.iterdir() if x.name.startswith('.probe')))")
r = subprocess.run([sys.executable, "-c", code], cwd=tmp, capture_output=True, text=True)
check("a write that fails half way leaves the old file whole and no temp file", r.stdout.strip() == "1 []", r.stdout + r.stderr)

# ---------------------------------------------------------------- RS-03: a killed apply is detected
code = "import sys; sys.path.insert(0, 'scripts'); import setup_interview as si; si._apply_begin()"
subprocess.run([sys.executable, "-c", code], cwd=tmp, check=True)
(tmp / "config/market.json").write_text("{half converted", encoding="utf-8")      # what a killed apply leaves behind
rc, out = run("apply")
check("apply refuses to continue from a half-converted copy, with a plain message", rc != 0 and "did not finish" in out and "apply --redo" in out and "Traceback" not in out, out)
rc, out = run("status")
check("status warns about the unfinished apply", "did not finish" in out and "WARNING" in out, out)
rc, out = run("scripts/start.py", script="scripts/start.py")
check("start.py refuses to ingest from a half-converted copy", rc != 0 and "did not finish" in out, out)
code = "import sys; sys.path.insert(0, 'scripts'); import setup_interview as si; si._apply_restore(); si._apply_end(); print(si.unfinished_apply())"
r = subprocess.run([sys.executable, "-c", code], cwd=tmp, capture_output=True, text=True)
check("redo puts the config files back as they were and clears the marker", r.stdout.strip().endswith("None") and (tmp / "config/market.json").read_text(encoding="utf-8").startswith("{") and "half" not in (tmp / "config/market.json").read_text(encoding="utf-8"), r.stdout + r.stderr)

subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts'); import setup_interview as si; si._apply_begin()"], cwd=tmp, check=True)
(tmp / "config/market.json").write_text("{half converted", encoding="utf-8")
rc, out = run("apply", "--redo")
check("apply --redo names the files it restored and never says nothing changed after the restore", "put back as they were" in out and "config/market.json" in out and "Nothing was written" not in out and "nothing written" not in out.replace("no new file was written", ""), out[-500:])
code = "import sys; sys.path.insert(0, 'scripts'); import setup_interview as si; si._apply_begin()"; subprocess.run([sys.executable, "-c", code], cwd=tmp, check=True)
(tmp / "state/setup/apply_in_progress.json").unlink(); shutil.rmtree(tmp / "state/setup/apply_backup")

# ---------------------------------------------------------------- a damaged status.json stops too
stp = tmp / "state/setup/status.json"; stp.write_text(json.dumps({"choice": "setup"}), encoding="utf-8"); run("choose", "setup"); good_st = stp.read_bytes()
stp.write_bytes(b'{"choice": "se')
outs = [run(*c) for c in (("status",), ("choose", "demo"), ("greet",))]
check("a damaged status.json stops the command, names the fix, and is left as it was", all(rc != 0 and "status.json" in o and "Traceback" not in o for rc, o in outs) and stp.read_bytes() == b'{"choice": "se', str(outs))
stp.write_bytes(good_st)

# ---------------------------------------------------------------- RS-04: reset says what it does
st = tmp / "state/setup/status.json"; st.write_text(json.dumps({"choice": "setup", "applied_at": "2026-11-01T00:00:00+00:00"}), encoding="utf-8")
rc, out = run("reset", "--yes")
check("reset clears 'applied_at' and says the written config stays", rc == 0 and "applied_at" not in json.loads(st.read_text(encoding="utf-8")) and "stays until you apply again" in out, out)
check("reset keeps a .bak of the answers it forgot", (tmp / "state/setup/answers.json.bak").is_file())

# ---------------------------------------------------------------- --help and unknown flags run nothing
t2 = make(); run2 = runner(t2)
for script in ("start.py", "adoption_triggers.py", "expansion_triggers.py", "compute_metrics.py", "ingest.py", "generate_dummy_data.py", "rank_actions.py", "build_board.py", "setup_interview.py"):
    before = snap(t2); rc, out = run2("--help", script=f"scripts/{script}")
    check(f"{script} --help prints usage, exits 0 and changes no file", rc == 0 and "Traceback" not in out and len(out.strip()) > 20 and snap(t2) == before, out[-200:])
before = snap(t2); rc, out = run2("--bogus", script="scripts/start.py")
check("start.py with an unknown flag stops before anything runs", rc == 2 and "unknown option --bogus" in out and "nothing was run" in out and snap(t2) == before, out)
before = snap(t2); rc, out = run2("apply", "--bogus")
check("setup_interview apply with an unknown flag stops before any write", rc != 0 and "unknown option" in out and snap(t2) == before, out)

# ---------------------------------------------------------------- LC-05 / SC-01: reviewed adoption file, and the undo line
run2(script="scripts/ingest.py"); run2(script="scripts/compute_metrics.py")
fin = t2 / "signals/adoption/2026-11-14.jsonl"; fin_bytes = fin.read_bytes()
rc, out = run2(script="scripts/adoption_triggers.py")
check("adoption_triggers refuses to move the reviewed adoption file aside without --force", rc != 0 and "already holds the reviewed decisions" in out and fin.read_bytes() == fin_bytes and not (t2 / "state/superseded").exists(), out)
rc, out = run2("--force", script="scripts/adoption_triggers.py")
moved = sorted((t2 / "state/superseded/2026-11-14").glob("adoption.*.jsonl"))
check("with --force it moves the file aside, says where, and prints the undo command", rc == 0 and moved and f"mv {moved[0].relative_to(t2)} signals/adoption/2026-11-14.jsonl" in out and "To undo" in out, out)

# ---------------------------------------------------------------- generate_dummy_data: files it did not write
t3 = make(); run3 = runner(t3)
rc, out = run3(script="scripts/generate_dummy_data.py")
check("it regenerates over its own files", rc == 0 and (t3 / "data/inbox_manifest.json").is_file(), out)
mine = t3 / "data/inbox/salesforce/my_company_export.csv"; mine.write_text("Account,ARR\nReal Co,1\n", encoding="utf-8")
rc, out = run3(script="scripts/generate_dummy_data.py")
check("it refuses when data/inbox holds a file it did not write, and keeps it", rc != 0 and "did not write" in out and "my_company_export.csv" in out and mine.read_text(encoding="utf-8").startswith("Account"), out)
mine.unlink(); acc = t3 / "data/inbox/salesforce/accounts.csv"; acc.write_text("Account,ARR\nReal Co,1\n", encoding="utf-8")
rc, out = run3(script="scripts/generate_dummy_data.py")
check("it refuses over a generated file the CSM has since replaced", rc != 0 and "accounts.csv" in out and acc.read_text(encoding="utf-8").startswith("Account,ARR\nReal"), out)

man = json.loads((t3 / "data/inbox_manifest.json").read_text(encoding="utf-8")); man["in_progress"] = True; (t3 / "data/inbox_manifest.json").write_text(json.dumps(man), encoding="utf-8")
shutil.rmtree(t3 / "data/dummy"); (t3 / "data/inbox/salesforce/accounts.csv").unlink()      # what a killed run leaves: dummy gone, the inbox part-written
rc, out = run3(script="scripts/generate_dummy_data.py")
check("an interrupted run (manifest marked in progress, data/dummy gone) does not make the next run refuse", rc == 0 and "in_progress" not in json.loads((t3 / "data/inbox_manifest.json").read_text(encoding="utf-8")), out)
for f in (t3 / "data/inbox").rglob("*.csv"): f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n"))      # the generator writes CRLF csv; a checkout that converts to LF
rc, out = run3(script="scripts/generate_dummy_data.py")
check("a checkout with other line endings of its own files is still recognised as its own", rc == 0, out)

# ---------------------------------------------------------------- start.py never moves a reviewed adoption file aside (outside the demo path)
t4 = make(); run4 = runner(t4)
cfgp = t4 / "config/company.json"; c = json.loads(cfgp.read_text(encoding="utf-8")); c["profile"] = "own"; cfgp.write_text(json.dumps(c), encoding="utf-8")
fin4 = t4 / "signals/adoption/2026-11-14.jsonl"; b4 = fin4.read_bytes()
rc, out = run4("data/inbox", script="scripts/start.py")
check("start.py outside the demo keeps the reviewed adoption file and says how to start that review again", fin4.read_bytes() == b4 and "adoption candidates: kept as they are" in out and not (t4 / "state/superseded/2026-11-14").exists(), out[-700:])

print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

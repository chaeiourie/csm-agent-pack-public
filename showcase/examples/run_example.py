#!/usr/bin/env python3
"""Run the pack's script steps on one invented example company, in a throwaway copy, and keep the copy.

Usage: python3 showcase/examples/run_example.py device|usage <work folder>

It never writes to the repository. It copies the pack, answers the set-up interview for the example company
(the same scripted interview the pack's own tests use), generates the fictional exports, and runs the script
pipeline: ingest, metrics, every trigger family, rank, status, board, digest (dry), why, fact sheet, every playbook.

The analysts (adoption-monitor, risk-sentinel, expansion-scout) and the drafter are model agents. They are NOT run here.
As in the pack's own tests, every candidate a script marked "standard" is carried through unchanged, so what comes out is the
scripts' reading with no judgement layer. showcase/build.py says so on every example page.
Then: python3 showcase/build.py --run <demo copy> --example device=<folder> --example usage=<folder>
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACK = HERE.parents[1]
kind = sys.argv[1]; work = Path(sys.argv[2]).resolve()
SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox", "showcase", "site"}
SKIP_REL = {"data/accounts", "data/metrics", "data/history", "data/trends", "data/memory", "apps/sentinel/state", "data/inbox_brief_pack", "evals/runs"}
def ignore(d, names):
    rel = Path(d).relative_to(PACK)
    return {n for n in names if n in SKIP or (rel / n).as_posix() in SKIP_REL}
if work.exists(): shutil.rmtree(work)
shutil.copytree(PACK, work, ignore=ignore)

CFG = json.loads((HERE / f"{kind}.json").read_text(encoding="utf-8"))
DAY = CFG["run_date"]
fixture = work / "feeds.json"
fixture.write_text(json.dumps(CFG.get("feeds_fixture", {})), encoding="utf-8")
env = {**os.environ, "SETUP_DISCOVER_FIXTURE": str(fixture), "CSM_TODAY": DAY}
LOG = []
def run(*a, script="scripts/setup_interview.py", log=None):
    r = subprocess.run([sys.executable, script, *map(str, a)], cwd=work, capture_output=True, text=True, env=env)
    out = r.stdout + r.stderr
    if log: LOG.append((log, r.returncode, out))
    return r.returncode, out

stub = work / f"data/inbox_{kind}"; stub.mkdir(parents=True); (stub / "README.txt").write_text("exports go here\n", encoding="utf-8")
DEFAULTED = ("brief_tone", "brief_spend", "platform_phrases")
# The interview decides the order and which questions are asked; answer whatever it asks next from the example's answers
# (a question the example does not list gets the neutral EXTRA answer or "skip", and is reported so the example file can be completed).
ANS = {q: raw for q, raw in CFG["answers"]}
EXTRA = {"brief_regulated": "no", "edit_capture": "no"}
for qid in DEFAULTED:      # never asked (a shipped default), but the example sets its own: answer it first, as the CSM would with reopen
    if qid in ANS:
        rc, out = run("answer", qid, ANS[qid] if isinstance(ANS[qid], str) else json.dumps(ANS[qid]))
        if rc: sys.exit(f"answer {qid} refused: {out[-600:]}")
for _ in range(80):
    rc, out = run("next"); nxt = json.loads(out)
    if nxt.get("done"): break
    qid = nxt.get("id")
    if qid in ANS: raw = ANS[qid]
    elif qid in EXTRA: raw = EXTRA[qid]; print(f"note: the example file has no answer for {qid}; used {raw!r}")
    else: raw = "skip"; print(f"note: the example file has no answer for {qid}; used 'skip'")
    rc, out = run("answer", qid, raw if isinstance(raw, str) else json.dumps(raw))
    if rc: sys.exit(f"answer {qid} refused: {out[-600:]}")
else: sys.exit("the interview did not finish in 80 questions")
rc, out = run("apply")
if rc: sys.exit("apply failed: " + out[-800:])
print("set-up applied")

# the exports go into the copy's inbox, exactly as a CSM's own files would
inbox = work / "data/inbox"
for p in list(inbox.iterdir()):
    shutil.rmtree(p) if p.is_dir() else p.unlink()
gen = subprocess.run([sys.executable, str(HERE / f"gen_{kind}.py"), str(inbox)], capture_output=True, text=True)
if gen.returncode: sys.exit(gen.stderr)
for line in CFG.get("pre_ingest", []):          # e.g. a stack file for exports the default stack does not fit
    rc, out = run(*line["args"], script=f"scripts/{line['script']}", log=line["script"])
    if rc and not line.get("allow_fail"): sys.exit(f"{line['script']} failed: {out[-800:]}")

def step(label, script, *args):
    rc, out = run(*args, script=f"scripts/{script}", log=label)
    print(("ok   " if rc == 0 else "FAIL ") + label)
    if rc: print(out[-500:])
    return rc, out
for label, script, *args in CFG["steps_before"]: step(label, script, *args)
for k in ("adoption", "risk", "expansion"): subprocess.run([sys.executable, "scripts/presettle.py", k], cwd=work, capture_output=True, text=True, env=env)
for kd in ("adoption", "risk", "expansion"):
    f = work / f"signals/{kd}/{DAY}.candidates.jsonl"
    rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []
    keep = [{**{k: v for k, v in r.items() if k not in ("tier", "decision")}, "status": "confirmed"} for r in rows if r.get("tier") == "standard" and r["trigger_id"] != "X-NOTE"]
    keep += [{**{k: v for k, v in r.items() if k not in ("tier", "decision")}, "status": "dismissed", "judgement_reason": "stand-in: no analyst agent was run"} for r in rows if r["trigger_id"] == "X-NOTE"]
    (work / f"signals/{kd}/{DAY}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in keep), encoding="utf-8")
    subprocess.run([sys.executable, "scripts/presettle.py", "merge", kd], cwd=work, capture_output=True, text=True, env=env)
step("cost record (no agent ran: unmeasured)", "run_cost.py", "record", "--agent", "example-run", "--unmeasured", "--reason", "scripted example run: no agent call")      # the scribe stops without a cost record for the day; a 0-token row does not count
# A scripted run has no Claude Code session, so nothing runs the guard hook and the scribe's heartbeat gate (WI-16) would stop it.
# Run the real path guard here once, with the input Claude Code sends before the scribe's Bash call, in this throwaway copy only.
hb = subprocess.run([sys.executable, str(work / ".claude/hooks/path_guard.py")], cwd=work, capture_output=True, text=True, env={**env, "CLAUDE_PROJECT_DIR": str(work)},
                    input=json.dumps({"hook_event_name": "PreToolUse", "session_id": "showcase-example", "transcript_path": str(work / "state/example-session.jsonl"),
                                      "tool_name": "Bash", "tool_input": {"command": "python3 scripts/scribe.py"}, "cwd": str(work)}))
print(("ok   " if hb.returncode == 0 else "FAIL ") + "guard hook (as Claude Code runs it before the scribe)")
for label, script, *args in CFG["steps_after"]: step(label, script, *args)
shutil.copy(HERE / f"{kind}.json", work / "EXAMPLE_CONFIG.json")
(work / "EXAMPLE_LOG.json").write_text(json.dumps(LOG, indent=1), encoding="utf-8")
print("done:", work)

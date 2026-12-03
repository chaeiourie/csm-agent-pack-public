#!/usr/bin/env python3
"""Feedback is safe, confirmable and undoable (WI-08), in a throwaway copy of the repository.
Run: python3 tests/test_feedback_safety.py
Unknown options and --help never write; the direct status path needs --confirm; the same call twice counts once; a changed call says what it
replaces; "cancel", "undo" and "take back" withdraw instead of recording; sarcasm, questions and an "agreed" inside a sentence record nothing
new; a ticket must be named, never the last row; digest numbers are tied to the digest's date; plain phrasing ("number 4", lists, "emailed",
"amber") is understood; every match echoes the account's name; /feedback always proposes first.
"""
import json, os, shutil, subprocess, sys, tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/dummy", "data/inbox", "playbooks"):
    if (ROOT / d).is_dir(): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
env = {k: v for k, v in os.environ.items() if k != "CSM_TODAY"}
def run(*args, day=None):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env=dict(env, **({"CSM_TODAY": day} if day else {})))
    return r.returncode, r.stdout + r.stderr
steps = ([] if (tmp / "data/inbox/salesforce").is_dir() else [["scripts/generate_dummy_data.py"]]) + [["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"]]
for s in steps:
    rc, out = run(*s)
    if rc: check(f"setup: {' '.join(s)}", False, out[-300:]); sys.exit(1)
D1 = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
SF, AH, LG, PD = tmp / "reviews/status_feedback.jsonl", tmp / "actions/history.jsonl", tmp / "state/review_ledger.jsonl", tmp / "reviews/feedback_pending"
def lines(p): return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []
def snap(): return tuple((p.read_bytes() if p.is_file() else b"") for p in (SF, AH, LG))
q = json.loads((tmp / "actions/queue.json").read_text(encoding="utf-8"))["actions"]; digest = {a["rank"]: a for a in q if a["in_digest"]}
T1, T2 = "aaaa1111bbbb2222", "aaaa1111cccc3333"
LG.parent.mkdir(exist_ok=True)
LG.write_text("".join(json.dumps({"ticket": t + "00" * 24, "class_key": "service/x", "gatekeeper_verdict": "hold", "csm_decision": None}) + "\n" for t in (T1, T2)), encoding="utf-8")
FT, ST, FB, RD = "scripts/feedback_text.py", "scripts/status_feedback.py", "scripts/feedback.py", "scripts/record_decision.py"

# --help and unknown options, before any write
before = snap()
for script, args in ((FT, ["3 done"]), (ST, ["Driftwood Heating", "red"]), (FB, [digest[1]["action_id"], "done"]), (RD, [T1, "discarded"])):
    rc, o = run(script, *args, "--help"); check(f"{script}: --help prints the usage and writes nothing", rc == 0 and "Usage" in o and snap() == before, o[:200])
    rc, o = run(script, *args, "--dyr"); check(f"{script}: a misspelled option (--dyr) writes nothing", rc != 0 and "unknown option" in o and snap() == before, o[:200])

# the direct status path needs --confirm
rc, o = run(ST, "Driftwood Heating", "red", "the sync broke"); check("status_feedback.py without --confirm only says what it would record", rc == 0 and "Would record" in o and not SF.is_file(), o)
rc, o = run(ST, "Driftwood Heating", "RED", "the sync broke", "--confirm"); check("with --confirm it records; the call word is read in any case", rc == 0 and "recorded" in o and lines(SF)[-1]["csm_status"] == "red", o)
rc, o = run(ST, "Driftwood Heating", "RED", "the sync broke", "--confirm"); check("the same call twice is recorded once", "Already recorded" in o and len(lines(SF)) == 1, o)
rc, o = run(ST, "Driftwood Heating", "amber", "--confirm"); check("amber is yellow, and a changed call says what it replaces", rc == 0 and lines(SF)[-1]["csm_status"] == "yellow" and "replaces your earlier call (red" in o, o)

# feedback_text: undo, sarcasm, questions, 'agreed' inside a sentence
n = len(lines(SF))
rc, o = run(FT, "Driftwood Heating cancel my red call")
check("'cancel my red call' never records Red: it takes the latest call back", lines(SF)[-1]["csm_status"] == "withdrawn" and "red" not in [r["csm_status"] for r in lines(SF)[n:]], o)
rc, o = run(FT, "Harbourline Facilities Services is totally green, sure"); check("sarcasm records nothing", rc == 1 and "NOT RECORDED" in o and len(lines(SF)) == n + 1, o)
rc, o = run(FT, "Driftwood is ok?"); check("a question records nothing", rc == 1 and "question" in o, o)
rc, o = run(FT, "Meridian Quay Building Services is red for me: they are shopping around, save plan agreed", "--dry")
check("'agreed' inside a sentence is not a second decision", rc == 0 and "-> red" in o, o)
rc, o = run(FT, "Kopi Lane Facilities: the customer agreed to a call next week", "--dry"); check("'the customer agreed' is not the CSM agreeing", "-> agree" not in o, o)
rc, o = run(FT, "Kopi Lane Facilities is amber", "--dry"); check("amber means yellow in the CSM's words", "-> yellow" in o, o)

# record_decision: a ticket must be named, never the last row; no silent overwrite
before = snap()
for bad in ("", "a", "aaaa1111"):
    rc, o = run(RD, bad, "discarded"); check(f"record_decision.py {bad!r} records nothing", rc != 0 and snap() == before, o)
rc, o = run(RD, T1, "sent_edited", "softened it"); check("a full ticket records", rc == 0 and lines(LG)[0]["csm_decision"] == "sent_edited" and lines(LG)[1]["csm_decision"] is None, o)
rc, o = run(RD, T1, "sent_edited"); check("the same decision twice changes nothing", "Already recorded" in o, o)
rc, o = run(RD, T1, "discarded"); r0 = lines(LG)[0]
check("a changed decision says what it replaces and keeps the earlier one", "replaces your earlier decision (sent_edited -> discarded)" in o and r0["csm_decision_history"][0]["decision"] == "sent_edited", o)
rc, o = run(RD, T1, "withdrawn"); check("withdrawn takes it back: the message waits again", rc == 0 and lines(LG)[0]["csm_decision"] is None, o)

# actions: names echoed, plain phrasing, lists, auto-select, propose then confirm
rc, o = run(FT, "number 4 is done", "--dry"); check("'number 4' means #4, and the account's name is echoed", rc == 0 and digest[4]["account_name"] in o and "#4" in o, o)
rc, o = run(FT, "1 done", "--about", "2"); check("a number that disagrees with --about records nothing", rc == 1 and "NOT RECORDED" in o, o)
nh = len(lines(AH))
rc, o = run(FT, "1, 2 and 4 done, 3 wrong", "--propose")
check("a list is read as one proposal, one line per action, and nothing is recorded yet", rc == 0 and o.count("I will record:") == 4 and len(lines(AH)) == nh and "--confirm" in o, o)
pn = o.split("--confirm ")[1].split()[0]
rc, o = run(FT, "--confirm", pn)
got = {r["action_id"]: r["csm_decision"] for r in lines(AH)[nh:]}
check("confirming the proposal records all four", got == {digest[1]["action_id"]: "done", digest[2]["action_id"]: "done", digest[4]["action_id"]: "done", digest[3]["action_id"]: "wrong"}, (got, o))
rc, o = run(FT, "3 wrong, the drop is seasonal"); check("the same decision again is not counted twice", "Already recorded" in o and len(lines(AH)) == nh + 4, o)
opn = {}
for a in q:
    if a["state"] == "open": opn.setdefault(a["account_id"], []).append(a)
solo = next(v[0] for k, v in sorted(opn.items()) if len(v) == 1 and v[0]["rank"] not in (1, 2, 3, 4))      # not one decided above
multi = next(v for k, v in sorted(opn.items()) if len(v) > 1)
rc, o = run(FT, f"I emailed {solo['account_name']}'s admin")
check("'I emailed <account>' is done on the account's only open action", lines(AH)[-1]["csm_decision"] == "done" and lines(AH)[-1]["action_id"] == solo["action_id"], o)
nh2 = len(lines(AH))
rc, o = run(FT, f"I emailed {multi[0]['account_name']}'s admin")
check("an account with more than one open action (in the digest or not) is asked about, never picked", rc == 1 and "Which action?" in o and f"It has {len(multi)} open" in o and len(lines(AH)) == nh2, o)
rc, o = run(FT, "undo"); check("'undo' takes back the latest decision and says which", rc == 0 and "Taken back" in o and solo["account_name"] in o and lines(AH)[-1]["csm_decision"] == "withdrawn", o)
rc, o = run(FT, "3 done"); rc, o = run(FT, "take back #3")
check("taking back a changed decision brings the earlier one back (#3: wrong, then done, then undo -> wrong)", "counts again: wrong" in o, o)
n0 = len(lines(SF))
rc, o = run(FT, "Sandalwood Property Maintenance is still red, they want to cancel", "--dry")
check("'cancel' inside a sentence with a call in it is not an undo", "-> red" in o and "withdraw" not in o, o)
rc, o = run(FT, "x", "--about", "facade", "--dry"); check("a word that only looks like hex is not read as a ticket", "held message fac" not in o, o)
rc, o = run(FT, "take back #1"); check("'take back #1' withdraws #1's decision", lines(AH)[-1]["csm_decision"] == "withdrawn" and lines(AH)[-1]["action_id"] == digest[1]["action_id"], o)

# a digest number is tied to its digest's date
D2 = (date.fromisoformat(D1) + timedelta(days=1)).isoformat()
for k in ("adoption", "risk", "expansion"): shutil.copy(tmp / f"signals/{k}/{D1}.jsonl", tmp / f"signals/{k}/{D2}.jsonl")
for s in (["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"]): run(*s, day=D2)
rc, o = run(FT, f"#5 from {D1} done", "--dry", day=D2)
check("'#5 from <date>' finds #5 of that day's digest, not today's", digest[5]["action_id"] in o and digest[5]["account_name"] in o, o)
rc, o = run(FT, "#5 done", "--dry", "--digest", D1, day=D2); check("--digest <date> does the same", digest[5]["action_id"] in o, o)
d1s = f"{int(D1[8:])} " + date.fromisoformat(D1).strftime("%b")
for t in (f"#5 done ({d1s})", "5 done, from yesterday's digest", "#5 done yesterday", f"5 done from the {D1} digest", f"5 done on {d1s}"):
    rc, o = run(FT, t, "--dry", day=D2); check(f"the digest date is found anywhere in the line: {t!r}", digest[5]["action_id"] in o, o)
rc, o = run(FT, "#5 snoozed until 5 Jan", "--dry", day=D2); check("a snooze date is the action's date, not the digest's", digest[5]["action_id"] not in o and "#5 in today's digest" in o and "parked until 5 Jan" in o, o)
rc, o = run(FT, "#5 from 2020-01-01 done", day=D2); check("a digest date with no record records nothing", rc == 1 and "no digest on record" in o, o)
rc, o = run(FT, f"#5 from {D1} done", day=D2); check("an earlier day's action can be recorded", rc == 0 and lines(AH)[-1]["action_id"] == digest[5]["action_id"], o)

# the command file
cmd = (ROOT / ".claude/commands/feedback.md").read_text(encoding="utf-8")
check("/feedback always proposes first and records only on yes", "--propose" in cmd and "--confirm <n>" in cmd and "only after" in cmd.lower())
check("/feedback forbids editing reviews/ or actions/ by hand", "Never edit" in cmd and "reviews/" in cmd and "actions/" in cmd)
shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""A renamed or re-keyed account keeps the CSM's decisions, parked dates and status calls (WI-07 with WI-17's stable ids).
In a throwaway copy: day 1 the CSM decides on two accounts and makes a status call; then the CRM re-keys one account (same name, new id)
and renames and re-keys another (the CSM says in her own words they are one customer). Day 2's ranking, /today and the status call
must still carry what she decided, and "<A> and <B> are different customers" undoes a link.
Run: python3 tests/test_account_links.py
"""
import json, os, shutil, subprocess, sys, tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/dummy", "data/inbox", "playbooks"):
    if (ROOT / d).is_dir(): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir(exist_ok=True)
for f in ("capabilities.json", "capabilities.md"):
    if (ROOT / "state" / f).is_file(): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
D1 = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
D2 = (date.fromisoformat(D1) + timedelta(days=1)).isoformat()
BACK = (date.fromisoformat(D1) + timedelta(days=30)).isoformat()
env = {k: v for k, v in os.environ.items() if k != "CSM_TODAY"}
def run(*args, day=None):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env=dict(env, **({"CSM_TODAY": day} if day else {})))
    return r.returncode, r.stdout + r.stderr
def jl(p): return [json.loads(l) for l in (tmp / p).read_text(encoding="utf-8").splitlines() if l.strip()] if (tmp / p).is_file() else []
def queue(): return json.loads((tmp / "actions/queue.json").read_text(encoding="utf-8"))
def act(q, name, tid=None): return next((a for a in q["actions"] if a["account_name"].startswith(name) and (tid is None or a["trigger_id"] == tid) and a.get("kind") not in ("win", "watch")), None)

pipeline = [["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"]]
for s in ([] if (tmp / "data/inbox/salesforce").is_dir() else [["scripts/generate_dummy_data.py"]]) + pipeline:
    rc, out = run(*s)
    if rc: check(f"setup: {' '.join(s)}", False, out[-400:]); sys.exit(1)

q1 = queue()
KL, SC = act(q1, "Kopi Lane"), act(q1, "Southern Cross")
check("the demo has actions on the two accounts this test re-keys", bool(KL and SC), [bool(KL), bool(SC)])
if not (KL and SC): sys.exit(1)
rc, o = run("scripts/feedback.py", KL["action_id"], "snoozed", "waiting for their budget", "--until", BACK); check("day 1: Kopi Lane parked", rc == 0, o)
rc, o = run("scripts/feedback.py", SC["action_id"], "done", "called the ops lead"); check("day 1: Southern Cross done", rc == 0, o)
rc, o = run("scripts/status_feedback.py", KL["account_name"], "red", "budget freeze", "--confirm"); check("day 1: a status call on Kopi Lane", rc == 0, o)

# the CRM re-keys Kopi Lane (same name) and renames and re-keys Southern Cross
OLD_K, OLD_S = KL["account_id"], SC["account_id"]
NEW_K, NEW_S = OLD_K.replace("DUMMY", "REKEY"), OLD_S.replace("DUMMY", "REKEY")
OLD_NAME, NEW_NAME = SC["account_name"], "Southern Cross Cooling"
def swap(t): return t.replace(OLD_K, NEW_K).replace(OLD_S, NEW_S).replace(OLD_NAME, NEW_NAME)
for p in list((tmp / "data/inbox").rglob("*")):
    if p.is_file() and p.suffix in (".csv", ".md", ".txt", ".json"):
        t = p.read_text(encoding="utf-8")
        if swap(t) != t: p.write_text(swap(t), encoding="utf-8")
    if p.is_file() and swap(p.name) != p.name: p.rename(p.with_name(swap(p.name)))
for k in ("adoption", "risk", "expansion"):
    f = tmp / f"signals/{k}/{D1}.jsonl"
    if f.is_file(): (tmp / f"signals/{k}/{D2}.jsonl").write_text(swap(f.read_text(encoding="utf-8")), encoding="utf-8")
shutil.rmtree(tmp / "data/accounts", ignore_errors=True)
for s in pipeline[:3]:
    rc, out = run(*s, day=D2)
    if rc: check(f"day 2: {' '.join(s)}", False, out[-400:])

# she says, in chat words, that the renamed account is the one she knew
rc, o = run("scripts/feedback_text.py", f"{OLD_NAME} and {NEW_NAME} are the same customer, keep {NEW_NAME}", day=D2)
check("'<old> and <new> are the same customer' is recorded", rc == 0 and "Recorded" in o, o)
for s in pipeline[3:]:
    rc, out = run(*s, day=D2)
    if rc: check(f"day 2: {' '.join(s)}", False, out[-400:])

q2 = queue()
k2, s2 = act(q2, "Kopi Lane", KL["trigger_id"]), act(q2, "Southern Cross", SC["trigger_id"])
check("day 2 ranks the re-keyed accounts under their new ids", bool(k2 and s2) and k2["account_id"] == NEW_K and s2["account_id"] == NEW_S, (k2 or {}).get("account_id"))
check("a re-keyed account (same name) keeps its parked date: still closed", (k2 or {}).get("state") == "closed", k2)
check("a renamed and re-keyed account keeps its 'done': still closed", (s2 or {}).get("state") == "closed", s2)
ch = json.loads((tmp / f"state/portfolio_changes/{D2}.json").read_text(encoding="utf-8"))
rl = {x["old_id"]: x for x in ch.get("relinked") or []}
check("the portfolio-changes file says both were relinked, not left and new", OLD_K in rl and OLD_S in rl and rl[OLD_S]["why"] == "you said" and rl[OLD_K]["why"] == "same name"
      and not any(x["account_id"] in (OLD_K, OLD_S) for x in ch["left"]), ch)
rc, o = run("scripts/today.py", "--no-write", day=D2)
flat = " ".join(o.split())
check("/today says the rename carried the decisions over", f"{OLD_NAME} is now {NEW_NAME}" in flat and "carry over" in flat, o[:3000])
check("/today still shows the parked date under the account", "Parked: Kopi Lane" in flat, o[:3000])
check("/today names no terminal command for the link", "python3 scripts/account_links" not in o)
code = f"import status_override as S; c=S.latest_calls(); print(c.get({NEW_K!r},{{}}).get('csm_status'), {OLD_K!r} in c)"
r = subprocess.run([sys.executable, "-c", code], cwd=tmp / "scripts", capture_output=True, text=True, env=dict(env, CSM_TODAY=D2))
check("the status call follows the re-keyed account", r.stdout.strip() == "red False", r.stdout + r.stderr)
rc, o = run("scripts/daily_loop.py", day=D2)
check("daily_loop lists the decisions under today's names", NEW_NAME in o and "Kopi Lane" in o, o)

code = f"import account_links as A; r=A.rekey({{'account_id': {OLD_K!r}, 'account_name': 'x', 'evidence_keys': ['salesforce|{OLD_K}']}}); print(r['account_id'], r['evidence_keys'])"
r = subprocess.run([sys.executable, "-c", code], cwd=tmp / "scripts", capture_output=True, text=True, env=dict(env, CSM_TODAY=D2))
check("a 'wrong' keeps its evidence: a record named by the old id is the same record", r.stdout.strip() == f"{NEW_K} ['salesforce|{NEW_K}']", r.stdout + r.stderr)
code = (f"import account_links as A; r=A.rekey({{'account_id': {OLD_K!r}, 'evidence_keys': ['salesforce|{OLD_K}', 'salesforce|{OLD_K}X', '{OLD_K}|x', 'risk|pre-{OLD_K}']}});"
        "print(r['evidence_keys'])")
r = subprocess.run([sys.executable, "-c", code], cwd=tmp / "scripts", capture_output=True, text=True, env=dict(env, CSM_TODAY=D2))
check("only a key whose record id IS the old id is rewritten (an id inside another token is left alone)",
      r.stdout.strip() == str(sorted([f"salesforce|{NEW_K}", f"salesforce|{OLD_K}X", f"{OLD_K}|x", f"risk|pre-{OLD_K}"])), r.stdout + r.stderr)

# undo: she says they are different customers
rc, o = run("scripts/feedback_text.py", f"{OLD_NAME} and {NEW_NAME} are different customers", day=D2)
check("'<old> and <new> are different customers' is recorded", rc == 0 and "Recorded" in o, o)
for s in pipeline[3:]: run(*s, day=D2)
s3 = act(queue(), "Southern Cross", SC["trigger_id"])
check("after the undo the renamed account's action is open again", (s3 or {}).get("state") != "closed", s3)
k3 = act(queue(), "Kopi Lane", KL["trigger_id"])
check("the undo touches only that pair: Kopi Lane stays parked", (k3 or {}).get("state") == "closed", k3)

# a same-name link found on the day the old id left keeps holding later (state/account_links.json)
D3 = (date.fromisoformat(D1) + timedelta(days=2)).isoformat()
def links_on(day):
    r = subprocess.run([sys.executable, "-c", "import json, account_links as A; print(json.dumps(A.links()))"], cwd=tmp / "scripts", capture_output=True, text=True, env=dict(env, CSM_TODAY=day))
    try: return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError): return {"error": r.stdout + r.stderr}
rc, o = run("scripts/portfolio_changes.py", day=D3)
check("a same-name link still holds two runs later (kept when it was found)", links_on(D3).get(OLD_K, {}).get("to") == NEW_K, links_on(D3))

# an account that left on an earlier run and comes back with the same name months later is NOT linked by itself
accs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/accounts").glob("*.json")}
H_OLD = next(k for k, v in accs.items() if k not in (NEW_K, NEW_S) and v.get("segment") == "scale"); H_NAME = accs[H_OLD]["name"]; H_NEW = H_OLD + "-NEW"
held = (tmp / f"data/accounts/{H_OLD}.json").read_text(encoding="utf-8"); (tmp / f"data/accounts/{H_OLD}.json").unlink()
D4, D60 = (date.fromisoformat(D1) + timedelta(days=3)).isoformat(), (date.fromisoformat(D1) + timedelta(days=60)).isoformat()
run("scripts/portfolio_changes.py", day=D3); run("scripts/portfolio_changes.py", day=D4)
(tmp / f"data/accounts/{H_NEW}.json").write_text(held.replace(H_OLD, H_NEW), encoding="utf-8")
rc, o = run("scripts/portfolio_changes.py", day=D60)
flat = " ".join(o.split())
check("same name, but the old id left on an earlier run: no link", H_OLD not in links_on(D60), links_on(D60).get(H_OLD))
check("portfolio changes say it may be the same customer, with the words to link it", "possibly the same customer, so nothing was linked" in flat and f"say '{H_OLD} and {H_NAME} are the same customer'" in flat, o)
rc, o = run("scripts/feedback_text.py", f"{H_OLD} and {H_NAME} are the same customer", day=D60)
check("saying those words links it", rc == 0 and "Recorded" in o and links_on(D60).get(H_OLD, {}).get("to") == H_NEW and links_on(D60)[H_OLD]["why"] == "you said", (o, links_on(D60).get(H_OLD)))

shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)

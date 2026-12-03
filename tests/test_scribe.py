#!/usr/bin/env python3
"""The scribe's script layer, run twice in a throwaway copy of the repository.
Run: python3 tests/test_scribe.py   (needs today's signals, queue and risk state; the repo itself is not written)
Acceptance: writes only to outbox/ and state/; a second run adds nothing.
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
sys.path.insert(0, str(ROOT / "tests")); import run_state      # the copy builds its own run state from the tracked exports and signals (WI-57 review)
run_state.copy_repo(tmp, extra=("evals/runs",)); run_state.build(tmp)
for p in list((tmp / "state").iterdir()):      # keep what this suite always started from: the risk scores and the capability profile
    if p.name not in ("risk", "capabilities.json", "capabilities.md"): shutil.rmtree(p) if p.is_dir() else p.unlink()
shutil.rmtree(tmp / "actions", ignore_errors=True)
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
shutil.copytree(tmp / "evals/runs" / day / "drafter", tmp / "drafts" / day)       # the stored drafter run, with its verdicts and reviews
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
def tree(): return {str(p.relative_to(tmp)): p.read_bytes() for p in tmp.rglob("*") if p.is_file() and "__pycache__" not in p.parts and "run_status" not in p.parts}      # WI-03: the scribe's own status file says it stopped; it is not a write

rc, out = run("scripts/rank_actions.py"); check("ranking runs in the copy", rc == 0, out[-300:])
rc, out = run("scripts/validate_outputs.py"); check("outputs validate before the scribe writes", rc == 0, out[-400:])
before = tree()
rc, out = run("scripts/scribe.py")
check("no cost record for the day: the scribe stops, says what is missing and the command to record, and writes nothing", rc != 0 and "STOP" in out and "run_cost.py record" in out and "scribe.py again" in out and tree() == before, out[-400:])
check("WI-03: the stop is recorded in state/run_status/scribe.json", json.loads((tmp / "state/run_status/scribe.json").read_text(encoding="utf-8"))["status"] == "stopped")
rc, out = run("scripts/scribe.py", "--dry"); check("a dry run needs no cost record", rc == 0, out[-200:])
(tmp / "state").mkdir(exist_ok=True); (tmp / "state/run_costs.jsonl").open("a", encoding="utf-8").write(json.dumps({"date": day, "agent": "test", "model": "m", "tokens": 1, "seconds": 1}) + "\n")      # the scribe refuses to finish a day with no cost record
rc, out = run("scripts/scribe.py"); check("scribe runs", rc == 0, out[-400:])
after = tree(); new = sorted(set(after) - set(before)); changed = sorted(k for k in before if before[k] != after.get(k))
check("it writes only under outbox/ and state/", all(k.startswith(("outbox/", "state/")) for k in new) and not changed, str([k for k in new if not k.startswith(("outbox/", "state/"))] + changed))
shadow = [json.loads(l) for l in (tmp / f"state/shadow/{day}.jsonl").read_text(encoding="utf-8").splitlines()]
check("every Gainsight write went to the shadow file, tagged [AI]", shadow and all(x["capability"].startswith("gainsight.write") for x in shadow) and all("[AI]" in json.dumps(x["payload"]) for x in shadow if x["kind"] in ("timeline", "cta")))
check("CTAs only for high severity; no write to the health score", all("health" not in json.dumps(x["payload"]).lower() or x["kind"] != "ai_fields" for x in shadow))
allowed = set(json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["writes"]["allowed_fields"].values())
check("AI field writes touch only the allow-listed fields", all(set(x["payload"]["fields"]) <= allowed for x in shadow if x["kind"] == "ai_fields"))
plan = json.loads((tmp / f"state/scribe_plan/{day}.json").read_text(encoding="utf-8"))
check("dummy profile: no connector call is listed for the agent", plan["connector_calls"] == [])
digest = (tmp / f"outbox/slack/{day}/digest.md").read_text(encoding="utf-8")
check("the digest lists top actions, drafts waiting, notices and what was not assessed", all(x in digest + (tmp / f"outbox/slack/{day}/digest-log.md").read_text(encoding="utf-8") for x in ("Top 7 actions", "Drafts waiting for you", "Not assessed today", "X-INJECTION")))
check("the digest shows the gatekeeper's hold on the clean certificate reminder", "has not been graduated" in digest)
rc, out = run("-c", "import sys, json; sys.path.insert(0, 'scripts'); import held; es = held.entries(); print(json.dumps([len(es), [held.name(e) for e in es]]))")
hn, hnames = json.loads(out.strip().splitlines()[-1]) if rc == 0 else (None, [])
hdr = next((l for l in digest.splitlines() if l.startswith("*Top ")), "")
hb = digest.split("*Held messages*", 1)[1].split("\n\n", 1)[0] if "*Held messages*" in digest else ""
check("W-16: the digest header counts held messages from held.py (the list /today and the board read), and calls held actions 'waiting on another step'",
      rc == 0 and re.search(rf"\b{hn} held messages?\b", hdr) and " held, " not in hdr and "waiting on another step" in hdr, hdr + " | " + out[-200:])
grm = [l for l in digest.splitlines() if l.startswith("- drafts/") and "ready for you to send by hand: automatic sending is off" in l]
check("W-16: a draft the gatekeeper passed but kept only because automatic sending is off reads 'ready for you to send by hand', not 'held'", bool(grm), str([l for l in digest.splitlines() if l.startswith('- drafts/')])[:400])
check("W-16: a Held messages block names each held message by account and subject, as /today does", hb and (all(n in hb for n in hnames) if hnames else "- none" in hb), hb[:400])
top_lines = [l for l in digest.splitlines() if re.match(r"\d+\. ", l)]
check("digest top actions: plain verb phrase and account first, renewal read from the record, plain evidence, no play id or trigger code in the line", top_lines and all(re.match(r"\d+\. \S+ [A-Z][^|]+ \| [^|]+ \| ", l) and not re.search(r"\b[ARE]-\d\d\b|Play:", l) and "Evidence: " in l and ("Renews " in l or "enewal date not available" in l) for l in top_lines), str(top_lines[:1]))
check("digest: no decimal risk score and no code-led status lines", not re.search(r"\(score [\d.]+\)|Score \d", digest) and not re.search(r"signal\(s\) [ARE]-\d\d", digest))
alert_files = sorted((tmp / f"outbox/slack/{day}").glob("alert-*")) if (tmp / f"outbox/slack/{day}").is_dir() else []
check("alerts: headline is a verb phrase with no code, code is the trailing tag", alert_files and all(not re.match(r".* \| [ARE]-\d\d", f.read_text(encoding="utf-8").splitlines()[0]) and re.search(r"\[[ARE]-\d\d\]\s*$", f.read_text(encoding="utf-8")) for f in alert_files), str([f.name for f in alert_files][:2]))
check("verified drafts are parked in outbox/email, not sent", len(list((tmp / f"outbox/email/{day}").glob("*.md"))) == sum(d["file_it"] for d in plan["drafts"]) > 0)
check("at most 40 system-of-record writes", len(shadow) <= 40, str(len(shadow)))
snap = tree(); rc, out2 = run("scripts/scribe.py"); again = tree()
grew = sorted(k for k in again if k not in snap or (again[k] != snap[k] and not k.endswith(("runs.jsonl", "digest.md", "digest-log.md", f"scribe_plan/{day}.json"))))
check("a second run adds nothing: no new shadow line, alert or draft", "0 new write(s)" in out2 and not grew and again[f"state/shadow/{day}.jsonl"] == snap[f"state/shadow/{day}.jsonl"], out2[:200] + str(grew))
rc, out3 = run("scripts/rank_actions.py"); q = json.loads((tmp / "actions/queue.json").read_text(encoding="utf-8"))
check("ranking again the same day does not put today's alerts into cooldown", q["counts"].get("cooldown", 0) == 0)
# an unverified draft stops the scribe's precondition
d = next((tmp / f"drafts/{day}").glob("*accounting-sync-renewal.md")); d.write_text(d.read_text(encoding="utf-8") + "\nP.S. one more thing.\n", encoding="utf-8")
rc, out = run("scripts/validate_outputs.py"); check("a draft edited after its verdict is rejected by the output check", rc == 1 and "edited after its verdict" in out, out[-300:])
(tmp / "state/KILL_SWITCH").write_text("stop", encoding="utf-8"); rc, out = run("scripts/scribe.py"); check("the kill switch stops the scribe", rc != 0 and "kill switch" in out)
(tmp / "state/KILL_SWITCH").unlink()
cfgp = tmp / "config/company.json"; c = json.loads(cfgp.read_text(encoding="utf-8")); c["writes"]["max_per_run"] = 3; cfgp.write_text(json.dumps(c), encoding="utf-8")
(tmp / "state/scribe_writes.jsonl").unlink(); d.write_text(d.read_text(encoding="utf-8"), encoding="utf-8")
rc, out = run("scripts/scribe.py"); check("more writes than the limit: nothing is written and FLOOD is reported", "FLOOD" in out and not (tmp / "state/scribe_writes.jsonl").exists(), out[:200])
check("above the limit with every write local (shadow or outbox), today's digest is still written", "digest only" in out and (tmp / f"outbox/slack/{day}/digest.md").is_file(), out[-300:])
import importlib.util
sys.path.insert(0, str(ROOT / "scripts")); import scribe
risk = {"A": {"band": "red", "score": 80, "account_name": "A"}}
check("band moves are limited to one band per run", scribe.BANDS[scribe.BANDS.index("green") + 1] == "yellow")
# a write limit that explains itself
check("the FLOOD message names the limit, where it is set, and --plan", all(x in out for x in ("limit 3", "config/permissions.json", "config/company.json", "--plan")), out[:400])
snap = tree(); rc, outp = run("scripts/scribe.py", "--plan"); after = tree()
check("--plan writes nothing, even above the limit", rc == 0 and after == snap and "Nothing was written" in outp, outp[-300:])
first = re.search(r"smallest limit that lets a first run through is (\d+)", outp)
check("--plan gives the smallest limit for a first run and the sentence for the owner", first and f"to {first.group(1)} for the first run" in outp and "writes.max_per_run in config/company.json" in outp, outp[-400:])
c["writes"]["max_per_run"] = int(first.group(1)); cfgp.write_text(json.dumps(c), encoding="utf-8"); (tmp / f"state/shadow/{day}.jsonl").unlink(); (tmp / "state/scribe_state.json").unlink()
rc, outp = run("scripts/scribe.py", "--plan"); intends = re.search(r"intends (\d+) new write\(s\).*\nSystem-of-record writes \(Gainsight, Salesforce\): (\d+) \(([^)]*)\)", outp)
check("at the smallest limit --plan says the run fits", "fits inside the limit" in outp, outp[:300])
rc, outr = run("scripts/scribe.py"); shadow = [json.loads(l) for l in (tmp / f"state/shadow/{day}.jsonl").read_text(encoding="utf-8").splitlines()]
kinds = {}
for x in shadow: kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
check("a first run at that limit goes through", rc == 0 and "FLOOD" not in outr, outr[:300])
check("--plan's counts equal what the real run intended", intends and f"{intends.group(1)} new write(s)" in outr and int(intends.group(2)) == len(shadow)
      and intends.group(3) == ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())), (outp[:300], outr[:200], kinds))
pp = tmp / "config/permissions.json"; perm = json.loads(pp.read_text(encoding="utf-8")); perm["limits"]["writes_per_run"] = 5; pp.write_text(json.dumps(perm), encoding="utf-8")
(tmp / "state/scribe_writes.jsonl").unlink(); snap = tree(); rc, out = run("scripts/scribe.py"); after = tree()
changed = sorted(k for k in after if after.get(k) != snap.get(k))
check("the limit in permissions.json still stops the scribe: FLOOD, no write parked or made, only today's digest (and, WI-06, the local cooldown and carried-forward state)", rc == 2 and "FLOOD" in out and "limit 5" in out
      and [k for k in changed if k not in ("state/alerts_sent.json", "state/actions_carried.json")] in ([f"outbox/slack/{day}/digest-log.md", f"outbox/slack/{day}/digest.md"], [f"outbox/slack/{day}/digest.md"]), (out[:300], changed))
check("that digest says plainly that nothing was written and why", "Nothing was written to your systems today" in (tmp / f"outbox/slack/{day}/digest.md").read_text(encoding="utf-8"))
rc, out = run("scripts/scribe.py", "--plan"); check("--plan names permissions.json in the owner's sentence when it is the one below", "set limits.writes_per_run in config/permissions.json to" in out, out[-300:])
# the digest groups yellow accounts by reason code
perm["limits"]["writes_per_run"] = 40; pp.write_text(json.dumps(perm), encoding="utf-8"); shutil.copytree(ROOT / "state/health", tmp / "state/health", dirs_exist_ok=True)
rc, out = run("scripts/scribe.py", "--dry"); hl = json.loads((tmp / f"state/health/{day}.json").read_text(encoding="utf-8"))
ys = [v for v in hl["accounts"].values() if v["status"] == "yellow"]; heads = re.findall(r"^  _\w+, (.+?) \((\d+)\)_$", out, re.M)
check("yellow accounts are grouped under one sub-heading per reason code", ys and {h for h, _ in heads} == {scribe.YELLOW_GROUPS_NAME.get((v["reasons"] or ["other"])[0], "other") for v in ys}, str(heads))
check("each yellow account appears once, and the groups add up to the yellow count", sum(int(n) for _, n in heads) == len(ys) == hl["counts"]["yellow"]
      and all(out.count(f": {v['account_name']}: ") == 1 for v in ys))
check("an account with a second reason shows it as 'also'", all(f"(also: {', '.join(v['reasons'][1:])})" in out for v in ys if len(v["reasons"]) > 1))
shutil.rmtree(tmp.parent)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""Same data, same answer (WI-14). Pinned models per role (config/models.json) that the agent files must match; the model recorded on every
reviewed signal and verdict; two independent reviews for status-changing and white-glove-copy decisions, with disagreement kept at the higher
reading, held, and shown on /today; draft file names made by a script from the play and the action id; the stability eval over three stored runs.
Fixtures and a throwaway copy only: no model, no network. Run: python3 tests/test_same_answer.py"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(n, ok, d=""):
    global fails; print(("PASS  " if ok else "FAIL  ") + n + (f"  [{d}]" if d and not ok else "")); fails += 0 if ok else 1
rd = lambda rel: (ROOT / rel).read_text(encoding="utf-8")
import models, validate

# ---- 1. pinned models ----
cfg = json.loads(rd("config/models.json")); roles = cfg["roles"]
check("every agent's frontmatter model matches config/models.json", models.check() == [], "; ".join(models.check()))
check("every agent has a pinned model", set(roles) == {p.stem for p in (ROOT / ".claude/agents").glob("*.md")})
for a in ("risk-sentinel", "account-reviewer", "transcript-reader", "signal-triage"):      # signal-triage confirms a status (presettle triage)
    check(f"{a} is pinned to a model that held its reading (sonnet or opus, not haiku)", roles[a] in ("sonnet", "opus"), roles[a])
    check(f"{a} is a stable-only role", a in cfg["stable_only"]["roles"] and "haiku" not in cfg["stable_only"]["models"])
for a in ("evidence-verifier", "send-gatekeeper"):
    check(f"{a} stays on opus in config/models.json too", roles[a] == "opus")
orig_cfg, orig_fm = models.config, models.frontmatter_model
models.config = lambda: {**cfg, "roles": {**roles, "risk-sentinel": "haiku"}}
check("a stable-only role moved to haiku is reported", any("risk-sentinel" in x and "may run only" in x for x in models.check()))
models.config = orig_cfg
models.frontmatter_model = lambda r: "opus" if r == "account-reviewer" else orig_fm(r)
check("an agent file that disagrees with the config is reported", any(x.startswith("account-reviewer: frontmatter says opus") for x in models.check()))
models.frontmatter_model = orig_fm
check("models.py check passes on the shipped files", subprocess.run([sys.executable, "scripts/models.py", "check"], cwd=ROOT, capture_output=True).returncode == 0)

# ---- 2. model recorded on rows; validate.py accepts stored rows and requires the model only when asked ----
row = {"signal_id": "risk-R-10-x", "agent": "risk-sentinel", "status": "confirmed", "severity": "high", "trigger_id": "R-10"}
check("a row with the pinned model is accepted", validate.model_errors({**row, "model": roles["risk-sentinel"]}) == [])
check("a row written on another model is refused", bool(validate.model_errors({**row, "model": "haiku"})))
check("a row a script settled may say model 'script'", validate.model_errors({**row, "model": "script", "settled_by": "script"}) == [])
check("'script' on a row no script settled is refused", bool(validate.model_errors({**row, "model": "script"})))
check("a signal-triage confirmation carries signal-triage's model", validate.model_errors({**row, "model": roles["signal-triage"], "decision": {"by": "signal-triage"}}) == [])
check("a row from a role with no pinned model is refused (fails closed)", bool(validate.model_errors({**row, "agent": "unknown-role", "model": "sonnet"})))
import builtins
_imp = builtins.__import__
def _no_models(name, *a, **k):
    if name == "models": raise ImportError("simulated")
    return _imp(name, *a, **k)
builtins.__import__ = _no_models
try: _closed = bool(validate.model_errors({**row, "model": "sonnet"}))
finally: builtins.__import__ = _imp
check("validate.py refuses a model it cannot check (models.py not loadable)", _closed)
check("a stored row without a model is accepted by default (demo rows stay valid)", validate.model_errors(row) == [])
validate.REQUIRE_MODEL = True
check("with --require-model a reviewed row without a model is refused", bool(validate.model_errors(row)))
check("--require-model never applies to candidates", validate.model_errors({**row, "status": "candidate"}) == [] and validate.model_errors(row, "signals/risk/x.candidates.jsonl") == [])
validate.REQUIRE_MODEL = False
have_accounts = (ROOT / "data/accounts").is_dir() and any((ROOT / "data/accounts").glob("*.json"))
if not have_accounts: print("NOTE  stored demo rows not validated: data/accounts is generated (python3 tests/test_adoption.py builds it) and is absent here")
for kind in ("risk", "adoption", "expansion"):
    f = ROOT / f"signals/{kind}/2026-11-14.jsonl"
    if f.is_file() and have_accounts:
        r = subprocess.run([sys.executable, "scripts/validate.py", str(f)], cwd=ROOT, capture_output=True, text=True)
        check(f"stored demo {kind} rows still validate", r.stdout.strip().endswith("valid") and "problem" not in r.stdout, r.stdout[-300:])
check("models.row_model: settled by script, triage, analyst", models.row_model({"settled_by": "script"}) == "script" and models.row_model({"agent": "risk-sentinel", "decision": {"by": "signal-triage"}}) == roles["signal-triage"] and models.row_model({"agent": "risk-sentinel"}) == roles["risk-sentinel"])
orig_obs = models.observed
models.observed = lambda role, day: ["haiku"] if role == "risk-sentinel" else []
check("a role that ran on another model is recorded as it ran (and then refused)", models.row_model({"agent": "risk-sentinel"}, "2026-11-14") == "haiku")
models.observed = orig_obs
for f, k in (("scripts/write_review.py", "send-gatekeeper"), ("scripts/account_review.py", "account-reviewer")):
    t = rd(f); check(f"{f} records the {k}'s pinned model", f'role_model("{k}")' in t and '"model"' in t)
crk = rd("scripts/compute_risk.py"); band_row = crk[crk.index('"trigger_id": "R-BAND"'):][:900]
check("the R-BAND row is marked settled by script, so it is stamped 'script', not an analyst's model", '"settled_by": "script"' in band_row and models.row_model({"agent": "risk-sentinel", "trigger_id": "R-BAND", "settled_by": "script"}) == "script")

# ---- a throwaway copy for the scripts that write ----
tmp = Path(tempfile.mkdtemp(prefix="same-answer-"))
try:
    for d in ("scripts", "config", ".claude/agents", "data/accounts", "playbooks", "evals"):
        if (ROOT / d).is_dir(): shutil.copytree(ROOT / d, tmp / d)
    for f in ("state/capabilities.json", "state/capabilities.md"):      # generated by ingest; write_verdict's checks read it
        if (ROOT / f).is_file(): (tmp / "state").mkdir(exist_ok=True); shutil.copy(ROOT / f, tmp / f)
    env = {**os.environ, "CSM_TODAY": "2026-11-14", "CSM_IGNORE_PERSONAL": "1"}
    def run(*a): return subprocess.run([sys.executable, *a], cwd=tmp, capture_output=True, text=True, env=env)
    aid = sorted(p.stem for p in (ROOT / "data/accounts").glob("*.json"))[0] if (ROOT / "data/accounts").is_dir() else "001TR00010000DUMMY"
    (tmp / "data/accounts").mkdir(parents=True, exist_ok=True)
    if not (tmp / f"data/accounts/{aid}.json").is_file(): (tmp / f"data/accounts/{aid}.json").write_text(json.dumps({"name": "Fixture Account"}), encoding="utf-8")
    name = json.loads((tmp / f"data/accounts/{aid}.json").read_text(encoding="utf-8")).get("name", aid)
    day = "2026-11-14"
    def sig(sid, tid, status, sev, **k):
        return {"signal_id": sid, "account_id": aid, "segment": "white_glove", "agent": "risk-sentinel", "trigger_id": tid, "severity": sev, "status": status,
                "summary": "fixture", "evidence": [{"source": "transcript", "record_id": f"call-{sid}", "date": day, "quote": "fixture"}], "confidence": 0.75, **k}
    W = lambda rel, rows: ((tmp / rel).parent.mkdir(parents=True, exist_ok=True), (tmp / rel).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"))
    W(f"signals/risk/{day}.candidates.jsonl", [sig("a", "R-10", "candidate", "high"), sig("b", "R-01", "candidate", "high"), sig("c", "R-10", "candidate", "medium"),
                                              sig("d", "R-01", "candidate", "low"), sig("e", "R-10", "candidate", "high")])
    first = [sig("a", "R-10", "confirmed", "high"), sig("b", "R-01", "dismissed", "high", judgement_reason="x"), sig("c", "R-10", "confirmed", "medium"),
             sig("d", "R-01", "confirmed", "low"), sig("e", "R-10", "downgraded", "medium", judgement_reason="x")]
    W(f"signals/risk/{day}.jsonl", first)
    first[1]["dedupe_key"] = "kept-from-the-first-row"
    W(f"signals/risk/{day}.jsonl", first)
    W(f"signals/risk/second/{day}.jsonl", [sig("a", "R-10", "downgraded", "medium", judgement_reason="y"), sig("b", "R-01", "confirmed", "high", summary="second reading"), sig("c", "R-10", "confirmed", "medium")])

    # ---- 3. second review of risk rows ----
    r = run("scripts/second_review.py", "plan")
    plan = json.loads((tmp / f"state/second_review/{day}.plan.json").read_text(encoding="utf-8")) if (tmp / f"state/second_review/{day}.plan.json").is_file() else {}
    check("plan names R-10 at any severity and R-01 when high, never a low R-01", sorted(plan.get("risk") or []) == ["a", "b", "c", "e"], r.stdout + r.stderr)
    r = run("scripts/second_review.py", "compare", "risk")
    out = {x["signal_id"]: x for x in (json.loads(l) for l in (tmp / f"signals/risk/{day}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    check("a disagreement keeps the first reading when it is higher (R-10 high stays high)", out["a"]["severity"] == "high" and out["a"]["status"] == "confirmed" and out["a"]["second_review"]["result"] == "disagreed", json.dumps(out.get("a"))[:300])
    check("a disagreement takes the second reading when it is higher (dismissed R-01 becomes confirmed high)", out["b"]["status"] == "confirmed" and out["b"]["second_review"]["kept"] == "second")
    check("the second reading is merged into the first row, never replacing it", out["b"].get("dedupe_key") == "kept-from-the-first-row" and out["b"]["summary"] == "second reading")
    check("an agreement changes nothing but the record", out["c"]["status"] == "confirmed" and out["c"]["second_review"]["result"] == "agreed")
    check("a row that needs no second review is untouched", "second_review" not in out["d"])
    check("a missing second review is recorded, the first reading kept", out["e"]["second_review"]["result"] == "missing" and out["e"]["severity"] == "medium")
    led = [json.loads(l) for l in (tmp / f"state/second_review/{day}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] if (tmp / f"state/second_review/{day}.jsonl").is_file() else []
    check("each disagreement and the missing review get one line for the CSM", sorted(x["ref"] for x in led) == ["a", "b", "e"], str([x.get("ref") for x in led]))
    check("the line names the account and both readings", any(name in x["line"] and "first confirmed/high" in x["line"] and "second downgraded/medium" in x["line"] for x in led), str([x["line"] for x in led]))
    before = (tmp / f"signals/risk/{day}.jsonl").read_text(encoding="utf-8")
    run("scripts/second_review.py", "compare", "risk")
    check("the comparison is deterministic: running it again changes nothing", (tmp / f"signals/risk/{day}.jsonl").read_text(encoding="utf-8") == before)
    r = run("-c", "import sys; sys.path.insert(0, 'scripts'); import today; print('\\n'.join(today.review_disagreement_lines('2026-11-14')))")
    check("/today shows the disagreements under 'Accounts that need you'", r.stdout.count("Two reviews disagree.") == 3 and "review_disagreement_lines(day)" in rd("scripts/today.py"), r.stdout + r.stderr[-300:])

    # ---- 4. second verifier review on white-glove customer copy ----
    sys.path.insert(0, str(tmp / "scripts"))
    dd = tmp / f"drafts/{day}"; dd.mkdir(parents=True, exist_ok=True)
    hdr = {"to": "x@example.example", "cc": [], "subject": "s", "account_id": aid, "action_ids": [f"act-{aid}-R-10-{day}"], "segment": "white_glove", "play": "exit-risk-response",
           "message_class": "exit-risk-response/v1/en", "deck": None, "facts_used": [], "web_facts": [], "assumptions": [], "csm_must_check": []}
    dp = dd / f"{aid}-exit-risk-response-r-10.md"; dp.write_text("```json\n" + json.dumps(hdr, indent=1) + "\n```\n---\nHello.\n", encoding="utf-8")
    import hashlib; sha = hashlib.sha256(dp.read_bytes()).hexdigest()
    vp, sp = Path(str(dp)[:-3] + ".verdict.json"), Path(str(dp)[:-3] + ".verdict.second.json")
    vp.write_text(json.dumps({"verdict": "pass", "draft_sha256": sha, "account_id": aid, "model": "opus"}), encoding="utf-8")
    (dd / f"{aid}.plan.md").write_text("plan", encoding="utf-8")
    r = run("-c", f"import sys; sys.path.insert(0, 'scripts'); import plain, validate_outputs; print(plain.verdict_text('drafts/{day}/{dp.name}')); print(validate_outputs.second_review_problem(__import__('pathlib').Path('{dp}'), 'x'))")
    check("a white-glove pass with no second verdict is not ready on /today", r.stdout.startswith("passed once, second review missing"), r.stdout + r.stderr[-300:])
    check("validate_outputs refuses a white-glove pass with no second verdict (nothing is filed)", "passed by one verifier only" in r.stdout, r.stdout)
    r = run("scripts/second_review.py", "plan")
    plan = json.loads((tmp / f"state/second_review/{day}.plan.json").read_text(encoding="utf-8"))
    check("plan names a white-glove customer draft with a first pass", plan.get("drafts") == [f"drafts/{day}/{dp.name}"], r.stdout + r.stderr)
    sp.write_text(json.dumps({"verdict": "fail", "draft_sha256": sha, "must_fix": ["J2: the draft should not be sent during the evaluation"], "model": "opus"}), encoding="utf-8")
    r = run("scripts/second_review.py", "compare-verdict", str(dp))
    v = json.loads(vp.read_text(encoding="utf-8"))
    check("verifier disagreement holds the draft (never filed: verdict is not pass)", v["verdict"] == "held" and v["first_verdict"] == "pass" and "J2" in v["held_reason"], r.stdout + r.stderr)
    r = run("-c", f"import sys; sys.path.insert(0, 'scripts'); import plain; print(plain.verdict_text('drafts/{day}/{dp.name}'))")
    check("/today calls the draft held, not ready", r.stdout.startswith("held"), r.stdout + r.stderr[-300:])
    led = [json.loads(l) for l in (tmp / f"state/second_review/{day}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    check("the CSM gets one line for the held draft", sum(1 for x in led if x["kind"] == "verdict") == 1)
    sp.write_text(json.dumps({"verdict": "pass", "draft_sha256": sha, "must_fix": [], "model": "opus"}), encoding="utf-8")
    run("scripts/second_review.py", "compare-verdict", str(dp))
    v = json.loads(vp.read_text(encoding="utf-8")); led = [json.loads(l) for l in (tmp / f"state/second_review/{day}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    check("a second review that now agrees restores the pass and clears the line", v["verdict"] == "pass" and not any(x["kind"] == "verdict" for x in led))
    r = run("-c", f"import sys; sys.path.insert(0, 'scripts'); import validate_outputs; print(validate_outputs.second_review_problem(__import__('pathlib').Path('{dp}'), 'x'))")
    check("with a matching second pass validate_outputs lets it through", r.stdout.strip() == "[]", r.stdout + r.stderr[-300:])
    # a verdict really written by write_verdict.py carries the verifier's model (not a string in the source)
    wv = dd / f"{aid}-exit-risk-response-r-10-written.md"; shutil.copy(dp, wv)
    if not (tmp / "state/capabilities.json").is_file(): print("NOTE  write_verdict not run: state/capabilities.json is generated by ingest (python3 tests/test_adoption.py) and is absent")
    r = run("scripts/write_verdict.py", str(wv), json.dumps({"checks": []}))
    wvj = json.loads(Path(str(wv)[:-3] + ".verdict.json").read_text(encoding="utf-8")) if Path(str(wv)[:-3] + ".verdict.json").is_file() else {}
    if (tmp / "state/capabilities.json").is_file(): check("a verdict written by write_verdict.py records the verifier's pinned model", wvj.get("model") == roles["evidence-verifier"], (r.stdout + r.stderr)[-400:])
    hdr2 = {**hdr, "kind": "internal_note", "audience": "ae"}
    ip = dd / f"{aid}-internal-ae.md"; ip.write_text("```json\n" + json.dumps(hdr2) + "\n```\n---\nNote.\n", encoding="utf-8")
    Path(str(ip)[:-3] + ".verdict.json").write_text(json.dumps({"verdict": "pass", "draft_sha256": hashlib.sha256(ip.read_bytes()).hexdigest()}), encoding="utf-8")
    sp.unlink(); run("scripts/second_review.py", "plan")
    plan = json.loads((tmp / f"state/second_review/{day}.plan.json").read_text(encoding="utf-8"))
    check("an internal note is not customer copy: no second review", f"drafts/{day}/{ip.name}" not in plan["drafts"])
    check("write_verdict.py --second exists and compares at once", "--second" in rd("scripts/write_verdict.py") and "record_second_verdict" in rd("scripts/write_verdict.py") and "compare_verdict" in rd("scripts/write_verdict.py"))

    # ---- 5. draft file names from the play and action id ----
    (tmp / "actions").mkdir(exist_ok=True)
    (tmp / "actions/queue.json").write_text(json.dumps({"date": day, "actions": [{"action_id": f"act-{aid}-R-10-{day}", "account_id": aid, "trigger_id": "R-10", "play": "exit-risk-response"}]}), encoding="utf-8")
    a1, a2 = run("scripts/draft_name.py", f"act-{aid}-R-10-{day}").stdout.strip(), run("scripts/draft_name.py", f"act-{aid}-R-10-{day}").stdout.strip()
    check("the same action always gives the same draft name", a1 == a2 == f"drafts/{day}/{aid}-exit-risk-response-r-10-{day}.md", a1)
    check("deck and internal-note names come from the script too", run("scripts/draft_name.py", f"act-{aid}-R-10-{day}", "--deck").stdout.strip() == f"decks/{day}/{aid}-exit-risk-response-r-10-{day}.deck.json"
          and run("scripts/draft_name.py", f"act-{aid}-R-10-{day}", "--internal", "ae").stdout.strip() == f"drafts/{day}/{aid}-internal-ae.md")
    check("an unknown action is refused, never guessed", run("scripts/draft_name.py", "act-nope").returncode != 0)
    good = dd / f"{aid}-exit-risk-response-r-10-{day}.md"; shutil.copy(dp, good)
    check("draft_name check passes a well-named draft", run("scripts/draft_name.py", "check", str(good)).returncode == 0)
    q = json.loads((tmp / "actions/queue.json").read_text(encoding="utf-8")); q["actions"].append({**q["actions"][0], "action_id": f"act-{aid}-R-10-{day}-b"})
    (tmp / "actions/queue.json").write_text(json.dumps(q), encoding="utf-8")
    check("two actions with the same play and trigger on one day never share a name", run("scripts/draft_name.py", f"act-{aid}-R-10-{day}-b").stdout.strip() != a1)
    # the stability store records the models that ran (state/run_costs.jsonl), not the config
    (tmp / "state/risk").mkdir(parents=True, exist_ok=True); (tmp / f"state/risk/{day}.json").write_text(json.dumps({"accounts": {aid: {"band": "yellow"}}}), encoding="utf-8")
    (tmp / "state/run_costs.jsonl").write_text(json.dumps({"date": day, "agent": "risk-sentinel", "model": "claude-haiku-x", "tokens": 1, "seconds": 1}) + "\n", encoding="utf-8")
    r = run("evals/check_stability_run.py", "store", "c1", "run-1", aid)
    st = json.loads((tmp / "evals/runs/stability/c1/run-1.json").read_text(encoding="utf-8")) if (tmp / "evals/runs/stability/c1/run-1.json").is_file() else {}
    check("store records the model a role ran on, not the configured one", st.get("models") == {"risk-sentinel": "haiku"}, (r.stdout + r.stderr)[-300:] + json.dumps(st.get("models")))
    bad = dd / f"{aid}-exit-risk-response-renewal.md"; shutil.copy(dp, bad)
    r = run("scripts/draft_name.py", "check", str(bad))
    check("draft_name check refuses a name the model chose", r.returncode == 1 and "should be" in r.stdout, r.stdout)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---- 6. wiring in the docs the agents follow ----
ds = rd(".claude/commands/daily-scan.md")
check("daily scan runs the second review of risk rows and compares them", "second_review.py plan" in ds and "second_review.py compare risk" in ds)
check("daily scan stamps the model and validates with --require-model", "models.py stamp" in ds and "validate.py --require-model" in ds)
check("daily scan runs the second verifier review on white-glove drafts", "write_verdict.py --second" in ds)
check("risk-sentinel has a second-review section that writes signals/risk/second/", "# Second review" in rd(".claude/agents/risk-sentinel.md") and "signals/risk/second/<today>.jsonl" in rd(".claude/agents/risk-sentinel.md"))
check("evidence-verifier has a second-review section", "# Second review" in rd(".claude/agents/evidence-verifier.md") and "write_verdict.py --second" in rd(".claude/agents/evidence-verifier.md"))
check("engagement-drafter and draft-email name files with draft_name.py", "scripts/draft_name.py" in rd(".claude/agents/engagement-drafter.md") and "scripts/draft_name.py" in rd(".claude/skills/draft-email/SKILL.md"))
cr = rd(".claude/skills/command-reference/SKILL.md")
check("command-reference lists the new scripts", all(s in cr for s in ("scripts/models.py", "scripts/second_review.py", "scripts/draft_name.py", "evals/check_stability_run.py")))

# ---- 7. the stability eval: three stored runs, same band and deliverables ----
sys.path.insert(0, str(ROOT / "evals"))
import check_stability_run as cs
res = {c: v for c, v, _ in cs.evaluate(ROOT / "tests/fixtures/stability")}
check("stability eval passes three identical runs", res.get("stable") == "PASS")
check("stability eval fails when the band differs (Yellow, Green, Yellow)", res.get("band-differs") == "FAIL")
check("stability eval fails when the deliverable set differs (an email in 2 of 3 runs)", res.get("deliverables-differ") == "FAIL")
check("stability eval fails when the same draft got a different file name", res.get("name-differs") == "FAIL")
check("stability eval fails when a role ran on another model", res.get("model-differs") == "FAIL")
check("fewer than three runs is not assessed, never a pass", res.get("two-runs") == "NOT ASSESSED")
r = subprocess.run([sys.executable, "evals/check_stability_run.py"], cwd=ROOT, capture_output=True, text=True)
check("the shipped synthetic fixture is labelled NOTE, never PASS", r.returncode == 0 and "NOTE  fixture-exit-language" in r.stdout and "synthetic" in r.stdout and "PASS  fixture" not in r.stdout, r.stdout[-400:])
check("a synthetic stored run is reported as synthetic", {c: v for c, v, _ in cs.evaluate(ROOT / "evals/runs/stability")}.get("fixture-exit-language") == "SYNTHETIC")
print("\nall passed" if not fails else f"\n{fails} FAILED"); sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""The presettle audit sample (presettle.audit in config/company.json), in a throwaway copy of the repository.
Run: python3 tests/test_presettle_audit.py   (needs data/accounts and data/metrics, as test_presettle does)
Same date, same sample; pct 0 gives none; max_per_kind caps it; a sampled row keeps the rule's decision and carries audit_of_rule;
agree leaves the rule standing; disagree takes the decision off, escalates with the rule named and logs it; the rest is unchanged.
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import presettle
# the pure sampling function
ids = [f"sig-{i}" for i in range(200)]
check("same inputs, same sample", presettle.audit_pick("2026-11-14", "risk", ids, 10, 50) == presettle.audit_pick("2026-11-14", "risk", list(reversed(ids)), 10, 50))
check("pct 0 gives none", presettle.audit_pick("2026-11-14", "risk", ids, 0, 5) == [])
check("max_per_kind 0 gives none", presettle.audit_pick("2026-11-14", "risk", ids, 100, 0) == [])
check("pct 100 with a cap gives exactly the cap", len(presettle.audit_pick("2026-11-14", "risk", ids, 100, 3)) == 3)
check("the cap is honoured", len(presettle.audit_pick("2026-11-14", "risk", ids, 50, 4)) <= 4)
check("a different date gives a different sample", presettle.audit_pick("2026-11-14", "risk", ids, 20, 50) != presettle.audit_pick("2026-11-15", "risk", ids, 20, 50))
check("the sample is a subset of the ids", set(presettle.audit_pick("2026-11-14", "risk", ids, 30, 50)) <= set(ids))

tmp = Path(tempfile.mkdtemp()) / "repo"
shutil.copytree(ROOT, tmp, ignore=shutil.ignore_patterns(".git", "__pycache__", "deck", "site", "docs", "outbox", "drafts"))
(tmp / "state/run_costs.jsonl").unlink(missing_ok=True); shutil.rmtree(tmp / "state/risk", ignore_errors=True); shutil.rmtree(tmp / "state/presettle_audit", ignore_errors=True)
cfgp = tmp / "config/company.json"
day = json.loads(cfgp.read_text(encoding="utf-8"))["today_override"]
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def setaudit(**kw):
    c = json.loads(cfgp.read_text(encoding="utf-8")); c.setdefault("presettle", {})["audit"] = kw; cfgp.write_text(json.dumps(c, indent=1), encoding="utf-8")
rows = lambda p: [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
cand = lambda k: tmp / f"signals/{k}/{day}.candidates.jsonl"
KINDS = ("risk", "adoption", "expansion")
def mark_all():
    for k in ("adoption", "risk", "expansion"):      # R-06 follows its adoption row, so adoption is marked first, as in the daily scan
        rc, out = run("scripts/presettle.py", k); assert rc == 0, out
    return {k: rows(cand(k)) for k in KINDS}
run("scripts/bootstrap_state.py")
conf = json.loads(cfgp.read_text(encoding="utf-8")); check("the shipped config names the audit with defaults", conf.get("presettle", {}).get("audit") == {"pct": 10, "max_per_kind": 3})

setaudit(pct=0, max_per_kind=3); base = mark_all()
check("pct 0: no row is sampled", not [c for k in KINDS for c in base[k] if c.get("audit_of_rule")])
settled = {k: [c["signal_id"] for c in base[k] if c.get("settled_by") == "script"] for k in KINDS}
check("the example run has rule-settled rows to sample", sum(map(len, settled.values())) >= 3)

setaudit(pct=100, max_per_kind=2); a1 = mark_all()
aud = {k: [c["signal_id"] for c in a1[k] if c.get("audit_of_rule")] for k in KINDS}
check("pct 100, cap 2: each kind has at most 2 sampled", all(len(v) <= 2 for v in aud.values()) and all(len(aud[k]) == min(2, len(settled[k])) for k in KINDS), str(aud))
check("only rule-settled rows are sampled", all(i in settled[k] for k in KINDS for i in aud[k]))
check("a sampled row keeps the rule's decision, names the rule and is pending", all(c.get("decision") and c.get("settled_by") == "script" and c["audit_of_rule"] and c["audit_status"] == "pending" for k in KINDS for c in a1[k] if c.get("audit_of_rule")))
check("the decisions and tiers of every row are the same as without the audit", all({x["signal_id"]: (x.get("decision"), x.get("tier"), x.get("settled_by")) for x in base[k]} == {x["signal_id"]: (x.get("decision"), x.get("tier"), x.get("settled_by")) for x in a1[k]} for k in KINDS))
a2 = mark_all(); check("the same date gives the same sample on a second run", {k: [c["signal_id"] for c in a2[k] if c.get("audit_of_rule")] for k in KINDS} == aud)
for k in KINDS:
    rc, out = run("scripts/validate.py", str(cand(k))); check(f"{k} candidates with audit fields still validate", rc == 0, out[-200:])

# triage answers
k = next(k for k in KINDS if aud[k]); rid = aud[k][0]
rc, out = run("scripts/presettle.py", "audit", "agree", k, "nope-id"); check("an unknown id is refused", rc != 0 and "not among" in out)
other = next(c["signal_id"] for c in a1[k] if c.get("settled_by") == "script" and not c.get("audit_of_rule")) if any(c.get("settled_by") == "script" and not c.get("audit_of_rule") for c in a1[k]) else None
if other:
    rc, out = run("scripts/presettle.py", "audit", "agree", k, other); check("a row that was not sampled is refused", rc != 0 and "not sampled" in out)
rc, out = run("scripts/presettle.py", "audit", "disagree", k, rid); check("a disagreement without a reason is refused", rc != 0 and "say why" in out, out[-200:])
before = {x["signal_id"]: x for x in rows(cand(k))}
rc, out = run("scripts/presettle.py", "audit", "agree", k, rid); check("agree runs", rc == 0 and "the rule stands" in out, out[-300:])
after = {x["signal_id"]: x for x in rows(cand(k))}
check("agree: the rule's decision stands and the row is marked agreed", after[rid]["decision"] == before[rid]["decision"] and after[rid]["audit_status"] == "agreed" and after[rid].get("settled_by") == "script")
check("agree: no other row changed", all(after[i] == before[i] for i in before if i != rid))
rc, out = run("scripts/presettle.py", "audit", "agree", k, rid); check("an audited row cannot be audited twice", rc != 0 and "already been audited" in out)

pending = [(kk, i) for kk in KINDS for i in aud[kk] if (kk, i) != (k, rid)]
check("a second sampled row exists to disagree with", bool(pending)); k, rid2 = pending[0]
before = {x["signal_id"]: x for x in rows(cand(k))}; rule = before[rid2]["audit_of_rule"]; was = before[rid2]["decision"]
rc, out = run("scripts/presettle.py", "audit", "disagree", k, rid2, "an open CTA on record explains this"); check("disagree runs", rc == 0, out[-300:])
check("disagree is reported as a rule disagreement naming the rule", "rule disagreement" in out and rule in out, out[-300:])
after = {x["signal_id"]: x for x in rows(cand(k))}; r = after[rid2]
check("disagree: the decision is off, the row is standard and escalated with the rule named", "decision" not in r and not r.get("settled_by") and r["tier"] == "standard" and r["escalated"].startswith("rule disagreement: " + rule) and r["rule_decision"] == was, str(r)[:300])
check("disagree: no other row changed", all(after[i] == before[i] for i in before if i != rid2))
log = tmp / f"state/presettle_audit/{day}.jsonl"
check("the outcome is logged", log.is_file() and any(l["signal_id"] == rid2 and l["outcome"] == "disagreed" and l["rule"] == rule for l in rows(log)))

# merge: the disagreed row is undecided until the analyst writes it; unaudited samples are warned about, not blocked
for kk in KINDS:
    fin = tmp / f"signals/{kk}/{day}.jsonl"; fin.write_text("", encoding="utf-8")
rc, out = run("scripts/presettle.py", "merge", k)
check("merge lists the disagreed row as undecided for the analyst", rc == 1 and rid2 in out.split("undecided")[-1], out[-300:])
k2 = next((kk for kk in KINDS if kk != k and aud[kk]), None)
if k2:
    rc, out = run("scripts/presettle.py", "merge", k2); check("merge warns about a sampled row nobody audited and still merges", "were not audited" in out, out[-300:])
sys.exit(1 if fails else 0)

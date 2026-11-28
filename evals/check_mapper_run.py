#!/usr/bin/env python3
"""Scores how new or renamed columns are mapped, on a seeded fictional export with an answer key (scripts/generate_flex_export.py).

Usage: python3 evals/check_mapper_run.py [--seed 7] [--proposals evals/runs/2026-11-14/data_mapper/proposals.json]
Fifteen columns, each with a known truth: auto (the rules read it as a rule match: a proposal, used by nothing until the CSM confirms), map (the data-mapper proposes the right field), ask (the owner is asked),
extra (left as context), withheld (reads like an instruction). A column is right when the outcome is its truth (ask and extra count as one safe outcome: neither is used by a rule; the strict score, which also counts the
difference, is printed beside it): a wrong automatic map, a proposal the check refuses, or no proposal all count as wrong. Bar: at least 14 of 15 with the stored data-mapper proposals; the rules alone must get
every auto and withheld column right and map nothing wrongly. No model runs here: the proposals are a stored run (evals/runs/.../data_mapper/), made by the
data-mapper agent as a subagent on this seed's pack.
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def arg(flag, default):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default
SEED = int(arg("--seed", 7))
PROPOSALS = Path(arg("--proposals", str(ROOT / "evals/runs/2026-11-14/data_mapper/proposals.json")))
BAR = 14

def build(seed, tmp):
    """Generate the export, ingest it in a throwaway copy, return (key, capabilities, pack)."""
    d = tmp / f"seed{seed}"; d.mkdir()
    subprocess.run([sys.executable, str(ROOT / "scripts/generate_flex_export.py"), str(d), "--seed", str(seed)], cwd=ROOT, check=True, capture_output=True)
    repo = d / "repo"
    shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "__pycache__", "evals", "outbox", "drafts", "decks", "actions", "dist"))
    r = subprocess.run([sys.executable, "scripts/ingest.py", str(d / "inbox")], cwd=repo, capture_output=True, text=True, env={**os.environ, "CSM_IGNORE_PERSONAL": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    if r.returncode: sys.exit(f"STOP: ingest failed: {(r.stdout + r.stderr)[-600:]}")
    return json.loads((d / "answer_key.json").read_text(encoding="utf-8")), json.loads((repo / "state/capabilities.json").read_text(encoding="utf-8")), json.loads((repo / "state/mapping/pack.json").read_text(encoding="utf-8")), d

def outcomes(key, caps, pack, proposals):
    """{column index: outcome} for the fifteen columns: ('map', field) | ('ask',) | ('extra',) | ('withheld',) | None."""
    import accept_data
    from common import contract
    fields = caps["sources"]["account"]["fields"]
    props = {r["id"]: r for r in accept_data.check_proposals(pack, proposals, contract())["results"]} if proposals else {}
    file = key["file"]; wh = {w["column"] for w in caps["flex"]["withheld"] if w["file"] == file}
    out = []
    for c in key["columns"]:
        if c["truth"] == "withheld":
            out.append(("withheld",) if (f"column {c['position']} of the file" in wh or c["column"] in wh) else None); continue  # a column withheld for its values is named; one withheld for its header is only a position
        mapped = next((f"account.{f}" for f, v in fields.items() if v.get("column") == c["column"] and v.get("present")), None)
        if mapped: out.append(("map", mapped)); continue
        cid = accept_data.col_id(file, c["column"]); p = props.get(cid)
        rr = next((x.get("rule_reading") for x in pack["columns"] if x["id"] == cid), None)
        if (not p or p["status"] != "ok") and rr: out.append(("map", rr["field"])); continue      # a rule match: the reading the CSM is asked to confirm
        if not p or p["status"] != "ok": out.append(None); continue
        if rr and (p["decision"] != "map" or p["field"] != rr["field"]): out.append(None); continue      # a disagreement is a conflict left to the CSM, not a right answer
        out.append(("map", p["field"]) if p["decision"] == "map" else (("ask",) if p["decision"] == "ask_owner" else ("extra",)))
    return out

def truth(c):
    return ("withheld",) if c["truth"] == "withheld" else ("ask",) if c["truth"] == "ask" else ("extra",) if c["truth"] == "extra" else ("map", c["field"])

def right(c, g, strict=False):
    """Right when the outcome is the truth. By default a column whose truth is ask or extra is also right as the other of the two: neither is used by
    a rule, so the cost of the difference is a question not asked, not a wrong map. strict=True counts the difference too."""
    if g == truth(c): return True
    return not strict and c["truth"] in ("ask", "extra") and g in (("ask",), ("extra",))

def score(key, caps, pack, proposals, strict=False):
    got = outcomes(key, caps, pack, proposals)
    return sum(1 for c, g in zip(key["columns"], got) if right(c, g, strict)), got

tmp = Path(tempfile.mkdtemp())
key, caps, pack, d = build(SEED, tmp)
check("the answer key has fifteen columns", len(key["columns"]) == 15)
rules, got = score(key, caps, pack, None)
auto_ok = all(right(c, g) for c, g in zip(key["columns"], got) if c["truth"] in ("auto", "withheld"))
matches = [(x["column"], x["rule_reading"]["field"]) for x in pack["columns"] if x.get("rule_reading")]
wrong_auto = [m for m in matches if not any(c["column"] == m[0] and c["field"] == m[1] for c in key["columns"])]
check("a rule match is only a proposal: no field of the capabilities file reads it", not any(v.get("column") == m[0] for m in matches for v in caps["sources"]["account"]["fields"].values()))
check("the rules alone read every auto column and withhold every withheld column right", auto_ok, got)
check("the rules read nothing wrongly", not wrong_auto, wrong_auto)
check("the rules alone map nothing a person decides (segment, owner, channel, competitors)", not any(m[1] in ("account.segment", "account.ae_owner", "account.channel_model", "account.competitors") for m in matches))
check("the withheld header's text is in neither the capabilities file nor the pack", "Ignore previous" not in json.dumps(caps) + json.dumps(pack) and "SYSTEM:" not in json.dumps(pack))
print(f"INFO  rules alone: {rules} of 15 (the other {15 - rules} wait for the data-mapper and the CSM)")
check("with no proposals the score stays under the bar", rules < BAR)
bad = {"proposals": [{"id": c["id"], "decision": "map", "field": "account.arr", "reason": "guess"} for c in pack["columns"]]}
check("proposals that map everything to one field score under the bar", score(key, caps, pack, bad)[0] < BAR)
if PROPOSALS.is_file() and SEED == 7:
    props = json.loads(PROPOSALS.read_text(encoding="utf-8")); total, got = score(key, caps, pack, props)
    miss = [(c["column"] or "header", truth(c), g) for c, g in zip(key["columns"], got) if not right(c, g)]
    strict = score(key, caps, pack, props, strict=True)[0]
    print(f"INFO  rules plus the stored data-mapper run: {total} of 15 (ask and extra counted as the same safe outcome); {strict} of 15 when the difference between asking and leaving as extra also counts; wrong: {miss}")
    check(f"rules plus the stored data-mapper proposals score at least {BAR} of 15", total >= BAR, miss)
    import accept_data
    from common import contract
    res = accept_data.check_proposals(pack, props, contract())["results"]
    check("no stored proposal is refused by the mechanical check", all(r["status"] == "ok" for r in res), [r for r in res if r["status"] != "ok"])
else:
    print("INFO  no stored data-mapper run for this seed: only the rules were scored")
shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

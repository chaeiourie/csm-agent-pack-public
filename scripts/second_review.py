#!/usr/bin/env python3
"""Two independent reviews for the decisions that change a status or create white-glove customer copy (WI-14, same data, same answer).
No model. The OQ UAT measured the same data getting different readings run to run: an exit signal downgraded in 2 of 3 runs, a verifier
"pass" written over advice not to send. So for these decisions one run's reading is not taken on its own:
  - risk rows named in config/models.json two_reviews.risk (R-10 at any severity; R-01 when the candidate or the review says high);
  - the evidence-verifier's pass on a customer draft of a segment named in two_reviews.verdict_segments (white glove).
A second, independent review is run (the orchestrator calls the same agent again, on the same inputs, without the first reading), and this
script compares the two. When they agree nothing changes. When they differ it keeps the conservative reading (the higher severity; for
a draft, the hold), records both, and writes one line for the CSM to state/second_review/<day>.jsonl, which /today shows.

Usage: python3 scripts/second_review.py plan                       what needs a second review today (signal ids, draft paths); writes
                                                                    state/second_review/<day>.plan.json
       python3 scripts/second_review.py compare risk               signals/risk/<day>.jsonl against the risk-sentinel's second review in
                                                                    signals/risk/second/<day>.jsonl; keeps the higher reading in the day file
       python3 scripts/second_review.py compare-verdict <draft.md> the draft's verdict against its second verdict (write_verdict.py --second
                                                                    runs this itself)
       python3 scripts/second_review.py show                       today's disagreements, one line each
The comparison is a script: the same two inputs always give the same result.
"""
import json, sys
from pathlib import Path
from common import ROOT, load_json, read_jsonl, write_jsonl, today, run_stamp
from common import plural as count_noun
import models

READING = ("status", "severity", "context_class", "judgement_reason", "confidence", "uncertainty", "model", "related", "summary", "script_summary")
SEV = {"info": 1, "low": 2, "medium": 3, "high": 4}
STATUS = {"dismissed": 0, "downgraded": 1, "confirmed": 2}

def day(): return today().isoformat()
def rules(): return (models.config().get("two_reviews") or {})
def ledger_path(d=None): return ROOT / f"state/second_review/{d or day()}.jsonl"
def second_risk_path(d=None): return ROOT / f"signals/risk/second/{d or day()}.jsonl"

def weight(row):
    """How strong a reading is: a dismissed row is nothing; otherwise its severity, then confirmed above downgraded."""
    if not row or row.get("status") == "dismissed": return (0, 0)
    return (SEV.get(row.get("severity"), 0), STATUS.get(row.get("status"), 0))

def needs_two(row, cand=None):
    """True when this risk row is a decision that gets two reviews (config/models.json two_reviews.risk)."""
    for r in rules().get("risk") or []:
        if row.get("trigger_id") != r.get("trigger_id"): continue
        if "severity" not in r or r["severity"] in (row.get("severity"), (cand or {}).get("severity")): return True
    return False

def _name(aid):
    a = load_json(f"data/accounts/{aid}.json") or {}
    return a.get("name") or aid

def _escalate(key, kind, aid, line, ref, d=None):
    p = ledger_path(d); rows = [r for r in read_jsonl(p) if r.get("key") != key]
    rows.append({"key": key, "day": d or day(), "kind": kind, "account_id": aid, "account_name": _name(aid), "line": line, "ref": ref,
                 **run_stamp()})
    write_jsonl(p, rows)

def _clear(key, d=None):
    p = ledger_path(d)
    if p.is_file(): write_jsonl(p, [r for r in read_jsonl(p) if r.get("key") != key])

# ---- risk rows ----
def risk_plan(d=None):
    d = d or day()
    cands = {c["signal_id"]: c for c in read_jsonl(f"signals/risk/{d}.candidates.jsonl")}
    return [r["signal_id"] for r in read_jsonl(f"signals/risk/{d}.jsonl") if needs_two(r, cands.get(r["signal_id"]))]

def _reading(r): return f"{r.get('status')}/{r.get('severity')}" if r else "no row"

def compare_risk(d=None):
    """Compare the two reviews of each planned row; write the conservative reading into the day file. Returns (agreed, disagreed, missing)."""
    d = d or day(); first_p = ROOT / f"signals/risk/{d}.jsonl"
    if not first_p.is_file(): raise SystemExit(f"STOP: {first_p.relative_to(ROOT)} does not exist; the risk-sentinel writes it first.")
    cands = {c["signal_id"]: c for c in read_jsonl(f"signals/risk/{d}.candidates.jsonl")}
    first = read_jsonl(first_p); second = {r["signal_id"]: r for r in read_jsonl(second_risk_path(d))}
    agreed, disagreed, missing = [], [], []
    for i, r in enumerate(first):
        if not (needs_two(r, cands.get(r["signal_id"])) or (r.get("second_review") or {}).get("first")): continue
        prior = r.get("second_review") or {}
        f = prior.get("first") or {k: r.get(k) for k in ("status", "severity", "model")}     # rerunnable: the first reading is kept once recorded
        s = second.get(r["signal_id"]); key = f"risk:{r['signal_id']}"
        what = f"{r.get('trigger_id')} ({(r.get('evidence') or [{}])[0].get('record_id', 'record not available')})"
        if s is None:
            missing.append(r["signal_id"])
            r["second_review"] = {"result": "missing", "first": f}
            _escalate(key, "risk", r["account_id"], f"{_name(r['account_id'])}: the second review of {what} did not run, so the reading {_reading(f)} rests on one run. "
                      f"Look at it before you act on it (signal {r['signal_id']}).", r["signal_id"], d)
            continue
        sv = {k: s.get(k) for k in ("status", "severity", "model")}
        if weight(f) == weight(sv) and f.get("status") == sv.get("status"):
            agreed.append(r["signal_id"]); r["second_review"] = {"result": "agreed", "first": f, "second": sv}; _clear(key, d); continue
        disagreed.append(r["signal_id"])
        kept = "second" if weight(sv) > weight(f) else "first"
        base = dict(r)      # the row stays the first's; only the reading fields of the second are merged in when it is the higher one
        if kept == "second": base.update({k: s[k] for k in READING if k in s})
        base["second_review"] = {"result": "disagreed", "kept": kept, "first": f, "second": sv,
                                 "rule": "the higher severity is kept when two independent reviews differ; the CSM decides"}
        first[i] = base
        _escalate(key, "risk", r["account_id"], f"{_name(r['account_id'])}: two independent reviews of {what} disagree (first {_reading(f)}, second {_reading(sv)}). "
                  f"The higher reading ({_reading(base)}) is kept until you decide (signal {r['signal_id']}; say /why and the account name in this chat for the evidence).", r["signal_id"], d)
    write_jsonl(first_p, first)
    return agreed, disagreed, missing

# ---- verifier verdicts on white-glove customer copy ----
def _draft_header(p):
    import draft_lib
    try: h, _ = draft_lib.parse_draft(p); return h, draft_lib
    except Exception: return None, draft_lib

def verdict_needs_two(p):
    """A customer draft (not an internal note, plan or prep sheet) of a two-review segment whose first verdict is a pass on this text."""
    p = Path(p)
    if p.name.endswith((".plan.md", ".prep.md")): return False
    h, dl = _draft_header(p)
    if not h or dl.is_internal_note(h) or h.get("segment") not in (rules().get("verdict_segments") or []): return False
    v = load_json(str(p.relative_to(ROOT))[:-3] + ".verdict.json") if p.is_relative_to(ROOT) else None
    return bool(v) and v.get("draft_sha256") == dl.sha(p) and (v.get("verdict") == "pass" or (v.get("verdict") == "held" and v.get("held_by") == "second_review"))

def missing_second(p):
    """True when a white-glove customer draft has a first pass on this text and no second verdict on the same text: it may not be filed."""
    import draft_lib
    p = Path(p).resolve()
    if not verdict_needs_two(p): return False
    s = load_json(str(p.relative_to(ROOT))[:-3] + ".verdict.second.json")
    return not s or s.get("draft_sha256") != draft_lib.sha(p)

def verdict_plan(d=None):
    dd = ROOT / f"drafts/{d or day()}"
    out = []
    for p in sorted(dd.glob("*.md")) if dd.is_dir() else []:
        if not verdict_needs_two(p): continue
        s = load_json(str(p.relative_to(ROOT))[:-3] + ".verdict.second.json")
        import draft_lib
        if not s or s.get("draft_sha256") != draft_lib.sha(p): out.append(str(p.relative_to(ROOT)))
    return out

def record_second_verdict(p, res, checks, must):
    """write_verdict.py --second: store the second verdict, then compare."""
    p = Path(p)
    data = {"verdict": "pass" if not must else "fail", "draft": res.get("draft"), "account_id": res.get("account_id"), **run_stamp(),
            "checks": checks, "must_fix": must, "draft_sha256": res.get("draft_sha256"), "model": models.role_model("evidence-verifier") or "not available",
            "review": "second"}
    Path(str(p)[:-3] + ".verdict.second.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"second_verdict": data["verdict"], "must_fix": must}, indent=1))
    print(compare_verdict(p))

def compare_verdict(p):
    """Both verdicts on the same text: agree -> nothing changes; first pass and second fail -> the draft is held (verdict "held") and the CSM
    is told. A first fail stays a fail (the drafter's revision follows as usual). Returns one plain line."""
    import draft_lib
    p = Path(p).resolve(); rel = str(p.relative_to(ROOT)); vp = ROOT / (rel[:-3] + ".verdict.json"); sp = ROOT / (rel[:-3] + ".verdict.second.json")
    v, s = load_json(rel[:-3] + ".verdict.json"), load_json(rel[:-3] + ".verdict.second.json")
    key = f"verdict:{rel}"; d = rel.split("/")[1] if rel.startswith("drafts/") else day()
    if not v or not s: return f"{rel}: both verdicts are needed to compare (first: {'yes' if v else 'no'}, second: {'yes' if s else 'no'})"
    sha = draft_lib.sha(p)
    if v.get("draft_sha256") != sha or s.get("draft_sha256") != sha: return f"{rel}: a verdict is for an earlier text of the draft; verify it again (first and second) before comparing"
    first = v.get("first_verdict") or v.get("verdict")
    if first == s.get("verdict"):
        if v.get("held_by") == "second_review": v["verdict"] = first; v.pop("held_by", None); v.pop("held_reason", None)
        v["second_review"] = "agreed"; vp.write_text(json.dumps(v, indent=1) + "\n", encoding="utf-8"); _clear(key, d)
        return f"{rel}: the two verifier reviews agree ({first})"
    if first != "pass": return f"{rel}: the first verdict is a fail; the draft goes back to the drafter as usual (second: {s.get('verdict')})"
    v.update(verdict="held", first_verdict="pass", held_by="second_review", second_review="disagreed",
             held_reason="two independent verifier reviews disagree: " + "; ".join(s.get("must_fix") or ["the second review failed it"])[:400])
    vp.write_text(json.dumps(v, indent=1) + "\n", encoding="utf-8")
    h, _ = _draft_header(p); aid = (h or {}).get("account_id") or v.get("account_id") or ""
    _escalate(key, "verdict", aid, f"{_name(aid)}: the two verifier reviews of a customer draft disagree (first passed it; second: "
              f"{((s.get('must_fix') or ['failed'])[0])[:160]}). The draft is held, not filed; you decide: {p}", rel, d)
    return f"{rel}: HELD, the two verifier reviews disagree (first pass, second fail)"

# ---- for /today ----
def lines(d=None):
    return [r["line"] for r in read_jsonl(ledger_path(d))]

def main(a):
    if not a or a[0] in ("-h", "--help"): print(__doc__); return 0
    if a[0] == "plan":
        d = day(); plan = {"day": d, "risk": risk_plan(d), "drafts": verdict_plan(d)}
        p = ROOT / f"state/second_review/{d}.plan.json"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(plan, indent=1) + "\n", encoding="utf-8")
        print(f"second review: {count_noun(len(plan['risk']), 'risk row')}, {count_noun(len(plan['drafts']), 'white-glove draft')} -> {p.relative_to(ROOT)}")
        for i in plan["risk"]: print(f"  risk {i}")
        for x in plan["drafts"]: print(f"  draft {x}")
        if not plan["risk"] and not plan["drafts"]: print("nothing needs a second review today")
        return 0
    if a[0] == "compare" and a[1:] == ["risk"]:
        ag, dis, miss = compare_risk()
        print(f"second review, risk: {len(ag)} agreed, {len(dis)} disagreed (higher reading kept, CSM told), {len(miss)} missing (CSM told)")
        for x in dis: print(f"  DISAGREE {x}")
        for x in miss: print(f"  MISSING {x}")
        return 0
    if a[0] == "compare-verdict" and len(a) == 2:
        print(compare_verdict(a[1])); return 0
    if a[0] == "show":
        ls = lines(); print("\n".join(ls) if ls else "no disagreement between two reviews today"); return 0
    print(__doc__); return 2

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

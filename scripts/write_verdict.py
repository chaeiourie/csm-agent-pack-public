#!/usr/bin/env python3
"""Record the evidence-verifier's verdict on one draft.

Usage: python3 scripts/write_verdict.py <draft.md> '<judgement JSON>'
  judgement: {"checks": [{"check": "J1", "result": "ok" | "fail", "detail": "..."}, ...]}
  Required: J1 claims traced, J2 signal reading defensible, J3 competitor claims, J4 tone and one ask,
  J5 nothing attributed to a call or internal source, plus one entry for every mechanical warning,
  named by its code (D10, D13, D18 ...).

The mechanical checks are rerun here. The verdict is "pass" only if no mechanical check fails,
every required judgement is present and ok, and every warning was answered ok. The script, not
the agent, decides and writes <draft>.verdict.json, with the hash of the draft and of the send
request it covers, so a later edit is detectable. After two fails the draft is dropped.

Every verdict records "model": the evidence-verifier's pinned model (config/models.json), written by this script (WI-14).
Second review (WI-14): python3 scripts/write_verdict.py --second <draft.md> '<judgement JSON>' records a second, independent
verifier's verdict on a white-glove customer draft in <draft>.verdict.second.json (no fail count), then compares it with the first
(scripts/second_review.py): when the two differ the draft is held and the CSM sees one line on /today.
"""
import json, sys
from datetime import datetime, timezone
from pathlib import Path
import draft_checks, draft_lib
from common import run_stamp

NEED = {"J1": "every factual claim (names, events, products, numbers) traces to the fact sheet or a cited page",
        "J2": "what the draft says about the account is a fair reading of the signals",
        "J3": "no claim about a competitor without checked evidence, and no criticism of one",
        "J4": "tone matches config/voice.md: no pressure, one ask that is easy to do",
        "J5": "nothing is attributed to a call recording, an internal score or another customer"}

NEED_INTERNAL = {"J1": "every claim in the note (what happened, the record id and date, the renewal timing, the ask) is true to the evidence on the fact sheet",
                 "J2": "what the note says about the account is a fair reading of the signals, at the lower severity when in doubt",
                 "J3": "no competitor is characterised: the note reports what the evidence says and nothing more",
                 "J5": "no quote from a call beyond 40 words, nothing about another customer, no promise of price, discount, term or roadmap date"}

def _pinned_model():
    """WI-14: the verifier's pinned model, from config/models.json (never the agent's word about itself)."""
    try:
        import models
        return models.role_model("evidence-verifier") or "not available"
    except ImportError: return "not available"

if __name__ == "__main__":
    second = "--second" in sys.argv[1:]; argv = [sys.argv[0]] + [a for a in sys.argv[1:] if a != "--second"]
    if len(argv) != 3: sys.exit("usage: write_verdict.py [--second] <draft.md> '<judgement JSON>'")
    p = Path(argv[1]).resolve()
    try: j = json.loads(argv[2])
    except ValueError as e: sys.exit(f"judgement is not JSON: {e}")
    res = draft_checks.run(p); checks = [dict(c) for c in res["checks"]]; must = []
    given = {str(c.get("check", ""))[:3].strip(): c for c in j.get("checks", [])}
    for c in checks:
        if c["result"] == "fail": must.append(f"{c['check']}: {c['detail']}")
        if c["result"] == "warn":
            code = c["check"][:3].strip(); ans = given.get(code)
            if not ans: c["result"] = "fail"; must.append(f"{c['check']}: warning not answered by the verifier ({c['detail']})")
            else:
                c["result"] = "ok" if ans.get("result") == "ok" else "fail"; c["detail"] = f"{c['detail']} | verifier: {ans.get('detail', '')}"
                if c["result"] == "fail": must.append(f"{c['check']}: {ans.get('detail', '')}")
    for code, what in (NEED_INTERNAL if res.get("kind") == "internal_note" else NEED).items():
        ans = given.get(code)
        if not ans: checks.append({"check": f"{code} {what}", "result": "fail", "detail": "not judged"}); must.append(f"{code}: not judged")
        else:
            ok = ans.get("result") == "ok"; checks.append({"check": f"{code} {what}", "result": "ok" if ok else "fail", "detail": ans.get("detail", "")})
            if not ok: must.append(f"{code}: {ans.get('detail', '')}")
    if second:      # WI-14: the second review never counts a fail and never overwrites the first; the comparison decides
        import second_review
        second_review.record_second_verdict(p, res, checks, must); sys.exit(0)
    out = Path(str(p)[:-3] + ".verdict.json")
    prior = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
    fails_before = prior.get("fail_count", 0)
    verdict = "pass" if not must else "fail"
    data = {"verdict": verdict, "draft": res.get("draft"), "account_id": res.get("account_id"), **run_stamp(),
            "checks": checks, "must_fix": must, "draft_sha256": res.get("draft_sha256"), "send_request_sha256": res.get("send_request_sha256"),
            "fail_count": fails_before + (verdict == "fail"), "dropped": fails_before + (verdict == "fail") >= 2}
    data["model"] = _pinned_model()
    out.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    first = Path(str(p)[:-3] + ".verdict.first.json")      # the first fail is kept: the pass that follows a fix must not erase that it was needed
    if verdict == "fail" and not first.is_file(): first.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": verdict, "must_fix": must}, indent=1))
    import ready_view; ready_view.one(p)      # the CSM's one-screen page for this draft (drafts/<day>/ready/) shows the new verdict
    if data["dropped"]: print("This draft has failed twice. It is dropped: the orchestrator tells the CSM and does not send it back again.")
    if Path(str(p)[:-3] + ".verdict.second.json").is_file():      # WI-14: a second verdict on file is compared with this one at once
        import second_review
        print(second_review.compare_verdict(p))

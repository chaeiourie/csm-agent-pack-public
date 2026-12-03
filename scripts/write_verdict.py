#!/usr/bin/env python3
"""Record the evidence-verifier's verdict on one draft.

Usage: python3 scripts/write_verdict.py <draft.md> '<judgement JSON>'
  judgement: {"checks": [{"check": "J1", "result": "ok" | "fail", "detail": "..."}, ...]}
  Required: J1 claims traced, J2 signal reading defensible, J3 competitor claims, J4 tone and one ask,
  J5 nothing attributed to a call or internal source, plus one entry for every mechanical warning,
  named by its code (D10, D13, D18 ...).

The mechanical checks are rerun here. The verdict is "pass" only if no mechanical check fails,
every required judgement is present and ok, and every warning was answered ok. A third outcome, "hold_timing", records that the draft
is accurate but should not be sent now (for example a customer email during a live competitor evaluation): give it as {"hold_timing": {"reason": "..."}}
beside the checks (or a check with result "hold_timing"); the reason is required, a mechanical fail still wins, and the draft is not filed or sent
and shows on /today with the reason. Text only the CSM reads (the D25 deck-footer line, D26, N6, N7) gets one automatic fix round, then is a warning. The script, not
the agent, decides and writes <draft>.verdict.json, with the hash of the draft and of the send
request it covers, so a later edit is detectable. After two distinct failed versions of a draft it is dropped; checking an unchanged draft again is not a new failure.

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

CSM_ONLY = ("D25 the footer", "D26", "N6", "N7")      # check-name prefixes (D25 alone is also the customer watch-word check, which stays a fail)      # issues in text only the CSM reads: the verifier gets one fix round, after that they are warnings, not failures

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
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
                c["result"] = "ok" if ans.get("result") in ("ok", "hold_timing") else "fail"; c["detail"] = f"{c['detail']} | verifier: {ans.get('detail', '')}"
                if c["result"] == "fail": must.append(f"{c['check']}: {ans.get('detail', '')}")
    for code, what in (NEED_INTERNAL if res.get("kind") == "internal_note" else NEED).items():
        ans = given.get(code)
        if not ans: checks.append({"check": f"{code} {what}", "result": "fail", "detail": "not judged"}); must.append(f"{code}: not judged")
        else:
            ok = ans.get("result") in ("ok", "hold_timing"); checks.append({"check": f"{code} {what}", "result": "ok" if ok else "fail", "detail": ans.get("detail", "")})
            if not ok: must.append(f"{code}: {ans.get('detail', '')}")
    if second:      # WI-14: the second review never counts a fail and never overwrites the first; the comparison decides
        import second_review
        second_review.record_second_verdict(p, res, checks, must); sys.exit(0)
    hold = j["hold_timing"] if "hold_timing" in j else next((c for c in j.get("checks", []) if c.get("result") == "hold_timing"), None)
    if hold is not None:
        reason = str((hold.get("reason") or hold.get("detail") or "") if isinstance(hold, dict) else (hold or "")).strip()
        if not reason: sys.exit("hold_timing needs a reason: say why this should not be sent now (for example a live competitor evaluation)")
    csm_only = [m for m in must if m.startswith(CSM_ONLY)]      # text only the CSM reads (plan, footer line, note layout): one fix round, then a warning
    out = Path(str(p)[:-3] + ".verdict.json")
    prior = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
    sha = res.get("draft_sha256"); failed_hashes = list(prior.get("failed_hashes") or ([prior.get("draft_sha256")] if prior.get("verdict") == "fail" and prior.get("fail_count") else []))
    fix_used = bool(prior.get("csm_fix_round_used")); csm_warn = []
    if must and len(csm_only) == len(must):      # nothing but CSM-only issues
        if fix_used: csm_warn, must = must, []
        else: fix_used = True; must = [f"(fix round, does not count as a failure) {m}" for m in must]; csm_only = []
        fix_round = bool(must)
    else: fix_round = False
    verdict = "fail" if must else ("hold_timing" if hold is not None else "pass")
    if verdict == "fail" and not fix_round and sha not in failed_hashes: failed_hashes.append(sha)      # distinct failures: the same draft failing again is one failure
    n_fail = len(set(failed_hashes))
    data = {"verdict": verdict, "draft": res.get("draft"), "account_id": res.get("account_id"), **run_stamp(),
            "checks": checks, "must_fix": must, "draft_sha256": sha, "send_request_sha256": res.get("send_request_sha256"),
            "fail_count": n_fail, "failed_hashes": failed_hashes, "csm_fix_round_used": fix_used, "csm_warnings": csm_warn, "fix_round": fix_round,
            "dropped": n_fail >= 2}
    if hold is not None: data["hold_reason"] = reason; data["blocks"] = "filing and sending: the CSM decides when, or whether, this goes out"
    data["model"] = _pinned_model()
    out.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    first = Path(str(p)[:-3] + ".verdict.first.json")      # the first fail is kept: the pass that follows a fix must not erase that it was needed
    if verdict == "fail" and not first.is_file(): first.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": verdict, "must_fix": must, **({"hold_reason": reason} if hold is not None else {}), **({"csm_warnings": csm_warn} if csm_warn else {})}, indent=1))
    import ready_view; ready_view.one(p)      # the CSM's one-screen page for this draft (drafts/<day>/ready/) shows the new verdict
    if data["dropped"]: print("This draft has failed twice. It is dropped: the orchestrator tells the CSM and does not send it back again.")
    if Path(str(p)[:-3] + ".verdict.second.json").is_file():      # WI-14: a second verdict on file is compared with this one at once
        import second_review
        print(second_review.compare_verdict(p))

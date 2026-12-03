#!/usr/bin/env python3
"""Record the send-gatekeeper's decision on one message and pass it to scripts/release.py.

Usage: python3 scripts/write_review.py <send_request.json> '<judgement JSON>'
  judgement: {"checks": [{"id": "C2", "result": "ok" | "flag", "reason": "..."}, ...], "reject": null | "which privacy rule or ban"}
  Required ids: C2 tone, C3 reads as one person to one person, C5 one easy ask, P5 nothing from a call
  quoted or attributed, V1 topic concerns a product they own or a problem their data shows,
  V4 the recipient's role fits the ask, V6 business claims match their site, L1 lessons applied.

The mechanical checks are rerun for the whole folder (so B1 and B2 are current). Any flag from
either half means hold; any reject means reject; a judgement that was not given counts as a flag.
Only a message with no flag at all is offered to release.py as a release, and release.py still
holds it unless the class is graduated, legal has signed, the play is allowed and this session
holds the signing key. Writes <request>.review.json. Do not argue with the result.
"""
import json, subprocess, sys
from pathlib import Path
from common import ROOT
from common import plural as count_noun
import send_checks

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    if len(sys.argv) != 3: sys.exit("usage: write_review.py <send_request.json> '<judgement JSON>'")
    p = Path(sys.argv[1]).resolve()
    try: j = json.loads(sys.argv[2])
    except ValueError as e: sys.exit(f"judgement is not JSON: {e}")
    res, upstream = send_checks.batch(p.parent); r = res[p]
    checks = [dict(c, source="script") for c in r["checks"]]
    given = {c.get("id"): c for c in j.get("checks", [])}
    for cid in send_checks.JUDGEMENT:
        c = given.get(cid)
        checks.append({"id": cid, "result": (c.get("result") if c and c.get("result") in ("ok", "flag") else "flag"), "reason": c.get("reason", "") if c else "not judged", "source": "agent"})
    for cid, c in given.items():      # the agent may also flag a check the script passed; it may never clear one the script flagged
        if cid not in send_checks.JUDGEMENT and c.get("result") == "flag":
            checks.append({"id": cid, "result": "flag", "reason": c.get("reason", ""), "source": "agent"})
    flags = [f"{c['id']} {c['reason']}".strip() for c in checks if c["result"] == "flag"]
    rejects = [f"{c['id']} {c['reason']}".strip() for c in checks if c["result"] == "reject"] + ([f"agent: {j['reject']}"] if j.get("reject") else [])
    verdict = "reject" if rejects else "hold" if flags else "release"
    review = {"request": r["request"], "account_id": r["account_id"], "class_key": r["class_key"], "play": r["play"], "message_type": r["message_type"],
              "recipient_country": r["recipient_country"], "checks": checks, "flags": flags + rejects, "verdict": verdict,
              "reasons": rejects or flags or ["clean"], "request_sha256": r["request_sha256"]}
    try:      # WI-14: the gatekeeper's pinned model, recorded by script from config/models.json
        import models; review["model"] = models.role_model("send-gatekeeper") or "not available"
    except ImportError: review["model"] = "not available"
    out = Path(str(p).replace(".send_request.json", ".review.json")); out.write_text(json.dumps(review, indent=1) + "\n", encoding="utf-8")
    rel = subprocess.run([sys.executable, str(ROOT / "scripts/release.py"), str(p), verdict, str(out)], capture_output=True, text=True, cwd=ROOT)
    final = rel.stdout.strip() or rel.stderr.strip()
    review["recorded_as"] = final; out.write_text(json.dumps(review, indent=1) + "\n", encoding="utf-8")
    print(f"gatekeeper verdict: {verdict}" + (f" ({count_noun(len(flags + rejects), 'flag')})" if flags or rejects else " (clean)"))
    for f in flags + rejects: print(f"  - {f}")
    print(f"recorded by release.py as: {final}")

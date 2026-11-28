#!/usr/bin/env python3
"""Run every mechanical check on one draft and save the result beside it.

Usage: python3 scripts/draft_checks.py <draft.md>        -> <draft>.checks.json, and a readable list
Each check is ok, fail or warn (D23: a trend word needs a trend fact on the fact sheet). A fail cannot be overruled by an agent. A warn is a question
only a reader can settle (is a competitor being criticised? is a call being quoted?); the
evidence-verifier must answer each one. See scripts/draft_lib.py for what is checked.
"""
import json, sys
from pathlib import Path
import draft_lib

def run(path):
    res = draft_lib.check_draft(path)
    Path(str(path)[:-3] + ".checks.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    return res

if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1].endswith(".md"): sys.exit("usage: draft_checks.py <draft.md>")
    kind = next((k for k in ("prep", "plan") if sys.argv[1].endswith(f".{k}.md")), None)
    if kind:
        print(f"this is a {'prep sheet' if kind == 'prep' else 'plan'}, not a draft: draft checks run on the email or internal note (drafts/<date>/<id>-<play>.md)"); sys.exit(0)
    res = run(Path(sys.argv[1]).resolve())
    for c in res["checks"]: print(f"{c['result'].upper():5} {c['check']}" + (f"  -> {c['detail']}" if c["detail"] else ""))
    if res.get("skipped"): print("\nSkipped for an internal note (customer-only checks): " + "; ".join(res["skipped"]))
    n = {k: sum(1 for c in res["checks"] if c["result"] == k) for k in ("ok", "fail", "warn")}
    print(f"\n{n['fail']} fail, {n['warn']} warn, {n['ok']} ok. " + ("Mechanical checks alone make this a FAIL." if n["fail"] else "No mechanical failure; the judgement checks decide."))

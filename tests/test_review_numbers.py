#!/usr/bin/env python3
"""Account review number check: a ticket priority (P1, P2) is a label, not a figure, and a refusal says what to do.
Found in the 28 Nov rehearsal: a reviewer was refused for "P2" and for a figure that only the history pack showed, with a message that
named neither. Run: python3 tests/test_review_numbers.py"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import account_review as ar
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

known = {"t1": {"source": "tickets", "date": None, "texts": ["checkout keeps failing"]}}
def review(story):
    return {"story": story, "main_concern": "usage", "proposed_status": "yellow", "status_reason": "it fell", "confidence": "medium",
            "evidence": [{"record_id": "t1", "quote": "checkout keeps failing"}]}
errs, *_ = ar.validate_review("A1", review("An open P2 ticket says checkout keeps failing."), "context with no figures", known, True)
check("P1 to P4 labels are not read as figures", not [e for e in errs if re.search(r"\bnumbers? not in the context", e)], errs)
errs, *_ = ar.validate_review("A1", review("An open P2 ticket; usage fell 79.2 points."), "context with no figures", known, True)
bad = [e for e in errs if re.search(r"\bnumbers? not in the context", e)]
check("a real figure that is not in the context is still refused", bad and "79.2" in bad[0] and "P2" not in bad[0], errs)
check("the refusal says where figures come from", bad and "account_review.py context" in bad[0], bad)
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""K3 (every number on a slide is in a cited fact) must not read a fact id such as (F50) as the number 50.
Found in the 28 Nov rehearsal: a review deck's appendix bullets that pointed at facts were refused with "numbers ['17','19'] are not in the facts".
Run: python3 tests/test_deck_fact_ids.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import render_deck as R
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
sheet = {"facts": [{"id": "F17", "text": "F17: Activation was 84% on 14 October 2026.", "customer_safe": True}]}
def deck(bullet): return {"slides": [{"type": "content", "heading": "Where things stand", "bullets": [bullet], "evidence": ["F17"]}]}
check("a fact id beside a claim is not a figure", not R.number_problems(deck("Activation was 84% (F17) and the next check is due."), sheet), R.number_problems(deck("Activation was 84% (F17) and the next check is due."), sheet))
check("a figure that is in no cited fact is still refused", any("99" in p for p in R.number_problems(deck("Activation was 99% (F17)."), sheet)))
check("a fact id is not allowed to hide a figure written like one beside it", any("17" not in p or "99" in p for p in R.number_problems(deck("F17 shows 99 seats."), sheet)))
sys.exit(1 if fails else 0)

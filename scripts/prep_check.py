#!/usr/bin/env python3
"""Mechanical length and shape check of a prep sheet (WI-35; UAT OQ Top 10: "one-page" sheets ran to 965 words in 9 sections).

Usage: python3 scripts/prep_check.py drafts/<day>/<account_id>.prep.md
The sheet is what the CSM reads before the call: at most config/company.json drafts.prep_max_words words (default 300), counted by this script.
The history (90-day arc, timeline notes) and the battle card live in drafts/<day>/history/<account_id>.md, which the sheet links; they do not count.
Exit 1 lists each problem: over the cap, the INTERNAL first line missing, a history or battle-card block inside the sheet, or no link to the history file
when that file exists. Nothing is sent or changed.
"""
import re, sys
from pathlib import Path
from common import ROOT, company
from common import plural as count_noun

INTERNAL = "INTERNAL: for the CSM only. Not for the customer."
HISTORY_BLOCKS = re.compile(r"^\s*(?:#+\s*|\*\*)?(90-day arc|Battle card for this account|Timeline notes)\b", re.I | re.M)

def cap():
    v = ((company() or {}).get("drafts") or {}).get("prep_max_words")
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 300

def words(text):
    body = "\n".join(l for l in text.splitlines() if l.strip() != INTERNAL)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'%.,:/-]*", body))

def problems(path):
    p = Path(path); text = p.read_text(encoding="utf-8"); out = []
    if not text.lstrip().startswith(INTERNAL): out.append(f"the first line must be exactly: {INTERNAL}")
    n, c = words(text), cap()
    if n > c: out.append(f"{n} words; the cap is {c} (config drafts.prep_max_words): keep goal, attendees, what changed, three questions, risks and asks; move the rest to the history file")
    m = HISTORY_BLOCKS.search(text)
    if m: out.append(f"the block '{m.group(1)}' belongs in drafts/<day>/history/<account_id>.md, linked from the sheet, not in the sheet")
    aid = p.name.split(".")[0]; hist = p.parent / "history" / f"{aid}.md"
    if hist.is_file() and f"history/{aid}.md" not in text: out.append(f"the history file history/{aid}.md exists but the sheet does not link it")
    return n, out

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"): sys.exit(__doc__)
    n, bad = problems(sys.argv[1])
    for b in bad: print(f"PROBLEM: {b}")
    print(f"prep sheet: {n} words (cap {cap()}): " + ("ok" if not bad else f"{count_noun(len(bad), 'problem')}"))
    sys.exit(1 if bad else 0)

#!/usr/bin/env python3
"""Search a draft, deck spec or any text file for another customer's name, domain or people.

Usage: python3 scripts/leak_check.py <file> --account <id>
Exit 1 and list every hit if anything belonging to a different account appears. One customer's
name, data or situation must never reach another customer's output.
"""
import sys
from pathlib import Path
from common import flag
from common import plural as count_noun
import draft_lib

if __name__ == "__main__":
    aid = flag(sys.argv, "--account")
    if len(sys.argv) < 4 or not aid: sys.exit("usage: leak_check.py <file> --account <id>")
    hits = draft_lib.leak_check(Path(sys.argv[1]).read_text(encoding="utf-8"), aid)
    for h in hits: print(f"LEAK: {h}")
    print("clean: nothing from any other account" if not hits else f"{count_noun(len(hits), 'hit')}: this is a fail")
    sys.exit(1 if hits else 0)

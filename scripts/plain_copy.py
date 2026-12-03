#!/usr/bin/env python3
"""CC1: customer-facing copy is in plain words. A mechanical check for draft emails and customer deck text.

Fails text that carries a pack code (A-04, R-10, Q-12, W-02, T-01, X-NEW style: [ARQWTX]-\\d\\d), a snake_case field name or enum (crew_groups,
activation_pct), or the pack's own phrase "live share". It is a separate check from the verifier's D- and K- checks and only looks at wording.
Usage: python3 scripts/plain_copy.py <text file>      prints the problems, exit 1 when there are any
"""
import re, sys
import plain

CODE = re.compile(r"(?<![\w-])[ARQWTX]-\d\d(?![\w-])")
SNAKE = re.compile(r"(?<![/\w.@\-])[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+(?![/\w@]|\.[A-Za-z0-9])")
PHRASE = re.compile(r"\blive[ -]share\b", re.I)
CODE_NAME = "CC1 customer copy is in plain words (no pack codes, no snake_case names, no 'live share')"

def problems(text):
    """A list of what is wrong, each naming the offending token; [] when the copy is plain."""
    t = str(text or ""); out = []
    codes = sorted({c for c in CODE.findall(t) if plain.code_title(c) or c in plain.TITLES})      # only the pack's own codes ("T-90 models" is a product name)
    if codes: out.append(f"{'pack code' if len(codes) == 1 else 'pack codes'} {codes}: say it in words")
    snake = sorted(set(SNAKE.findall(re.sub(r"\S+://\S+|\bwww\.\S+", " ", t))))      # a link's own path, anchor and query (utm_source) are not field names
    if snake: out.append(f"internal field or enum {'name' if len(snake) == 1 else 'names'} {snake}: use the product's own words")
    if PHRASE.search(t): out.append("\"live share\" is the pack's term: use the company's own word for it")
    return out

def check(text):
    """(check name, result, detail) in the shape draft_lib's rec() and deck_checks' results take."""
    p = problems(text)
    return CODE_NAME, ("fail" if p else "ok"), "; ".join(p)

if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    p = problems(open(sys.argv[1], encoding="utf-8").read())
    print("\n".join(p) or "plain")
    sys.exit(1 if p else 0)

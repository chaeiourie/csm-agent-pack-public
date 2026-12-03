"""Helpers for a long book: show the top N and say how many more; fold identical notices into one line. Pure functions, no files.

top_and_more(lines, n, hint)      first n lines, then "and K more: <hint>" when there are more
group_identical(pairs, min_count) [(account name, text)] -> lines; a text shared by min_count or more accounts becomes one line naming
                                  three of them and counting the rest. Below that count every row stays on its own line (small books
                                  read exactly as before).
"""
from collections import OrderedDict

def top_and_more(lines, n, hint=""):
    lines = list(lines)
    if len(lines) <= n: return lines
    return lines[:n] + [f"and {len(lines) - n} more" + (f": {hint}" if hint else "")]

def group_identical(pairs, min_count=4, show=3):
    groups = OrderedDict()
    for who, text in pairs: groups.setdefault(text, []).append(who)
    out = []
    for text, whos in groups.items():
        if len(whos) < min_count: out += [f"{w}: {text}" for w in whos]
        else:
            names = ", ".join(whos[:show]); rest = len(whos) - show
            out.append(f"{len(whos)} accounts ({names}" + (f" and {rest} more" if rest > 0 else "") + f"): {text}")
    return out

#!/usr/bin/env python3
"""Keep a script's printed lines readable in a chat pane and on a phone (WI-25): lines over `WIDTH` characters are wrapped at spaces with a hanging indent.

The assistant pastes a script's output into its reply as a fenced block, so a 250-character line would scroll sideways. A word that cannot be broken
(a path, a record id) stays whole on its own line. Wrapping only moves line breaks: no word, figure or date changes.
"""
import re, textwrap

CMD = re.compile(r"python3 scripts/\S+(?: (?:--?[a-z][\w-]*|<[^>\s]*>|[a-z][\w|-]*))*")
def keep(text):
    """Join a command's words with NUL so a wrap never splits it (unkeep restores the spaces)."""
    return CMD.sub(lambda m: m.group(0).replace(" ", "\0"), text)
def unkeep(lines): return [l.replace("\0", " ") for l in lines]

WIDTH = 100

def wrap_line(line, width=WIDTH):
    if len(line) <= width + 10: return [line]      # "under about 110": only a clearly long line is wrapped
    lead = len(line) - len(line.lstrip(" ")); body = line.strip()
    bullet = body[:2] if body[:2] in ("- ",) else ""
    ind = " " * lead; sub = ind + ("  " if bullet else "  ")
    return unkeep(textwrap.wrap(keep(body), width, initial_indent=ind, subsequent_indent=sub, break_long_words=False, break_on_hyphens=False)) or [line]

def wrap_text(text, width=WIDTH):
    return "\n".join(l for line in text.split("\n") for l in wrap_line(line, width))

def printed(fn, *a, **k):
    """Run fn(*a, **k), which prints; print its output wrapped."""
    import io, contextlib
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf): return fn(*a, **k)
    finally:       # a STOP line printed before sys.exit() must still reach the CSM
        print(wrap_text(buf.getvalue()), end="", flush=True)

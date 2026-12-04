#!/usr/bin/env python3
"""UserPromptSubmit hook: the first-message greeting, injected so it cannot be skipped (CLAUDE.md "First message of a session").

Claude Code runs this before each message the CSM types. On the first message of a session, while this copy still runs the
demo (or set-up is half done), it runs `setup_interview.py greet` (in-process) and hands its text to the assistant as context, with the
instruction to show it once as numbered options at the top of the reply and then answer what the CSM asked in the same reply.
On a set-up or quick-start copy with no saved CSM name, greet prints NO GREETING plus setup_interview.NAME_LINE; the hook passes on
that one constant line (never other text) with the same once-per-session rule.
Every later message of the same session gets nothing. A delegated agent never sees it: agents are not typed messages.

Reads the hook's JSON from stdin (session_id). Writes one small marker per session under state/setup/greeted/. No network,
no model call, and it never blocks a message: every problem exits 0 and prints nothing on stdout.
Run by hand: echo '{"session_id": "x"}' | python3 scripts/greet_hook.py
"""
import contextlib, io, json, os, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "scripts/setup_interview.py").is_file():
    ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
MARKS = ROOT / "state/setup/greeted"
KEEP = 50          # markers kept; older sessions are forgotten (a forgotten session is never greeted again: it is over)

OPTIONS = ("  1. Set it up for my company (/setup)\n"
           "  2. Quick start: see my own board from one customer list (/start <file.csv>)\n"
           "  3. Explore the demo first (try /today or /why <account>)")

def context(kind, lines):
    text = "\n".join(lines).strip()
    if kind == "GREET":
        return ("FIRST MESSAGE OF THIS SESSION (from the pack's greeting hook, not from the CSM). This copy still runs the demo. "
                "Open your reply with the greeting below, once, as it is, followed by the three numbered options exactly as listed. "
                "Then, in the same reply, answer what the CSM asked; label any figure from the demo data as from the fictional demo. "
                "If they pick an option, record it with `python3 scripts/setup_interview.py choose setup`, `choose quick` or `choose demo` "
                "(1, 2, 3 in that order). Do not run `setup_interview.py greet` yourself this session and do not offer it again.\n\n"
                f"{text}\n{OPTIONS}")
    return ("FIRST MESSAGE OF THIS SESSION (from the pack's greeting hook, not from the CSM). Set-up was started and is not finished. "
            "Open your reply with the line below, once, as it is, then answer what the CSM asked in the same reply. "
            "Do not run `setup_interview.py greet` yourself this session.\n\n" + text)

def name_context():
    """WI-45: a set-up or quick-start copy with no saved CSM name. Only the pack's own constant is passed on, never other greet text."""
    import setup_interview
    return ("FIRST MESSAGE OF THIS SESSION (from the pack's greeting hook, not from the CSM). "
            "Open your reply with the line below, once, as it is, then answer what the CSM asked in the same reply. "
            "Do not run `setup_interview.py greet` yourself this session.\n\n" + setup_interview.NAME_LINE)

def main():
    try:
        d = json.loads(sys.stdin.read() or "{}")
        sid = re.sub(r"[^A-Za-z0-9_-]", "", str(d.get("session_id") or ""))[:80]
        if not sid: return
        mark = MARKS / sid
        if mark.exists(): return
        buf = io.StringIO()
        sys.path.insert(0, str(ROOT / "scripts"))
        with contextlib.redirect_stdout(buf):
            import setup_interview          # in-process: the hook starts no other program (scripts/clone_check.py reads hook files for that)
            setup_interview.cmd_greet()
        MARKS.mkdir(parents=True, exist_ok=True)
        mark.write_text("", encoding="utf-8")
        old = sorted(MARKS.iterdir(), key=lambda p: p.stat().st_mtime)[:-KEEP]
        for p in old: p.unlink(missing_ok=True)
        out = buf.getvalue().strip().splitlines()
        if out and out[0].startswith("NO GREETING"):
            if setup_interview.NAME_LINE in (l.strip() for l in out[1:]):
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": name_context()}}))
            return
        if not out or out[0] not in ("GREET", "RESUME"): return
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": context(out[0], out[1:])}}))
    except (Exception, SystemExit) as e:
        print(f"greet_hook: {type(e).__name__}: {e}", file=sys.stderr)

if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]): print((__doc__ or "").strip()); sys.exit(0)      # usage, before anything is read or written
    main()
    sys.exit(0)

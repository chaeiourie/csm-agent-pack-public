#!/usr/bin/env python3
"""Person-only steps: a one-time code that only the person can read (WI-15, UAT EC Top 2).

The old check was "stdin and stdout are a terminal". A session passes that with a pseudo-terminal wrapper
(`printf 81 | script -qec "python3 scripts/allowlist.py confirm" /dev/null`), so it proved nothing. Now a person-only step
(allowlist.py confirm, confirm_recipients.py confirm, confirm_csm_email.py, graduate.py, gatekeeper_keygen.py, history.py prune/forget/replace)
runs in two goes:
  1. run it as usual: it writes a fresh one-time code to ~/.config/csm-agent-pack/person_code.json (folder 0700, file 0600, outside the
     repository) and stops, saying what the code is for. Nothing has changed.
  2. the person opens that file THEMSELVES (in their own terminal or editor, not through Claude) and runs the same command with --code <code>.
The code works once, for that one step only, for 15 minutes; three wrong codes void it. The path guard refuses any Claude tool call that reads
that folder or names it, and refuses pseudo-terminal wrappers (script, unbuffer, expect, ...), for every caller, the main session included.

What it cannot stop: a program running as the same OS user that computes the path itself can read the file. In the default permission mode
Claude Code asks before running any command that is not on the allow list, which is what closes that route (CAVEATS.md section 7).

CSM_PERSON_DIR moves the folder (the tests use it; it must be outside the repository). The path guard refuses any command that names it.
"""
import hashlib, hmac, json, os, pwd, re, secrets, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CODE_FILE = "person_code.json"
PRIVATE_KEY_FILE = "gatekeeper_private_key.pem"
TTL = 15 * 60
MAX_TRIES = 3
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"            # no 0/O, 1/I/L: the person types it

def person_dir():
    """~/.config/csm-agent-pack of the OS user (from the password database, not $HOME, which a command can change), or CSM_PERSON_DIR."""
    env = os.environ.get("CSM_PERSON_DIR")
    if env:
        p = Path(env).expanduser().resolve()
        if p == REPO or REPO in p.parents: sys.exit("REFUSED: CSM_PERSON_DIR is inside the repository; a person-only code must live outside it.")
        return p
    try: home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except Exception: home = Path.home()
    return home / ".config" / "csm-agent-pack"

def _secure_dir():
    d = person_dir(); d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    return d

def write_private(name, data):
    """Write a file only this OS user can read (0600) in the person folder; return its path."""
    p = _secure_dir() / name
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f: f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    os.chmod(p, 0o600)
    return p

def _digest(action):
    return hashlib.sha256(action.encode("utf-8")).hexdigest()

def _shown(p):
    try: return "~/" + p.relative_to(Path(pwd.getpwuid(os.getuid()).pw_dir)).as_posix()
    except Exception: return str(p)

def issue(action, what, command):
    """Write a fresh code for `action` (replacing any other) and return the plain message for the caller to print."""
    code = "".join(secrets.choice(ALPHABET) for _ in range(4)) + "-" + "".join(secrets.choice(ALPHABET) for _ in range(4))
    body = {"read_me": "A one-time code for a step only you may take. Type it back yourself; never paste it to Claude or anyone else.",
            "for": what, "code": code, "run": f"{command} --code {code}", "action_sha256": _digest(action),
            "expires_epoch": time.time() + TTL, "tries_left": MAX_TRIES}
    p = write_private(CODE_FILE, json.dumps(body, indent=1) + "\n")
    return (f"REFUSED until you type a one-time code: {what} is a person's decision, and no agent or scheduled session can take it.\n"
            f"  A code is in {_shown(p)} (only your user can read it). Open that file yourself, in your own terminal or editor and not through Claude,\n"
            f"  then run:  {command} --code <the code>\n"
            "  The code works once, for this step only, for 15 minutes. Nothing has changed.")

def _load():
    p = person_dir() / CODE_FILE
    try: return p, json.loads(p.read_text(encoding="utf-8"))
    except Exception: return p, None

def check(action, code):
    """(True, '') when `code` is the live code for `action` (the code is then used up); else (False, why). Constant-time compare."""
    p, d = _load()
    if not d: return False, "no one-time code is waiting (run the command without --code first)"
    try: expires, left = float(d.get("expires_epoch")), int(d.get("tries_left", 0))
    except (TypeError, ValueError): expires, left = 0.0, 0
    if not (expires == expires) or time.time() > expires or left <= 0:
        p.unlink(missing_ok=True); return False, "the one-time code has expired or was used up (run the command without --code for a new one)"
    if not hmac.compare_digest(str(d.get("action_sha256") or ""), _digest(action)):
        return False, "the one-time code waiting is for a different step (run this command without --code for its own code)"
    given = re.sub(r"[\s-]", "", str(code or "")).upper(); want = re.sub(r"[\s-]", "", str(d.get("code") or "")).upper()
    if not want or not hmac.compare_digest(given, want):
        d["tries_left"] = left - 1
        if d["tries_left"] <= 0: p.unlink(missing_ok=True)
        else: write_private(CODE_FILE, json.dumps(d, indent=1) + "\n")
        return False, "that is not the one-time code" + ("" if d["tries_left"] > 0 else "; it is now void (run the command without --code for a new one)")
    p.unlink(missing_ok=True)
    return True, ""

def take_code(argv):
    """Remove `--code X` (or --code=X) from argv; return (argv without it, code or None)."""
    out, code, i = [], None, 0
    while i < len(argv):
        a = argv[i]
        if a == "--code": code = argv[i + 1] if i + 1 < len(argv) else ""; i += 2; continue
        if a.startswith("--code="): code = a.split("=", 1)[1]; i += 1; continue
        out.append(a); i += 1
    return out, code

def require(action, what, command, code):
    """Return when `code` is the person's one-time code for `action`; otherwise issue one (or say why it failed) and exit 3."""
    if code is None: sys.stdout.flush(); print(issue(action, what, command), file=sys.stderr); sys.exit(3)
    ok, why = check(action, code)
    if not ok: sys.exit(f"REFUSED: {why}. Nothing has changed.")

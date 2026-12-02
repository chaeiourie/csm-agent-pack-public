#!/usr/bin/env python3
"""Person-only steps: a one-time code that only the person can read (WI-15, UAT EC Top 2).

The old check was "stdin and stdout are a terminal". A session passes that with a pseudo-terminal wrapper
(`printf 81 | script -qec "python3 scripts/allowlist.py confirm" /dev/null`), so it proved nothing. Now a person-only step
(allowlist.py confirm, confirm_recipients.py confirm, confirm_csm_email.py, graduate.py, gatekeeper_keygen.py, history.py prune/forget/replace)
runs in two goes:
  1. the person runs it in their OWN terminal window: it prints a fresh one-time code on that terminal (/dev/tty, never stdout or
     stderr, which a calling session captures) and stops, saying what the code is for. Nothing has changed. A session with no
     terminal of its own (Claude Code's shell, a scheduled run) gets no code at all.
  2. the person runs the same command again with --code <code>.
The code works once, for that one step only, for 15 minutes; three wrong codes void it. ~/.config/csm-agent-pack/person_code.json
(folder 0700, file 0600, outside the repository) keeps only a salted HMAC of the code under the person's key (person_key, same
folder): a copy of the file gives the code away to nobody, and a file written without the key fails. The path guard refuses any
Claude tool call that reads, writes or searches that folder, Bash commands that reach outside the repository with wildcards,
expansions or inline code, and pseudo-terminal wrappers, for every caller (CAVEATS G33d).

What it cannot stop: a program running as the same OS user, from a script file the guard never sees, can open a pseudo-terminal or
rewrite both files. In the default permission mode Claude Code asks before running any command that is not on the allow list,
which is what closes that route (CAVEATS.md section 7).

CSM_PERSON_DIR moves the folder (the tests use it; it must be outside the repository). The path guard refuses any command that names it.
"""
import hashlib, hmac, json, os, pwd, re, secrets, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CODE_FILE = "person_code.json"
KEY_FILE = "person_key"
DELIVER = None          # tests only: a function that receives the terminal text instead of /dev/tty (in-process callers)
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

def _key():
    """The person's secret (32 random bytes, 0600 in the person folder). The code file holds only an HMAC of the code under it, so a
    copied code file gives nothing away, and a code file written by anyone without this key fails (WI-15 review)."""
    p = person_dir() / KEY_FILE
    try:
        k = bytes.fromhex(p.read_text(encoding="utf-8").strip())
        if len(k) == 32: return k
    except Exception: pass
    k = secrets.token_bytes(32); write_private(KEY_FILE, k.hex() + "\n")
    return k

def _mac(key, salt, action, code):
    return hmac.new(key, f"{salt}|{_digest(action)}|{_norm(code)}".encode("utf-8"), hashlib.sha256).hexdigest()

def _norm(code):
    return re.sub(r"[\s-]", "", str(code or "")).upper()

def _to_terminal(text):
    """Print to the person's own terminal (/dev/tty; CONOUT$ on Windows), never to stdout or stderr, which a calling session captures.
    True when it was printed. A session with no terminal (Claude Code's shell, a scheduled run) gets False."""
    if DELIVER is not None: DELIVER(text); return True
    try:
        with open("CONOUT$" if os.name == "nt" else "/dev/tty", "w", encoding="utf-8") as t: t.write(text + "\n"); t.flush()
        return True
    except OSError:
        return False

def issue(action, what, command):
    """Make a fresh code for `action` (replacing any other), print it on the person's own terminal only, and return the plain message
    for the caller's output. The code file keeps a salted HMAC of the code, never the code. With no terminal, nothing is issued."""
    code = "".join(secrets.choice(ALPHABET) for _ in range(4)) + "-" + "".join(secrets.choice(ALPHABET) for _ in range(4))
    refused = (f"REFUSED until you type a one-time code: {what} is a person's decision, and no agent or scheduled session can take it.\n")
    if DELIVER is None:
        try: open("CONOUT$" if os.name == "nt" else "/dev/tty", "w", encoding="utf-8").close()
        except OSError:
            return (refused + "  This session has no terminal of its own, so no code could be shown. Run the command yourself in your own terminal\n"
                    "  window (on a Mac, the Terminal app; on Windows, PowerShell; go to the pack's folder first), not through Claude:\n"
                    f"    {command}\n  It prints a one-time code on that terminal. Nothing has changed.")
    salt = secrets.token_hex(16)
    body = {"read_me": "A one-time code was shown on the person's own terminal. This file holds only a keyed hash of it.",
            "for": what, "run": f"{command} --code <code>", "action_sha256": _digest(action), "salt": salt,
            "code_hmac": _mac(_key(), salt, action, code), "expires_epoch": time.time() + TTL, "tries_left": MAX_TRIES}
    write_private(CODE_FILE, json.dumps(body, indent=1) + "\n")
    if not _to_terminal(f"\n  One-time code for {what}:  {code}\n  Type it yourself:  {command} --code {code}\n  (never paste it to Claude or anyone else; it works once, for 15 minutes)\n"):
        (person_dir() / CODE_FILE).unlink(missing_ok=True)
        return refused + "  The code could not be shown on your terminal. Run the command yourself in your own terminal window. Nothing has changed."
    return (refused + "  A one-time code was shown on your own terminal only (not in this output). Then run:\n"
            f"    {command} --code <the code>\n"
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
    kp = person_dir() / KEY_FILE
    try: key = bytes.fromhex(kp.read_text(encoding="utf-8").strip())
    except Exception: key = b""
    want = str(d.get("code_hmac") or "")
    if len(key) != 32 or not want or not _norm(code) or not hmac.compare_digest(_mac(key, str(d.get("salt") or ""), action, code), want):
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

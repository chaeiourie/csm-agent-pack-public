"""Test helper: run a command as a person at their own terminal (a pseudo-terminal that is the process's controlling terminal),
so scripts/person_gate.py can show its one-time code there. Returns (exit code, stdout+stderr, what appeared on the terminal).
Only the tests use this; the path guard refuses pseudo-terminal code in any Claude session (CAVEATS G33d)."""
import fcntl, os, pty, re, select, subprocess, termios

CODE = re.compile(r"\b([A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4})\b")

def run(args, cwd=None, env=None, timeout=300):
    master, slave = pty.openpty()
    def make_ctty():
        fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
    try:
        p = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             start_new_session=True, preexec_fn=make_ctty, pass_fds=(slave,))
        out = p.communicate(timeout=timeout)[0].decode("utf-8", "replace")
    finally:
        os.close(slave)
    seen = b""
    while True:
        r, _, _ = select.select([master], [], [], 0.2)
        if not r: break
        try: chunk = os.read(master, 65536)
        except OSError: break
        if not chunk: break
        seen += chunk
    os.close(master)
    return p.returncode, out, seen.decode("utf-8", "replace")

def code_in(text):
    m = CODE.findall(text or "")
    return m[-1] if m else None

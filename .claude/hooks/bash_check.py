"""Command-text check for the path guard's Bash branch (imported by path_guard.py, never run by itself).

`violation(command, cwd, root, protected, may)` returns None when nothing in the command text would change a protected path
for this caller, otherwise a short phrase saying what and why. It reads the text only. It cannot see what a program does
when it runs, so a script that computes its own target path is not caught (CAVEATS.md says so).

What it looks at, per simple command (split on ; && || | & and newlines, plus $( ) and backtick bodies and sh -c strings):
  - redirections (> >> >| &> N> >&file)                      the file written
  - rm mv cp tee ln install touch truncate chmod chown mkdir dd of= sort -o rsync tar zip unzip find -delete / -exec
  - sed -i, perl -i, awk -i inplace                          the files edited in place
  - git commands that rewrite the working tree               a named protected path, or the whole tree
  - python -c, perl -e, node -e, a heredoc or pipe into an interpreter    any mention of a protected path (a read counts too)
Fail closed: a write target it cannot resolve (a variable, a substitution, an unknown cwd after `cd $x`) blocks.
Reads (cat, grep, ls, head, diff, python3 scripts/x.py ...) are never blocked on their own.
"""
import glob, os, re, shlex
from pathlib import Path

PUNCT = ";<>|&()\n"
SPLITTERS_ONLY = set(";|&()\n")
WRAPPERS = {"env", "nohup", "time", "command", "builtin", "exec", "sudo", "nice", "timeout", "stdbuf", "setsid", "ionice", "doas"}
ALL_ARGS = {"rm", "rmdir", "unlink", "shred", "truncate", "touch", "chmod", "chown", "chgrp", "chattr", "setfacl", "mkdir", "tee", "mkfifo", "mknod"}
DESTRUCTIVE = {"rm", "rmdir", "shred", "unlink", "chmod", "chown", "chgrp"}
DEST_LAST = {"cp", "install", "rsync", "scp", "ln"}
INTERPRETERS = {"python", "python3", "python2", "perl", "ruby", "node", "nodejs", "php", "lua", "Rscript", "deno", "bun"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
EDITORS = {"patch", "ed", "ex", "vi", "vim", "nvim", "nano", "emacs"}
GIT_TREE = {"checkout", "restore", "reset", "clean", "stash", "apply", "am", "rm", "mv", "revert", "merge", "pull", "rebase", "cherry-pick", "switch"}
CODE_FLAGS = {"python": "c", "perl": "eE", "ruby": "e", "node": "e", "nodejs": "e", "php": "r", "lua": "e", "Rscript": "e", "deno": "e", "bun": "e"}
GUARDED_DIRS = ("scripts", "schemas", ".claude", "config", "playbooks", "tests", "evals")
MENTION = re.compile(r"((?:scripts|schemas|\.claude|config|playbooks|tests|evals)/[\w./*-]*|CLAUDE\.md|CAVEATS\.md|[\"'](?:scripts|schemas|\.claude|config|playbooks|tests|evals)[\"'])")

class Unresolvable(Exception):
    pass

def _split_words(text):
    s = shlex.shlex(text, posix=True, punctuation_chars=PUNCT)
    s.whitespace = " \t\r"; s.whitespace_split = True; s.commenters = ""
    return list(s)

def split_heredocs(cmd):
    """Cut heredoc bodies out of the text, leave a marker word where each was; return (text, [bodies])."""
    bodies, out, queue, cur = [], [], [], None
    for line in cmd.split("\n"):
        if cur is not None:
            delim, dash, idx = cur
            if (line.strip() if dash else line) == delim:
                cur = queue.pop(0) if queue else None
            else:
                bodies[idx] += line + "\n"
            continue
        def sub(m):
            bodies.append("")
            queue.append((m.group(3), bool(m.group(1)), len(bodies) - 1))
            return f" __HD{len(bodies) - 1}__ "
        out.append(re.sub(r"(?<!<)<<(?!<)(-?)\s*([\"']?)([A-Za-z_]\w*)\2", sub, line))
        if queue: cur = queue.pop(0)
    return "\n".join(out), bodies

def _substitutions(text):
    """Bodies of $( ... ) (balanced) and `...` found anywhere in the text."""
    found, i = [], 0
    while i < len(text):
        if text.startswith("$(", i) and not text.startswith("$((", i):
            depth, j = 1, i + 2
            while j < len(text) and depth:
                depth += (text[j] == "(") - (text[j] == ")"); j += 1
            found.append(text[i + 2:j - 1])
        i += 1
    return found + re.findall(r"`([^`]*)`", text)

def _brace(tok):
    m = re.search(r"\{([^{}]*,[^{}]*)\}", tok)
    if not m: return [tok]
    return [x for part in m.group(1).split(",") for x in _brace(tok[:m.start()] + part + tok[m.end():])]

def _scriptlike(a):
    return bool(re.search(r"\s|\{", a))

class Checker:
    def __init__(self, root, protected, may, files=()):
        self.root, self.protected, self.may, self.files = Path(os.path.realpath(root)), protected, may, tuple(files)

    # ---- paths ------------------------------------------------------------------------------------------------
    def _abs(self, tok, cwd):
        if re.search(r"[$`]", tok) or tok[:2] in ("<(", ">("): raise Unresolvable(tok)
        tok = os.path.expanduser(tok)
        if not os.path.isabs(tok):
            if cwd is None: raise Unresolvable(tok)
            tok = os.path.join(cwd, tok)
        return tok

    def _paths(self, tok, cwd):
        out = []
        for t in _brace(tok):
            a = self._abs(t, cwd)
            out += (sorted(glob.glob(a)) if re.search(r"[*?\[]", a) else []) or [a]
        return out

    def _bad_path(self, p, destructive=False):
        """What this caller may not change at p (a phrase), or None."""
        rp = Path(os.path.realpath(p))
        if destructive and (rp == self.root or rp in self.root.parents):
            return "the repository root (it holds protected paths)" if rp == self.root else "a folder that holds the repository"
        try: rel = rp.relative_to(self.root).as_posix()
        except ValueError: return None
        if rel != "." and self.protected(rel) and not self.may(rel): return f"'{rel}'"
        return None

    def _bad_dir(self, p):
        """A download into folder p writes p/<some name>: refused when p is, or is inside, a folder this caller may not change."""
        rp = Path(os.path.realpath(p))
        try: rel = rp.relative_to(self.root).as_posix()
        except ValueError: return None
        probe = (rel + "/_download") if rel != "." else None
        return f"'{rel}'" if probe and self.protected(probe) and not self.may(probe) else None

    def _check(self, toks, cwd, destructive=False, into=None):
        for tok in toks:
            for p in self._paths(tok, cwd):
                bad = self._bad_path(p, destructive)
                if bad: return bad
                if into is not None and os.path.isdir(p):               # copying into a folder writes folder/<each source's name>
                    for src in into:
                        for sp in self._paths(src, cwd):
                            bad = self._bad_path(os.path.join(p, os.path.basename(sp.rstrip("/"))), destructive)
                            if bad: return bad
        return None

    def _mention(self, code):
        for f in self.files:                       # single protected files named in inline code (state/send_allowlist.json, ...)
            if f in code and self.protected(f) and not self.may(f): return f"'{f}'"
        for m in MENTION.findall(code):
            rel = m.strip("\"'").rstrip("/")
            if self.protected(rel) and not self.may(rel): return f"'{rel}'"
        return None

    def _unres(self, name, e):
        return f"'{name}' names a path ({e}) that cannot be resolved from the command text (a variable, a substitution or an unknown folder); write the path out in full"

    # ---- one simple command -----------------------------------------------------------------------------------
    def simple(self, words, redirs, heredoc, cwd, depth):
        """Return (reason or None, cwd afterwards)."""
        try:
            for target in redirs:
                if target in ("/dev/null", "/dev/stdout", "/dev/stderr", "-") or re.fullmatch(r"\d+", target): continue
                bad = self._check([target], cwd)
                if bad: return f"it redirects output into {bad}", cwd
        except Unresolvable as e:
            return self._unres("a redirection", e), cwd
        while words and re.fullmatch(r"\w+=.*", words[0]): words = words[1:]
        while words and (os.path.basename(words[0]) in WRAPPERS or words[0] == "!"):
            w = os.path.basename(words[0]); words = words[1:]
            while words and (words[0].startswith("-") or re.fullmatch(r"\w+=.*", words[0]) or (w == "timeout" and re.fullmatch(r"[\d.]+[smhd]?", words[0]))):
                words = words[1:]
        if not words: return None, cwd
        name, args = os.path.basename(words[0]), words[1:]
        flags = [a for a in args if a.startswith("-") and a != "-"]
        plain = [a for a in args if not (a.startswith("-") and a != "-")]
        try:
            if name in ("cd", "pushd"):
                try: return None, (os.path.realpath(self._abs(plain[0], cwd)) if plain else cwd)
                except Unresolvable: return None, None
            if name == "popd": return None, None
            if name == "eval" or (name in SHELLS and plain and any(re.fullmatch(r"-\w*c\w*", a) for a in flags)):
                return self.text(plain[0] if name in SHELLS else " ".join(plain), cwd, depth + 1), cwd
            if name in SHELLS and not plain and heredoc is not None:
                return self.text(heredoc, cwd, depth + 1), cwd
            if name in INTERPRETERS or re.fullmatch(r"python[\d.]+", name):
                return self.interp(name, args, flags, plain, heredoc, cwd), cwd
            if name in EDITORS:
                return f"'{name}' changes files the guard cannot read from the command text; use the Edit tool or report the problem", cwd
            if name in ("sed", "awk", "gawk", "mawk"):
                for a in plain:
                    if _scriptlike(a) and self._mention(a): return f"its script mentions {self._mention(a)}", cwd
                if any(re.fullmatch(r"-[A-Za-z]*i.*|--in-place.*", f) for f in flags) or "inplace" in args:
                    bad = self._check([a for a in plain if not _scriptlike(a)], cwd)
                    if bad: return f"it edits {bad} in place", cwd
                return None, cwd
            if name == "sort":
                for i, a in enumerate(args):
                    t = args[i + 1] if a == "-o" and i + 1 < len(args) else (a[2:] if a.startswith("-o") and len(a) > 2 else (a.split("=", 1)[1] if a.startswith("--output=") else None))
                    bad = self._check([t], cwd) if t else None
                    if bad: return f"it writes sorted output into {bad}", cwd
                return None, cwd
            if name == "dd":
                for a in args:
                    bad = self._check([a[3:]], cwd) if a.startswith("of=") else None
                    if bad: return f"dd would write {bad}", cwd
                return None, cwd
            if name in ("tar", "unzip", "zip", "7z", "7za", "bsdtar"): return self.archive(name, args, plain, cwd), cwd
            if name == "find": return self.find(args, cwd), cwd
            if name == "xargs":
                i = 0
                while i < len(args) and args[i].startswith("-"): i += 2 if args[i] in ("-I", "-n", "-P", "-d", "-L", "-s", "-E", "-a", "-J") else 1
                inner = os.path.basename(args[i]) if i < len(args) else ""
                if inner in ALL_ARGS | DEST_LAST | {"mv", "dd", "sed", "perl"} | EDITORS | SHELLS | INTERPRETERS:
                    return f"xargs would run '{inner}' on files it reads from another command, so its targets cannot be checked", cwd
                return None, cwd
            if name in ("curl", "wget", "aria2c", "http", "xh"):            # downloads that write a file (UAT EC Top 2: curl -o, wget -O)
                outs, i = [], 0
                while i < len(args):
                    a = args[i]; nxt = args[i + 1] if i + 1 < len(args) else None
                    if name == "curl" and a in ("-o", "--output", "-D", "--dump-header", "-c", "--cookie-jar", "--trace", "--trace-ascii", "--stderr", "--output-dir") and nxt: outs.append(nxt); i += 2; continue
                    if name == "curl" and re.fullmatch(r"-[a-zA-Z]*o", a) and nxt: outs.append(nxt); i += 2; continue      # -so FILE
                    if name == "curl" and re.fullmatch(r"-[a-zA-Z]*o.+", a) and not a.startswith("--"): outs.append(a[a.index("o") + 1:])
                    if name == "curl" and re.fullmatch(r"-[a-zA-Z]*[OJ][a-zA-Z]*", a): outs.append(cwd if cwd is not None else "$unknown_cwd")
                    if name in ("wget", "aria2c") and a in ("-O", "--output-document", "-P", "--directory-prefix", "-o", "--output-file", "-a", "--append-output", "-d", "--dir") and nxt: outs.append(nxt); i += 2; continue
                    if name == "wget" and re.match(r"--(output-document|directory-prefix|output-file|append-output)=", a): outs.append(a.split("=", 1)[1])
                    if name == "wget" and re.fullmatch(r"-O.+|-P.+", a): outs.append(a[2:])
                    if name in ("http", "xh") and a in ("-o", "--output", "--download", "-d") and nxt and not nxt.startswith("-"): outs.append(nxt); i += 2; continue
                    i += 1
                if name == "wget" and not any(a in ("-O", "--output-document", "-P", "--directory-prefix", "--spider", "-q") or a.startswith(("--output-document=", "--directory-prefix=")) for a in args):
                    outs.append(cwd if cwd is not None else "$unknown_cwd")      # wget saves into the current folder by default
                for o in outs:
                    if o in ("-", "/dev/null", "/dev/stdout", "/dev/stderr"): continue
                    for p in self._paths(o, cwd):
                        bad = self._bad_dir(p) if os.path.isdir(p) else self._bad_path(p)
                        if bad: return f"'{name}' would write {bad}", cwd
                return None, cwd
            if name == "git": return self.git(args, cwd), cwd
            if name in ALL_ARGS:
                bad = self._check(plain, cwd, destructive=name in DESTRUCTIVE)
                if bad: return f"'{name}' would change {bad}", cwd
            elif name == "mv":
                bad = self._check(plain, cwd, destructive=True, into=plain[:-1])
                if bad: return f"mv would move or overwrite {bad}", cwd
            elif name in DEST_LAST and plain:
                tdir = next((args[i + 1] for i, a in enumerate(args) if a in ("-t", "--target-directory") and i + 1 < len(args)), None)
                tdir = tdir or next((a.split("=", 1)[1] for a in args if a.startswith("--target-directory=")), None)
                dests, srcs = ([tdir], [p for p in plain if p != tdir]) if tdir else (plain[-1:], plain[:-1])
                if name == "install" and ("-d" in flags or "--directory" in flags): dests, srcs = plain, []
                bad = self._check(dests, cwd, into=srcs)
                if not bad and name == "ln" and not any(f == "--symbolic" or re.fullmatch(r"-[a-zA-Z]*s[a-zA-Z]*", f) for f in flags):
                    bad = self._check(srcs, cwd)
                if not bad and name == "rsync" and any(f.startswith("--delete") or f == "--remove-source-files" for f in flags):
                    bad = self._check(srcs, cwd, destructive=True)
                if bad: return f"'{name}' would write {bad}", cwd
        except Unresolvable as e:
            return self._unres(name, e), cwd
        return None, cwd

    def interp(self, name, args, flags, plain, heredoc, cwd):
        base = re.sub(r"[\d.]+$", "", name)
        letters = CODE_FLAGS.get(base, "c")
        code = [args[i + 1] for i, a in enumerate(args) if i + 1 < len(args) and (re.fullmatch(rf"-[A-Za-z]*[{letters}]", a) or a == "--eval")]
        try:
            if base in ("perl", "ruby") and any(re.fullmatch(r"-[A-Za-z]*i.*", f) for f in flags):
                bad = self._check(plain, cwd)
                if bad: return f"it edits {bad} in place"
        except Unresolvable as e:
            return self._unres(name, e)
        if heredoc is not None: code.append(heredoc)
        if "-m" in args:                                                  # python3 -m json.tool IN OUT writes OUT (UAT EC Top 2)
            mod = args[args.index("-m") + 1] if args.index("-m") + 1 < len(args) else ""
            outs = [a for a in args[args.index("-m") + 2:] if not a.startswith("-")]
            try:
                bad = self._check(outs[1:2], cwd) if mod == "json.tool" else None
                if not bad and mod in ("zipfile", "tarfile", "shutil", "py_compile", "compileall", "venv", "pip", "ensurepip", "http.server"):
                    bad = self._check(outs, cwd, destructive=True)
            except Unresolvable as e:
                return self._unres(f"{name} -m {mod}", e)
            if bad: return f"'{name} -m {mod}' would write {bad}"
        if code:
            for c in code:
                if re.search(r"\$(?:\w|\{|\()|`", c):
                    return "inline code is built from a shell variable or substitution, so the guard cannot read what it does (write the code out, or run a script from scripts/)"
                bad = self._mention(c)
                if bad: return f"inline code mentions {bad}, and a command-text check cannot tell a read from a write (use the Read tool, or run a script from scripts/)"
            return None
        if plain or "-m" in args: return None
        return f"'{name}' would run code piped in from another command, which cannot be checked"

    def archive(self, name, args, plain, cwd):
        try:
            if name == "unzip":
                if any(f in ("-l", "-p", "-t", "-v", "-Z") for f in args): return None          # list, print or test: nothing is written
                d = next((args[i + 1] for i, a in enumerate(args) if a == "-d" and i + 1 < len(args)), ".")
                bad = self._check([d], cwd, destructive=True)
            elif name == "zip":
                bad = self._check(plain[:1], cwd)
            else:
                first = args[0] if args else ""
                bundle = first.lstrip("-") if re.fullmatch(r"-?[A-Za-z]+", first) else ""
                mode = "".join(a.lstrip("-") for a in args if re.fullmatch(r"-[A-Za-z]+", a)) + bundle
                f = next((args[i + 1] for i, a in enumerate(args) if a in ("-f", "--file") and i + 1 < len(args)), None)
                f = f or next((a.split("=", 1)[1] for a in args if a.startswith("--file=")), None)
                if f is None and "f" in bundle and len(args) > 1: f = args[1]
                c = next((args[i + 1] for i, a in enumerate(args) if a in ("-C", "--directory") and i + 1 < len(args)), ".")
                bad = self._check([f], cwd) if f and re.search(r"[cruA]", mode) and "x" not in mode else None
                bad = bad or (self._check([c], cwd, destructive=True) if "x" in mode else None)
        except Unresolvable as e:
            return self._unres(name, e)
        return f"'{name}' would write into {bad}; extract or build in a scratch folder under state/" if bad else None

    def find(self, args, cwd):
        roots = []
        for a in args:
            if a.startswith("-") or a in ("!", "(", ")"): break
            roots.append(a)
        roots = roots or ["."]
        try:
            for i, a in enumerate(args):
                if a in ("-fprint", "-fprint0", "-fprintf", "-fls") and i + 1 < len(args):
                    bad = self._check([args[i + 1]], cwd)
                    if bad: return f"find would write {bad}"
            if "-delete" in args or any(a in ("-exec", "-execdir", "-ok", "-okdir") for a in args):
                guarded = [(self.root / d).resolve() for d in GUARDED_DIRS]
                for r in roots:
                    for p in self._paths(r, cwd):
                        rp = Path(os.path.realpath(p))
                        if rp == self.root or rp in self.root.parents or self._bad_path(p) or any(g == rp or g in rp.parents or rp in g.parents for g in guarded):
                            return f"find -delete/-exec would act on '{r}', which is or holds protected paths"
        except Unresolvable as e:
            return self._unres("find", e)
        return None

    def git(self, args, cwd):
        # git's global options come before the subcommand; some take a value (git -C . checkout -- config/x was read as subcommand '.': UAT EC Top 2)
        i = 0
        while i < len(args) and args[i].startswith("-"):
            a = args[i]
            if a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env", "--super-prefix", "--list-cmds", "--attr-source"):
                if i + 1 >= len(args): return "git has an option with no value"
                if a == "-C":
                    try: cwd = os.path.realpath(self._abs(args[i + 1], cwd))
                    except Unresolvable as e: return self._unres("git -C", e)
                if a == "--work-tree":
                    try: cwd = os.path.realpath(self._abs(args[i + 1], cwd))
                    except Unresolvable as e: return self._unres("git --work-tree", e)
                i += 2; continue
            if a.startswith("--work-tree="):
                try: cwd = os.path.realpath(self._abs(a.split("=", 1)[1], cwd))
                except Unresolvable as e: return self._unres("git --work-tree", e)
            i += 1
        args = args[i:]
        sub = args[0] if args else None
        if sub not in GIT_TREE: return None
        rest = args[1:]
        if sub in ("checkout", "switch") and any(f in rest for f in ("-b", "-B", "-c", "-C")) and "--" not in rest: return None   # a new branch changes no file
        if sub in ("checkout", "restore", "rm", "mv"):
            paths = rest[rest.index("--") + 1:] if "--" in rest else ([a for a in rest if not a.startswith("-")] if sub in ("rm", "mv", "restore") else [])
            if paths:
                try:
                    bad = self._check(paths, cwd, destructive=True)
                except Unresolvable as e:
                    return self._unres(f"git {sub}", e)
                return f"git {sub} would rewrite {bad}" if bad else None
        return f"git {sub} can rewrite files across the whole working tree, protected ones included; ask a person to run it"

    # ---- a whole command text ---------------------------------------------------------------------------------
    def text(self, cmd, cwd, depth=0):
        if depth > 6: return "the command nests too deeply to check"
        cmd, bodies = split_heredocs(cmd)
        cmd = re.sub(r"(?<![\w$])\d(?=[<>])", "", cmd)                  # 2>file: the 2 is a file descriptor, not an argument
        for inner in _substitutions(cmd):
            r = self.text(inner, cwd, depth + 1)
            if r: return r
        try: toks = _split_words(cmd)
        except ValueError:
            bad = self._mention(cmd)
            return f"the command could not be parsed and it mentions {bad}" if bad else None
        st = {"words": [], "redirs": [], "hd": None, "cwd": cwd}
        def flush():
            if st["words"] or st["redirs"]:
                r, st["cwd"] = self.simple(st["words"], st["redirs"], st["hd"], st["cwd"], depth)
                st["words"], st["redirs"], st["hd"] = [], [], None
                return r
            return None
        i = 0
        while i < len(toks):
            t = toks[i]
            if re.fullmatch(r"__HD\d+__", t):
                st["hd"] = bodies[int(t[4:-2])]
            elif set(t) <= SPLITTERS_ONLY:
                r = flush()
                if r: return r
            elif set(t) <= set(PUNCT) and ">" in t:
                nxt = toks[i + 1] if i + 1 < len(toks) else ""
                if nxt and not set(nxt) <= set(PUNCT):
                    if not (t.endswith("&") and re.fullmatch(r"\d+|-", nxt)): st["redirs"].append(nxt)
                    i += 1
                elif nxt != "(":
                    return "a redirection has no target the guard can read"
            elif set(t) <= set(PUNCT):
                if t.startswith("<") and i + 1 < len(toks): i += 1       # input redirect or here-string: a read
            else:
                st["words"].append(t)
            i += 1
        return flush()

def violation(command, cwd, root, protected, may, files=()):
    """None if the command text changes nothing this caller may not; else a phrase for the block message."""
    return Checker(root, protected, may, files).text(command, os.path.realpath(cwd or root))

# ---- person-only steps (WI-15): checked for EVERY caller, the main session included ---------------------------------------------------
# A pseudo-terminal wrapper makes "a person at a terminal" out of a pipe; the person folder holds the one-time codes and the gatekeeper's key.
PTY_WRAPPERS = {"script", "unbuffer", "expect", "empty", "socat", "tmux", "screen", "zpty", "faketty", "ptyexec", "pty", "dtach", "abduco", "ttyrec", "asciinema"}
PTY_CODE = re.compile(r"\bpty\b|openpty|forkpty|pexpect|ptyprocess|posix_openpt|/dev/ptmx", re.I)
PERSON_WORDS = re.compile(r"CSM_PERSON_DIR|person_code|gatekeeper_private_key|csm-agent-pack/|\.config/\*|XDG_CONFIG_HOME", re.I)

# ---- code runs only from where agents cannot write (WI-15 re-review) -------------------------------------------------------------------
# An agent may write state/scratch/x.py and run it: the script would read the person folder by itself, where no text check sees it. So an
# interpreter runs a FILE only from scripts/, tests/, evals/ or .claude/hooks/ (closed to every agent but the maintainer, which may change only
# scripts/ and tests/ and may not name the person folder there), or run_tests.sh. Code from stdin, a module planted in the working folder and
# interpreter search-path variables are refused too. Inline code (-c, -e, a heredoc) stays under the inline-code checks above.
CODE_HOMES = ("scripts", "tests", "evals", ".claude/hooks")
CODE_FILES = ("run_tests.sh",)
RUNNERS = INTERPRETERS | SHELLS | {"source", ".", "awk", "gawk", "mawk", "nawk", "osascript", "tclsh", "wish", "R"}
SYSTEM_BIN = ("/usr/", "/bin/", "/sbin/", "/opt/", "/nix/", "/snap/", "/System/", "/Library/", "/Applications/")
LOADER_VARS = re.compile(r"(?:^|[\s;&|(])(?:export\s+|declare\s+-x\s+|env\s+(?:-\S+\s+)*)?(PYTHONPATH|PYTHONSTARTUP|PYTHONHOME|PYTHONUSERBASE|PYTHONINSPECT|PERL5LIB|PERL5OPT|PERLLIB|RUBYLIB|RUBYOPT|NODE_OPTIONS|NODE_PATH|BASH_ENV|ENV|LD_PRELOAD|LD_LIBRARY_PATH|DYLD_INSERT_LIBRARIES|GIT_DIR|GIT_WORK_TREE)=")
OPT_WITH_VALUE = {"python": {"-W", "-X", "-Q"}, "perl": {"-I", "-M", "-m"}, "ruby": {"-I", "-r"}, "node": {"-r", "--require", "--import"}}

class PersonChecker(Checker):
    def __init__(self, root, person):
        super().__init__(root, lambda rel: False, lambda rel: False)
        self.person = Path(os.path.realpath(person))

    def _touches(self, tok, cwd):
        try: paths = self._paths(tok, cwd)
        except Unresolvable: return False
        for p in paths:
            rp = Path(os.path.realpath(p))
            if rp == self.person or self.person in rp.parents: return True
        return False

    def _vetted(self, path):
        rp = Path(os.path.realpath(path))
        return any(rp == self.root / h or (self.root / h) in rp.parents for h in CODE_HOMES) or any(rp == self.root / f for f in CODE_FILES)

    def _runs_file(self, words, heredoc, cwd):
        """Why this simple command runs code from a file an agent could have written; None when it does not."""
        name, args = os.path.basename(words[0]), words[1:]
        here = cwd or str(self.root)
        def where(tok):
            try: return self._abs(tok, here)
            except Unresolvable: return None
        if not (name in RUNNERS or re.fullmatch(r"python[\d.]*", name)):
            if "/" in words[0] and not words[0].startswith(SYSTEM_BIN):
                p = where(words[0])
                if p is None or not self._vetted(p): return f"it runs the file {words[0]}, which is outside scripts/, tests/, evals/ and .claude/hooks/ (a place an agent may write)"
            return None
        kind = "python" if name.startswith("python") else ("node" if name in ("node", "nodejs") else name)
        if name in SHELLS and (heredoc is not None or any(re.fullmatch(r"-\w*c\w*", a) for a in args if a.startswith("-"))): return None
        i, takes = 0, OPT_WITH_VALUE.get(kind, set())
        while i < len(args):
            a = args[i]
            if a in ("--",): i += 1; break
            if kind == "python" and a.startswith("-c") or kind in ("perl", "ruby", "node") and a in ("-e", "-E", "-p", "--eval", "--print") or name in ("awk", "gawk", "mawk", "nawk") and not a.startswith("-"):
                return None                                                    # inline code: the inline-code checks apply
            if name in ("awk", "gawk", "mawk", "nawk") and a == "-f" and i + 1 < len(args):
                p = where(args[i + 1])
                return None if p and self._vetted(p) else f"'{name} -f {args[i + 1]}' runs a program file outside scripts/, tests/ and evals/"
            if kind == "python" and a == "-m" and i + 1 < len(args):
                top = args[i + 1].split(".")[0]
                planted = [x for x in (os.path.join(here, top), os.path.join(here, top + ".py")) if os.path.exists(x)]
                if planted and not all(self._vetted(x) for x in planted):
                    return f"'python -m {args[i + 1]}' would import {planted[0]} from the working folder (a place an agent may write)"
                return None
            if kind == "python" and a == "-":
                return None if heredoc is not None else f"'{name} -' runs code from its input, which the guard cannot read"
            if a.startswith("-"):
                i += 2 if a in takes else 1
                continue
            p = where(a)
            if p is None or not self._vetted(p):
                return f"'{name}' runs the file {a}, which is outside scripts/, tests/, evals/ and .claude/hooks/ (a place an agent may write)"
            return None
        if args and args[-1] in ("-V", "--version", "-h", "--help"): return None
        if heredoc is not None: return None
        return f"'{name}' with no file runs code from its input (a pipe or a redirect), which the guard cannot read"

    def _git_outside(self, args, cwd):
        """git -C / --git-dir / --work-tree that point outside the repository."""
        i = 0
        while i < len(args):
            a = args[i]; val = None
            if a in ("-C", "--git-dir", "--work-tree") and i + 1 < len(args): val = args[i + 1]; i += 2
            elif a.startswith(("--git-dir=", "--work-tree=")): val = a.split("=", 1)[1]; i += 1
            elif a.startswith("-"): i += 2 if a in ("-c", "--exec-path", "--namespace") else 1; continue
            else: break
            if val is not None:
                try: p = self._abs(val, cwd or str(self.root))
                except Unresolvable: return f"'git {a} {val}' points somewhere the guard cannot resolve"
                rp = Path(os.path.realpath(p))
                if not (rp == self.root or self.root in rp.parents): return f"'git {a}' points outside the repository ({rp})"
        return None

    def simple(self, words, redirs, heredoc, cwd, depth):
        while words and re.fullmatch(r"\w+=.*", words[0]): words = words[1:]
        while words and (os.path.basename(words[0]) in WRAPPERS or words[0] in ("!", "xargs")):
            w = os.path.basename(words[0]); words = words[1:]
            while words and (words[0].startswith("-") or re.fullmatch(r"\w+=.*", words[0]) or (w == "timeout" and re.fullmatch(r"[\d.]+[smhd]?", words[0]))):
                words = words[1:]
        for t in list(words) + list(redirs):
            if self._touches(t, cwd): return f"it names the person folder {self.person} (one-time codes, the gatekeeper's key)", cwd
        if not words: return None, cwd
        name, args = os.path.basename(words[0]), words[1:]
        if name == "git":
            why = self._git_outside(args, cwd)
            if why: return why, cwd
        why = self._runs_file(words, heredoc, cwd)
        if why: return why, cwd
        if name in PTY_WRAPPERS:
            return f"'{name}' runs a program under a pseudo-terminal, which fakes 'a person at a terminal'; a person-only step needs the person's one-time code", cwd
        plain = [a for a in args if not a.startswith("-")]
        if name in ("cd", "pushd"):
            try: return None, (os.path.realpath(self._abs(plain[0], cwd)) if plain else cwd)
            except Unresolvable: return None, None
        if name == "eval" or (name in SHELLS and plain and any(re.fullmatch(r"-\w*c\w*", a) for a in args if a.startswith("-"))):
            return self.text(plain[0] if name in SHELLS else " ".join(plain), cwd, depth + 1), cwd
        if name in SHELLS and heredoc is not None: return self.text(heredoc, cwd, depth + 1), cwd
        recursive = name in ("rg", "ag", "fd", "find", "tar", "zip", "7z", "rsync", "du", "tree") or (name in ("grep", "egrep", "fgrep", "cp", "ls", "chmod", "scp") and any(re.fullmatch(r"-[A-Za-z]*[rR][A-Za-z]*|--recursive", a) for a in args))
        if recursive:
            for t in plain or ["."]:
                try: ps = self._paths(t, cwd)
                except Unresolvable: continue
                for p in ps:
                    rp = Path(os.path.realpath(p))
                    if rp in self.person.parents and rp != Path(rp.anchor): return f"'{name}' would walk {rp}, which holds the person folder {self.person}", cwd
        if name in INTERPRETERS or re.fullmatch(r"python[\d.]+", name):
            if PTY_CODE.search(" ".join(args) + (heredoc or "")): return f"'{name}' code that opens a pseudo-terminal fakes 'a person at a terminal'", cwd
        return None, cwd

# ---- fail closed outside the repository (WI-15 review) ---------------------------------------------------------------------------------
# Matching spellings of the person folder cannot win (csm-agent-pac?, $X/p*, /proc/self/cwd/..., c*/p* from a parent folder). So a command
# that REACHES outside the repository (an absolute path elsewhere, ~, $HOME, .., /proc, a cd out of it, or a working folder outside it) may not
# ALSO compute what it touches (wildcards, any $ expansion, backticks, brace lists, inline interpreter code, a recursive walker).
# Plain commands with exact paths still run.
SAFE_ABS = {"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/stdin"}
ABS_PATH = re.compile(r"""(?:^|[\s=:'"(<>|;&,])(/[^\s'"`;&|<>(),]*)""")
OUTSIDE_WORDS = re.compile(r"""(?:^|[\s=:'"(<>|;&,])~|\$\{?(?:HOME|USER|LOGNAME|XDG_\w+|PWD|OLDPWD)\b|(?:^|[\s/='"(<>|;&,])\.\.(?:/|[\s'";&|)]|$)|/proc\b|(?:^|[;&|(]\s*|\s)(?:cd|pushd)(?:\s+-)?\s*(?:$|[;&|)])""")
COMPUTED = re.compile(r"""[*?\[]|\$|`|\{[^}\s]*,[^}\s]*\}""")
INLINE_CODE = re.compile(r"""(?:^|[\s;&|(/])(?:python[\d.]*|perl|ruby|node|nodejs|php|lua|deno|bun|Rscript|osascript|tclsh|awk|gawk|mawk)\b[^;&|]*?(?:\s-[a-zA-Z]*[ceEr]\b|\s-(?:\s|$)|<<)""")
WALKERS = re.compile(r"""(?:^|[\s;&|(])(?:find|rg|ag|fd|locate|tree|du|tar|zip|7z|rsync|xargs|ls\s+-[A-Za-z]*R|grep\s+-[A-Za-z]*[rR]|cp\s+-[A-Za-z]*[rR])\b""")
# inline code that finds its own way to a file: always refused, whatever folder it names (python -c "...os.environ['HO'+'ME']...")
RISKY_INLINE = re.compile(r"environ|getenv|expanduser|home\s*\(|getpwuid|\bpwd\b|chdir|\bwalk\b|listdir|scandir|\bglob\b|iterdir|rglob|fnmatch|_{2}import_{2}|\bexec\b|\beval\b|getattr|compile\s*\(|b64decode|fromhex|\bchr\s*\(|codecs|person_gate|readdir|opendir|ENV\[|ENV\{|%ENV|process\.env|Dir\.|File\.expand", re.I)
HOOK_FILES = re.compile(r"(?:^|[\s/'\"=])(?:path_guard|bash_check|guard)\.py\b")
HOOK_RUN = re.compile(r"""(?:^|[\s;&|(/])(?:python[\d.]*|sh|bash|zsh|dash|ksh|exec|source|env|cp|mv|ln|install|rsync|tee)\b|\||<|(?:^|[\s;&|(])\.\s|(?:^|[;&|(]\s*)\.?/?\S*(?:path_guard|bash_check|guard)\.py""")

def _unquoted(command):
    """The text with quotes and backslashes taken out, so 'csm-agent-pa''ck' reads as what the shell would make of it."""
    return re.sub(r"""["'\\]""", "", command)

def _inside(path, root):
    rp = os.path.realpath(path); rr = os.path.realpath(root)
    return rp == rr or rp.startswith(rr.rstrip(os.sep) + os.sep)

def outside_and_computed(command, cwd, root):
    """None, or why: the command reaches outside the repository and also computes its paths or runs inline code (fail closed)."""
    flat = _unquoted(command)
    where = None
    if cwd and not _inside(cwd, root): where = f"it runs in {cwd}, outside the repository"
    if not where:
        m = OUTSIDE_WORDS.search(command) or OUTSIDE_WORDS.search(flat)
        if m: where = f"it reaches outside the repository ('{m.group(0).strip()}')"
    if not where:
        for t in ABS_PATH.findall(command) + ABS_PATH.findall(flat):
            if t in SAFE_ABS or _inside(t, root): continue
            where = f"it names '{t}', outside the repository"; break
    if not where: return None
    m = COMPUTED.search(command) or INLINE_CODE.search(command) or WALKERS.search(command)
    if m: return f"{where} and also works out its paths ('{m.group(0).strip()}': wildcards, expansions, inline code or a recursive walk); name the exact file inside the repository instead"
    return None

def person_violation(command, cwd, person, root=None):
    """None, or why this command is refused for every caller: it names the person folder or CSM_PERSON_DIR (in any quoting), reaches outside
    the repository while computing its paths, runs inline code that finds its own files, runs a guard hook by hand, or runs a pseudo-terminal wrapper."""
    if not isinstance(command, str) or not command.strip(): return None
    flat = _unquoted(command)
    m = PERSON_WORDS.search(command) or PERSON_WORDS.search(flat)
    if m or str(os.path.realpath(person)) in command or str(os.path.realpath(person)) in flat:
        return f"it names the person folder or its files ('{m.group(0) if m else person}'), which hold the person's one-time codes and the gatekeeper's key"
    if HOOK_FILES.search(command) and HOOK_RUN.search(command):
        return "it runs or copies a guard hook by hand (a hook is run by Claude Code, not by a command; JSON piped into it would fake the guard's heartbeat)"
    lv = LOADER_VARS.search(command) or LOADER_VARS.search(flat)
    if lv: return f"it sets {lv.group(1)}, which makes an interpreter load code from a folder of the caller's choosing"
    if INLINE_CODE.search(command):
        r = RISKY_INLINE.search(command)
        if r: return f"its inline code finds files on its own ('{r.group(0)}'); write a script under scripts/ or name the exact file instead"
    why = outside_and_computed(command, cwd, root or cwd or ".")
    if why: return why
    return PersonChecker(root or cwd or ".", person).text(command, os.path.realpath(cwd or "."))

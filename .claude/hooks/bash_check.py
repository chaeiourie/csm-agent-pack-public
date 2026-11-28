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
        if code:
            for c in code:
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
        sub = next((a for a in args if not a.startswith("-")), None)
        if sub not in GIT_TREE: return None
        rest = args[args.index(sub) + 1:]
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

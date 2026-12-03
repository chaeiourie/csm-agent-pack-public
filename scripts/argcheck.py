"""Check a feedback script's options before anything is read or written.

    import argcheck; argcheck.check(sys.argv, __doc__, flags=("--dry",), valued=("--about",))

--help or -h prints the script's usage and stops (exit 0) before any file is touched. An option the script does not know
(a typo such as --dyr) stops the script with a one-line message (exit 2) and nothing is recorded: a misspelled
"dry run" must never write for real. Free text that starts with "--" is not expected in feedback; quote it differently.
"""
import sys


def check(argv, doc, flags=(), valued=()):
    """flags: options without a value; valued: options followed by a value (the value is never itself read as an option)."""
    args = argv[1:]
    if any(a in ("-h", "--help") for a in args):
        print((doc or "").strip()); sys.exit(0)
    known = set(flags) | set(valued); skip = False
    for a in args:
        if skip: skip = False; continue
        if a in valued: skip = True; continue
        if a.startswith("--") and a not in known:
            opts = ", ".join(sorted(known)) or "none"
            sys.exit(f"NOT RECORDED: unknown option {a[:40]!r}. Nothing was written. Options this script takes: {opts} (and --help).")
        if a.startswith("-") and len(a) == 2 and a[1].isalpha():
            sys.exit(f"NOT RECORDED: unknown option {a!r}. Nothing was written. Use --help to see the options.")
    for v in valued:
        if v in args and (args.index(v) + 1 >= len(args) or args[args.index(v) + 1].startswith("--")):
            sys.exit(f"NOT RECORDED: {v} needs a value. Nothing was written.")


def positional(argv, valued=()):
    """The arguments that are not options and not an option's value."""
    out, skip = [], False
    for a in argv[1:]:
        if skip: skip = False; continue
        if a in valued: skip = True; continue
        if a.startswith("--"): continue
        out.append(a)
    return out

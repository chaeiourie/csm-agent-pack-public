#!/usr/bin/env python3
"""WI-55: no "(s)" plural literal in the text the CSM reads, and counts and day offsets read as words.
Run: python3 tests/test_plural_literals.py"""
import io, re, sys, tokenize
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import common, plain
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

# the board and the held-message code are cleaned by the board track; generators write demo data, not CSM text
SKIP = {"build_board.py", "held.py", "held_help.py",
        # these write the stored signal summaries; the committed signal files carry their exact words, so their wording is changed together with the stored data (risk/safety track)
        "compute_risk.py", "adoption_triggers.py", "expansion_triggers.py", "trend_triggers.py", "win_triggers.py", "quiet_risk.py", "generate_dummy_data.py", "generate_backtest_pack.py", "generate_history_pack.py", "generate_brief_pack.py", "generate_flex_export.py"}
# machine lines that plain.why() matches and turns into words, and "http(s)" (not a plural)
ALLOWED = ("http(s)", "signal(s)")
LIT = re.compile(r"[A-Za-z]\((?:s|es|ies)\)")
hits = []
for p in sorted((ROOT / "scripts").glob("*.py")):
    if p.name in SKIP: continue
    for t in tokenize.generate_tokens(io.StringIO(p.read_text(encoding="utf-8")).readline):
        if t.type not in (tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", -1)): continue      # 3.11 has no f-string tokens: an f-string is one STRING
        if t.string.startswith(('"""', "'''", 'f"""', "f'''")): continue      # docstrings are for developers
        txt = t.string
        if t.type == tokenize.STRING and re.match(r"[rRbBuU]*[fF]", txt):      # 3.11: the whole f-string, so drop its {expressions} (len(s) is not a plural)
            while re.search(r"\{[^{}]*\}", txt): txt = re.sub(r"\{[^{}]*\}", "", txt)
        for a in ALLOWED: txt = txt.replace(a, "")
        if LIT.search(txt): hits.append(f"{p.name}:{t.start[0]}: {t.string.strip()[:60]}")
check("no '(s)' plural literal in any CSM-facing string", not hits, "; ".join(hits[:6]))

check("plural: one, many, irregular, zero", common.plural(1, "check") == "1 check" and common.plural(2, "account") == "2 accounts" and common.plural(0, "use case") == "0 use cases"
      and common.plural(2, "opportunity") == "2 opportunities" and plain.plural(3, "open sign") == "3 open signs")
check("when_days: never 'in 0 days'", plain.when_days(0) == "today" and plain.when_days(1) == "tomorrow" and plain.when_days(45) == "in 45 days" and plain.when_days(-3) == "3 days ago")
check("before_run: never '0 days before'", plain.before_run(0) == "on the run date" and plain.before_run(1) == "1 day before the run date" and plain.before_run(14) == "14 days before the run date")
src = (ROOT / "scripts/draft_lib.py").read_text(encoding="utf-8")
check("draft_lib facts say 'today', not 'in 0 days'", not re.search(r"\(in \{[^}]*\} days", src) and "days before the run date)" not in src)
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)

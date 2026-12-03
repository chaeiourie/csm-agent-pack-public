#!/usr/bin/env python3
"""WI-19: customer data stays where the pack promises.
- CLAUDE.md forbids saving customer information to Claude memory or outside the pack;
- unmapped columns that look like personal identifiers (a planted fake SSN) never reach the account record;
- history.py forget --account also deletes the memory, trend and other per-account run-output files, lists what still names the
  account, keeps a tombstone (id and date) and warns when the account is still in the exports;
- the board makes no font request and, outside the demo, is untracked and git-ignored;
- the path guard blocks a subagent write outside the pack folder (also covered in tests/test_path_guard.py).
Run: python3 tests/test_customer_data.py   (the repository itself is not written)
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

cl = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
never = cl.split("## Never")[1].split("## Always")[0]
check("CLAUDE.md Never list has a rule against Claude memory and files outside the pack", re.search(r"\n10\. Never save customer information.*Claude memory.*outside\s+this pack folder", never, re.S) is not None)

import ingest
for v in ("123-45-6789", "4111 1111 1111 1111"):
    check(f"an identifier-shaped value ({v[:3]}...) is withheld from extra columns", bool(ingest.SENSITIVE_VAL.search(v)))
check("an SSN-named column is withheld", bool(ingest.SENSITIVE_COL.search("Contact SSN")) and bool(ingest.SENSITIVE_COL.search("Date of Birth")))
check("a column like ssn_last4 or SSN-Number is withheld too", bool(ingest.SENSITIVE_COL.search("ssn_last4")) and bool(ingest.SENSITIVE_COL.search("SSN-Number")) and not ingest.SENSITIVE_COL.search("classname"))
check("an ordinary extra column and value are kept", not ingest.SENSITIVE_COL.search("Renewal Owner Hint") and not ingest.SENSITIVE_VAL.search("prefers phone calls, 2 weeks notice"))

# the board: no font request
import build_board
check("the board page requests no font from another site", "googleapis" not in build_board.PAGE and "gstatic" not in build_board.PAGE)

# building the board never runs git or edits the ignore file; the repository's own ignore file lists it
check("build_board.py does not run git or edit .gitignore", "subprocess" not in (ROOT / "scripts/build_board.py").read_text(encoding="utf-8") and "keep_board_out_of_version_control" not in (ROOT / "scripts/build_board.py").read_text(encoding="utf-8"))
check("the repository .gitignore lists the generated board", "/site/board.html" in (ROOT / ".gitignore").read_text(encoding="utf-8").split("\n"))
check("shipped risk signals have no stray apostrophe ('X' latest')", "' latest" not in (ROOT / "signals/risk/2026-11-14.jsonl").read_text(encoding="utf-8"))

# forget
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
A = "001TR99990000TEST"
def put(rel, text):
    p = tmp / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
put(f"data/accounts/{A}.json", json.dumps({"account_id": A, "name": "Zeta Fern Testing"}))
put(f"data/memory/{A}.json", "{}"); put(f"data/trends/{A}.json", "{}"); put(f"data/metrics/{A}.json", "{}"); put(f"drafts/2026-11-14/{A}-x.md", "d")
put("signals/risk/2026-11-14.jsonl", json.dumps({"account_id": A}) + "\n"); put("data/accounts/001TR99990000TEST2.json", "{}"); put("data/accounts/other.json", json.dumps({"account_id": "other", "name": "Other Co"}))
put("data/inbox/accounts.csv", f"id,name\n{A},Zeta Fern Testing\n")
def count(): return sorted(str(f) for d in ("data", "drafts", "signals", "state") if (tmp / d).is_dir() for f in (tmp / d).rglob("*") if f.is_file())
def forget(acc):
    """history.py forget as a person runs it (WI-15): a one-time code on their own terminal, then the same command with --code."""
    sys.path.insert(0, str(Path(__file__).resolve().parent)); import person_tty
    cmd = [sys.executable, "scripts/history.py", "forget", "--account", acc]
    rc, out, seen = person_tty.run(cmd, cwd=tmp)
    if rc == 3 and "one-time code" in out: rc, out, _ = person_tty.run(cmd + ["--code", person_tty.code_in(seen)], cwd=tmp)
    return rc, out
n0 = count()
for short in ("TEST", "001TR9999", "DUMMY"):
    rc, out = forget(short)
    check(f"forget with a piece of an id ({short}) is refused and deletes nothing", rc != 0 and "REFUSED" in out and count() == n0, out[-300:])
rc, out = forget(A)
check("forget runs", rc == 0, out[-300:])
gone = [f"data/accounts/{A}.json", f"data/memory/{A}.json", f"data/trends/{A}.json", f"data/metrics/{A}.json", f"drafts/2026-11-14/{A}-x.md"]
check("forget deletes the record, memory, trend, metrics and draft files named for the account", not any((tmp / g).exists() for g in gone), out[-400:])
check("forget leaves other accounts alone, even one whose id starts with the same letters", (tmp / "data/accounts/other.json").is_file() and (tmp / "data/accounts/001TR99990000TEST2.json").is_file())
check("forget lists the shared file that still names the account", "signals/risk/2026-11-14.jsonl" in out and "Still naming" in out, out[-400:])
tomb = json.loads((tmp / "state/forgotten_accounts.json").read_text(encoding="utf-8"))
check("forget keeps a tombstone with the id and the date only", set(tomb[A]) == {"date"} and "Zeta" not in json.dumps(tomb))
check("forget warns that the account is still in the exports", "WARNING" in out and "accounts.csv" in out, out[-400:])
shutil.rmtree(tmp.parent)
print(f"\n{fails} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

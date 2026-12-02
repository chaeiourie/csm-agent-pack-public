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
check("an ordinary extra column and value are kept", not ingest.SENSITIVE_COL.search("Renewal Owner Hint") and not ingest.SENSITIVE_VAL.search("prefers phone calls, 2 weeks notice"))

# the board: no font request
import build_board
check("the board page requests no font from another site", "googleapis" not in build_board.PAGE and "gstatic" not in build_board.PAGE)

# the board is untracked and ignored outside the demo
rt = Path(tempfile.mkdtemp()) / "repo"; (rt / "site").mkdir(parents=True)
def git(*a): return subprocess.run(["git", *a], cwd=rt, capture_output=True, text=True)
git("init", "-q"); (rt / "site/board.html").write_text("<html>x</html>", encoding="utf-8"); git("add", "-A")
git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "x")
saved = build_board.ROOT; build_board.ROOT = rt
build_board.keep_board_out_of_version_control(True)
check("the demo's board is left tracked", "site/board.html" in git("ls-files").stdout)
build_board.keep_board_out_of_version_control(False); build_board.ROOT = saved
check("outside the demo the board is untracked", "site/board.html" not in git("ls-files").stdout)
check("outside the demo the board is git-ignored", "/site/board.html" in (rt / ".gitignore").read_text(encoding="utf-8"))
shutil.rmtree(rt.parent)

# forget
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
A = "001TR99990000TEST"
def put(rel, text):
    p = tmp / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
put(f"data/accounts/{A}.json", json.dumps({"account_id": A, "name": "Zeta Fern Testing"}))
put(f"data/memory/{A}.json", "{}"); put(f"data/trends/{A}.json", "{}"); put(f"data/metrics/{A}.json", "{}"); put(f"drafts/2026-11-14/{A}-x.md", "d")
put("signals/risk/2026-11-14.jsonl", json.dumps({"account_id": A}) + "\n"); put("data/accounts/other.json", json.dumps({"account_id": "other", "name": "Other Co"}))
put("data/inbox/accounts.csv", f"id,name\n{A},Zeta Fern Testing\n")
r = subprocess.run([sys.executable, "scripts/history.py", "forget", "--account", A, "--i-am-the-csm"], cwd=tmp, capture_output=True, text=True); out = r.stdout + r.stderr
check("forget runs", r.returncode == 0, out[-300:])
gone = [f"data/accounts/{A}.json", f"data/memory/{A}.json", f"data/trends/{A}.json", f"data/metrics/{A}.json", f"drafts/2026-11-14/{A}-x.md"]
check("forget deletes the record, memory, trend, metrics and draft files named for the account", not any((tmp / g).exists() for g in gone), out[-400:])
check("forget leaves other accounts alone", (tmp / "data/accounts/other.json").is_file())
check("forget lists the shared file that still names the account", "signals/risk/2026-11-14.jsonl" in out and "Still naming" in out, out[-400:])
tomb = json.loads((tmp / "state/forgotten_accounts.json").read_text(encoding="utf-8"))
check("forget keeps a tombstone with the id and the date only", set(tomb[A]) == {"date"} and "Zeta" not in json.dumps(tomb))
check("forget warns that the account is still in the exports", "WARNING" in out and "accounts.csv" in out, out[-400:])
shutil.rmtree(tmp.parent)
print(f"\n{fails} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

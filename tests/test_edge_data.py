#!/usr/bin/env python3
"""How exports are read: encodings, delimiters, empty and duplicate rows, id matching, future dates, conflicts, impossible values.
Run: python3 tests/test_edge_data.py   (the repository itself is not written; ingest runs in throwaway copies)
"""
import csv, os, shutil, subprocess, sys, tempfile
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import common, ingest   # noqa: E402

fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

TMP = Path(tempfile.mkdtemp())
NOW = date(2026, 11, 14)

# ---- read_csv
def f(name, data):
    p = TMP / name; p.write_bytes(data); return p
h, rs, n = common.read_csv(f("a.csv", "﻿id,name\r\n1,Zoë\r\n".encode("utf-8")))
check("read_csv: UTF-8 with byte-order mark, header clean, no note", h == ["id", "name"] and rs[0]["name"] == "Zoë" and not n, (h, n))
h, rs, n = common.read_csv(f("b.csv", "id,name\n1,Zoë\n".encode("cp1252")))
check("read_csv: cp1252 decoded and noted", rs[0]["name"] == "Zoë" and any("cp1252 (not UTF-8): save as CSV UTF-8 next time" in x for x in n), (rs, n))
h, rs, n = common.read_csv(f("c.csv", b"id;name\n1;A, Inc\n"))
check("read_csv: semicolon-delimited read as such", h == ["id", "name"] and rs[0]["name"] == "A, Inc" and any("semicolon-delimited: read as such" in x for x in n), (h, rs, n))
h, rs, n = common.read_csv(f("d.csv", b"id\tname\n1\tA\n"))
check("read_csv: tab-delimited read", h == ["id", "name"] and rs[0]["id"] == "1", (h, rs))
h, rs, n = common.read_csv(f("e.csv", b'id,name\n1,"A; B"\n'))
check("read_csv: a comma file with semicolons in a value stays comma", h == ["id", "name"] and rs[0]["name"] == "A; B" and not n, (rs, n))
h, rs, n = common.read_csv(f("g.csv", b"id,name\n"))
check("read_csv: header with no rows gives the header and no rows", h == ["id", "name"] and rs == [], (h, rs))

# ---- clean_export
CANON = {"001A": "001A", "001B": "001B"}
def tel(aid, d, activated="10", licensed="20", active="5"):
    return {"account_id": aid, "snapshot_date": d, "licensed": licensed, "activated": activated, "active_30d": active}
def clean(source, rs, canon=CANON):
    notes, changed = [], {}
    out = ingest.clean_export(source, rs, NOW, canon, notes, changed)
    return out, notes, changed

out, notes, changed = clean("telemetry", [tel(" 001a ", "2026-11-13"), tel("001B", "2026-11-13")])
check("ids matched ignoring case and spaces", [r["account_id"] for r in out] == ["001A", "001B"] and changed == {" 001a ": "001A"}, (out, changed))
out, notes, _ = clean("telemetry", [tel("001Z", "2026-11-13")])
check("an id that matches nothing is listed", any(x == "not matched to any account: telemetry 001Z" for x in notes), notes)
out, notes, _ = clean("telemetry", [tel("001A", "2026-11-13"), tel("001A", "2027-01-01"), tel("001A", "2027-01-02")])
check("future telemetry left out and counted", len(out) == 1 and any("left out 2 snapshots dated after the run date 2026-11-14 (future dates;" in x for x in notes), notes)
out, notes, _ = clean("feature", [{"account_id": "001A", "as_of": "2027-02-01", "feature": "x"}])
check("future feature rows left out too", out == [] and any("left out 1 snapshot dated after the run date" in x for x in notes), notes)
out, notes, _ = clean("telemetry", [tel("001A", "2026-11-13", activated="10"), tel("001A", "13/11/2026", activated="5")])
check("conflicting values on one date: last row kept and said", len(out) == 1 and out[0]["activated"] == "5" and any(x.startswith("conflict: 1 account has two different values on the same date (for example 001A 2026-11-13); kept the last row") for x in notes), (out, notes))
out, notes, _ = clean("telemetry", [tel("001A", "2026-11-13"), tel("001A", "2026-11-13")])
check("identical double row: one kept, no conflict message", len(out) == 1 and not notes, notes)
out, notes, _ = clean("gs_company", [{"account_id": "001A", "health_score": "140", "nps": "-250", "adoption_score": "50"}])
check("health 140 and NPS -250 stored as not available, said", out[0]["health_score"] == "" and out[0]["nps"] == "" and out[0]["adoption_score"] == "50"
      and "out of range: health_score 140 for 001A, stored as not available" in notes and "out of range: nps -250 for 001A, stored as not available" in notes, notes)
out, notes, _ = clean("gs_company", [{"account_id": "001A", "health_score": "100", "nps": "-100"}])
check("the limits themselves are fine", not notes and out[0]["nps"] == "-100", notes)
out, notes, _ = clean("telemetry", [tel("001A", "2026-11-13", activated="-3")])
check("negative seat count stored as not available", out[0]["activated"] == "" and "out of range: activated -3 for 001A, stored as not available" in notes, notes)
out, notes, _ = clean("telemetry", [tel("001A", "2026-11-13"), tel("001B", "2026-11-13")])
check("clean data prints nothing and changes nothing", not notes and len(out) == 2)

# ---- end to end in a throwaway copy
def repo(name):
    r = TMP / name
    for d in ("scripts", "config", "data/inbox"): shutil.copytree(ROOT / d, r / d, ignore=shutil.ignore_patterns("__pycache__"))
    return r
def ing(r):
    p = subprocess.run([sys.executable, "scripts/ingest.py"], cwd=r, capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return p.returncode, p.stdout + p.stderr
ACC = "data/inbox/salesforce/accounts.csv"
def rows_of(p):
    with open(p, newline="", encoding="utf-8") as fh: return list(csv.DictReader(fh))

r = repo("empty"); fields = list(rows_of(r / ACC)[0].keys()); (r / ACC).write_text(",".join(fields) + "\n", encoding="utf-8")
rc, o = ing(r)
check("header-only account export stops with the plain line", rc == 1 and "STOP: the account export salesforce/accounts.csv has a header row but no rows. Export the accounts again." in o, o)
r = repo("dup"); rs = rows_of(r / ACC); first = rs[0]
with open(r / ACC, "a", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(first.keys())); w.writerow(dict(first, **{k: first[k] + " (old)" for k in first if k.lower() == "name"}))
rc, o = ing(r)
check("duplicate account id: first row kept, one line", rc == 0 and "possible duplicate accounts: duplicate account id" in o and "the first row's name, revenue and dates are used" in o and "fix the id in the CRM" in o and "ingested 36 accounts" in o, o)
r = repo("cp"); t = (r / ACC).read_text(encoding="utf-8").replace("Harbourline Facilities Services", "Harbourline Logistiqué"); (r / ACC).write_bytes(t.encode("cp1252"))
rc, o = ing(r)
check("cp1252 account export ingests with the note", rc == 0 and "ingested 36 accounts" in o and "read as cp1252" in o, o)
r = repo("clean"); rc, o = ing(r)
check("clean data: only the ingest line is printed", rc == 0 and len([l for l in o.splitlines() if l.strip()]) == 1, o)

shutil.rmtree(TMP, ignore_errors=True)
print("\nall passed" if not fails else f"\n{len(fails)} failed: {fails}")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""WI-17: account ids made from names are stable (no row-order dependence, no collapse of non-Latin names); true duplicate names stop.
Run: python3 tests/test_uat_wi17_stable_ids.py"""
import csv, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import profile_data
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

names = ["東京物流", "大阪商事", "شركة النور", "חברת השמש", "Cobble & Quill", "Cobble Quill", "Aspen Reach Logistics"]
ids, dups = profile_data.stable_ids(names)
check("no duplicates reported", dups == [])
check("every id is distinct", len(set(ids)) == len(names), str(ids))
check("non-Latin names do not collapse to an empty slug", all(i and i not in ("-", "wk-") for i in ids), str(ids))
check("a unique Latin name keeps its readable slug", ids[6] == "aspen-reach-logistics", ids[6])
check("two different names with one slug are told apart", ids[4] != ids[5], str(ids[4:6]))
rev = list(reversed(names)); rids, _ = profile_data.stable_ids(rev)
check("reordering the rows does not move any id", dict(zip(names, ids)) == dict(zip(rev, rids)))
a, _ = profile_data.stable_ids(["東京物流 ", "ＡＢＣ  Ltd"]); b, _ = profile_data.stable_ids(["東京物流", "abc ltd"])
check("normalisation: NFKC, case, whitespace", a[0] == b[0] and a[1] == b[1] and b[1] == "abc-ltd", f"{a} {b}")
_, d = profile_data.stable_ids(["Acme", "ACME ", "Other"])
check("true duplicate names are reported", d == ["ACME "], str(d))
check("an accented Latin name keeps its plain slug", profile_data.name_id("Müller GmbH") == "m-ller-gmbh")
check("a name with no Latin letters gets h-<hash>", ids[0].startswith("h-") and ids[2].startswith("h-"), str(ids))
reg = {}; first, _ = profile_data.stable_ids(["Cobble Quill", "Aspen"], reg); old = dict(reg)
second, _ = profile_data.stable_ids(["Cobble & Quill", "Aspen", "Cobble Quill", "Zed"], reg)
check("a newcomer with a colliding slug gets the suffix; existing ids never move", second[2] == first[0] and second[1] == first[1] and second[0] != first[0] and all(reg[k] == v for k, v in old.items()), f"{first} {second}")
check("demo-style names keep their old slug ids", profile_data.name_id("Cobble & Quill") == "cobble-quill" and profile_data.name_id("Aspen Reach Logistics") == "aspen-reach-logistics")

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "data/inbox/brief").mkdir(parents=True); shutil.copy(ROOT / "data/inbox/brief/week.json", tmp / "data/inbox/brief/week.json")
def weekly(rows, label):
    f = tmp / f"{label}.csv"
    with f.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["Customer", "ARR", "Renewal date"]); w.writerows(rows)
    r = subprocess.run([sys.executable, "scripts/weekly.py", str(f)], cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
def idmap():
    return {r["name"]: r["id"] for r in csv.DictReader((tmp / "state/weekly/inbox/salesforce/accounts.csv").open(encoding="utf-8"))}
rows = [["東京物流", "100000", "2027-03-01"], ["大阪商事", "90000", "2027-04-01"], ["شركة النور", "80000", "2027-05-01"], ["חברת השמש", "70000", "2027-06-01"]]
rc, out = weekly(rows, "one"); m1 = idmap() if rc == 0 else {}
check("weekly runs on Japanese/Arabic/Hebrew names", rc == 0 and len(set(m1.values())) == 4, out[-300:])
rc, out = weekly(list(reversed(rows)), "two"); m2 = idmap() if rc == 0 else {}
check("weekly: reordering the rows keeps every customer's id", m1 and m1 == m2, f"{m1} {m2}")
rc, out = weekly(rows + [["新規会社", "1", "2027-07-01"]], "added"); m3 = idmap() if rc == 0 else {}
check("weekly: a new row does not move any existing id", m1 and all(m3.get(k) == v for k, v in m1.items()) and len(m3) == 5, f"{m1} {m3}")
(tmp / "state/account_ids.json").unlink(); rc, out = weekly(rows[:2] + [["Müller GmbH", "1", "2027-07-01"]], "acc"); m4 = idmap() if rc == 0 else {}
check("weekly: an accented Latin name keeps its plain slug id", m4.get("Müller GmbH") == "wk-m-ller-gmbh", str(m4))
rc, out = weekly(rows + [["東京物流 ", "5", "2027-01-01"]], "dup")
check("weekly: a duplicate name stops with a plain message", rc != 0 and "STOP" in out and "more than one row" in out and "Traceback" not in out, out[-300:])
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

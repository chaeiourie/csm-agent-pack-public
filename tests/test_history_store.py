#!/usr/bin/env python3
"""The history store, the [AI] exclusion, the CSM's commands and the disclosure (docs/HISTORY.md section 4).
Run: python3 tests/test_history_store.py   (the repository itself is not written: everything runs in throwaway copies)

The store goes to a temporary folder (CSM_HISTORY_DIR) with CSM_HISTORY=1; the run date moves with CSM_TODAY.
"""
import csv, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

TMP = Path(tempfile.mkdtemp())
def copy(name):
    dst = TMP / name
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "evals", "outbox", "drafts", "decks", "actions", "dist"))
    return dst
def run(repo, *args, env=None, tty=False):
    e = {k: v for k, v in os.environ.items() if k not in ("CSM_HISTORY", "CSM_HISTORY_DIR", "CSM_TODAY")}
    e.update(env or {})
    r = subprocess.run([sys.executable, *map(str, args)], cwd=repo, capture_output=True, text=True, env=e, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr
PERSON = tempfile.mkdtemp()      # the person folder for one-time codes (scripts/person_gate.py), outside every repository copy
os.environ["CSM_PERSON_DIR"] = PERSON
def person_run(repo, *args, env=None):
    """A person-only history command as a person runs it (WI-15): the first run writes a one-time code and stops (exit 3);
    the person reads the code on their own terminal and runs the command again with --code. A command that needs no code runs once."""
    sys.path.insert(0, str(Path(__file__).resolve().parent)); import person_tty
    e = {k: v for k, v in os.environ.items() if k not in ("CSM_HISTORY", "CSM_HISTORY_DIR", "CSM_TODAY")}; e.update(env or {})
    rc, out, seen = person_tty.run([sys.executable, *map(str, args)], cwd=repo, env=e)
    if rc != 3 or "one-time code" not in out: return rc, out
    return run(repo, *args, "--code", person_tty.code_in(seen), env=env)
def on(store, day): return {"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store), "CSM_TODAY": day}
def edit_csv(p, fn):
    with p.open(newline="", encoding="utf-8") as fh: rd = csv.DictReader(fh); cols, rows = rd.fieldnames, list(rd)
    rows, cols = fn(rows, cols)
    with p.open("w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
def accounts(repo): return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (repo / "data/accounts").glob("*.json")}
def stored(store, aid): return json.loads((store / "accounts" / f"{aid}.json").read_text(encoding="utf-8"))
def manifest(store): return json.loads((store / "manifest.json").read_text(encoding="utf-8"))
def tree(d): return {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}

repo = copy("base")
TEL = repo / "data/inbox/telemetry/seat_counts.csv"
FULL = TEL.read_text(encoding="utf-8")
dates = sorted({r["snapshot_date"] for r in csv.DictReader(TEL.open(encoding="utf-8"))})
AID = "001TR00010000DUMMY"; GSID = "1P02GS0001"

def day_export(d):
    """A static daily upload: only the one snapshot date."""
    edit_csv(TEL, lambda rows, cols: ([r for r in rows if r["snapshot_date"] == d], cols))

# ---- history off: the records are what they were
(repo / "config/history.json").rename(repo / "config/history.json.bak")
rc, out = run(repo, "scripts/ingest.py"); assert rc == 0, out
baseline = tree(repo / "data/accounts")
(repo / "config/history.json.bak").rename(repo / "config/history.json")
rc, out = run(repo, "scripts/ingest.py"); assert rc == 0, out
check("history off (shipped config): data/accounts identical to a baseline ingest", tree(repo / "data/accounts") == baseline)
check("history off: shipped config is off with mode unset", json.loads((repo / "config/history.json").read_text(encoding="utf-8"))["enabled"] is False
      and json.loads((repo / "config/history.json").read_text(encoding="utf-8"))["store"]["mode"] == "unset")
rc, out = run(repo, "scripts/ingest.py", env={"CSM_HISTORY": "0", "CSM_HISTORY_DIR": str(TMP / "never")})
check("history off: nothing is written to a store", rc == 0 and not (TMP / "never").exists())
rec = accounts(repo)[AID]
check("history off: no history section; telemetry rows have no origin", "history" not in rec and all("origin" not in h for h in rec["telemetry"]["history"]))
check("history off: CTA and timeline rows carry none of the store-only fields",
      all(not ({"id", "created", "closed"} & set(c)) for r in accounts(repo).values() for c in r["open_ctas"] or [])
      and all("id" not in t for r in accounts(repo).values() for t in r["timeline"] or []))
check("history off: opportunity rows carry no id", all("id" not in o for r in accounts(repo).values() for o in r["opportunities"] or []))

# ---- three days of single-snapshot daily exports
S1 = TMP / "store1"; days = ["2026-11-14", "2026-11-15", "2026-11-16"]; exp = dates[-3:]
for d, e in zip(days, exp):
    TEL.write_text(FULL, encoding="utf-8"); day_export(e)
    rc, out = run(repo, "scripts/ingest.py", env=on(S1, d)); assert rc == 0, out
a = stored(S1, AID)
check("daily exports: three telemetry points in the store", [p["date"] for p in a["series"]["telemetry"]] == exp, str(a["series"]["telemetry"]))
check("daily exports: each point is origin snapshot, dated by the export", all(p["origin"] == "snapshot" and p["date_source"] == "export" for p in a["series"]["telemetry"]))
rec = accounts(repo)[AID]
check("daily exports: the account record's telemetry.history has three points", len(rec["telemetry"]["history"]) == 3 and all(h["origin"] == "snapshot" for h in rec["telemetry"]["history"]))
check("daily exports: the record's history section", rec["history"] == {"store": "on", "telemetry_points": 3, "first": exp[0], "last": exp[-1]}, str(rec.get("history")))
check("daily exports: the record's timeline stays the newest ten and open_ctas stays as it is", len(rec["timeline"]) <= 10 and "history" in rec)
check("daily exports: scores stamped with the run date and labelled assumed",
      [(s["date"], s["date_source"]) for s in a["series"]["scores"]] == [(d, "assumed: run date") for d in days], str(a["series"]["scores"]))
check("daily exports: commercial stamped with the run date and labelled assumed",
      all(c["date_source"] == "assumed: run date" and c["date"] in days for c in a["series"]["commercial"]) and len(a["series"]["commercial"]) == 3)
check("daily exports: feature points carry the export's as_of", a["series"]["features"][0]["date"] == "2026-11-13" and a["series"]["features"][0]["date_source"] == "export")
m = manifest(S1)
check("manifest: version, profile, per-series first/last/points, three ingests",
      m["version"] == 1 and m["profile"] == "dummy" and m["series"]["telemetry"]["first"] == exp[0] and m["series"]["telemetry"]["last"] == exp[-1]
      and m["series"]["telemetry"]["points"] == 36 * 3 and len(m["ingests"]) == 3, json.dumps(m["series"]))
check("notes: stored as a quote of at most 40 words, with no email address",
      all(len(n["quote"].split()) <= 40 and "@" not in n["quote"] + n["subject"] for x in S1.glob("accounts/*.json") for n in json.loads(x.read_text(encoding="utf-8"))["events"]["notes"]))
bounce = [n for n in stored(S1, "001TR00060000DUMMY")["events"]["notes"] if "Bounce" in (n["subject"] or "")]
check("notes: a note naming a contact's email keeps the quote with the address redacted", bool(bounce) and "[email]" in bounce[0]["quote"], str(bounce))

# ---- same-day re-ingest adds nothing
before = tree(S1 / "accounts")
rc, out = run(repo, "scripts/ingest.py", env=on(S1, days[-1])); assert rc == 0, out
check("same-day re-ingest: the account files are byte-identical", tree(S1 / "accounts") == before)
check("same-day re-ingest: still three points, one ingest entry for the day", len(stored(S1, AID)["series"]["telemetry"]) == 3 and len(manifest(S1)["ingests"]) == 3)

# ---- a source export with full history beats the snapshots
TEL.write_text(FULL, encoding="utf-8")
rc, out = run(repo, "scripts/ingest.py", env=on(S1, "2026-11-17")); assert rc == 0, out
a = stored(S1, AID)
check("source export: origin source for every point, snapshots beaten", [p["origin"] for p in a["series"]["telemetry"]] == ["source"] * len(dates) and len(a["series"]["telemetry"]) == len(dates))
rec = accounts(repo)[AID]
check("source export: the record carries all points with origin source", len(rec["telemetry"]["history"]) == len(dates) and rec["telemetry"]["history"][0]["origin"] == "source")
check("source export: no restatement when the values agree", manifest(S1)["restatements"] == [])
# a later snapshot never replaces a source point
day_export(exp[0]); edit_csv(TEL, lambda rows, cols: ([{**r, "activated_seats": "1"} for r in rows], cols))
rc, out = run(repo, "scripts/ingest.py", env=on(S1, "2026-11-18")); assert rc == 0, out
check("source beats snapshot: a snapshot for a date held by the source is ignored", stored(S1, AID)["series"]["telemetry"][-3]["origin"] == "source"
      and all(p["activated"] != 1 for p in stored(S1, AID)["series"]["telemetry"]))
# restatement
TEL.write_text(FULL, encoding="utf-8")
old = next(r for r in csv.DictReader(TEL.open(encoding="utf-8")) if r["account_id"] == AID and r["snapshot_date"] == dates[0])["activated_seats"]
edit_csv(TEL, lambda rows, cols: ([{**r, "activated_seats": "1" if r["account_id"] == AID and r["snapshot_date"] == dates[0] else r["activated_seats"]} for r in rows], cols))
rc, out = run(repo, "scripts/ingest.py", env=on(S1, "2026-11-19")); assert rc == 0, out
rs = manifest(S1)["restatements"]
check("restatement: logged with old and new, on the run date",
      len(rs) == 1 and rs[0]["account"] == AID and rs[0]["date"] == dates[0] and rs[0]["field"] == "activated" and str(rs[0]["old"]).rstrip("0").rstrip(".") == old and rs[0]["new"] == 1 and rs[0]["on"] == "2026-11-19", str(rs))
check("restatement: the new value is kept", stored(S1, AID)["series"]["telemetry"][0]["activated"] == 1)

# ---- tasks: left the export, derived closed date, closed date from the export
R2 = copy("tasks"); S2 = TMP / "store2"; CT = R2 / "data/inbox/gainsight/ctas.csv"
rc, out = run(R2, "scripts/ingest.py", env=on(S2, "2026-11-14")); assert rc == 0, out
with CT.open(newline="", encoding="utf-8") as fh: ctas = list(csv.DictReader(fh))
gone, closed, closed2 = ctas[0], ctas[1], ctas[2]
gone_aid = next(r["SFDC_Account_Id"] for r in csv.DictReader((R2 / "data/inbox/gainsight/company.csv").open(encoding="utf-8")) if r["Gsid"] == gone["Company_Gsid"])
cl_aid = next(r["SFDC_Account_Id"] for r in csv.DictReader((R2 / "data/inbox/gainsight/company.csv").open(encoding="utf-8")) if r["Gsid"] == closed["Company_Gsid"])
cl2_aid = next(r["SFDC_Account_Id"] for r in csv.DictReader((R2 / "data/inbox/gainsight/company.csv").open(encoding="utf-8")) if r["Gsid"] == closed2["Company_Gsid"])
def day2(rows, cols):
    out = []
    for r in rows:
        if r["CTA_Id"] == gone["CTA_Id"]: continue
        if r["CTA_Id"] == closed["CTA_Id"]: r = {**r, "Status": "Closed"}
        if r["CTA_Id"] == closed2["CTA_Id"]: r = {**r, "Status": "Closed", "Closed_Date": "2026-11-14"}
        out.append(r)
    return out, cols
edit_csv(CT, lambda rows, cols: (day2([{**r, "Closed_Date": ""} for r in rows], cols)[0], cols + ["Closed_Date"]))
rc, out = run(R2, "scripts/ingest.py", env=on(S2, "2026-11-15")); assert rc == 0, out
t_gone = next(t for t in stored(S2, gone_aid)["events"]["tasks"] if t["id"] == gone["CTA_Id"])
t_cl = next(t for t in stored(S2, cl_aid)["events"]["tasks"] if t["id"] == closed["CTA_Id"])
t_cl2 = next(t for t in stored(S2, cl2_aid)["events"]["tasks"] if t["id"] == closed2["CTA_Id"])
check("task absent on day 2: left_export_after is the last day it was seen", t_gone["left_export_after"] == "2026-11-14" and t_gone["status"] != "Closed" and t_gone["closed"] is None, str(t_gone))
check("task seen open then closed, no closed date: derived closed_source with both days",
      t_cl["closed"] is None and t_cl["closed_source"] == "derived: between 2026-11-14 and 2026-11-15" and t_cl["left_export_after"] is None, str(t_cl))
check("task closed with a closed date in the export: the export's date", t_cl2["closed"] == "2026-11-14" and t_cl2["closed_source"] == "export", str(t_cl2))
check("tasks: first_seen and last_seen kept", t_cl["first_seen"] == "2026-11-14" and t_cl["last_seen"] == "2026-11-15")
rc, out = run(R2, "scripts/ingest.py", env=on(S2, "2026-11-15")); assert rc == 0, out
check("task: same-day re-ingest keeps the derived date unchanged", next(t for t in stored(S2, cl_aid)["events"]["tasks"] if t["id"] == closed["CTA_Id"])["closed_source"] == t_cl["closed_source"])
# a task that reappears is no longer marked as left
edit_csv(CT, lambda rows, cols: (rows + [{**{c: "" for c in cols}, **gone}], cols))
rc, out = run(R2, "scripts/ingest.py", env=on(S2, "2026-11-16")); assert rc == 0, out
check("task that returns: left_export_after cleared", next(t for t in stored(S2, gone_aid)["events"]["tasks"] if t["id"] == gone["CTA_Id"])["left_export_after"] is None)

# ---- [AI] rows
R3 = copy("ai"); S3 = TMP / "store3"
edit_csv(R3 / "data/inbox/gainsight/ctas.csv", lambda rows, cols: (rows + [{"CTA_Id": "CTA-AI1", "Company_Gsid": GSID, "Name": "Review adoption", "Type": "Risk", "Reason": "Low Adoption",
    "Priority": "High", "Status": "Open", "Owner": "x", "Due_Date": "2026-12-01", "Created_Date": "2026-11-10", "Source": "AI"}], cols))
edit_csv(R3 / "data/inbox/gainsight/timeline.csv", lambda rows, cols: (rows + [{"Activity_Id": "ACT-AI1", "Company_Gsid": GSID, "Type": "Update", "Subject": "[AI] Risk band set to amber",
    "Activity_Date": "2026-11-13", "Author": "agent", "Notes": "Written by the system."}], cols))
rc, out = run(R3, "scripts/ingest.py"); assert rc == 0, out          # history off: excluded all the same
recs = accounts(R3)
check("[AI] rows excluded on ingest with history off", all(t["subject"] != "[AI] Risk band set to amber" for t in recs[AID]["timeline"]) and all(c["name"] != "Review adoption" for c in recs[AID]["open_ctas"]))
rc, out = run(R3, "scripts/ingest.py", env=on(S3, "2026-11-14")); assert rc == 0, out
a = stored(S3, AID)
check("[AI] rows counted under excluded.ai_tagged and absent from the store", a["excluded"]["ai_tagged"] == 2 and all(n["id"] != "ACT-AI1" for n in a["events"]["notes"]) and all(t["id"] != "CTA-AI1" for t in a["events"]["tasks"]), str(a["excluded"]))

# ---- profile mismatch refuses
m = manifest(S1); m["profile"] = "another-company"; (S1 / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
snap = tree(repo / "data/accounts"); pts = tree(S1 / "accounts")
rc, out = run(repo, "scripts/ingest.py", env=on(S1, "2026-11-20"))
check("profile mismatch: ingest refuses, says why, and leaves records and store alone", rc != 0 and "another-company" in out and tree(repo / "data/accounts") == snap and tree(S1 / "accounts") == pts, out[-300:])
m["profile"] = "dummy"; (S1 / "manifest.json").write_text(json.dumps(m), encoding="utf-8")

# ---- a different portfolio under the same profile refuses
SX = TMP / "store-strangers"; (SX / "accounts").mkdir(parents=True)
(SX / "accounts" / "001ZZ00010000OTHER.json").write_text(json.dumps({"account_id": "001ZZ00010000OTHER", "series": {}, "events": {}, "excluded": {"ai_tagged": 0}}), encoding="utf-8")
(SX / "manifest.json").write_text(json.dumps({"version": 1, "profile": "dummy"}), encoding="utf-8")
snap = tree(repo / "data/accounts")
rc, out = run(repo, "scripts/ingest.py", env=on(SX, "2026-11-20"))
check("different portfolio, same profile: ingest refuses before overwriting anything", rc != 0 and "different portfolio" in out and tree(repo / "data/accounts") == snap and len(list((SX / "accounts").glob("*.json"))) == 1, out[-300:])

# ---- commands that change the store need a person
HIST = ["scripts/history.py"]
a = stored(S1, AID); a["series"]["telemetry"].insert(0, {"date": "2025-06-01", "licensed": 1, "activated": 1, "active_30d": 1, "origin": "source", "date_source": "export"})
(S1 / "accounts" / f"{AID}.json").write_text(json.dumps(a), encoding="utf-8")
rc, out = run(repo, *HIST, "prune", env=on(S1, "2026-11-20"))
check("prune: refuses without a terminal", rc != 0 and "REFUSED" in out and stored(S1, AID)["series"]["telemetry"][0]["date"] == "2025-06-01", out)
rc, out = person_run(repo, *HIST, "prune", "--dry", env=on(S1, "2026-11-20"))
check("prune --dry: lists, changes nothing", rc == 0 and stored(S1, AID)["series"]["telemetry"][0]["date"] == "2025-06-01" and "1 expired" in out, out)
rc, out = person_run(repo, *HIST, "prune", env=on(S1, "2026-11-20"))
check("prune: removes points older than retention and records it", rc == 0 and all(p["date"] != "2025-06-01" for p in stored(S1, AID)["series"]["telemetry"]) and manifest(S1)["prunes"], out)

email = next(r["ContactEmail"] for r in csv.DictReader((repo / "data/inbox/tickets/cases.csv").open(encoding="utf-8")) if r["AccountId"] == AID)
check("tickets: stored by a contact reference, never the address", email not in json.dumps(stored(S1, AID)) and any(t["contact_ref"] for t in stored(S1, AID)["events"]["tickets"]))
rc, out = run(repo, *HIST, "forget", "--contact", email, env=on(S1, "2026-11-20"))
check("forget --contact: refuses without a terminal", rc != 0 and "REFUSED" in out)
n0 = len(stored(S1, AID)["events"]["tickets"])
rc, out = person_run(repo, *HIST, "forget", "--contact", email, env=on(S1, "2026-11-20"))
check("forget --contact: the ticket rows of that contact are gone", rc == 0 and len(stored(S1, AID)["events"]["tickets"]) < n0, out)
check("forget --contact: the manifest keeps no email", email not in (S1 / "manifest.json").read_text(encoding="utf-8") and email not in json.dumps(tree_text := {k: v.decode() for k, v in tree(S1).items()}))
rc, out = run(repo, *HIST, "forget", "--account", AID, env=on(S1, "2026-11-20"))
check("forget --account: refuses without a terminal and keeps the file", rc != 0 and (S1 / "accounts" / f"{AID}.json").exists())
rc, out = person_run(repo, *HIST, "forget", "--account", AID, env=on(S1, "2026-11-20"))
fg = [f for f in manifest(S1)["forgets"] if f["kind"] == "account"]
check("forget --account: removes the file and records account id and date only", rc == 0 and not (S1 / "accounts" / f"{AID}.json").exists()
      and fg == [{"account": AID, "date": "2026-11-20", "kind": "account"}], str(fg))

rc, out = run(repo, *HIST, "replace", "--date", "2026-11-17", env=on(S1, "2026-11-21"))
check("replace: refuses without a terminal", rc != 0 and "REFUSED" in out)
rc, out = person_run(repo, *HIST, "replace", "--date", "2026-11-14", env=on(S2, "2026-11-21"))
check("replace: drops that date's snapshot points and re-reads the export as of that date", rc == 0 and "Dropped" in out and "history store" in out, out[-400:])
check("replace: the date is back, once", [s["date"] for s in stored(S2, cl_aid)["series"]["scores"]].count("2026-11-14") == 1)

rc, out = run(repo, *HIST, "export", str(TMP / "csv"), env=on(S1, "2026-11-21"))
files = sorted(p.name for p in (TMP / "csv").glob("*.csv")) if rc == 0 else []
check("export: one CSV per series and event kind", files == ["commercial.csv", "features.csv", "notes.csv", "scores.csv", "tasks.csv", "telemetry.csv", "tickets.csv"], str(files) + out)
rows = list(csv.DictReader((TMP / "csv/telemetry.csv").open(encoding="utf-8")))
check("export: telemetry rows carry the account id and origin", rows and "account_id" in rows[0] and "origin" in rows[0])

# ---- choosing where the history lives
R4 = copy("choose")
rc, out = run(R4, *HIST, "choose", "folder", str(TMP / "demo-explorer-folder"))
check("choose folder in the demo: refused with a plain message, nothing written, no folder made (exploring the demo never binds the CSM's real history)",
      rc != 0 and "REFUSED: this copy is still the demo" in out and "after /setup" in out and json.loads((R4 / "config/history.json").read_text(encoding="utf-8"))["store"]["mode"] == "unset"
      and not (TMP / "demo-explorer-folder").exists(), out[-300:])
rc, out = run(R4, *HIST, "status")
check("status in the demo: one DEMO line, not the disclosure", rc == 0 and out.startswith("DEMO:") and "Before any history is kept" not in out, out[:300])
rc, out = run(R4, *HIST, "choose", "folder", "--in-demo", str(R4 / "data/inside"))
check("choose folder: refuses a path inside the repository", rc != 0 and "inside the repository" in out and json.loads((R4 / "config/history.json").read_text(encoding="utf-8"))["store"]["mode"] == "unset", out)
rc, out = run(R4, *HIST, "choose", "folder", "--in-demo", "relative/path")
check("choose folder: refuses a relative path", rc != 0)
outside = TMP / "csm-folder"
rc, out = run(R4, *HIST, "choose", "folder", "--in-demo", str(outside), env={"CSM_TODAY": "2026-11-18"})
cfg = json.loads((R4 / "config/history.json").read_text(encoding="utf-8"))
check("choose folder: writes mode, path, date and enables", rc == 0 and cfg["enabled"] is True and cfg["store"] == {"mode": "folder", "path": str(outside.resolve()), "chosen_on": "2026-11-18"} and "_about" in cfg, str(cfg))
rc, out = run(R4, "scripts/ingest.py")
check("after choose folder: ingest writes the store in that folder", rc == 0 and (outside / "manifest.json").is_file() and manifest(outside)["mode"] == "folder", out[-300:])
check("after choose folder: nothing of the store is inside the repository", not (R4 / "data/history").exists())
R5 = copy("branch")
rc, out = run(R5, *HIST, "choose", "runtime_branch", env={"CSM_TODAY": "2026-11-18"})
cfg = json.loads((R5 / "config/history.json").read_text(encoding="utf-8"))
check("choose runtime_branch: path data/history, enabled", rc == 0 and cfg["store"] == {"mode": "runtime_branch", "path": "data/history", "chosen_on": "2026-11-18"} and cfg["enabled"], str(cfg))
rc, out = run(R5, "scripts/ingest.py")
check("runtime_branch: ingest writes data/history inside the copy", rc == 0 and (R5 / "data/history/manifest.json").is_file())
gi = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
check(".gitignore holds data/history/, data/trends/, data/memory/", all(x in gi for x in ("data/history/", "data/trends/", "data/memory/")))

# ---- the disclosure
R6 = copy("disclosure")
c6 = json.loads((R6 / "config/company.json").read_text(encoding="utf-8")); c6["profile"] = "own"; (R6 / "config/company.json").write_text(json.dumps(c6), encoding="utf-8")   # a copy set up for a company: the demo shows no disclosure
rc, out = run(R6, *HIST, "status")
low = out.lower()
check("status while unset prints the disclosure naming both options", rc == 0 and "your own folder" in low and "runtime branch" in low, out[:300])
check("disclosure recommends the folder for company data, because the data never enters git and deleting deletes",
      "recommended for company data" in low and "never enters git" in low and "really deletes" in low)
check("disclosure says what the runtime branch means for deletion", "older commits" in low and "does not remove" in low)
sys.path.insert(0, str(ROOT / "scripts"))
import history_store as hs
check("history_store.DISCLOSURE is that text", hs.DISCLOSURE.strip() in out)
rc, out = run(R4, *HIST, "status")
check("status after a choice: no disclosure, per-series lines", rc == 0 and "Before any history is kept" not in out and "telemetry" in out and "points" in out, out)

# ---- edge cases P05-P13 (messages are plain lines prefixed "history store: ")
E = copy("edges"); ETEL = E / "data/inbox/telemetry/seat_counts.csv"; EFULL = ETEL.read_text(encoding="utf-8")
def eday(src, day):
    ETEL.write_text(EFULL, encoding="utf-8"); edit_csv(ETEL, lambda rows, cols: ([dict(r, snapshot_date=day) for r in rows if r["snapshot_date"] == src], cols))
ES = TMP / "edge-store"
eday(dates[-1], "2026-11-14"); rc, out = run(E, "scripts/ingest.py", env=on(ES, "2026-11-14"))
check("first upload prints no history-store notice", rc == 0 and not any(w in out for w in ("already stored", "older than", "gap:")), out)
rc, out = run(E, "scripts/ingest.py", env=on(ES, "2026-11-14"))
check("P05 same upload twice: says it was already stored, keeps the summary line", "history store: this upload (2026-11-14) was already stored by an earlier ingest" in out and "nothing new added" in out and "0 points added" in out, out)
eday(dates[-2], "2026-11-13"); rc, out = run(E, "scripts/ingest.py", env=on(ES, "2026-11-14"))
check("P06 older upload: says it is older and that trends end on the newest stored date", "this upload's newest date 2026-11-13 is older than the newest stored date 2026-11-14" in out, out)
eday(dates[-1], "2026-11-30"); rc, out = run(E, "scripts/ingest.py", env=on(ES, "2026-11-30"))
check("P07 gap over 7 days: says how many days since the last upload", "gap: 16 days since the last upload (2026-11-14)" in out, out)
eday(dates[-1], "2026-12-03"); rc, out = run(E, "scripts/ingest.py", env=on(ES, "2026-12-03"))
check("P07 gap of 3 days: no gap notice", "gap:" not in out, out)

F = copy("edge-cmds"); newf = TMP / "made" / "deep" / "hist"
rc, out = run(F, *HIST, "choose", "folder", "--in-demo", newf)
check("P08 choose folder creates a missing folder, parents included, and says created", rc == 0 and newf.is_dir() and f"created {newf}" in out, out)
rc, out = run(F, *HIST, "choose", "folder", "--in-demo", "rel-hist")
check("P09 relative path refused with the full-path message, exit 1", rc == 1 and "choose folder needs a full path (absolute), for example /Users/you/CSM-history" in out, out)

G = copy("edge-move"); rc, out = run(G, *HIST, "choose", "runtime_branch"); rc, out = run(G, "scripts/ingest.py", env={"CSM_TODAY": "2026-11-14"})
dest = TMP / "moved"; rc, out = run(G, *HIST, "choose", "folder", "--in-demo", dest)
check("P10 change of place with a store: refused, names move, copy, --copy, --start-empty and the counts",
      rc != 0 and "move" in out and "copy" in out and "--copy" in out and "--start-empty" in out and "accounts" in out and not dest.exists(), out)
check("P10 refusal leaves config on runtime_branch", json.loads((G / "config/history.json").read_text(encoding="utf-8"))["store"]["mode"] == "runtime_branch")
rc, out = run(G, *HIST, "choose", "folder", "--in-demo", dest, "--copy")
n_old = len(list((G / "data/history/accounts").glob("*.json")))
check("P10 --copy copies, checks, switches; old copy stays", rc == 0 and len(list((dest / "accounts").glob("*.json"))) == n_old > 0
      and (G / "data/history/manifest.json").is_file() and json.loads((G / "config/history.json").read_text(encoding="utf-8"))["store"]["mode"] == "folder", out)
H2 = copy("edge-empty"); run(H2, *HIST, "choose", "runtime_branch"); run(H2, "scripts/ingest.py", env={"CSM_TODAY": "2026-11-14"})
d2 = TMP / "fresh"; rc, out = run(H2, *HIST, "choose", "folder", "--in-demo", d2, "--start-empty")
check("WI-15: --start-empty (it leaves a store behind) needs the person's one-time code; without it nothing switches", rc == 3 and "one-time code" in out and not d2.exists(), out)
rc, out = person_run(H2, *HIST, "choose", "folder", "--in-demo", d2, "--start-empty")
check("P10 --start-empty switches with nothing copied", rc == 0 and d2.is_dir() and not (d2 / "manifest.json").exists(), out)
J = copy("edge-first"); rc, out = run(J, *HIST, "choose", "folder", "--in-demo", TMP / "first-time")
check("P10 first-time choice with no store is unchanged", rc == 0 and "REFUSED" not in out, out)

K = copy("edge-gone"); kf = TMP / "gone"; run(K, *HIST, "choose", "folder", "--in-demo", kf)
rc, out = run(K, "scripts/ingest.py")
check("P11 folder store start is recorded", rc == 0 and json.loads((K / "config/history.json").read_text(encoding="utf-8"))["store"].get("started_on"), out)
shutil.rmtree(kf); rc, out = run(K, "scripts/ingest.py")
check("P11 vanished folder: ingest stops with history folder not found and the way out, folder not recreated",
      rc != 0 and f"history folder not found: {kf}" in out and "--start-empty" in out and not kf.exists() and "Traceback" not in out, out)
rc, out = run(K, *HIST, "choose", "folder", "--in-demo", kf, "--start-empty"); rc2, out2 = run(K, "scripts/ingest.py")
check("P11 --start-empty starts again", rc == 0 and rc2 == 0 and (kf / "manifest.json").is_file(), out + out2)
rc, out = run(K, "scripts/ingest.py", env={"CSM_HISTORY_DIR": str(TMP / "envstore"), "CSM_HISTORY": "1"})
shutil.rmtree(TMP / "envstore"); rc, out = run(K, "scripts/ingest.py", env={"CSM_HISTORY_DIR": str(TMP / "envstore"), "CSM_HISTORY": "1"})
check("P11 env override keeps today's behaviour (new store is made)", rc == 0 and (TMP / "envstore/manifest.json").is_file(), out)

rc, out = person_run(E, *HIST, "forget", "--account", "001NOPE", env=on(ES, "2026-12-03"))
check("P13 forget unknown account: refused, nothing deleted (WI-19)", rc != 0 and "REFUSED" in out and "001NOPE" in out, out)
rc, out = person_run(E, *HIST, "forget", "--contact", "nobody@example.com", env=on(ES, "2026-12-03"))
check("P13 forget unknown contact: not in the store, exit 0", rc == 0 and "nobody@example.com is not in the store: nothing removed" in out, out)

shutil.rmtree(TMP, ignore_errors=True)
print("\nall passed" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)

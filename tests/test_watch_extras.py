#!/usr/bin/env python3
"""The optional fields behind the five shadow quiet-risk signs (docs/GREEN_CHURN.md section 7): contact.email_bounced, telemetry.active_7d,
current_version_pct, admin_changes_30d and the invoice source. Ingest carries them; without them every record is what it was before.
Run: python3 tests/test_watch_extras.py   (the repository itself is not written: everything runs in a throwaway copy)
"""
import csv, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

TMP = Path(tempfile.mkdtemp())
def copy(name):
    dst = TMP / name
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "evals", "outbox", "drafts", "decks", "actions", "dist"))
    return dst
def run(repo, *args, env=None):
    e = {k: v for k, v in os.environ.items() if k not in ("CSM_HISTORY", "CSM_HISTORY_DIR", "CSM_TODAY")}
    e.update(env or {})
    r = subprocess.run([sys.executable, *map(str, args)], cwd=repo, capture_output=True, text=True, env=e, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr
def edit_csv(p, fn):
    with p.open(newline="", encoding="utf-8") as fh: rd = csv.DictReader(fh); cols, rows = rd.fieldnames, list(rd)
    rows, cols = fn(rows, cols)
    with p.open("w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
def accounts(repo): return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (repo / "data/accounts").glob("*.json")}
def caps(repo): return {u["id"]: u for u in json.loads((repo / "state/capabilities.json").read_text(encoding="utf-8"))["use_cases"]}

AID = "001TR00010000DUMMY"
base = copy("base")
code, out = run(base, "scripts/ingest.py")
check("ingest runs on today's exports", code == 0, out[-400:])
A0 = accounts(base)
old_contact_keys = set(next(iter(A0.values()))["contacts"][0])
check("without the new fields no contact gets email_bounced", all("email_bounced" not in c for a in A0.values() for c in a["contacts"]))
check("without them no telemetry row gets a new key and no record gets invoices", all(set(h) == {"date", "licensed", "activated", "active_30d"} for a in A0.values() for h in a["telemetry"]["history"])
      and all("invoices" not in a for a in A0.values()))
c0 = caps(base)["Q-13"]
check("capabilities list the watch extras as running with limits, naming what is missing (never inactive: the watch needs none of them)", c0["status"] == "degraded" and not c0["missing_required"]
      and {"contact.email_bounced", "telemetry.active_7d", "telemetry.admin_changes_30d", "invoice.due_date"} <= set(c0["missing_optional"]), c0)
check("the other use cases keep their status", {k: v["status"] for k, v in caps(base).items() if k != "Q-13"} and all(v["status"] in ("active", "degraded", "inactive") for v in caps(base).values()))

# ---- with the fields: contacts, telemetry, invoices
repo = copy("extras")
inbox = repo / "data/inbox"
def add_contacts(rows, cols):
    cols = cols + ["EmailBouncedDate", "HasOptedOutOfEmail"]
    for i, r in enumerate(rows):
        r["EmailBouncedDate"] = "2026-10-01" if (r["AccountId"] == AID and i == 0) else ""
        r["HasOptedOutOfEmail"] = "true"            # an opt-out is not a bounce
    return rows, cols
edit_csv(inbox / "salesforce/contacts.csv", add_contacts)
def add_tel(rows, cols):
    cols = cols + ["checked_in_7d_seats", "pct_on_current_os", "admin_changes_30d"]
    for r in rows:
        r["checked_in_7d_seats"], r["pct_on_current_os"], r["admin_changes_30d"] = "600", "71.5", "9"
    return rows, cols
edit_csv(inbox / "telemetry/seat_counts.csv", add_tel)
(inbox / "finance").mkdir()
(inbox / "finance/invoices.csv").write_text("Account ID,Invoice ID,Due Date,Paid Date,Amount,Status\n"
                                            f"{AID.lower()},INV-1,2026-09-01,,12000,Open\n{AID},INV-2,2026-07-01,2026-07-10,12000,Paid\nNOT-AN-ACCOUNT,INV-3,2026-07-01,,5,Open\n", encoding="utf-8")
code, out = run(repo, "scripts/ingest.py")
check("ingest runs with the new fields", code == 0, out[-400:])
A = accounts(repo)[AID]
bounced = [c for c in A["contacts"] if c.get("email_bounced")]
check("EmailBouncedDate non-empty is a bounce, with its date; blank is not", len(bounced) == 1 and bounced[0]["email_bounced_date"] == "2026-10-01"
      and all(c["email_bounced"] is False for c in A["contacts"] if c not in bounced), A["contacts"])
check("HasOptedOutOfEmail is not read as a bounce", len(bounced) == 1)
check("telemetry history rows keep the three fields", all(h.get("active_7d") == 600 and h.get("current_version_pct") == 71.5 and h.get("admin_changes_30d") == 9 for h in A["telemetry"]["history"]) and A["telemetry"]["history"], A["telemetry"]["history"][:1])
check("invoices are a list on the record, ids matched ignoring case, unmatched ones left out", [i["invoice_id"] for i in A["invoices"]] == ["INV-1", "INV-2"]
      and A["invoices"][0] == {"invoice_id": "INV-1", "due_date": "2026-09-01", "paid_date": None, "amount": 12000.0, "status": "Open"}, A.get("invoices"))
check("an account with no invoice rows has an empty list, not null", all(a["invoices"] == [] for k, a in accounts(repo).items() if k != AID))
cs = caps(repo)["Q-13"]
check("with every field the watch extras are active", cs["status"] == "active" and not cs["missing_optional"], cs)
check("the invoice source and the new columns are mapped (nothing left unmapped from them)", not any(h in sum(json.loads((repo / "state/capabilities.json").read_text(encoding="utf-8"))["unmapped_headers"].values(), [])
      for h in ("EmailBouncedDate", "checked_in_7d_seats", "pct_on_current_os", "admin_changes_30d", "Invoice ID", "Due Date", "Paid Date")))
check("HasOptedOutOfEmail stays an unmapped header", "HasOptedOutOfEmail" in sum(json.loads((repo / "state/capabilities.json").read_text(encoding="utf-8"))["unmapped_headers"].values(), []))
# a pct above 100 is stored as not available, like any other impossible value
edit_csv(inbox / "telemetry/seat_counts.csv", lambda rows, cols: ([{**r, "pct_on_current_os": "140"} for r in rows], cols))
run(repo, "scripts/ingest.py")
check("an impossible current_version_pct is stored as not available", all(h.get("current_version_pct") is None for h in accounts(repo)[AID]["telemetry"]["history"]))
edit_csv(inbox / "telemetry/seat_counts.csv", lambda rows, cols: ([{**r, "pct_on_current_os": "71.5"} for r in rows], cols))

# ---- the history store keeps the fields, and only when the export has them
store = TMP / "store"
env = {"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store)}
code, out = run(repo, "scripts/ingest.py", env=env)
check("ingest with the history store runs", code == 0, out[-400:])
pts = json.loads((store / "accounts" / f"{AID}.json").read_text(encoding="utf-8"))["series"]["telemetry"]
check("stored telemetry points keep active_7d, current_version_pct and admin_changes_30d", pts and all(p.get("active_7d") == 600 and p.get("current_version_pct") == 71.5 and p.get("admin_changes_30d") == 9 for p in pts), pts[:1])
check("the record built from the store keeps them too", all(h.get("admin_changes_30d") == 9 for h in accounts(repo)[AID]["telemetry"]["history"]))
store0 = TMP / "store0"
run(base, "scripts/ingest.py", env={"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store0)})
p0 = json.loads((store0 / "accounts" / f"{AID}.json").read_text(encoding="utf-8"))["series"]["telemetry"]
check("without the export's columns a stored point has no new key", p0 and all(not ({"active_7d", "current_version_pct", "admin_changes_30d"} & set(p)) for p in p0), p0[:1])

# ---- the other readers of the contract do not break
code, out = run(repo, "scripts/join_report.py", "data/inbox", "--stack", "salesforce-gainsight")
check("join_report runs with the invoice source", code == 0, out[-300:])
code, out = run(base, "scripts/join_report.py", "data/inbox", "--stack", "salesforce-gainsight")
check("join_report runs without it", code == 0, out[-300:])
code, out = run(repo, "scripts/setup_stack.py", "data/inbox", "--name", "extras_check")
check("setup_stack finds the invoice file", code == 0 and "invoice" in out.lower(), out[-400:])
code, out = run(repo, "scripts/compute_metrics.py")
check("compute_metrics runs on the extended records", code == 0, out[-300:])
code, out = run(repo, "scripts/quiet_risk.py")
s = json.loads((repo / "data/metrics/quiet" / f"{AID}.json").read_text(encoding="utf-8"))
check("quiet_risk reads the ingested fields: Q-16 and Q-14 assessed (or named), nothing counted from them", code == 0 and "Q-16" not in s["fired"] and "Q-13" not in s["fired"]
      and "invoice (finance/invoices.csv)" not in s["shadow_not_assessed"].values() and "contacts[].email_bounced" not in s["shadow_not_assessed"].values(), s["shadow_not_assessed"])

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall watch-extras checks passed")
sys.exit(1 if fails else 0)

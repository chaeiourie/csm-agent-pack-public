#!/usr/bin/env python3
"""The path from set-up to the first run on the CSM's OWN exports, and the self-check a CSM can run on their set-up.

In a throwaway copy set up for an invented company (Brindle, exports in data/inbox_brindle, recorded in config/adapters.json the way apply
records it):
  - a plain `ingest.py` and `profile_data.py` (no folder) read the recorded folder, not data/inbox;
  - `start.py` with no folder runs on it, and a stack the CSM confirmed that no longer fits is never replaced in silence: it stops and says why;
  - a usage file with no date column is one undated snapshot, not a blocker;
  - `selfcheck.py` reports config, files, dates, what runs and what to fix next, and changes no file at all;
  - a history-store stop in start.py names the history fix, not /connect.
Run: python3 tests/test_selfcheck.py   (the repository itself is never written)
"""
import hashlib, json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures/exports"
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:900]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp(prefix="selfcheck_t_"))
def sandbox(name):
    root = tmp / name
    for d in ("scripts", "config", "schemas", "playbooks"): shutil.copytree(ROOT / d, root / d, ignore=shutil.ignore_patterns("__pycache__"))
    for d in ("data", "signals", "state"): (root / d).mkdir(parents=True, exist_ok=True)
    shutil.copytree(FIX / "sheet_monthly_names", root / "data/inbox_brindle")
    c = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
    c.update(profile="own", today_override="2026-11-24", company="Brindle", core_product="Brindle Gateway",
             unit={"singular": "merchant", "plural": "merchants", "live_word": "live", "live_noun": "go-live"})
    c["products"] = {"core": "Brindle Gateway", "addons": [], "bundles": []}
    c["expansion"] = {k: v for k, v in c["expansion"].items() if not k.startswith("E-")}
    c["adoption"].update(expiring_dependencies=[], core_features=[], telemetry_cadence="monthly")
    c["usage"] = {"volume_unit": "transactions", "value_basis": "volume", "has_allowance": True}
    (root / "config/company.json").write_text(json.dumps(c, indent=1), encoding="utf-8")
    h = json.loads((root / "config/history.json").read_text(encoding="utf-8")); h["enabled"] = False; (root / "config/history.json").write_text(json.dumps(h), encoding="utf-8")
    return root

def run(root, *args):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=root, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "CSM_HISTORY": "0"})
    return r.returncode, r.stdout + r.stderr

def tree_hash(root, dirs):
    h = hashlib.sha1()
    for d in dirs:
        for p in sorted((root / d).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts: h.update(str(p.relative_to(root)).encode()); h.update(p.read_bytes())
    return h.hexdigest()

r = sandbox("recorded")
rc, o = run(r, "scripts/setup_stack.py", "data/inbox_brindle", "--name", "brindle")
check("stack worked out for a name-only customer list", rc == 0, o[-500:])
ad = json.loads((r / "config/adapters.json").read_text(encoding="utf-8")); ad.update(inbox="data/inbox_brindle", stack="brindle"); (r / "config/adapters.json").write_text(json.dumps(ad), encoding="utf-8")
rc, o = run(r, "scripts/ingest.py")
check("a plain ingest.py (no folder) reads the folder recorded at set-up", rc == 0 and "from data/inbox_brindle" in o and len(list((r / "data/accounts").glob("*.json"))) == 6, o[-600:])
rc, o = run(r, "scripts/profile_data.py")
check("a plain profile_data.py reads it too", rc == 0 and "data/inbox_brindle [brindle]" in o, o[-400:])

# selfcheck: reports, and changes nothing
before = tree_hash(r, ("data", "config", "state", "signals"))
rc, o = run(r, "scripts/selfcheck.py")
check("selfcheck runs and reports the recorded folder, the stack, each file's rows and dates, what runs, and what to fix next",
      rc == 0 and "data/inbox_brindle" in o and "config/stacks/brindle.json" in o and "usage.csv: 30 row(s), dates 2026-06-30 to 2026-10-31" in o
      and "What runs with this data" in o and "What to fix next" in o, o[-1500:])
check("selfcheck names the owner guess still waiting for the CSM", "\"Owner\" may be account.ae_owner" in o, o[-800:])
check("selfcheck changes no file (not even the derived files in the exports folder)", tree_hash(r, ("data", "config", "state", "signals")) == before)
shutil.rmtree(r / "data/inbox_brindle"); (r / "data/inbox_brindle").mkdir()
rc, o = run(r, "scripts/selfcheck.py")
check("selfcheck on an empty exports folder says what to fix, exit 1", rc == 1 and "missing or empty" in o, o[-400:])

# start.py: the recorded folder; a confirmed stack that no longer fits is never replaced
r2 = sandbox("start")
run(r2, "scripts/setup_stack.py", "data/inbox_brindle", "--name", "brindle")
ad = json.loads((r2 / "config/adapters.json").read_text(encoding="utf-8")); ad.update(inbox="data/inbox_brindle", stack="brindle"); (r2 / "config/adapters.json").write_text(json.dumps(ad), encoding="utf-8")
rc, o = run(r2, "scripts/start.py")
check("start.py with no folder runs on the recorded exports", "First day on the exports in data/inbox_brindle" in o and "[x] stack: brindle fits these files" in o and "[x] ingest: 6 accounts" in o, o[-1500:])
stf = r2 / "config/stacks/brindle.json"; st = json.loads(stf.read_text(encoding="utf-8"))
st["sources"]["account"]["file"] = "crm/customers_old_name.csv"; stf.write_text(json.dumps(st, indent=1), encoding="utf-8"); before = stf.read_text(encoding="utf-8")
rc, o = run(r2, "scripts/start.py")
check("a confirmed stack that does not fit: start.py stops, says why and replaces nothing", rc != 0 and "does not fit these files" in o and "nothing was replaced" in o
      and stf.read_text(encoding="utf-8") == before and (r2 / "data/inbox_brindle/_stack").read_text(encoding="utf-8").strip() == "brindle" and not (r2 / "config/stacks/inbox-brindle.json").exists(), o[-900:])

# a usage file with no date column: one undated snapshot, not a blocker
r3 = sandbox("undated")
u = r3 / "data/inbox_brindle/usage.csv"; rows = u.read_text(encoding="utf-8").splitlines()
u.write_text("\n".join(["Account name,Transactions"] + [",".join([l.split(",")[0], l.split(",")[2]]) for l in rows[1:] if ",2026-10," in l]) + "\n", encoding="utf-8")
rc, o = run(r3, "scripts/setup_stack.py", "data/inbox_brindle", "--name", "brindle")
rc2, o2 = run(r3, "scripts/ingest.py", "data/inbox_brindle")
caps = json.loads((r3 / "state/capabilities.json").read_text(encoding="utf-8")) if (r3 / "state/capabilities.json").is_file() else {}
check("a usage file with no date column is one undated snapshot (said), not a blocker", rc == 0 and rc2 == 0 and not caps.get("blockers")
      and "undated snapshot" in json.dumps(caps.get("derived")), (o[-300:], o2[-500:], caps.get("derived")))

# a history-store stop names the history fix
src = (ROOT / "scripts/start.py").read_text(encoding="utf-8")
check("start.py: a history-store stop names the history fix (choose folder --start-empty), not /connect", "the history folder is the problem" in src and "--start-empty" in src)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

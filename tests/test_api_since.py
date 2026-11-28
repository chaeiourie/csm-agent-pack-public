#!/usr/bin/env python3
"""Incremental API pulls: api_pull.py --since <date|last>, against a local stand-in server.
Run: python3 tests/test_api_since.py   (writes only to a temp folder; no real API is reachable from the build environment)
"""
import csv, json, os, shutil, subprocess, sys, tempfile, threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); import api_pull
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"       # the stand-in is local; never through the proxy

iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
OLD = "2026-01-05T00:00:00Z"
records = {f"C{n}": {"id": f"C{n}", "name": f"Company {n} (fictional)", "updated_at": OLD} for n in range(1, 6)}
seen, fail = [], {"on": False}
class Stand(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        q = dict(parse_qsl(urlsplit(self.path).query)); seen.append(q)
        if fail["on"]: self.send_response(500); self.end_headers(); return
        rows = sorted((r for r in records.values() if not q.get("updated_after") or r["updated_at"] > q["updated_after"]), key=lambda r: r["id"])
        page = int(q.get("page", 1)); body = json.dumps({"results": rows[(page - 1) * 2: page * 2]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)
srv = HTTPServer(("127.0.0.1", 0), Stand); threading.Thread(target=srv.serve_forever, daemon=True).start()

tmp = Path(tempfile.mkdtemp()); inbox, state = tmp / "inbox", tmp / "state/api_pulls.json"
cfg = {"name": "stand-in", "capability": "salesforce.read", "url": f"http://127.0.0.1:{srv.server_port}/v1/companies?limit=2", "allow_http_for_tests": True,
       "auth": "managed", "records_path": "results", "next": {"in": "page", "param": "page"}, "write_to": "crm/companies.csv",
       "since_param": "updated_after", "since_format": "%Y-%m-%dT%H:%M:%SZ", "id_column": "id"}
def fetch(**kw): return api_pull.fetch(cfg, inbox=inbox, state=state, **kw)
def file_rows():
    with (inbox / "crm/companies.csv").open(newline="", encoding="utf-8") as fh: return list(csv.DictReader(fh))

rows, msg = fetch(since="last")
check("a first pull with --since last and nothing on record gets everything", len(rows) == 5 and "everything was pulled" in msg and all("updated_after" not in q for q in seen), msg)
saved = json.loads(state.read_text(encoding="utf-8"))["stand-in"]["last_success"]
check("the start time of a successful pull is saved", saved and len(file_rows()) == 5)

later = iso(datetime.now(timezone.utc) + timedelta(minutes=5))
records["C2"].update(name="Company 2 renamed (fictional)", updated_at=later); records["C6"] = {"id": "C6", "name": "Company 6 (fictional)", "updated_at": later}
seen.clear(); rows, msg = fetch(since="last")
check("a second pull with --since last asks only for later rows", seen and all(q.get("updated_after") == saved for q in seen) and sorted(r["id"] for r in rows) == ["C2", "C6"], f"{seen} {msg}")
got = file_rows(); ids = [r["id"] for r in got]
check("the merged file has each id once", sorted(ids) == [f"C{n}" for n in range(1, 7)] and len(ids) == len(set(ids)), str(ids))
check("a changed record replaces its old row; unchanged rows stay", next(r for r in got if r["id"] == "C2")["name"] == "Company 2 renamed (fictional)" and next(r for r in got if r["id"] == "C1")["name"] == "Company 1 (fictional)")
saved2 = json.loads(state.read_text(encoding="utf-8"))["stand-in"]["last_success"]
for k in ("C2", "C6"): records[k]["updated_at"] = saved2          # changed before the second pull started, so not again

seen.clear(); rows, msg = fetch(since="last")
check("nothing changed since: no rows, the file is kept, the time still moves", rows == [] and len(file_rows()) == 6 and json.loads(state.read_text(encoding="utf-8"))["stand-in"]["last_success"] >= saved2, msg)
saved3 = json.loads(state.read_text(encoding="utf-8"))["stand-in"]["last_success"]

fail["on"] = True; before = (inbox / "crm/companies.csv").read_bytes()
try: fetch(since="last"); ok = False
except Exception: ok = True
fail["on"] = False
check("a failed pull raises, does not move the saved time and leaves the file alone",
      ok and json.loads(state.read_text(encoding="utf-8"))["stand-in"]["last_success"] == saved3 and (inbox / "crm/companies.csv").read_bytes() == before)

seen.clear(); fetch(since="2026-11-01")
check("a date is sent in the source's format", seen and seen[0].get("updated_after") == "2026-11-01T00:00:00Z", str(seen[:1]))
check("epoch formats", api_pull.since_value("2026-11-01", "epoch") + "000" == api_pull.since_value("2026-11-01", "epoch_ms") and api_pull.since_value("2026-11-01", "epoch").isdigit())
try: api_pull.fetch({k: v for k, v in cfg.items() if k != "id_column"}, since="2026-11-01", inbox=inbox, state=state); ok = False
except SystemExit as e: ok = "id_column" in str(e)
check("--since without an id column to merge on stops before any request", ok)
records["C7"] = {"id": "", "name": "No id (fictional)", "updated_at": iso(datetime.now(timezone.utc) + timedelta(minutes=10))}; before = (inbox / "crm/companies.csv").read_bytes()
try: fetch(since="last"); ok = False
except SystemExit as e: ok = "cannot be merged" in str(e)
check("a changed record with no id stops the merge and writes nothing", ok and (inbox / "crm/companies.csv").read_bytes() == before)
del records["C7"]

# the command line: GET only, --dry writes nothing
(tmp / "src.json").write_text(json.dumps(cfg), encoding="utf-8")
r = subprocess.run([sys.executable, "scripts/api_pull.py", str(tmp / "src.json"), "--dry", "--since", "2026-11-01"], cwd=ROOT, capture_output=True, text=True, env=os.environ)
check("--dry --since reports what would be written and writes nothing", r.returncode == 0 and "changed since 2026-11-01" in r.stdout and not (ROOT / "data/inbox/crm").exists(), r.stdout + r.stderr)
check("the example source names since_param, since_format and id_column", all(k in json.loads((ROOT / "config/api_sources/_example.json").read_text(encoding="utf-8")) for k in ("since_param", "since_format", "id_column")))
srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

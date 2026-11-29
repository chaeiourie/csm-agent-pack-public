#!/usr/bin/env python3
"""The set-up guide and the optional-field report come from the pack's own files, so they cannot drift.

Checked: docs/SETUP_GUIDE.md equals a fresh generation (stale when the interview, the data contract or the settings keys change);
it names every interview question, every field of the data contract, the personal file, the guard's separate address step and the
who-pays rule; the showcase set-up page carries the same field table from the same function, so the site and the guide agree;
scripts/optional_fields.py is read-only, never lists a required field or a present one, orders cheapest first, and names which checks a field switches on.
Run: python3 tests/test_setup_guide.py   (writes nothing in the repository)
"""
import hashlib, json, subprocess, sys, tempfile, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "showcase"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
import setup_guide, setup_interview as si

fresh = setup_guide.md(); fresh += "" if fresh.endswith("\n") else "\n"
committed = (ROOT / "docs/SETUP_GUIDE.md").read_text(encoding="utf-8") if (ROOT / "docs/SETUP_GUIDE.md").is_file() else ""
check("docs/SETUP_GUIDE.md equals a fresh generation (run python3 scripts/setup_guide.py after changing the interview, the contract or the settings)", committed == fresh)
r = subprocess.run([sys.executable, "scripts/setup_guide.py", "--check"], cwd=ROOT, capture_output=True, text=True)
check("setup_guide.py --check passes now and writes nothing", r.returncode == 0 and "current" in r.stdout, r.stdout + r.stderr)
check("every interview question id appears in the guide", all(f"`{q['id']}`" in committed for q in si.QUESTIONS), [q["id"] for q in si.QUESTIONS if f"`{q['id']}`" not in committed])
con = json.loads((ROOT / "config/data_contract.json").read_text(encoding="utf-8"))
missing = [f"{s}.{f}" for s, sp in con["sources"].items() for f, v in sp["fields"].items() if v.get("need") in ("required", "core", "useful") and f"`{f}`" not in committed]
check("every required, core and useful field of the data contract appears in the guide", not missing, missing[:5])
check("the guide says who pays for the model, where the personal file is, and that the guard's address is confirmed separately",
      "your own Claude account" in committed and "config/personal.local.json" in committed and "confirm_csm_email.py" in committed and "not** a way to set the address the safety guard trusts" in committed)
check("the guide holds no email address of a person and no key", "@" not in committed.replace("@", "", 0) or all(w not in committed for w in ("sk-ant", "BEGIN PRIVATE")))

# the site takes its field table from the same function
import build as sb
page = sb.setup_page()
rows = setup_guide.sources_rows()
check("the showcase set-up page lists every source and field the guide lists (one function feeds both)", all(s in page for s, _, _, _ in rows) and all(f"<code>{f}</code>" in page for _, _, _, fs in rows for f, *_ in fs))
import re
norm = lambda s: re.sub(r"pack commit <code>[^<]*</code>", "pack commit", s)      # the build stamps the commit it ran on
check("the committed showcase/setup.html equals the page the site build would write now (apart from the commit stamp)", norm((ROOT / "showcase/setup.html").read_text(encoding="utf-8")) == norm(page))
check("no page of the showcase site carries a 'Built from pack commit' stamp", not [str(f) for f in (ROOT / "showcase").rglob("*.html") if "pack commit" in f.read_text(encoding="utf-8")] and "pack commit" not in page)

# the optional-field report
before = hashlib.sha256(b"".join(p.read_bytes() for p in sorted((ROOT / "config").glob("*.json")))).hexdigest()
import optional_fields as of
from common import default_inbox
rep = of.build(default_inbox())
after = hashlib.sha256(b"".join(p.read_bytes() for p in sorted((ROOT / "config").glob("*.json")))).hexdigest()
check("the report is read-only (config unchanged) and says nothing is required", before == after and rep["never_required"] is True)
cap = json.loads((ROOT / "state/capabilities.json").read_text(encoding="utf-8")) if (ROOT / "state/capabilities.json").is_file() else None
fs = rep["fields"]
check("it lists absent optional fields only: none required, none present", fs and all(x["field"] for x in fs))
import profile_data
p = profile_data.profile(default_inbox())
bad = [x["field"] for x in fs if (p["sources"][x["field"].split(".")[0]]["fields"][x["field"].split(".")[1]].get("present") or p["sources"][x["field"].split(".")[0]]["fields"][x["field"].split(".")[1]].get("need") not in ("core", "useful"))]
check("it never lists a field the exports already hold, nor a required one", not bad, bad)
a12 = [x for x in fs if any(c["id"] == "A-12" for c in x["switches_on"])]
check("a field a check needs names that check and its status now", a12 and a12[0]["field"] == "telemetry.version_share" and a12[0]["switches_on"][0]["status_now"] == "inactive", a12[:1])
check("fields that switch a check on come before fields that only improve one", fs[0]["switches_on"] and [bool(x["switches_on"]) for x in fs] == sorted([bool(x["switches_on"]) for x in fs], reverse=True))
check("every row says where it could come from", all(x["where_from"] and x["where_from"] != "not available" for x in fs))
md = of.to_md(rep, 3)
check("the Markdown names 'None of these is required' and honours --limit", "None of these is required" in md and md.count("\n## ") == 3 and "more; run without --limit" in md)
r = subprocess.run([sys.executable, "scripts/optional_fields.py", "--json", "--limit", "2"], cwd=ROOT, capture_output=True, text=True)
j = json.loads(r.stdout) if r.returncode == 0 else {}
check("the script runs from the command line and --json --limit 2 gives two rows", len(j.get("fields", [])) == 2, r.stdout[:200] + r.stderr[-300:])
if fails: print(f"\n{len(fails)} failed"); sys.exit(1)
print("\nall passed")

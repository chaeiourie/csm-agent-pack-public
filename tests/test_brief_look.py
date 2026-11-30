#!/usr/bin/env python3
"""The weekly brief pages and the weekly page share the site's look: white base, dark blue, beige and turquoise accents, orange only for negative states.
The brief stylesheet lives in apps/sentinel/src/build_site.py and is mirrored byte for byte (site/brief, the site's sample), hash in MIRROR.json.
Run: python3 tests/test_brief_look.py
"""
import hashlib, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/sentinel/src")); sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))
import build_site, weekly_page
css = build_site.CSS
check("brief stylesheet carries the look block: navy band, rounded headings, turquoise markers", all(s in css for s in ("/*stuey-look*/", "#06acd3".replace("#06acd3", "--turq:#06acd3"), "--band:#1f2130", "ui-rounded")))
check("orange (#dc5318) appears only as the negative-state marker in the brief stylesheet", [m.start() for m in re.finditer("dc5318", css)] == [css.index("dc5318")] and "--neg:#dc5318" in css and "background:var(--neg)" in css)
check("brief stylesheet has a dark scheme with a dark blue base", "prefers-color-scheme: dark" in css and "--bg:#1f2130" in css)
mirrored = {p: (ROOT / p).read_text(encoding="utf-8") for p in ("site/brief/assets/site.css", "showcase/samples/brief/assets/site.css")}
check("site/brief and the site's brief sample hold exactly the engine's stylesheet", all(v == css for v in mirrored.values()))
m = json.loads((ROOT / "site/brief/MIRROR.json").read_text(encoding="utf-8"))
h = hashlib.sha256(css.encode()).hexdigest(); f = [x for x in m["files"] if x["path"] == "assets/site.css"][0]
check("MIRROR.json records that stylesheet's hash", f["mirrored_sha256"] == h and f["source_sha256"] == h)
check("no manager page was added to the brief mirror", not list((ROOT / "site/brief").rglob("*manager*")))
page = weekly_page.PAGE
check("weekly page: navy header panel, turquoise section markers, dark scheme for the header", all(s in page for s in ("header{background:#1f2130", "border-left:4px solid #06acd3", "header{background:#171925")))
check("weekly page: orange only marks the red badge", page.count("#dc5318") == 1 and ".badge.red::before" in page)
print("all passed" if not fails else f"{fails} failed"); sys.exit(1 if fails else 0)

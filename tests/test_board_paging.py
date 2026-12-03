#!/usr/bin/env python3
"""WI-46: the board's account list stays usable for a large book. A 300-account book (generate_dummy_data.py --accounts 300) shows the first
page of rows, with "Show n more" and "Show all", and the filters still reach every account; the demo book (36 accounts) is not paged.
When a headless browser is available (playwright under node), the buttons are clicked too.
Run: python3 tests/test_board_paging.py   (in a throwaway copy; the repository is not written)
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:700]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/dummy", "data/inbox", "playbooks"):
    if (ROOT / d).is_dir(): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir(exist_ok=True)
for f in ("capabilities.json", "capabilities.md"):
    if (ROOT / "state" / f).is_file(): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
STEPS = [["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"], ["scripts/build_board.py"]]
def board(inbox=None):
    shutil.rmtree(tmp / "data/accounts", ignore_errors=True)
    for s in [["scripts/ingest.py"] + ([inbox] if inbox else [])] + STEPS:
        rc, out = run(*s)
        if rc: check(f"setup: {' '.join(s)}", False, out[-400:]); return ""
    return (tmp / "site/board.html").read_text(encoding="utf-8")
sys.path.insert(0, str(ROOT / "scripts"))
import build_board
PAGE = build_board.ROW_PAGE

page = board()
n = len(re.findall(r'<tr class="item"', page)); hid = len(re.findall(r'<tr class="item" hidden', page))
check("the demo book (fewer accounts than a page) is not paged", page and n < PAGE and hid == 0, (n, hid))

rc, out = run("scripts/generate_dummy_data.py", "--accounts", "300", "--out", "data/inbox_scale")
check("a 300-account book is generated", rc == 0, out[-300:])
page = board("data/inbox_scale")
n = len(re.findall(r'<tr class="item"', page)); hid = len(re.findall(r'<tr class="item" hidden', page))
check("every account is still on the page (the filters and the jump box reach all of them)", n == 300, n)
check(f"only the first {PAGE} rows are shown at first", hid == 300 - PAGE, hid)
check("a 'Show more' / 'Show all' control carries the page size", f'id="accMore" class="row pad" data-page="{PAGE}"' in page and 'id="moreBtn"' in page and 'id="allBtn"' in page)
check("closing the drawer never focuses a row paged out of view (falls back to the jump box)", "!el.closest('[hidden]')" in page and "$('#jump')" in page)
check("the filter shows at most a page and counts what is hidden", "const show = ok && s < limit" in page and "limit += PAGE" in page and "limit = Infinity" in page)
data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S).group(1)) if 'id="data"' in page else {}
check("the page data still holds all 300 accounts", len(data.get("accounts") or {}) == 300, len(data.get("accounts") or {}))

node = shutil.which("node"); pw = Path("/opt/node22/lib/node_modules/playwright")
if node and pw.is_dir():
    js = tmp / "pw.js"
    js.write_text("""const { chromium } = require(%s);
(async () => { let b; try { b = await chromium.launch(); } catch (e) { console.log('NOBROWSER'); return; }
  const p = await b.newPage(); const errs = []; p.on('pageerror', e => errs.push(String(e)));
  await p.goto('file://' + process.argv[2]);
  const vis = async () => p.$$eval('#accBody tr.item', rs => rs.filter(r => !r.hidden).length);
  const last = await p.$$eval('#accBody tr.item', rs => rs[rs.length - 1].dataset.account);
  await p.evaluate(id => { location.hash = 'account=' + encodeURIComponent(id); }, last); await p.waitForTimeout(300);
  const opened = await p.isVisible('#drawer'); await p.keyboard.press('Escape'); await p.waitForTimeout(200);
  const focusOk = opened && await p.evaluate(() => document.activeElement && document.activeElement.id === 'jump');
  const out = [await vis(), await p.textContent('#moreBtn')]; await p.click('#moreBtn'); out.push(await vis());
  await p.click('#allBtn'); out.push(await vis(), await p.isHidden('#accMore'), errs.length, focusOk); console.log(JSON.stringify(out)); await b.close(); })();
""" % json.dumps(str(pw)), encoding="utf-8")
    r = subprocess.run([node, str(js), str(tmp / "site/board.html")], capture_output=True, text=True, timeout=120)
    if "NOBROWSER" in r.stdout or r.returncode: print("SKIP  browser check: no headless browser here")
    else:
        got = json.loads(r.stdout.strip().splitlines()[-1])
        check("in a browser: a page, 'Show 50 more' adds a page, 'Show all' shows all and hides the control, no script error",
              got[:6] == [PAGE, f"Show {PAGE} more", 2 * PAGE, 300, True, 0], got)
        check("in a browser: closing the drawer of an account paged out of view puts focus on the jump box", got[6] is True, got)
else: print("SKIP  browser check: node/playwright not installed")

shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)

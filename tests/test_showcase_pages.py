#!/usr/bin/env python3
"""WI-53: the brief and showcase pages are finished product pages.

Checks the committed pages: brief pages (product name, header, footer, a way back, no file paths or build jargon, no repeated
template paragraphs, a week label and a stale banner), the 404 page has "Get started", the first command sits above the video,
every scroll wrapper is reachable by keyboard, and the sample board has every section the current board has.
Run: python3 tests/test_showcase_pages.py
"""
import re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))
def text(html): return re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", html, flags=re.S))

PATHS = re.compile(r"(config/|apps/|scripts/|state/|\.json\b|\.py\b|\.md\b)")
JARGON = ("template text (no model wrote this line)", "Model step", "offline replay", "Pillar", "four tests", "feeds live")
for base in (ROOT / "site/brief", ROOT / "showcase/samples/brief"):
    pages = sorted(base.rglob("*.html")); tag = base.relative_to(ROOT).as_posix()
    check(f"{tag}: pages exist", len(pages) >= 4, str(len(pages)))
    bad_paths, bad_jargon, no_chrome, bad_title = [], [], [], []
    for f in pages:
        h = f.read_text(encoding="utf-8"); t = text(h)
        if PATHS.search(t): bad_paths.append(f.name + ":" + PATHS.search(t).group(0))
        if [j for j in JARGON if j in t]: bad_jargon.append(f.name)
        if not ("<footer" in h and "Back to the board" in h and 'class="brand"' in h and "Stuey" in h): no_chrome.append(f.name)
        m = re.search(r"<title>(.*?)</title>", h)
        if not (m and m[1].endswith("· Stuey")): bad_title.append(f.name)
    check(f"{tag}: no file paths or file names in the visible text", not bad_paths, str(bad_paths[:4]))
    check(f"{tag}: no build jargon (template markers, model step, pillar, feeds)", not bad_jargon, str(bad_jargon))
    check(f"{tag}: every page has the product name, a header, a footer and a way back", not no_chrome, str(no_chrome))
    check(f"{tag}: every title ends with '· Stuey'", not bad_title, str(bad_title))
    wk = next(f for f in pages if f.name == "week-of-16-november.html")
    h = wk.read_text(encoding="utf-8")
    check(f"{tag}: the week page carries its week label and a stale banner that shows only when old", 'id="stale"' in h and "data-week=" in h and "Out of date" in h and "<h1>Week of" in h)
    check(f"{tag}: the week page opens with a 'Top of the week' block", "Top of the week" in h)
    check(f"{tag}: provenance is stated once, not under every card", h.count("template text") == 0 and h.count("written by a model") + h.count("comes from templates") <= 2)
    paras = re.findall(r"<p>(.{60,}?)</p>", h)
    check(f"{tag}: no paragraph is repeated on the week page", len(paras) == len(set(paras)), str([p[:50] for p in paras if paras.count(p) > 1][:2]))

nf = (ROOT / "showcase/404.html").read_text(encoding="utf-8")
check("the 404 page has 'Get started' in its navigation and in the page", nf.count("Get started") >= 2 and 'href="/start.html"' in nf)
st = (ROOT / "showcase/start.html").read_text(encoding="utf-8")
check("start.html shows the first command above the video", "Your first command" in st and st.index("Your first command") < st.index("<video") and "scripts/doctor.py" in st[: st.index("<video")])

wraps = 0; unreachable = []
for f in sorted((ROOT / "showcase").rglob("*.html")):
    h = f.read_text(encoding="utf-8")
    for m in re.finditer(r'<div class="table-wrap"[^>]*>', h):
        wraps += 1
        if not ('tabindex="0"' in m[0] and 'role="region"' in m[0] and "aria-label=" in m[0]): unreachable.append(f.relative_to(ROOT).as_posix())
check("showcase has scroll wrappers", wraps > 5, str(wraps))
check("every showcase scroll wrapper has tabindex=0, role=region and an aria-label", not unreachable, str(sorted(set(unreachable))[:4]))
for f in sorted((ROOT / "site/brief").rglob("*.html")):
    h = f.read_text(encoding="utf-8")
    for m in re.finditer(r'<div class="scroll"[^>]*>', h):
        check(f"{f.name}: the brief's table wrapper is keyboard-scrollable", 'tabindex="0"' in m[0] and 'role="region"' in m[0] and "aria-label=" in m[0])

sys.path.insert(0, str(ROOT / "showcase")); import refresh_board_sample as rbs
check("the section check ignores a heading inside a script template", rbs.h2s('<h2>Real</h2><script>x = `<h2>${esc(a.name)}</h2>`</script>') == ["Real"])
check("the brief's stale check compares calendar dates in the viewer's time zone, not UTC midnight",
      "getFullYear(),t.getMonth(),t.getDate()" in (ROOT / "site/brief/2026/11/week-of-16-november.html").read_text(encoding="utf-8") and "T00:00:00Z" not in (ROOT / "site/brief/2026/11/week-of-16-november.html").read_text(encoding="utf-8"))
r = subprocess.run([sys.executable, str(ROOT / "showcase/refresh_board_sample.py"), "--check"], capture_output=True, text=True)
check("the sample 'board after a full run' has every section the current board has (refresh: python3 showcase/refresh_board_sample.py)", r.returncode == 0, (r.stdout + r.stderr)[-300:])
print(f"\n{'FAILED: ' + str(fails) if fails else 'ALL PASSED'}"); sys.exit(1 if fails else 0)

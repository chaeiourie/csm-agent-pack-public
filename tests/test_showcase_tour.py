#!/usr/bin/env python3
"""Site walkthrough and visuals: the clickable demo morning (tour.html), the how-it-works swimlane, the sample thumbnails
and the home-page walkthrough band.

Checks the committed pages: every quote in the walkthrough (marked data-src) is still on the sample page it names, the
status bar is the demo board's own counts, tour.html is what build.py makes from tour_body.tmpl, every page's main
navigation has the walkthrough, every sample card has a thumbnail that exists, the swimlane has a lane for every
daily-run step, the walkthrough never names the app in the customer email, and the source and refresh files are kept off
the public site.
Run: python3 tests/test_showcase_tour.py
"""
import html as H, importlib.util, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SC = ROOT / "showcase"
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))
def norm(s):
    s = H.unescape(re.sub(r"<script.*?</script>|<style.*?</style>", "", s, flags=re.S))
    s = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"([(])\s+", r"\1", re.sub(r"\s+([;,.:)])", r"\1", s)).strip()

tour = (SC / "tour.html").read_text(encoding="utf-8")
src = (SC / "tour_body.tmpl").read_text(encoding="utf-8")

# 1. quotes: each data-src element's text must still be on that sample page
quotes = [q for doc in (tour, src) for q in re.findall(r'<(span|h3|div)\b[^>]*\bdata-src="([^"]+)"[^>]*>(.*?)</\1>', doc, flags=re.S)]
check("the walkthrough marks its quotes (at least 25, in tour.html and tour_body.tmpl)", len(quotes) >= 50, str(len(quotes)))
pages, missing = {}, []
for _, rel, inner in quotes:
    f = SC / rel
    if rel not in pages: pages[rel] = norm(f.read_text(encoding="utf-8")) if f.is_file() else ""
    q = norm(inner)
    if not q or q not in pages[rel]: missing.append(f"{rel}: {q[:60]}")
check("every walkthrough quote is still on the sample page it names", not missing, "; ".join(missing[:3]))
check("the walkthrough quotes the digest, the board and the drafts", {"samples/digest.html", "samples/board-page.html", "samples/drafts.html"} <= set(pages))

# 2. status bar = the demo board's own counts
bt = norm((SC / "samples/board.html").read_text(encoding="utf-8"))
m = re.search(r"In this demo run: (\d+) red, (\d+) yellow, (\d+) green \+ expansion, (\d+) green \((\d+) on watch\)", bt)
check("the sample board states its counts", bool(m))
if m:
    red, yel, exp, grn, _ = map(int, m.groups()); total = red + yel + exp + grn
    lab = f"{total} accounts: {red} red, {yel} yellow, {exp} green plus expansion, {grn} green"
    check("the walkthrough's status bar is the board's counts", f'aria-label="{lab}"' in tour, lab)
    idx = (SC / "index.html").read_text(encoding="utf-8")
    check("the home page's status bar is the board's counts", f'aria-label="{lab}"' in idx, lab)
    check("the walkthrough's account total is the board's", f"Tallyroot, {total} accounts" in tour)

# 3. tour.html is what build.py makes from tour_body.tmpl
spec = importlib.util.spec_from_file_location("showcase_build", SC / "build.py"); b = importlib.util.module_from_spec(spec)
sys.argv = ["build.py"]; spec.loader.exec_module(b)
check("tour.html is up to date with tour_body.tmpl (run: python3 showcase/build.py --static-only)", b.tour_page() == tour)
check("no placeholder is left in tour.html", not re.search(r"\{(STATUSBAR|TOTAL)\}", tour))

# 4. navigation: the walkthrough is in the main navigation of every site page and sample page
nav_missing = []
for f in sorted(SC.rglob("*.html")):
    r = f.relative_to(SC).as_posix()
    if r.startswith("samples/brief/") or r.endswith("board-page.html") or "_files/" in r: continue   # the app's own pages, their own chrome
    h = f.read_text(encoding="utf-8")
    if 'aria-label="Main"' in h and ">Walkthrough</a>" not in h: nav_missing.append(r)
check("every page's main navigation links the walkthrough", not nav_missing, str(nav_missing[:4]))
check("the walkthrough page marks itself current in the navigation", 'href="tour.html" aria-current="page">Walkthrough' in tour)

# 5. interactivity is wired
check("tour.html loads its script and stylesheet", 'src="assets/tour.js"' in tour and 'href="assets/tour.css"' in tour and (SC / "assets/tour.js").is_file())
scenes = len(re.findall(r'<div class="scene\b', tour)); texts = len(re.findall(r'<div class="narr-txt\b', tour))
check("the walkthrough has seven scenes, each with its caption", scenes == texts == 7, f"{scenes} scenes, {texts} captions")
check("the hotspots the script needs are present", all(f'id="{i}"' in tour for i in ("pick2", "pickRow", "fact", "factWhy", "rail", "back", "next")))
check("the walkthrough works without JavaScript too (a noscript route to the sample pages)", "<noscript>" in tour)

# 6. never the app's name inside the customer email shown
mail = re.search(r'<div class="mail">(.*?)</div>\s*<div class="why"', tour, flags=re.S)
check("the customer email in the walkthrough does not name the app", bool(mail) and "Stuey" not in mail[1])

# 7. how-it-works swimlane
hw = (SC / "how-it-works.html").read_text(encoding="utf-8")
lanes = re.findall(r'<li data-lane="([a-z]+)">', hw)
check("every daily-run step has a lane (script, agent, check or you)", len(lanes) == 8 and set(lanes) <= {"script", "agent", "check", "you"}, str(lanes))
check("how-it-works loads the swimlane script and links the walkthrough", 'src="assets/lanes.js"' in hw and 'href="tour.html"' in hw and (SC / "assets/lanes.js").is_file())

# 8. sample thumbnails
si = (SC / "samples/index.html").read_text(encoding="utf-8")
thumbs = re.findall(r'<a class="card thumb" href="[^"]+"><img src="\.\./(assets/thumbs/[a-z-]+\.jpg)"', si)
check("every sample card has a thumbnail", len(thumbs) == 7 and 'class="card" href' not in si.split('class="grid g2"', 1)[-1], str(len(thumbs)))
check("every thumbnail file exists", all((SC / t).is_file() for t in thumbs) and (SC / "assets/thumbs/tour.jpg").is_file())

# 9. home page
idx = (SC / "index.html").read_text(encoding="utf-8")
check("the home page has the walkthrough band and a hero button to it", 'id="tour-teaser"' in idx and idx.count('href="tour.html"') >= 3)

# 10. source and refresh files are not published
ign = (SC / ".assetsignore").read_text(encoding="utf-8").split()
check("tour_body.tmpl and thumbs.mjs are kept off the public site", "tour_body.tmpl" in ign and "thumbs.mjs" in ign)

print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

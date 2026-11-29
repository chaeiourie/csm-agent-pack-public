#!/usr/bin/env python3
"""The showcase site: audience near the top of the home page, a company-type switcher on every sample page, example data that is
fictional and repeatable, honest labels on the two example companies, and no broken internal link.
Run: python3 tests/test_showcase.py   (reads showcase/; writes nothing in the repository)
"""
import csv, hashlib, re, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; SC = ROOT / "showcase"
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

home = (SC / "index.html").read_text(encoding="utf-8")
check("home page: who it is for appears in the hero, before the two-halves section", 0 < home.index("Who it is for, in beta") < home.index("The system in two halves"))
check("home page: the two-halves section sits near the top, right after the hero and before the calculator and the fit list", home.index("The system in two halves") < home.index('id="worth"') < home.index('id="fit"'))
check("home page: the hero names both halves (market and customers)", "watches the market each week" in home)
check("home page: the three company types link to their samples", all(x in home for x in ("samples/index.html", "samples/device/index.html", "samples/usage/index.html")))

# the Stuey look: navy hero band with a sample morning list, rounded type, white base kept for every other section
css = (SC / "assets" / "site.css").read_text(encoding="utf-8"); build_src = (SC / "build.py").read_text(encoding="utf-8")
check("look: the home hero carries the hero-band class and the sample morning list (hero stays switchable to white by removing the class)", 'class="hero hero-band"' in home and 'class="peek"' in home and "sample, invented data" in home)
check("look: the generator emits the same hero, so a rebuild keeps the look", 'class="hero hero-band"' in build_src and 'class="peek"' in build_src)
check("look: every page loads the rounded font and the sheet has the scoped Stuey block", all("family=Nunito" in p.read_text(encoding="utf-8") for p in SC.glob("*.html") if "fonts.googleapis.com" in p.read_text(encoding="utf-8")) and "Stuey look" in css and ".hero-band" in css)
check("look: the morning list card names no real person and no link out", "<a " not in home[home.index('class="peek"'):home.index("</aside>", home.index('class="peek"'))])
check("look: the demo video section is kept on the home page", 'id="demo"' in home and "stuey-onboarding.mp4" in home)

pages = ["index", "digest", "board", "drafts", "brief"]
sample_pages = [SC / "samples" / f"{p}.html" for p in pages] + [SC / "samples" / k / f"{p}.html" for k in ("device", "usage") for p in ("index", "digest", "board")]
check("every sample page exists", all(p.exists() for p in sample_pages), [str(p) for p in sample_pages if not p.exists()])
check("every sample page carries the company-type switcher with all three types", all(p.exists() and p.read_text(encoding="utf-8").count('class="ctype-t"') == 1 and all(w in p.read_text(encoding="utf-8") for w in ("Seat-priced", "Device-priced", "Usage-priced")) for p in sample_pages))
for k, co in (("device", "Marrowlake"), ("usage", "Streamwell")):
    t = (SC / "samples" / k / "index.html").read_text(encoding="utf-8")
    check(f"{k} example: says which agents were played, what was not run, and that nothing is hand-written", "What was and was not run" in t and "Then the model agents were played" in t and "Not run:" in t and "nothing is hand-written" in t)
    check(f"{k} example: shows an input sample, outputs and a still-rough section", "What this CSM" in t and "What the pack made of it" in t and "Still rough" in t)
    check(f"{k} example: drafts shown are the agents' own, with the verifier's verdict (and a fail where one happened)", "The drafts the engagement-drafter wrote" in t and "Verifier:" in t and ("First draft: verifier fail" in t or "kept no record of a draft failing its first check" in t))
    check(f"{k} example: an agents section shows the reviews and the briefing", "What the model agents added" in t and "whole-account review" in t and "briefing-writer" in t)
    check(f"{k} example pages name only {co} as the company, never another sample company", all(o not in re.sub(r'<nav class="ctype".*?</nav>', "", (SC / "samples" / k / "digest.html").read_text(encoding="utf-8"), flags=re.S) for o in ("Tallyroot", "Streamwell" if k == "device" else "Marrowlake")))

# every relative link in the built site resolves
bad = []
for f in SC.rglob("*.html"):
    for m in re.finditer(r'(?:href|src)="([^"#?]+)', f.read_text(encoding="utf-8")):
        u = m.group(1)
        if re.match(r"(https?:|mailto:|/|data:)", u) or "${" in u: continue      # the board page builds some links in script
        if not (f.parent / u).exists(): bad.append((str(f.relative_to(SC)), u))
check("every relative link and file in showcase/ exists", not bad, bad[:5])

# the example data: fictional, repeatable
DENY = ["SoftBank", "Telstra", "Samsung", "Sony", "Atlassian", "Fujitsu", "Salesforce Inc", "Acme Inc"]
for k in ("device", "usage"):
    outs = []
    for _ in range(2):
        d = Path(tempfile.mkdtemp()); r = subprocess.run([sys.executable, str(SC / "examples" / f"gen_{k}.py"), str(d)], capture_output=True, text=True)
        check(f"gen_{k}.py runs", r.returncode == 0, r.stderr[-300:])
        files = sorted(p for p in d.rglob("*") if p.is_file())
        outs.append({str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
        text = "".join(p.read_text(encoding="utf-8") for p in files)
        addrs = set(re.findall(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text))
        check(f"gen_{k}: every address is on a .example domain", all(a.endswith(".example") for a in addrs), sorted(addrs)[:3])
        check(f"gen_{k}: no real company on the deny list", not any(re.search(r"(?<![A-Za-z])" + re.escape(x) + r"(?![A-Za-z])", text) for x in DENY))
    check(f"gen_{k}: the same files every run", outs[0] == outs[1])
print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

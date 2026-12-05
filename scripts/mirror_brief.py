#!/usr/bin/env python3
"""Mirror the built, CSM-facing weekly brief into site/brief/, exactly as this repository's brief engine (apps/sentinel) built it.

  python3 scripts/mirror_brief.py [--from <sentinel output folder>] [--check]

The source (config/adapters.json brief_page.mirror_from; empty means this repository's own sentinel output,
apps/sentinel/state) holds a static site in dist/ and the week store. The CSM should see the same contents here. This script copies what is CSM-facing: the dashboard (index.html),
the months index (months.html), each month hub (YYYY/MM/index.html), each week brief page (YYYY/MM/week-of-*.html) and the
stylesheet (assets/site.css). It never copies anything for managers or for access control: any *-manager.html, meetings.html,
_worker.js, anything under store/manager/ (and nothing else that is not on the list above: 404.html, robots.txt).

Pages are copied byte for byte. Only if a page used a root-absolute link (href="/...", src="/...", url(/...)) would that
link prefix be rewritten so the page works from a sub-folder; every other byte stays, and the script then proves that the
page's visible text (tags stripped) is identical to its source, and refuses to write a page where it is not.
Today no mirrored page has such a link, so every file is copied unchanged.

The engine builds a manager page per week only when config/market.json brief.audience is csm_and_manager; those pages are never mirrored or linked here.
Pages may link to meetings.html and to the manager page of a week. Those pages are not mirrored (they are for managers), so
those links lead nowhere in the mirror. The visible text is still identical; MIRROR.json lists the left-out links.

Writes site/brief/MIRROR.json: the source folder, when mirrored, each file with the sha256 of its source and
whether it was copied unchanged or had links rewritten, the newest published week, and the newest week in the source's
state. --check writes nothing: it says whether the mirror is current and whether the newest week the source has computed
has been built into a page at all (the sentinel can save state for a week and build no page; its publish check can stop a build).

A site whose newest week was built for another company than config/company.json names, or failed its publish check
(store/week-of-<monday>.check.json, written by the engine's check), or a page of which carries a term on the owner's no-trace
list (scripts/no_trace.py), is refused: nothing is mirrored (exit 2).

Exit code: 0 mirrored / current (an unpublished newer week is a warning, printed plainly, not a failure), 1 the mirror is
stale, incomplete or altered (--check), 2 no usable source. This script uses no network and no model.
"""
import argparse, hashlib, html.parser, json, re, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

def count_noun(n, word):
    """'1 file', '2 files' (this script stands alone, so it does not import common.plural)."""
    return f"{n} {word}" + ("" if n == 1 else ("es" if word.endswith(("s", "x", "ch", "sh")) else "s"))

ROOT = Path(__file__).resolve().parents[1]
def _default_source():
    """config/adapters.json brief_page.mirror_from (relative to this repository), else this repository's own sentinel output."""
    try: rel = (json.loads((ROOT / "config/adapters.json").read_text(encoding="utf-8")).get("brief_page") or {}).get("mirror_from") or ""
    except (OSError, ValueError): rel = ""
    return (ROOT / rel) if rel else ROOT / "apps/sentinel/state"
DEFAULT_SOURCE = _default_source()
OUT = ROOT / "site/brief"
MANIFEST = "MIRROR.json"
def _csm_zone():
    """The CSM's time zone from config/company.json csm.timezone (UTC when unset)."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(((__import__("common").load_company_raw() or {}).get("csm") or {}).get("timezone") or "UTC")
    except Exception: return timezone.utc
SGT = _csm_zone()
MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}

ALWAYS = {"index.html", "months.html", "assets/site.css"}
HUB = re.compile(r"^\d{4}/\d{2}/index\.html$")
WEEK = re.compile(r"^(\d{4})/(\d{2})/week-of-(\d{2})-([a-z]+)\.html$")
BLOCKED = re.compile(r"(^|/)[^/]*-manager\.html$|(^|/)meetings\.html$|(^|/)_worker\.js$|(^|/)store/manager/")
ROOT_LINK = re.compile(r"""((?:href|src|action)\s*=\s*["'])/(?!/)""", re.I)
CSS_URL = re.compile(r"""(url\(\s*["']?)/(?!/)""", re.I)


def sha(b): return hashlib.sha256(b).hexdigest()


class _Text(html.parser.HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.out = []
    def handle_data(self, d): self.out.append(d)


def visible_text(page):
    """The page with its tags stripped (script and style bodies included, entities decoded), whitespace as written."""
    p = _Text(); p.feed(page if isinstance(page, str) else page.decode("utf-8")); p.close()
    return "".join(p.out)


def rewrite_links(rel, data):
    """Make root-absolute links work from a sub-folder: only the prefix of a link changes. Returns (bytes, changed)."""
    depth = rel.count("/")
    pre = "../" * depth if depth else "./"
    text = data.decode("utf-8")
    new = ROOT_LINK.sub(lambda m: m.group(1) + pre, text) if rel.endswith(".html") else CSS_URL.sub(lambda m: m.group(1) + pre, text)
    if rel.endswith(".html"): new = CSS_URL.sub(lambda m: m.group(1) + pre, new)
    return new.encode("utf-8"), new != text


def select(dist):
    """(mirrored relative paths, left-out relative paths) for a dist folder."""
    take, leave = [], []
    for p in sorted(x for x in dist.rglob("*") if x.is_file()):
        rel = p.relative_to(dist).as_posix()
        ok = (rel in ALWAYS or HUB.match(rel) or WEEK.match(rel)) and not BLOCKED.search(rel)
        (take if ok else leave).append(rel)
    return take, leave


def week_of(rel):
    m = WEEK.match(rel)
    if not m: return None
    y, _mo, d, name = m.groups()
    return date(int(y), MONTHS[name], int(d)).isoformat() if name in MONTHS else None


def source_info(src):
    """Where the pages came from: this repository's own brief engine output (a folder), never a URL, never a credential."""
    where = str(src.relative_to(ROOT) if src.is_relative_to(ROOT) else src.name)
    return {"repository": where, "built_by": "apps/sentinel (config/market.json)"}


def state_weeks(src):
    """{week: where it was found} for the weeks the source has computed or stored."""
    found = {}
    def add(w, where):
        if w and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(w)): found.setdefault(str(w), []).append(where)
    for sub in ("store", "pipeline/sentinel"):
        d = src / sub
        for f in sorted(d.glob("week-of-*.week.json")) if d.is_dir() else []:
            add(re.match(r"week-of-(\d{4}-\d{2}-\d{2})", f.name).group(1), f"{sub}/{f.name}")
    wj = src / "pipeline/sentinel/week.json"
    if wj.is_file():
        try: add(json.loads(wj.read_text(encoding="utf-8")).get("week"), "pipeline/sentinel/week.json")
        except ValueError: pass
    idx = src / "store/weeks.json"
    if idx.is_file():
        try:
            for w in json.loads(idx.read_text(encoding="utf-8")): add(w.get("week"), "store/weeks.json")
        except (ValueError, AttributeError): pass
    return found


def plan(src):
    """Everything the mirror would hold, computed from the source only."""
    dist = src / "dist"
    take, leave = select(dist)
    files = []
    for rel in take:
        data = (dist / rel).read_bytes()
        out, changed = rewrite_links(rel, data)
        if changed and rel.endswith(".html") and visible_text(out) != visible_text(data):
            raise SystemExit(f"refusing to mirror {rel}: rewriting its links would change its visible text")
        files.append({"path": rel, "source": f"dist/{rel}", "source_sha256": sha(data), "mirrored_sha256": sha(out),
                      "mode": "links_rewritten" if changed else "copied_unchanged", "_bytes": out})
    published = sorted(w for w in (week_of(r) for r in take) if w)
    in_state = state_weeks(src)
    newest_state = max(in_state) if in_state else None
    newest_pub = published[-1] if published else None
    missing = sorted(w for w in in_state if w not in published and (newest_pub is None or w > newest_pub))
    left_links = sorted({m for rel in take if rel.endswith(".html")
                         for m in re.findall(r'href="([^"#]*(?:meetings|-manager)\.html)"', (dist / rel).read_text(encoding="utf-8"))})
    return {"files": files, "left_out": leave, "published_weeks": published, "newest_published_week": newest_pub,
            "newest_week_in_state": newest_state, "state_weeks": {w: in_state[w] for w in sorted(in_state)},
            "unpublished_weeks": missing, "links_to_pages_not_mirrored": left_links}


def say_weeks(p):
    print(f"  newest published week: {p['newest_published_week'] or 'none'}; newest week in the source's state: {p['newest_week_in_state'] or 'none'}")
    if p["unpublished_weeks"]:
        w = p["unpublished_weeks"]
        print(f"  NOT PUBLISHED: the source's state holds week {', '.join(w)} ({'; '.join(p['state_weeks'][x][0] for x in w)}), "
              f"but its dist/ has no page for it; the newest published week is {p['newest_published_week']}. "
              f"The mirror can only show what was published, so the CSM sees week {p['newest_published_week']}. "
              f"This script cannot tell why no page was published.")
    elif p["newest_week_in_state"]:
        print("  the newest week in the source's state is published")


def current_report(p, manifest_path):
    """Compare the plan with what is on disk. Returns (problems, notes)."""
    probs = []
    if not manifest_path.is_file():
        return [f"no {MANIFEST} in {shown(OUT)}: nothing has been mirrored yet"], []
    try: old = json.loads(manifest_path.read_text(encoding="utf-8"))
    except ValueError: return [f"{MANIFEST} is not valid JSON"], []
    have = {f["path"]: f for f in old.get("files", [])}
    want = {f["path"]: f for f in p["files"]}
    for rel in sorted(want.keys() - have.keys()): probs.append(f"not mirrored yet: {rel}")
    for rel in sorted(have.keys() - want.keys()): probs.append(f"no longer published by the source: {rel}")
    for rel, f in sorted(want.items()):
        if rel not in have: continue
        if have[rel].get("source_sha256") != f["source_sha256"]: probs.append(f"the source changed it since the mirror: {rel}")
        local = OUT / rel
        if not local.is_file(): probs.append(f"missing from the mirror: {rel}")
        elif sha(local.read_bytes()) != f["mirrored_sha256"]: probs.append(f"the mirrored file differs from what the mirror would write: {rel}")
    for rel in have:
        if BLOCKED.search(rel): probs.append(f"a file that must never be mirrored is listed: {rel}")
    return probs, [old.get("mirrored_at")]


def write(p, info, src):
    old_manifest = None
    mp = OUT / MANIFEST
    if mp.is_file():
        try: old_manifest = json.loads(mp.read_text(encoding="utf-8"))
        except ValueError: pass
    keep = {f["path"] for f in p["files"]}
    for f in (old_manifest or {}).get("files", []):
        if f["path"] not in keep and (OUT / f["path"]).is_file(): (OUT / f["path"]).unlink()
    for f in p["files"]:
        t = OUT / f["path"]; t.parent.mkdir(parents=True, exist_ok=True)
        if not t.is_file() or sha(t.read_bytes()) != f["mirrored_sha256"]: t.write_bytes(f["_bytes"])
    doc = {"schema": "csm.brief_mirror/1", "source": info, "mirrored_at": datetime.now(SGT).isoformat(timespec="seconds"),
           "newest_published_week": p["newest_published_week"], "newest_week_in_state": p["newest_week_in_state"],
           "unpublished_weeks": p["unpublished_weeks"], "published_weeks": p["published_weeks"],
           "files": [{k: v for k, v in f.items() if k != "_bytes"} for f in p["files"]],
           "links_to_pages_not_mirrored": p["links_to_pages_not_mirrored"],
           "not_mirrored": p["left_out"],
           "rule": "CSM-facing pages only: no *-manager.html, meetings.html, _worker.js or store/manager/. Visible text equals the source."}
    if old_manifest:                           # re-running changes nothing unless a file or the source changed
        a = {k: v for k, v in old_manifest.items() if k != "mirrored_at"}; b = {k: v for k, v in doc.items() if k != "mirrored_at"}
        if a == b: return doc, False
    mp.parent.mkdir(parents=True, exist_ok=True)
    mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return doc, True


def shown(p):
    try: return str(p.relative_to(ROOT))
    except ValueError: return str(p)


def _norm(s): return " ".join(str(s or "").split()).casefold()


def refusal(src, week):
    """Why the built site must not be mirrored, or None: its newest week was built for another company than
    config/company.json names (the demo's, after set-up), or failed its publish check (store/week-of-<monday>.check.json)."""
    if not week: return None
    try: company = (__import__("common").load_company_raw() or {}).get("company")
    except (OSError, ValueError): company = None
    try: built_for = json.loads((src / "store" / f"week-of-{week}.week.json").read_text(encoding="utf-8")).get("company")
    except (OSError, ValueError): built_for = None
    if built_for and company and _norm(built_for) != _norm(company):
        return f"the newest built week ({week}) is a brief for {built_for}, but config/company.json is {company}."
    try: rec = json.loads((src / "store" / f"week-of-{week}.check.json").read_text(encoding="utf-8"))
    except OSError: rec = None
    except ValueError: rec = {"passed": False, "blocking": ["the check record is not valid JSON"]}
    if rec is not None and not rec.get("passed"):
        return f"the newest built week ({week}) failed its publish check (" + "; ".join(rec.get("blocking") or ["no detail"])[:300] + ")."
    return None


def main(argv=None):
    global OUT
    ap = argparse.ArgumentParser(description="Mirror the published CSM-facing brief into site/brief/.")
    ap.add_argument("--from", dest="src", help="the sentinel output folder holding dist/ (default: config/adapters.json brief_page.mirror_from, else apps/sentinel/state)")
    ap.add_argument("--check", action="store_true", help="write nothing; say whether the mirror is current")
    ap.add_argument("--to", help="the mirror folder (default: site/brief; the tests use a temporary one)")
    a = ap.parse_args(argv)
    if a.to: OUT = Path(a.to).resolve()
    src = Path(a.src).resolve() if a.src else DEFAULT_SOURCE.resolve()
    if not (src / "dist").is_dir():
        print(f"NO SOURCE: {src} has no dist/ folder (a built brief site). Nothing was read or written.")
        return 2
    info = source_info(src); p = plan(src)
    if not p["files"]:
        print(f"NO SOURCE: {src / 'dist'} holds no CSM-facing page."); return 2
    why = refusal(src, p["newest_published_week"])
    if not why:      # the owner's no-trace terms (scripts/no_trace.py) never reach site/brief: reported by place, never the term
        import no_trace
        nt = sorted({h for f in p["files"] for h in no_trace.hits(f["path"] + "\n" + f["_bytes"].decode("utf-8", "replace"))})
        if nt: why = f"a page of the built brief carries a term on the owner's no-trace list ({', '.join(nt)})."
    if why:
        print(f"REFUSED: {why} Nothing was read into or written to {shown(OUT)}/."); return 2
    print(f"source: {info['repository']} (built by {info['built_by']})")
    if a.check:
        probs, _ = current_report(p, OUT / MANIFEST)
        print(f"mirror: {count_noun(len(p['files']), 'CSM-facing file')} in the source's dist/; " + ("CURRENT" if not probs else f"NOT CURRENT ({count_noun(len(probs), 'difference')})"))
        for x in probs[:20]: print(f"  - {x}")
        say_weeks(p); print("  --check wrote nothing")
        return 1 if probs else 0
    doc, changed = write(p, info, src)
    n_rw = sum(1 for f in p["files"] if f["mode"] == "links_rewritten")
    print(f"mirrored {count_noun(len(p['files']), 'file')} into {shown(OUT)}/: {len(p['files']) - n_rw} copied unchanged, {n_rw} with links rewritten"
          + ("" if changed else " (nothing changed since the last mirror)"))
    if p["left_out"]: print(f"  not mirrored ({len(p['left_out'])}): {', '.join(p['left_out'])}")
    say_weeks(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())

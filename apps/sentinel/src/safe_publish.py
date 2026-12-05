#!/usr/bin/env python3
"""The publish check: proves a built week is safe to show before anything leaves this machine.

    python3 src/safe_publish.py --dry-run [--quiet] --week <monday>

Every lock belongs to a group. integrity, content, structure and target failures block publishing; a presentation
failure is a warning. Output: one line per lock ("  PASS [group] label" or "  FAIL [group] label: detail"), then a
summary. Exit 0 when nothing blocking failed, 1 otherwise. There is no deploy step in this engine: without --dry-run
the check writes <state>/publish_instruction.json saying what may be published where (brief.publish.target), and a
person or a workflow does the rest.

The locks:
  integrity   the sweep ran in the week being published; enough feeds answered; the sweep scanned items; week.json
              is for this week and was written after the sweep; the build came after week.json; no stage failed
              silently; no feed went empty since the last sweep; the week's findings are on the record
  content     no placeholder text; every card, risk and win has all four guidance fields and says where each came
              from; model lines cite this week's sources; no publication and no "Industry news" presented as a vendor;
              every card's vendor is configured in config/market.json; no term on the owner's no-trace list
              (CSM_NO_TRACE_TERMS; the pack's mirror also checks its local list) anywhere in the brief; battlecards cite only the configured
              positioning pages (no handwritten positioning), and with none configured there are none and the page says so
  structure   every page was produced and is well formed; the week is in the index, newest first; no store file, build
              log or raw state in the site; robots.txt keeps the pages out of search; a manager page exists only when the
              audience includes managers, and no CSM page links to one
  target      the week is a Monday; the publish target is one this engine knows
  presentation  unwatched pillars are labelled on the page; sections switched off are not rendered
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "engine"))
import faultlog
import findings_store as fs
import market as mk
from sentinel_paths import STATE, STORE, DIST

BLOCKING = {"integrity", "content", "structure", "target"}
PLACEHOLDER = re.compile(r"\{[a-z_]+\}|\bTODO\b|\bTBD\b|Lorem ipsum|\[insert|\bXXX\b|\bundefined\b|\bNone\b")
GUIDE = ("why_it_matters", "talk_track", "customer_question", "next_step")


class Locks:
    def __init__(self):
        self.rows = []

    def check(self, ok, group: str, label: str, detail: str = ""):
        self.rows.append((bool(ok), group, label, detail))

    def failed(self, blocking_only=True):
        return [r for r in self.rows if not r[0] and (r[1] in BLOCKING or not blocking_only)]


def slug(week: str) -> str:
    d = date.fromisoformat(week)
    return f"{d.year}/{d.month:02d}/week-of-{d.day:02d}-{d.strftime('%B').lower()}"


def _secs(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp).replace(microsecond=0)


def _no_trace_hits(text: str) -> list:
    """The owner's no-trace terms found in text, by place in the list, never the term. The terms come only from the
    environment variable CSM_NO_TRACE_TERMS (one per line or comma-separated; the weekly workflow fills it from the
    repository secret NO_TRACE_TERMS), so this engine opens nothing outside its folder. The same rule as the agent pack's
    scripts/no_trace.py, which also reads the owner's local list and refuses to mirror a page that carries one: any case,
    a whole word or a run of words joined by a space, hyphen, underscore or dot, also in a web address or a glued name."""
    import os
    import unicodedata
    raw = [re.sub(r"[ _\-]+", " ", unicodedata.normalize("NFKC", t.split("#", 1)[0]).casefold().strip())
           for t in re.split(r"[\n,]", os.environ.get("CSM_NO_TRACE_TERMS", ""))]
    terms = list(dict.fromkeys(t for t in raw if t))
    t = re.sub("[\u200b\u200c\u200d\u2060\ufeff\u00ad]", "", unicodedata.normalize("NFKC", text))
    out = []
    for i, term in enumerate(terms, 1):
        body = r"[ _.\-]+".join(re.escape(w) for w in term.split(" "))
        if re.search(r"(?<![A-Za-z0-9])(?i:" + body + r")(?![a-z0-9])", t):
            out.append(f"no-trace term {i}")
    return out


def run_locks(week: str) -> Locks:
    L = Locks()
    m = mk.load()
    try:
        ing = json.loads((STATE / "latest_ingest.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        ing = {}
    try:
        w = json.loads((STORE / f"week-of-{week}.week.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError) as e:
        w = {}
        L.check(False, "integrity", "week.json was written and stored for this week", str(e))
    # ---------------- integrity
    run_at = ing.get("run_at") or ""
    swept = run_at[:10]
    in_week = bool(swept) and 0 <= (date.fromisoformat(swept) - date.fromisoformat(week)).days <= 6
    L.check(in_week, "integrity", "the sweep was run in the week being published", f"sweep {swept or 'missing'}, week {week}")
    st = ing.get("stats") or {}
    polled, ok = st.get("feeds_polled") or 0, st.get("feeds_ok") or 0
    need = float(m["scoring"]["min_sources_answered"])
    L.check(polled and ok / polled >= need, "integrity", "enough feeds answered the sweep", f"{ok} of {polled} (need {need:.0%})")
    L.check((st.get("items_scanned") or 0) > 0, "integrity", "the sweep scanned items", str(st.get("items_scanned")))
    L.check(w.get("week") == week, "integrity", "week.json is for the week being published", str(w.get("week")))
    built = (w.get("built_at") or "")
    # whole seconds on both sides: built_at is written in whole seconds, and a build that finishes in the same second
    # as the sweep is after it (a sweep record with microseconds once refused about two in three fresh weeks)
    L.check(bool(built and run_at) and _secs(built) >= _secs(run_at), "integrity",
            "week.json was written after the sweep", f"sweep {run_at}, week.json {built}")
    faults = faultlog.read()
    L.check(not faults, "integrity", "no stage failed silently", "; ".join(f"{f['where']}: {f['error']}" for f in faults[:3]))
    gone = (w.get("feeds") or {}).get("went_empty") or []
    L.check(not gone, "integrity", "no feed went empty since the last sweep", ", ".join(gone))
    L.check(week in fs.load()["weeks"], "integrity", "the week's findings are on the record")
    # ---------------- content
    text = json.dumps({k: w.get(k) for k in ("headline", "summary", "decision", "cards", "risks", "wins", "battlecards")}, ensure_ascii=False)
    ph = PLACEHOLDER.findall(text)
    L.check(not ph, "content", "no placeholder text in the brief", ", ".join(sorted(set(ph))[:4]))
    rows = (w.get("cards") or []) + (w.get("risks") or []) + (w.get("wins") or [])
    missing = [r.get("vendor") for r in rows if not all(r.get(f) for f in GUIDE) or set((r.get("field_sources") or {}).values()) - {"model", "template"}
               or set(r.get("field_sources") or {}) != set(GUIDE)]
    L.check(not missing, "content", "every card, risk and win has the four guidance fields and says where each came from", ", ".join(map(str, missing[:4])))
    model_ran = str((w.get("model") or {}).get("status", "")) == "ok"
    mislabelled = [r.get("vendor") for r in rows if not model_ran and r.get("text_source") != "template"]
    L.check(not mislabelled, "content", "text is marked as model text only when the model step ran", ", ".join(map(str, mislabelled[:4])))
    uncited = []
    for r in rows:
        for f in GUIDE:
            if (r.get("field_sources") or {}).get(f) == "model" and not re.search(r"\[S\d+\]", r.get(f) or ""):
                uncited.append(f"{r.get('vendor')}.{f}")
    L.check(not uncited, "content", "every model-written line cites this week's sources", ", ".join(uncited[:4]))
    pubs = {mk.norm(p["name"]) for p in m["publications"]} | {mk.norm("Industry news")}
    as_vendor = [c["vendor"] for c in (w.get("cards") or []) + (w.get("risks") or []) + (w.get("wins") or []) if mk.norm(c["vendor"]) in pubs]
    L.check(not as_vendor, "content", "no publication is presented as a vendor", ", ".join(as_vendor))
    known = {mk.norm(v["name"]) for v in m["vendors"]} | {mk.norm(mk.company(m))}
    unknown = [c["vendor"] for c in rows if mk.norm(c["vendor"]) not in known]
    L.check(not unknown, "content", "every vendor in the brief is configured in config/market.json", ", ".join(unknown))
    allowed = {s["url"] for s in m["positioning_sources"]}
    bcs = w.get("battlecards") or []
    stray = [f"{b['vendor']}: {u}" for b in bcs for u in (b.get("sources") or {}).values() if u not in allowed]
    uncited_bc = [b["vendor"] for b in bcs if not b.get("sources") or any(not re.search(r"\[P\d+\]", l) for l in b.get("lines") or [])]
    L.check(not stray and not uncited_bc, "content", "battlecards cite only your configured positioning pages", "; ".join(stray[:2] + uncited_bc[:2]))
    if "battlecards" not in (w.get("sections_off") or []):
        L.check(bool(allowed) or (not bcs and "no positioning sources are configured" in (w.get("battlecards_note") or "")), "content",
                "with no positioning source there are no battlecards and the brief says so")
    nt = _no_trace_hits("\n".join([text] + [str(p.relative_to(DIST)) + "\n" + p.read_text(encoding="utf-8", errors="replace")
                                           for p in DIST.rglob("*") if p.is_file() and p.suffix in (".html", ".css", ".txt", ".xml", ".js")]))
    L.check(not nt, "content", "no term on the owner's no-trace list (CSM_NO_TRACE_TERMS) in the brief or its pages", ", ".join(nt))
    # ---------------- structure
    page = DIST / f"{slug(week)}.html"
    need_pages = ["index.html", "404.html", "robots.txt", "assets/site.css", f"{slug(week)}.html"]
    if "month_view" not in (w.get("sections_off") or []):
        need_pages += ["months.html", f"{slug(week).rsplit('/', 1)[0]}/index.html"]
    absent = [p for p in need_pages if not (DIST / p).is_file()]
    L.check(not absent, "structure", "the build produced every required page", ", ".join(absent))
    bad = []
    for p in DIST.rglob("*.html"):
        h = p.read_text(encoding="utf-8")
        if not h.lstrip().lower().startswith("<!doctype html>") or "<title>" not in h or re.search(r"(^|\s)(\*\*|##\s)", re.sub(r"<[^>]+>", " ", h)):
            bad.append(str(p.relative_to(DIST)))
    L.check(not bad, "structure", "every page is well formed (doctype, title, no unrendered Markdown)", ", ".join(bad[:4]))
    try:
        idx = json.loads((STORE / "weeks.json").read_text(encoding="utf-8"))
        weeks = [i["week"] for i in idx]
        L.check(week in weeks and weeks == sorted(weeks, reverse=True), "structure", "the week is in the index, newest first", ", ".join(weeks[:4]))
    except (FileNotFoundError, ValueError) as e:
        L.check(False, "structure", "the week is in the index, newest first", str(e))
    private = [str(p.relative_to(DIST)) for p in DIST.rglob("*") if p.is_file() and (p.suffix in (".json", ".md", ".jsonl", ".log", ".out"))]
    L.check(not private, "structure", "no store file, build log or raw state in the site", ", ".join(private[:4]))
    robots = (DIST / "robots.txt").read_text(encoding="utf-8") if (DIST / "robots.txt").is_file() else ""
    L.check("Disallow: /" in robots, "structure", "robots.txt keeps the pages out of search engines")
    mgr = list(DIST.rglob("*-manager.html"))
    linked = [str(p.relative_to(DIST)) for p in DIST.rglob("*.html") if not p.name.endswith("-manager.html") and "-manager.html" in p.read_text(encoding="utf-8")]
    if m["brief"]["audience"] == "csm_and_manager":
        L.check(bool(mgr), "structure", "the manager page exists (audience csm_and_manager)")
    else:
        L.check(not mgr, "structure", "no manager page is built when the audience is CSMs only", ", ".join(str(p.relative_to(DIST)) for p in mgr[:2]))
    L.check(not linked, "structure", "no CSM page links to a manager page", ", ".join(linked[:3]))
    # ---------------- target
    L.check(date.fromisoformat(week).weekday() == 0, "target", "the week being published is a Monday", week)
    target = (m["brief"].get("publish") or {}).get("target", "none")
    L.check(target in mk.TARGETS, "target", "the publish target is one this engine knows", target)
    # ---------------- presentation
    html_ = page.read_text(encoding="utf-8") if page.is_file() else ""
    unwatched = [p["name"] for p in ((w.get("feeds") or {}).get("pillars") or {}).values() if p.get("status") == "not watched"]
    if "feed_health" not in (w.get("sections_off") or []):
        L.check(all(n in html_ for n in unwatched) and (not unwatched or "not watched" in html_), "presentation", "unwatched pillars are labelled on the page", ", ".join(unwatched))
    waiting = list((w.get("feeds") or {}).get("not_watched_yet") or [])
    if waiting and "feed_health" not in (w.get("sections_off") or []):
        L.check(all(n in html_ for n in waiting) and "Not watched yet" in html_, "presentation", "vendors with no confirmed feed are named as not watched yet", ", ".join(waiting))
    off = set(w.get("sections_off") or [])
    shown = [s for s, marker in (("risks", 'id="risks"'), ("wins", 'id="wins"'), ("vendor_cards", 'id="cards"'), ("battlecards", 'id="battlecards"')) if s in off and marker in html_]
    L.check(not shown, "presentation", "sections switched off are not rendered", ", ".join(shown))
    return L


def write_check_record(week: str, L: Locks) -> None:
    """<store>/week-of-<monday>.check.json: whether this week passed its publish check, and for which company. The agent
    pack's readers (scripts/fetch_brief.py, scripts/mirror_brief.py) refuse a week whose check failed or that was built
    for another company than config/company.json names."""
    blocking = L.failed()
    try:
        company = mk.company(mk.load())
    except Exception:
        company = None
    STORE.mkdir(parents=True, exist_ok=True)
    (STORE / f"week-of-{week}.check.json").write_text(json.dumps({
        "schema": "sentinel.check/1", "week": week, "company": company, "passed": not blocking,
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "blocking": [f"[{g}] {label}" + (f": {d}" if d else "") for _, g, label, d in blocking]}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--week", required=True)
    a = ap.parse_args(argv)
    L = run_locks(a.week)
    for ok, group, label, detail in L.rows:
        if ok and a.quiet:
            continue
        print(f"  {'PASS' if ok else 'FAIL'} [{group}] {label}" + (f": {detail}" if detail and not ok else ""))
    blocking, warn = L.failed(), [r for r in L.failed(False) if r[1] not in BLOCKING]
    print(f"publish check: {sum(1 for r in L.rows if r[0])} of {len(L.rows)} locks passed; {len(blocking)} blocking failure(s), {len(warn)} warning(s)")
    write_check_record(a.week, L)
    if not a.dry_run and not blocking:
        target = (mk.load()["brief"].get("publish") or {}).get("target", "none")
        (STATE / "publish_instruction.json").write_text(json.dumps({"week": a.week, "site": str(DIST), "target": target,
                                                                    "what": "nothing to publish (target none)" if target == "none" else f"publish {DIST} to {target}"}, indent=1), encoding="utf-8")
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())

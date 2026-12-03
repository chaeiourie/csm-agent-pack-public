"""Battlecards, written only from your own company's public pages (config/market.json "positioning_sources").

No positioning is written by hand and none ships with the engine. Each battlecard answers one competitor card of
the week with short quotes from those pages, each quote cited (P1, P2, ...) to the page it came from. A quote is
chosen first because it names the competitor, then because it shares words with the products the competitor's move
touches; a paragraph that reads like an instruction to an assistant is never quoted; when no page says anything about
them, that vendor gets no battlecard and the brief says so. With no positioning source configured the brief has no
battlecards at all and says so plainly.

The pages are read on a live run and kept in <state>/positioning_cache.json; an offline replay reads the cache.
The model step (llm.py) may rewrite the quotes as answer lines, citing the same P numbers; its lines are checked
the same way as every other model line, and fall back to the quotes.

    python3 positioning.py --refresh     read the configured pages now (needs the network)
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import faultlog
import feeds
import injection
import market as mk
from sentinel_paths import STATE

CACHE = STATE / "positioning_cache.json"
MAX_WORDS = 40
NONE_CONFIGURED = ("No battlecards this week: no positioning sources are configured (config/market.json, positioning_sources). "
                   "Battlecards are written only from your own company's public pages, with citations, never by hand.")


def paragraphs(raw_html: str) -> tuple[str, list[str]]:
    title = feeds.clean((re.search(r"<title>([\s\S]*?)</title>", raw_html, re.I) or [None, ""])[1])
    out = []
    for _, body in re.findall(r"<(p|li|h2|h3)\b[^>]*>([\s\S]*?)</\1>", raw_html, flags=re.I):
        t = feeds.clean(body)
        if len(t) >= 40 and t not in out:
            out.append(t)
    return title, out


def refresh(m) -> dict:
    """Read every configured positioning page; keep the last good copy of a page that fails this time."""
    cache = load_cache()
    pages = cache.get("pages") or {}
    for src in m["positioning_sources"]:
        try:
            raw, status = feeds.fetch(src["url"])
            title, paras = paragraphs(raw)
            pages[src["url"]] = {"title": src.get("title") or title, "paragraphs": paras, "status": status,
                                 "read_at": datetime.now(timezone.utc).isoformat()}
        except Exception as e:
            old = pages.get(src["url"]) or {}
            pages[src["url"]] = {**old, "status": f"error: {e}", "title": src.get("title") or old.get("title", "")}
    cache = {"schema": "sentinel.positioning/1", "pages": pages}
    CACHE.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
    return cache


def load_cache() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {"pages": {}}


def _words(s: str) -> set[str]:
    return {w for w in mk.norm(s).split() if len(w) > 3}


def quote(text: str) -> str:
    words = text.split()
    return text if len(words) <= MAX_WORDS else " ".join(words[:MAX_WORDS]).rstrip(",;:") + " ..."


def build(cards: list[dict], m, cache: dict | None = None) -> dict:
    """{"status", "note", "battlecards": [...], "no_cited_positioning": [vendor, ...]}"""
    if not m["positioning_sources"]:
        return {"status": "none_configured", "note": NONE_CONFIGURED, "battlecards": [], "no_cited_positioning": []}
    cache = cache if cache is not None else load_cache()
    allowed = {s["url"]: s.get("title") or "" for s in m["positioning_sources"]}
    pages = {u: p for u, p in (cache.get("pages") or {}).items() if u in allowed and p.get("paragraphs")}
    if not pages:
        return {"status": "unreadable", "battlecards": [], "no_cited_positioning": [],
                "note": "No battlecards this week: none of the configured positioning pages could be read yet (run a live sweep, "
                        "or check the addresses with python3 apps/sentinel/run.py --validate --online)."}
    out, missing = [], []
    for c in cards:
        if c.get("role") != "competitor" or not c.get("products"):
            continue
        want = set()
        for pname in c["products"]:
            p = mk.product_by_name(m, pname)
            want |= _words(pname) | {w for k in (p or {}).get("keywords", []) for w in _words(k)} | {k.lower() for k in (p or {}).get("keywords", []) if len(k) <= 4}
        want -= _words(mk.company(m))   # every page names the company: that is not a match
        scored = []
        for url, page in pages.items():
            for para in page["paragraphs"]:
                if injection.flags(para):       # a page's text is data: a line that reads like an instruction is never quoted
                    continue
                ws = _words(para) | {w.lower() for w in re.findall(r"[A-Za-z]+", para) if len(w) <= 4}
                hit = len(want & ws)
                # a paragraph that names this competitor answers it directly: it ranks above one that only shares product words
                names = 1 if any(v["name"] == c["vendor"] for v in mk.vendors_named(m, para)) else 0
                if hit or names:
                    scored.append((names, hit, -len(para), url, para))
        if not scored:
            missing.append(c["vendor"]); continue
        scored.sort(reverse=True)
        points, sources, seen = [], {}, set()
        for names, hit, _, url, para in scored:
            if para in seen or (points and hit < 2 and not names):   # a second quote must share more than one word, or name the competitor
                continue
            seen.add(para)
            key = next((k for k, u in sources.items() if u == url), None) or f"P{len(sources) + 1}"
            sources[key] = url
            points.append({"text": quote(para), "source": key})
            if len(points) >= 2:
                break
        out.append({"vendor": c["vendor"], "products": c["products"], "answers": c["title"], "points": points, "sources": sources,
                    "source_titles": {k: allowed.get(u) or pages[u].get("title", "") for k, u in sources.items()}, "text_source": "template"})
    note = "" if out else "No battlecards this week: your positioning pages say nothing about the products this week's moves touch."
    if missing and out:
        note = "No cited positioning for: " + ", ".join(missing) + " (your pages say nothing about the products their moves touch)."
    return {"status": "ok" if out else "no_match", "note": note, "battlecards": out, "no_cited_positioning": missing}


if __name__ == "__main__":
    mkt = mk.load()
    if "--refresh" in sys.argv:
        if os.environ.get("SENTINEL_OFFLINE") == "1":
            print("  positioning: skipped (offline replay: the cached pages are used)"); sys.exit(0)
        if not mkt["positioning_sources"]:
            print("  positioning: no positioning sources configured (no battlecards)"); sys.exit(0)
        try:
            c = refresh(mkt)
            ok = sum(1 for p in c["pages"].values() if str(p.get("status", "")).startswith("ok"))
            print(f"  positioning: {ok}/{len(mkt['positioning_sources'])} page(s) read")
        except Exception as e:
            faultlog.note("positioning", e); print(f"  ! positioning refresh failed: {e}")

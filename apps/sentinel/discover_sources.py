#!/usr/bin/env python3
"""Find a vendor's feeds from its website, for a person to confirm. It writes nothing unless --add is given.

    python3 apps/sentinel/discover_sources.py --vendor "<name>" --site <url> [--json]
    python3 apps/sentinel/discover_sources.py --vendor "<name>" --site <url> --add <url> [--add <url> ...]
                                             [--pillar <id>] [--tier primary|secondary|watch] [--competes-with "<product>" ...]

What it tries, in order: the feeds the home page announces (<link rel="alternate">), then the usual places
(/feed, /rss, /rss.xml, /atom.xml, /feed.xml, /blog/feed, /blog/rss.xml, /blog/atom.xml, /news/rss, /news/feed,
/press/rss), then release-note and changelog pages read as html_index (/changelog, /release-notes, /releases,
/whats-new, /news, /blog). A candidate is shown only when it parses and has dated items; each line says how many
items and the newest date, so a person can judge whether it is alive.

--add <url>: after you have looked at the candidates, add the ones you confirm to config/market.json (the vendor is
created when it is new; --pillar is then required). Only addresses that were found and validated in this same run
can be added. Nothing else in the file is changed.

Offline, or when the site cannot be reached, it says so ("could not reach ...; not added") and exits 1. It never
guesses a feed it could not read.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "engine"))
import feeds
import market as mk

FEED_PATHS = ["/feed", "/rss", "/rss.xml", "/atom.xml", "/feed.xml", "/index.xml", "/blog/feed", "/blog/rss.xml", "/blog/atom.xml",
              "/blog/feed.xml", "/news/rss", "/news/feed", "/press/rss"]
INDEX_PATHS = ["/changelog", "/release-notes", "/releases", "/whats-new", "/news", "/blog"]


def candidates(site: str) -> tuple[list[dict], list[str]]:
    """(valid candidates, notes)."""
    if not urlparse(site).scheme:
        site = "https://" + site
    base = site.rstrip("/") + "/"
    notes, found, tried = [], [], set()
    try:
        home, _ = feeds.fetch(base, tries=1, timeout=15)
    except feeds.FetchError as e:
        return [], [f"could not reach {base} ({e}); not added"]
    announced = feeds.alternate_links(home, base)
    order = [(u, "rss") for u in announced] + [(urljoin(base, p.lstrip("/")), "rss") for p in FEED_PATHS] + \
            [(urljoin(base, p.lstrip("/")), "html_index") for p in INDEX_PATHS]
    for url, kind in order:
        if url in tried:
            continue
        tried.add(url)
        try:
            raw, _ = feeds.fetch(url, tries=1, timeout=15)
        except feeds.FetchError:
            continue
        try:
            items = feeds.parse("html_index" if kind == "html_index" else "rss", raw, url)
            if kind != "html_index":
                kind = "atom" if raw.lstrip()[:400].find("<feed") >= 0 else "rss"
        except ValueError:
            continue
        dated = [i for i in items if i.get("published")]
        if not dated:
            notes.append(f"{url}: read, but no dated items (not usable)")
            continue
        found.append({"kind": kind, "url": url, "items": len(items), "dated": len(dated), "newest": max(i["published"] for i in dated)[:10],
                      "announced": url in announced, "sample": dated[0]["title"][:90]})
    return found, notes


def add(vendor: str, confirmed: list[dict], a, market_path: Path) -> list[str]:
    raw = json.loads(market_path.read_text(encoding="utf-8"))
    v = next((x for x in raw.get("vendors", []) if mk.norm(x.get("name")) == mk.norm(vendor)), None)
    out = []
    if v is None:
        if not a.pillar:
            return ["not added: a new vendor needs --pillar <id>"]
        v = {"name": vendor, "aliases": [vendor], "pillar": a.pillar, "tier": a.tier or "watch", "competes_with": a.competes_with or [], "sources": []}
        raw.setdefault("vendors", []).append(v)
        out.append(f"new vendor {vendor} (pillar {a.pillar}, tier {v['tier']})")
    have = {s["url"] for s in v.get("sources", [])}
    for c in confirmed:
        if c["url"] in have:
            out.append(f"already there: {c['url']}"); continue
        v.setdefault("sources", []).append({"kind": c["kind"], "url": c["url"]})
        out.append(f"added {c['kind']} {c['url']}")
    probs = mk.problems(raw)
    if probs:
        return [f"not added: the result would have problems: {'; '.join(probs[:3])}"]
    market_path.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Find a vendor's feeds for a person to confirm.")
    ap.add_argument("--vendor", required=True)
    ap.add_argument("--site", required=True)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--add", action="append", default=[], help="a candidate URL you confirm (repeatable)")
    ap.add_argument("--pillar")
    ap.add_argument("--tier", choices=mk.TIERS)
    ap.add_argument("--competes-with", action="append", default=[])
    ap.add_argument("--market", help="market file (default: config/market.json)")
    a = ap.parse_args(argv)
    found, notes = candidates(a.site)
    if a.json:
        print(json.dumps({"vendor": a.vendor, "site": a.site, "candidates": found, "notes": notes}, indent=1))
    else:
        print(f"{a.vendor}: {len(found)} usable feed(s) found at {a.site}")
        for c in found:
            print(f"  {c['kind']:<10} {c['url']}  ({c['dated']} dated items, newest {c['newest']}{'; announced by the site' if c['announced'] else ''})  e.g. \"{c['sample']}\"")
        for n in notes:
            print(f"  {n}")
        if found and not a.add:
            print("Nothing was written. To add the ones you confirm: --add <url> (repeat), plus --pillar <id> for a new vendor.")
    if not a.add:
        return 0 if found else 1
    valid = {c["url"]: c for c in found}
    unknown = [u for u in a.add if u not in valid]
    if unknown:
        print(f"not added: {', '.join(unknown)} {'was' if len(unknown) == 1 else 'were'} not found and validated in this run")
        return 1
    import sentinel_paths as sp
    path = Path(a.market).resolve() if a.market else sp.MARKET
    for line in add(a.vendor, [valid[u] for u in a.add], a, path):
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

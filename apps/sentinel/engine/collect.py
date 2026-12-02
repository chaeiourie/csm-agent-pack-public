"""Stage 1: the sweep. Polls every feed in config/market.json and writes latest_ingest.json.

For each source (vendor feeds, publications, the company's own feeds) it fetches and parses the feed, keeps the
items inside the sweep window (scoring.sweep_window_days), drops items dated in the future, and keeps an item when
it names something the market cares about: a pillar keyword, a product keyword or a tracked vendor.

Attribution: a publication is a source, never a vendor. An article from a publication that names a tracked vendor
is filed under that vendor (reported_by keeps the publication); one that names none is filed under "Industry news".
Exact-case aliases (a vendor whose name is also an ordinary word) are matched with their capitals only.

Corroboration: items in different feeds whose titles share a story are grouped under one story_id, and each item
carries the number of independent sources that reported the story.

The sweep fails (exit 1) when no feed could be read at all: the brief is never built on a previous week's sweep.

    python3 collect.py           write <state>/latest_ingest.json
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import faultlog
import feeds
import injection
import market as mk
from sentinel_paths import STATE

INDUSTRY = "Industry news"


def _keywords(m) -> dict[str, list[str]]:
    """keyword -> what it points at ("pillar:<id>" or "product:<name>")."""
    out = defaultdict(list)
    for p in m["pillars"]:
        for k in p.get("keywords") or []:
            out[k.lower()].append(f"pillar:{p['id']}")
    for p in m["products"]:
        for k in p.get("keywords") or []:
            out[k.lower()].append(f"product:{p['name']}")
    return out


def matched_keywords(text: str, kw: dict) -> list[str]:
    t = " " + (text or "").lower() + " "
    return sorted(k for k in kw if re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", t))


def attribute(item: dict, m) -> dict:
    """File a publication's article under the vendor it names, or under Industry news; leave anything else alone."""
    if item.get("role") != "publication":
        return item
    named = mk.vendors_named(m, f"{item.get('title', '')} {item.get('summary', '')}")
    out = {**item, "reported_by": item["vendor"]}
    if named:
        v = named[0]
        out.update(vendor=v["name"], role=v["role"], pillar=v.get("pillar"), tier=v["tier"], attributed=True)
    else:
        out.update(vendor=INDUSTRY, role="news", pillar=None, attributed=False)
    return out


def story_key(title: str) -> str:
    words = [w for w in mk.norm(title).split() if len(w) > 3][:8]
    return hashlib.sha1(" ".join(sorted(words)).encode()).hexdigest()[:12]


def sweep(m, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.replace(microsecond=0)      # week.json's built_at is in whole seconds: a build in the same second must not look earlier
    window = timedelta(days=int(m["scoring"]["sweep_window_days"]))
    kw = _keywords(m)
    feed_rows, hits, scanned, undated, future = [], [], 0, 0, 0
    flagged = []
    for src in mk.all_sources(m):
        sid = mk.source_id(src)
        row = {"name": sid, "vendor": src["vendor"], "role": src["role"], "pillar": src.get("pillar"),
               "tier": src["tier"], "kind": src["kind"], "url": src["url"], "items": 0, "in_window": 0, "status": ""}
        try:
            raw, status = feeds.fetch(src["url"])
            items = feeds.parse(src["kind"], raw, src["url"])
            row.update(status=status, items=len(items))
            dated = [d for d in (feeds.parse_date(i.get("published")) for i in items) if d is not None]
            row["newest"] = max(dated).isoformat() if dated else None
        except feeds.FetchError as e:
            row["status"] = f"error: {e}"; feed_rows.append(row); continue
        except ValueError as e:
            row["status"] = f"unreadable: {e}"; feed_rows.append(row); continue
        except Exception as e:   # one broken feed never stops the sweep
            faultlog.note("collect", e); row["status"] = f"error: {type(e).__name__}"; feed_rows.append(row); continue
        for it in items:
            scanned += 1
            when = feeds.parse_date(it.get("published"))
            if when is None:
                undated += 1; continue
            if when > now + timedelta(hours=1):
                future += 1; continue
            if now - when > window:
                continue
            row["in_window"] += 1
            text = f"{it['title']} {it.get('summary', '')}"
            planted = injection.flags(text)
            if planted:      # text that reads like an instruction to an assistant: reported, never scored or copied
                flagged.append({"vendor": src["vendor"], "feed": sid, "link": it.get("link") or src["url"], "published": when.isoformat(),
                                "matched": planted, "note": "possible injected instruction: not used in the brief"})
                continue
            keys = matched_keywords(text, kw)
            named = mk.vendors_named(m, text)
            # a vendor's or the company's own post is always kept (it may be a commercial move with no market
            # word); a publication's article only when it names a keyword or a tracked vendor
            if src["role"] == "publication" and not keys and not named:
                continue
            hit = {"title": it["title"], "summary": it.get("summary", ""), "link": it.get("link") or src["url"],
                   "published": when.isoformat(), "vendor": src["vendor"], "role": src["role"], "pillar": src.get("pillar"),
                   "tier": src["tier"], "feed": sid, "source_url": src["url"], "keywords": keys}
            hits.append(attribute(hit, m))
        feed_rows.append(row)
    # corroboration: one story told by several sources
    by_story = defaultdict(set)
    for h in hits:
        h["story_id"] = story_key(h["title"])
        by_story[h["story_id"]].add(h.get("reported_by") or h["feed"])
    for h in hits:
        h["sources"] = len(by_story[h["story_id"]])
    ok = [f for f in feed_rows if f["status"].startswith("ok")]
    stats = {
        "sources_registered": len(feed_rows), "feeds_polled": len(feed_rows), "feeds_ok": len(ok),
        "feeds_dead": len(feed_rows) - len(ok), "sources_quiet": sum(1 for f in ok if not f["in_window"]),
        "items_scanned": scanned, "keyword_hits": len(hits), "undated_items": undated, "future_dated_items": future,
        "by_pillar": dict(sorted(_count(h.get("pillar") or "none" for h in hits).items())),
        "by_role": dict(sorted(_count(h["role"] for h in hits).items())),
        "possible_injections": len(flagged),
    }
    return {"schema": "sentinel.ingest/1", "run_at": now.isoformat(), "company": mk.company(m),
            "window_days": int(m["scoring"]["sweep_window_days"]), "feeds": feed_rows, "hits": hits, "stats": stats,
            "flagged": flagged}


def no_sweep(m, now: datetime, reason: str) -> dict:
    """An honest sweep record for a week in which no feed was read (offline, with no stored sweep for this company, or
    no feed confirmed yet). Every configured source is listed as not read, with the reason; every count is true (zero).
    The brief built from it says so, and the publish check fails on it (no feed answered), so it is never published."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.replace(microsecond=0)      # week.json's built_at is in whole seconds: the sweep must not look later than it
    rows = [{"name": mk.source_id(s), "vendor": s["vendor"], "role": s["role"], "pillar": s.get("pillar"), "tier": s["tier"],
             "kind": s["kind"], "url": s["url"], "items": 0, "in_window": 0, "status": f"not read: {reason}"} for s in mk.all_sources(m)]
    stats = {"sources_registered": len(rows), "feeds_polled": 0, "feeds_ok": 0, "feeds_dead": 0, "sources_quiet": 0,
             "items_scanned": 0, "keyword_hits": 0, "undated_items": 0, "future_dated_items": 0, "by_pillar": {}, "by_role": {},
             "not_read": reason}
    return {"schema": "sentinel.ingest/1", "run_at": now.isoformat(), "company": mk.company(m),
            "window_days": int(m["scoring"]["sweep_window_days"]), "feeds": rows, "hits": [], "stats": stats}


def _count(xs):
    out = defaultdict(int)
    for x in xs:
        out[x] += 1
    return out


def main() -> int:
    m = mk.load()
    ing = sweep(m)
    if not ing["stats"]["feeds_polled"]:     # no feed confirmed yet: an honest empty week (its publish check fails), never an old sweep
        ing = no_sweep(m, datetime.fromisoformat(ing["run_at"]), "no feed is confirmed yet for this company")
        (STATE / "latest_ingest.json").write_text(json.dumps(ing, indent=1, ensure_ascii=False), encoding="utf-8")
        print("  ! no feed is confirmed yet in config/market.json: the week is built empty and says so; its publish check fails")
        return 0
    if not ing["stats"]["feeds_ok"]:
        print(f"  ! no feed could be read ({ing['stats']['feeds_polled']} tried). Stopping: the brief is never built on an old sweep.")
        return 1
    (STATE / "latest_ingest.json").write_text(json.dumps(ing, indent=1, ensure_ascii=False), encoding="utf-8")
    s = ing["stats"]
    print(f"  sweep: {s['feeds_ok']}/{s['feeds_polled']} feeds answered, {s['items_scanned']} items scanned, {s['keyword_hits']} kept")
    for f in ing["feeds"]:
        if not f["status"].startswith("ok"):
            print(f"  ! {f['vendor']}: {f['url']} {f['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

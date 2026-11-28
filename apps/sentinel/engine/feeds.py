"""Fetching and parsing feeds: RSS 2.0, Atom and dated HTML index pages (release notes, changelogs, news lists).

Used by the sweep (collect.py), the positioning step (positioning.py) and source discovery (discover_sources.py).

fetch() reads the network, except when SENTINEL_FETCH_DIR names a folder of stored raw documents: then it reads
<dir>/index.json ({url: file name}) and serves the stored file instead, and an address not in the index fails as a
404 would. The tests and the seed builder use that to replay fictional feeds with no network.
"""
from __future__ import annotations

import html
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

UA = "market-brief-sweep/1 (weekly public feed reader)"
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9


class FetchError(Exception):
    pass


def fetch(url: str, tries: int = 2, timeout: int = 20) -> tuple[str, str]:
    """(text, status) for a URL. Raises FetchError with a plain reason when it cannot be read."""
    stored = os.environ.get("SENTINEL_FETCH_DIR")
    if stored:
        idx_file = Path(stored) / "index.json"
        idx = json.loads(idx_file.read_text(encoding="utf-8")) if idx_file.is_file() else {}
        name = idx.get(url)
        if not name or not (Path(stored) / name).is_file():
            raise FetchError("not found (404)")
        return (Path(stored) / name).read_text(encoding="utf-8"), "ok:200"
    last = "unknown error"
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read(3_000_000)
                cs = r.headers.get_content_charset() or "utf-8"
                return raw.decode(cs, errors="replace"), f"ok:{r.status}"
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code in (401, 403, 404, 410):
                break
        except Exception as e:  # DNS, TLS, timeout, blocked network
            last = f"{type(e).__name__}: {str(e)[:120]}"
        if n + 1 < tries:
            time.sleep(2 * (n + 1))
    raise FetchError(last)


# ---------------------------------------------------------------- dates
def parse_date(raw: str):
    """A timezone-aware datetime from the date formats feeds and pages use, or None."""
    s = (raw or "").strip()
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
        if d:
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?(\.\d+)?(Z|[+-]\d{2}:?\d{2})?)?", s)
    if m:
        try:
            iso = s[:m.end()].replace("Z", "+00:00").replace(" ", "T")
            d = datetime.fromisoformat(iso if m.group(4) else iso[:10])
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    m = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b", s)            # 12 November 2026
    if m and m.group(2).lower() in MONTHS:
        return _mk(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
    m = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b", s)             # November 12, 2026
    if m and m.group(1).lower() in MONTHS:
        return _mk(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
    return None


def _mk(y, mo, d):
    try:
        return datetime(y, mo, d, tzinfo=timezone.utc)
    except ValueError:
        return None


# ---------------------------------------------------------------- text
def clean(t: str) -> str:
    t = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", t or "", flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child(el, *names):
    for c in el:
        if _local(c.tag) in names:
            return c
    return None


def parse_feed(raw: str, base_url: str = "") -> list[dict]:
    """Items from an RSS 2.0 or Atom document: [{title, link, published, summary}]. Raises ValueError if it is neither."""
    try:
        root = ET.fromstring(raw.strip().encode("utf-8"))
    except ET.ParseError as e:
        raise ValueError(f"not XML ({e})")
    kind = _local(root.tag)
    out = []
    if kind in ("rss", "rdf"):
        for it in root.iter():
            if _local(it.tag) != "item":
                continue
            t, l = _child(it, "title"), _child(it, "link")
            d = _child(it, "pubdate", "date", "published", "updated")
            s = _child(it, "description", "summary", "encoded")
            out.append({"title": clean(t.text if t is not None else ""), "link": urljoin(base_url, (l.text or "").strip()) if l is not None else "",
                        "published": _iso(d.text if d is not None else ""), "summary": clean(s.text if s is not None else "")[:600]})
    elif kind == "feed":
        for it in root:
            if _local(it.tag) != "entry":
                continue
            t = _child(it, "title")
            link = ""
            for c in it:
                if _local(c.tag) == "link" and c.get("rel", "alternate") == "alternate":
                    link = urljoin(base_url, c.get("href") or ""); break
            d = _child(it, "published", "updated")
            s = _child(it, "summary", "content")
            out.append({"title": clean(t.text if t is not None else ""), "link": link,
                        "published": _iso(d.text if d is not None else ""), "summary": clean(s.text if s is not None else "")[:600]})
    else:
        raise ValueError(f"not a feed (root element <{kind}>)")
    return [i for i in out if i["title"]]


def _iso(raw: str) -> str:
    d = parse_date(raw)
    return d.isoformat() if d else ""


_DATE_IN_TEXT = re.compile(r"(\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\.?,?\s+\d{4}|[A-Za-z]{3,9}\.?\s+\d{1,2},?\s+\d{4})")


def parse_html_index(raw: str, base_url: str = "", limit: int = 20) -> list[dict]:
    """Dated entries from a release-notes or news index page. An entry is a heading or list item that holds a link
    and a date (a <time datetime> or a written date). Entries without a date are dropped: the brief never guesses."""
    out, seen = [], set()
    blocks = re.findall(r"<(article|li|section|div|h[1-4])\b[^>]*>([\s\S]*?)</\1>", raw, flags=re.I)
    for _, body in blocks:
        a = re.search(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>([\s\S]*?)</a>", body, flags=re.I)
        if not a:
            continue
        title = clean(a.group(2))
        tm = re.search(r"<time\b[^>]*datetime=[\"']([^\"']+)[\"']", body, flags=re.I)
        when = parse_date(tm.group(1)) if tm else None
        if when is None:
            dm = _DATE_IN_TEXT.search(clean(body))
            when = parse_date(dm.group(1)) if dm else None
        if not title or when is None:
            continue
        link = urljoin(base_url, a.group(1))
        if link in seen:
            continue
        seen.add(link)
        summ = clean(re.sub(r"<a\b[\s\S]*?</a>", " ", body, flags=re.I))
        summ = _DATE_IN_TEXT.sub(" ", summ).strip(" -|:")
        out.append({"title": title, "link": link, "published": when.isoformat(), "summary": re.sub(r"\s+", " ", summ)[:600]})
        if len(out) >= limit:
            break
    return out


def parse(kind: str, raw: str, base_url: str = "") -> list[dict]:
    if kind == "html_index":
        return parse_html_index(raw, base_url)
    return parse_feed(raw, base_url)


def alternate_links(raw: str, base_url: str) -> list[str]:
    """Feed addresses a page announces with <link rel="alternate" type="application/rss+xml|atom+xml">."""
    out = []
    for tag in re.findall(r"<link\b[^>]*>", raw or "", flags=re.I):
        if re.search(r"rel=[\"']?alternate", tag, re.I) and re.search(r"type=[\"']?application/(rss|atom)\+xml", tag, re.I):
            h = re.search(r"href=[\"']([^\"']+)[\"']", tag, re.I)
            if h:
                out.append(urljoin(base_url, h.group(1)))
    return out

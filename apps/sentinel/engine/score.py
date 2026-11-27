"""Stage 2: scoring. Four tests decide what an item means for a CSM, in this order:

  replace   could it displace one of your products?  A competitor's item that uses the keywords of a product it
            competes with, or a replace marker ("migrate", "alternative to").
  reduce    could it shrink seats or unbundle a product?  Commercial markers: bundles, free tiers, pricing, acquisitions.
  conflict  could it cause friction with your product?  Deprecations, breaking changes, known issues.
  grow      does it open a conversation?  Adjacent capability, or a competitor's own flaw (a vulnerability, an outage).

Points per test, marker words, tier weights and levels all come from config/market.json "scoring". A flaw in a
competitor's or platform's own product (scoring.flaw_markers: a vulnerability, an outage, a breach) is never a
replace: it is an opening (grow; a vulnerability also earns the vulnerability bonus).
A platform vendor (role platform) or your own company never "replaces" you either: their items read as conflict or grow.

score = (sum of the points of the tests that fired, plus the bonus) times the vendor's tier weight (at least 0.6).
level: critical, high, medium or low by scoring.levels. Pure marketing (a webinar with no product substance) is low.

Freshness: an item dated inside scoring.this_week_days is this week's movement; an undated item never is.
"""
from __future__ import annotations

import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import feeds
import market as mk

CVE_RE = re.compile(r"CVE-\d{4}-\d{4,7}", re.I)
WHY = {"replace": "could displace {products}", "reduce": "could shrink seats or unbundle {products}",
       "conflict": "could cause friction with {products}", "grow": "opens a conversation about {products}"}


def now_utc() -> datetime:
    """The current time, or the moment in SENTINEL_NOW when a test pins the clock."""
    fixed = os.environ.get("SENTINEL_NOW")
    if fixed:
        d = datetime.fromisoformat(fixed)
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    return datetime.now(timezone.utc)


def text_of(hit: dict) -> str:
    return f" {hit.get('title') or ''} {hit.get('summary') or ''} ".lower()


def has(text: str, markers) -> list[str]:
    """Markers found at the start of a word ("migrat" finds "migration"; "api" does not find "rapid")."""
    return [k for k in markers if re.search(r"(?<![a-z0-9])" + re.escape(k.lower()), text)]


def age_days(hit: dict, now: datetime | None = None):
    d = feeds.parse_date(hit.get("published") or "")
    if d is None:
        return None
    return max(((now or now_utc()) - d).days, 0)


def is_this_week(hit: dict, m, now=None) -> bool:
    a = age_days(hit, now)
    return a is not None and a <= int(m["scoring"]["this_week_days"])


def freshness_points(age) -> tuple[int, str]:
    if age is None:
        return 0, "no publish date in the feed"
    if age <= 7:
        return 10, f"published {age}d ago, inside this week"
    if age <= 30:
        return 5, f"published {age}d ago, this month"
    if age <= 90:
        return 2, f"published {age}d ago, this quarter"
    return 0, f"published {age}d ago, older than a quarter"


def is_movement(hit: dict, m) -> bool:
    return bool(has(text_of(hit), m["scoring"]["movement_words"]))


def products_for(hit: dict, m) -> list[str]:
    """Your products an item touches: those whose keywords it uses; for a competitor with none, those it competes with."""
    t = text_of(hit)
    named = [p["name"] for p in m["products"] if any(re.search(r"(?<![a-z0-9])" + re.escape(k.lower()) + r"(?![a-z0-9])", t) for k in p["keywords"])]
    named += [p["name"] for p in m["products"] if p["name"].lower() in t and p["name"] not in named]
    if named:
        return named
    v = mk.vendor(m, hit.get("vendor") or "")
    return list(v["competes_with"]) if v else []


def modules_for(hit: dict, m) -> list[str]:
    """Short product names (the agent pack adds the company name back)."""
    return [mk.product_by_name(m, p)["short"] for p in products_for(hit, m)]


def priority(hit: dict, m) -> dict:
    sc = m["scoring"]
    t = text_of(hit)
    role = hit.get("role") or "competitor"
    v = mk.vendor(m, hit.get("vendor") or "")
    prods = products_for(hit, m)
    base = {"modules": [mk.product_by_name(m, p)["short"] for p in prods], "products": prods}
    marketing = has(t, sc["marketing_only"])
    substance = has(t, [k for tt in sc["tests"].values() for k in tt["markers"]] + [k for p in m["products"] for k in p["keywords"]])
    if marketing and not (substance and is_movement(hit, m)):
        return {**base, "level": "low", "score": 0, "tests": [], "why": f"marketing material with no product change ({marketing[0].strip()})"}
    tests = []
    is_cve = bool(CVE_RE.search(t))
    flaw = is_cve or bool(has(t, sc.get("flaw_markers") or []))   # the vendor's own flaw: an opening, never a replace
    competes = set(v["competes_with"]) if v else set()
    own_kw = [k for p in m["products"] if p["name"] in competes for k in p["keywords"]]
    if role == "competitor" and not flaw and (has(t, sc["tests"]["replace"]["markers"]) or
                                                 any(re.search(r"(?<![a-z0-9])" + re.escape(k.lower()) + r"(?![a-z0-9])", t) for k in own_kw)):
        tests.append("replace")
    if role in ("competitor", "platform") and has(t, sc["tests"]["reduce"]["markers"]):
        tests.append("reduce")
    if has(t, sc["tests"]["conflict"]["markers"]) and role in ("platform", "self", "competitor"):
        tests.append("conflict")
    if has(t, sc["tests"]["grow"]["markers"]):
        tests.append("grow")
    points = sum(int(sc["tests"][x]["points"]) for x in tests)
    if flaw and role != "self":
        if "grow" not in tests:
            tests.append("grow")
            points += int(sc["tests"]["grow"]["points"])
        points += int(sc.get("vulnerability_bonus", 0)) if is_cve else 0
    weight = float(sc["tier_weights"].get(hit.get("tier") or (v or {}).get("tier") or "watch", 1.0))
    score = int(points * max(weight, 0.6))
    lv = sc["levels"]
    level = "critical" if score >= lv["critical"] else "high" if score >= lv["high"] else "medium" if score >= lv["medium"] else "low"
    tests = [x for x in mk.TESTS if x in tests]
    pr = " and ".join(prods) if prods else f"{mk.company(m)}'s products"
    why = " + ".join(WHY[x].format(products=pr) for x in tests) if tests else f"no effect found on {pr}"
    return {**base, "level": level, "score": score, "tests": tests, "why": why, "cve": (CVE_RE.search(t).group(0).upper() if is_cve else None)}


def analyse(ingest: dict, m, now=None) -> list[dict]:
    """Every hit with its priority, age and freshness attached."""
    now = now or now_utc()
    out = []
    for h in ingest.get("hits") or []:
        p = priority(h, m)
        age = age_days(h, now)
        kws = set(h.get("keywords") or [])
        matched = sorted(pl["id"] for pl in m["pillars"] if kws & {k.lower() for k in pl.get("keywords") or []})
        out.append({**h, "priority": p, "pillars_matched": matched, "age_days": age, "this_week": age is not None and age <= int(m["scoring"]["this_week_days"]),
                    "fresh_points": freshness_points(age)[0], "movement": is_movement(h, m)})
    return out

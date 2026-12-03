"""Stage 3: cards, risks and wins, from the scored sweep.

A card is one vendor that moved this week: its lead item is the strongest change it published inside
scoring.this_week_days that is not low priority. A vendor whose only items are older, undated, marketing or
standing pages gets no card. Publications never get a card (their articles are filed under the vendor they name,
or under Industry news, which is context and never a card).

Order: score, then the vendor's tier weight, then freshness, then a vulnerability, then how much the vendor
published. At most brief.max_cards cards.

Risks: what could hurt this month (a competitor's replace or reduce move; a platform's or your own conflict).
Wins: openings this month (your own company's new capability; a competitor's or platform's own flaw).
One line per vendor, at most brief.max_risks and brief.max_wins. Both look back over the month (MONTH_DAYS), cards over
the week: every row carries its published date so a page can show it.
Incidents: a vendor's own incident or regulatory matter (score.py class "incident") is never a card, risk or win. It is
listed apart as internal context, with no talk track or customer question.
Set aside: every item of this week used nowhere, with the reason.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import market as mk

CARD_ROLES = ("competitor", "platform", "self")
MONTH_DAYS = 30


def _pillars_of(h: dict) -> str:
    if h.get("pillar"):
        return h["pillar"]
    return ", ".join(h.get("pillars_matched") or [])


def rank_key(c: dict, m) -> tuple:
    w = float(m["scoring"]["tier_weights"].get(c.get("tier") or "watch", 1.0))
    return (c["score"] + int(w * 8) + c["fresh_points"] + (6 if c.get("cve") else 0), c["score"], c["fresh_points"], c["count"])


def build_cards(scored: list[dict], m, limit: int | None = None) -> list[dict]:
    limit = int(m["brief"]["max_cards"] if limit is None else limit)
    by_vendor: dict[str, list[dict]] = {}
    for h in scored:
        if h.get("role") in CARD_ROLES:
            by_vendor.setdefault(h["vendor"], []).append(h)
    cards = []
    for vendor, pool in by_vendor.items():
        movers = [h for h in pool if h["this_week"] and h["movement"] and h["priority"]["level"] != "low" and not is_incident(h)]
        if not movers:
            continue
        lead = sorted(movers, key=lambda h: (h["priority"]["score"], h["fresh_points"], h.get("sources", 1), h["published"]), reverse=True)[0]
        others = sorted((h for h in pool if h is not lead and h["this_week"]), key=lambda h: h["published"], reverse=True)[:3]
        srcs = {f"S{i}": h["link"] for i, h in enumerate([lead] + others, 1)}
        p = lead["priority"]
        cards.append({
            "vendor": vendor, "role": lead["role"], "tier": lead.get("tier"), "title": lead["title"], "link": lead["link"],
            "published": lead["published"], "summary": lead.get("summary", ""), "pillars": _pillars_of(lead),
            "modules": p["modules"], "products": p["products"], "tests": p["tests"], "score": p["score"], "priority": p["level"],
            "why": p["why"], "cve": p.get("cve"), "fresh_points": lead["fresh_points"], "count": len(pool),
            "reported_by": lead.get("reported_by") or vendor, "corroborated_by": lead.get("sources", 1), "sources": srcs,
            "claims": p.get("claims") or [],
        })
    cards.sort(key=lambda c: rank_key(c, m), reverse=True)
    return cards[:limit]


def is_incident(h: dict) -> bool:
    return h["priority"].get("class") == "incident"


def _row(h: dict) -> dict:
    p = h["priority"]
    return {"vendor": h["vendor"], "title": h["title"], "link": h["link"], "published": h["published"], "role": h["role"],
            "pillar": _pillars_of(h), "modules": p["modules"], "products": p["products"], "tests": p["tests"], "score": p["score"],
            "summary": h.get("summary", ""), "reported_by": h.get("reported_by") or h["vendor"], "claims": p.get("claims") or [],
            "class": p.get("class") or "move"}


def _pick(rows: list[dict], limit: int) -> list[dict]:
    rows = sorted(rows, key=lambda h: (h["priority"]["score"], h["fresh_points"], h["published"]), reverse=True)
    seen, out = set(), []
    for h in rows:
        if h["vendor"] in seen:
            continue
        seen.add(h["vendor"]); out.append(_row(h))
        if len(out) >= limit:
            break
    return out


def _recent(h) -> bool:
    return h.get("age_days") is not None and h["age_days"] <= MONTH_DAYS and h["priority"]["level"] != "low"


def risks(scored: list[dict], m) -> list[dict]:
    rows = [h for h in scored if _recent(h) and not is_incident(h) and (
        (h["role"] == "competitor" and {"replace", "reduce"} & set(h["priority"]["tests"])) or
        (h["role"] in ("platform", "self") and "conflict" in h["priority"]["tests"]))]
    return _pick(rows, int(m["brief"]["max_risks"]))


def wins(scored: list[dict], m) -> list[dict]:
    rows = [h for h in scored if _recent(h) and not is_incident(h) and "grow" in h["priority"]["tests"] and (
        (h["role"] == "self" and "conflict" not in h["priority"]["tests"]) or
        (h["role"] in ("competitor", "platform") and not {"replace", "reduce", "conflict"} & set(h["priority"]["tests"])))]
    return _pick(rows, int(m["brief"]["max_wins"]))


def incidents(scored: list[dict], m) -> list[dict]:
    """A vendor's own incident or regulatory matter this month (a breach, an outage, a vulnerability, a warning letter, a
    recall, a lawsuit): internal context only, one per vendor. Never a card, a risk or a win, and never a talking point."""
    rows = [h for h in scored if h.get("age_days") is not None and h["age_days"] <= MONTH_DAYS and is_incident(h)]
    return _pick(rows, int(m["brief"]["max_risks"]))


def set_aside(scored: list[dict], m, used: set) -> list[dict]:
    """Every item dated this week that is in no card, risk, win or incident, with the reason it was set aside."""
    out = []
    for h in sorted(scored, key=lambda h: h["published"], reverse=True):
        if not h["this_week"] or (h["vendor"], h["title"]) in used:
            continue
        p = h["priority"]
        why = (p["why"] if p["level"] == "low" and p["score"] == 0 and str(p.get("why", "")).startswith("marketing") else
               "a publication's article that names no tracked vendor (industry news)" if h.get("role") == "news" else
               f"no test fired ({p['why']})" if not p["tests"] and not is_incident(h) else
               f"low priority (score {p['score']})" if p["level"] == "low" else
               "no change announced (no movement word)" if not h["movement"] else
               f"a stronger item leads {h['vendor']}'s card")
        out.append({"vendor": h["vendor"], "title": h["title"], "link": h["link"], "published": h["published"], "reason": why})
    return out

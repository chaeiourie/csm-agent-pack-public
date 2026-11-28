"""The run's memory: what each week's sweep found, so the brief can say what is new since last week.

<state>/findings_store.json: {"schema": "sentinel.findings/1", "weeks": {"<monday>": [finding, ...]}}. A week is
overwritten when it is swept again (the latest sweep of a week wins). At most 26 weeks are kept.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sentinel_paths import STATE

STORE = STATE / "findings_store.json"
KEEP_WEEKS = 26


def load() -> dict:
    try:
        d = json.loads(STORE.read_text(encoding="utf-8"))
        return d if isinstance(d.get("weeks"), dict) else {"schema": "sentinel.findings/1", "weeks": {}}
    except (FileNotFoundError, ValueError):
        return {"schema": "sentinel.findings/1", "weeks": {}}


def findings(scored: list[dict]) -> list[dict]:
    return [{"vendor": h["vendor"], "title": h["title"], "link": h["link"], "published": h["published"], "role": h["role"],
             "pillar": h.get("pillar"), "score": h["priority"]["score"], "level": h["priority"]["level"], "tests": h["priority"]["tests"],
             "this_week": h["this_week"]} for h in scored]


def record(week: str, rows: list[dict]) -> list[dict]:
    d = load()
    d["weeks"][week] = rows
    for old in sorted(d["weeks"])[:-KEEP_WEEKS]:
        del d["weeks"][old]
    STORE.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    return rows


def week_over_week(week: str) -> dict:
    """Vendors that moved this week and not the week before, and the other way round (this-week items, low priority left out)."""
    d = load()
    earlier = sorted(w for w in d["weeks"] if w < week)
    now = {r["vendor"] for r in d["weeks"].get(week, []) if r.get("this_week") and r.get("level") != "low" and r.get("role") in ("competitor", "platform", "self")}
    if not earlier:
        return {"first_run": True, "previous_week": None, "new": sorted(now), "quiet_again": [], "this_week": sorted(now)}
    prev_w = earlier[-1]
    prev = {r["vendor"] for r in d["weeks"][prev_w] if r.get("this_week") and r.get("level") != "low" and r.get("role") in ("competitor", "platform", "self")}
    return {"first_run": False, "previous_week": prev_w, "new": sorted(now - prev), "quiet_again": sorted(prev - now), "this_week": sorted(now)}

"""Stages 2 and 3 together: score the stored sweep, build the cards, risks, wins and battlecards, record the
week's findings, and write <state>/analysis.json for the model step and week.json.

The week is the Monday of the sweep's own date (run_at). The clock for ages is the sweep time, so a replay of a
stored sweep gives the same week and the same ages on any day.

    python3 analysis.py
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cards as cd
import findings_store as fs
import market as mk
import positioning
import score
from sentinel_paths import STATE

OUT = STATE / "analysis.json"


def week_of(run_at: str) -> str:
    d = datetime.fromisoformat(run_at).date()
    return (d - timedelta(days=d.weekday())).isoformat()


def week_label(week: str) -> str:
    d = date.fromisoformat(week)
    return f"Week of {d.day} {d.strftime('%B %Y')}"


def build(m=None, ingest=None) -> dict:
    m = m or mk.load()
    ingest = ingest or json.loads((STATE / "latest_ingest.json").read_text(encoding="utf-8"))
    clock = datetime.fromisoformat(ingest["run_at"])
    clock = (clock if clock.tzinfo else clock.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    scored = score.analyse(ingest, m, clock)
    cards = cd.build_cards(scored, m)
    week = week_of(ingest["run_at"])
    out = {"week": week, "label": week_label(week), "run_at": ingest["run_at"], "clock": clock.isoformat(),
           "cards": cards, "risks": cd.risks(scored, m), "wins": cd.wins(scored, m), "incidents": cd.incidents(scored, m),
           "battle": positioning.build(cards, m), "scored": scored}
    used = {(r["vendor"], r["title"]) for k in ("cards", "risks", "wins", "incidents") for r in out[k]}
    out["set_aside"] = cd.set_aside(scored, m, used)
    return out


def load() -> dict:
    return json.loads(OUT.read_text(encoding="utf-8"))


def main() -> int:
    m = mk.load()
    a = build(m)
    OUT.write_text(json.dumps(a, indent=1, ensure_ascii=False), encoding="utf-8")
    rec = fs.record(a["week"], fs.findings(a["scored"]))
    print(f"  findings: {len(a['scored'])} scored, {len(a['cards'])} cards, {len(a['risks'])} risks, {len(a['wins'])} wins, "
          f"{len(a['battle']['battlecards'])} battlecards ({a['battle']['status']}); {len(rec)} recorded for {a['week']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

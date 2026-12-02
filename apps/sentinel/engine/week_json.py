"""Stage 5: week.json (schema sentinel.week/1), the one file the agent pack reads, and the feed-health record.

Every card, risk and win carries the four guidance fields (why_it_matters, talk_track, customer_question,
next_step) with field_sources ({field: "model" | "template"}) and text_source ("model", "template" or "mixed").
Model text is used only where it passed its check (llm.py); everything else is template text (guidance.py).

Feed health: a feed that had items in the previous sweep and has none now is a broken reader that looks like a
quiet vendor. It is listed under feeds.went_empty and the publish check fails on it. A pillar whose every feed is
empty is reported as "not watched", never as quiet.

Sections switched off in brief.sections are written empty (lists empty, text "") and listed in "sections_off".

    python3 week_json.py        write <state>/week.json and <state>/feed_history.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import analysis
import findings_store as fs
import guidance as gd
import llm
import market as mk
from sentinel_paths import STATE

OUT = STATE / "week.json"
FEED_HISTORY = STATE / "feed_history.json"
SCHEMA = "sentinel.week/1"
QUIET_DAYS = 90


def feed_health(ingest: dict, m) -> dict:
    rows = ingest.get("feeds") or []
    try:
        hist = json.loads(FEED_HISTORY.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        hist = {"runs": []}
    earlier = [r for r in hist.get("runs") or [] if r.get("run_at") != ingest.get("run_at")]
    prev = earlier[-1]["items"] if earlier else {}
    now = {f["name"]: int(f.get("items") or 0) for f in rows}
    went_empty = sorted(n for n, c in now.items() if c == 0 and (prev.get(n) or 0) > 0)
    pillars = {}
    for p in m["pillars"]:
        mine = [f for f in rows if f.get("pillar") == p["id"]]
        live = [f for f in mine if f.get("items")]
        pillars[p["id"]] = {"name": p["name"], "feeds": len(mine), "live": len(live), "status": "watched" if live else "not watched"}
    if not hist.get("runs") or hist["runs"][-1].get("run_at") != ingest.get("run_at"):
        hist["runs"] = earlier[-11:] + [{"run_at": ingest.get("run_at"), "items": now}]
        FEED_HISTORY.write_text(json.dumps(hist, indent=1), encoding="utf-8")
    not_read = sorted({f["vendor"] for f in rows if str(f.get("status", "")).startswith("not read")})
    try:
        swept = datetime.fromisoformat(ingest.get("run_at") or "")
    except ValueError:
        swept = None
    quiet = sorted({f["vendor"] for f in rows if swept and f.get("newest") and (swept - datetime.fromisoformat(f["newest"])).days > QUIET_DAYS})
    out = {"configured": len(rows), "live": sum(1 for c in now.values() if c),
            "empty": sorted({f["vendor"] for f in rows if not f.get("items")}), "went_empty": went_empty,
            "unreachable": sorted({f["vendor"] for f in rows if not str(f.get("status", "")).startswith(("ok", "not read"))}),
            "pillars": pillars, "compared_with": earlier[-1]["run_at"] if earlier else None,
            # a feed that answers but whose newest item is older than QUIET_DAYS: alive on paper, probably inactive
            "quiet": quiet,
            # named in the market file's "_without_feeds" (set-up found no confirmed feed): listed so the page says plainly they are not watched yet
            "not_watched_yet": sorted({str(x.get("name")) for x in m.get("_without_feeds") or [] if isinstance(x, dict) and x.get("name")})}
    if not_read:   # no feed was read this week (offline with no stored sweep for this company): said, never called unreachable
        out["not_read"] = not_read
        out["not_read_reason"] = str((ingest.get("stats") or {}).get("not_read") or "no feed was read this week")
    return out


def write_registry(ingest: dict, m) -> dict:
    """<state>/vendor_registry.json: every configured feed with whether it answered and its newest item, derived from
    config/market.json and this sweep. Kept for readers that compare the tracked vendors with another list; the
    market file stays the only place a vendor is added."""
    newest = {}
    for h in ingest.get("hits") or []:
        f = h.get("feed")
        if f and h.get("published", "") > newest.get(f, ""):
            newest[f] = h["published"]
    rows = {f["name"]: f for f in ingest.get("feeds") or []}
    srcs = []
    for s in mk.all_sources(m):
        sid = mk.source_id(s); f = rows.get(sid) or {}
        srcs.append({"vendor": s["vendor"], "role": s["role"], "pillar": s.get("pillar"), "tier": s["tier"], "kind": s["kind"], "url": s["url"],
                     "active": str(f.get("status", "")).startswith("ok"), "last_signal": newest.get(sid, "")[:10] or None})
    reg = {"schema": "sentinel.registry/1", "from": "config/market.json", "run_at": ingest.get("run_at"), "sources": srcs}
    (STATE / "vendor_registry.json").write_text(json.dumps(reg, indent=1, ensure_ascii=False), encoding="utf-8")
    return reg


def _guidance(m, model: dict, vendor, title, tests, products, pillar, reported_by=None, claims=None, cls=None) -> dict:
    gen = gd.item_guidance(m, vendor, title, tests, products, pillar, reported_by, claims, cls)
    # an incident, or a headline carrying a vendor's own claim: the template's careful wording always wins over model text
    locked = set(gd.FIELDS) if cls == "incident" else {"talk_track", "customer_question"} if (claims or gd.regulated(m)) else set()
    out, fs_ = {}, {}
    for f in gd.FIELDS:
        v = None if f in locked else model.get(f)
        out[f] = v if v else gen[f]
        fs_[f] = "model" if v else "template"
    kinds = set(fs_.values())
    out["field_sources"] = fs_
    out["text_source"] = "template" if kinds == {"template"} else "model" if kinds == {"model"} else "mixed"
    if claims:
        out["vendor_claims"] = sorted(set(claims)); out["claims_label"] = gd.CLAIM_NOTE
    if cls == "incident":
        out["internal_only"] = True
    return out


def build(m=None) -> dict:
    m = m or mk.load()
    a = analysis.load()
    ingest = json.loads((STATE / "latest_ingest.json").read_text(encoding="utf-8"))
    rec = llm.load_latest()
    if rec.get("week") not in (None, a["week"]):
        rec = {"status": "model step skipped: the model output on file is for another week"}
    on = {k: bool(v) for k, v in m["brief"]["sections"].items()}
    items = rec.get("items") or {}

    def row(r, side):
        md = items.get(f"{side}|{r['vendor']}|{r['title']}") or {}
        line = (gd.incident_line(m, r) if side == "incident" else
                md.get("line") or (gd.risk_line(m, r) if side == "risk" else gd.win_line(m, r)))
        out = {"vendor": r["vendor"], "title": r["title"], "link": r["link"], "published": r["published"], "modules": r["modules"],
               "line": line, "line_source": "model" if md.get("line") and side != "incident" else "template",
               "reported_by": r.get("reported_by") or r["vendor"],
               **_guidance(m, md, r["vendor"], r["title"], r["tests"], r["products"], r.get("pillar"), r.get("reported_by"), r.get("claims"), r.get("class"))}
        if md.get("sources"):
            out["sources"] = md["sources"]
        return out

    cards = []
    for c in a["cards"]:
        md = items.get(f"card|{c['vendor']}|{c['title']}") or {}
        cards.append({"vendor": c["vendor"], "title": c["title"], "link": c["link"], "published": c["published"], "role": c["role"],
                      "pillars": c["pillars"], "modules": c["modules"], "tests": c["tests"], "score": c["score"], "priority": c["priority"],
                      **_guidance(m, md, c["vendor"], c["title"], c["tests"], c["products"], c["pillars"], c.get("reported_by"), c.get("claims")),
                      "counter_arguments": md.get("counter_arguments") or [], "sources": c["sources"],
                      "reported_by": c.get("reported_by"), "corroborated_by": c.get("corroborated_by", 1)})
    risks = [row(r, "risk") for r in a["risks"]]
    wins = [row(r, "win") for r in a["wins"]]
    incidents = [row(r, "incident") for r in a.get("incidents") or []]
    tmpl = gd.week_text(m, a["cards"], a["risks"], a["wins"], ingest.get("stats"))
    ws = rec.get("week_summary") or {}
    battle = a["battle"]
    bcs = []
    for b in battle["battlecards"]:
        lines = (rec.get("battlecards") or {}).get(b["vendor"])
        bcs.append({**b, "lines": lines or [f"{p['text']} [{p['source']}]" for p in b["points"]], "text_source": "model" if lines else "template"})
    out = {
        "schema": SCHEMA, "week": a["week"], "label": a["label"], "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "company": mk.company(m), "audience": m["brief"]["audience"],
        "headline": (ws.get("headline") or tmpl["headline"]) if on.get("headline") else "",
        "summary": (ws.get("summary") or tmpl["summary"]) if on.get("summary") else "",
        "decision": (ws.get("decision") or tmpl["decision"]) if on.get("decision") else "",
        "headline_source": ("model" if ws.get("headline") else "template"),
        "summary_sources": ws.get("sources") or {f"S{i}": c["link"] for i, c in enumerate(a["cards"], 1)},
        "risks": risks if on.get("risks") else [],
        "wins": wins if on.get("wins") else [],
        # a vendor's own incident or regulatory matter: internal context, never a card, risk or win, never customer text
        "incidents": incidents,
        "windows": {"cards": f"this week (last {m['scoring']['this_week_days']} days)", "risks_wins_incidents": "this month (last 30 days)"},
        "set_aside": {"count": len(a.get("set_aside") or []), "items": (a.get("set_aside") or [])[:25]},
        # feed items whose text reads like an instruction to an assistant: never scored, never copied into a card
        "possible_injections": ingest.get("flagged") or [],
        "cards": cards if on.get("vendor_cards") else [],
        "battlecards": bcs if on.get("battlecards") else [],
        "battlecards_note": battle.get("note", "") if on.get("battlecards") else "",
        "battlecards_status": battle.get("status"),
        "week_over_week": fs.week_over_week(a["week"]) if on.get("week_over_week") else {},
        "stats": ingest.get("stats") or {},
        "feeds": feed_health(ingest, m),
        "model": {"status": rec.get("status") or "model step skipped: the model step did not run", "calls": rec.get("calls", 0),
                  "cost_usd": rec.get("cost_usd", 0.0), "by_model": rec.get("by_model") or {},
                  "rejected_lines": len(rec.get("rejected") or []), "spend_cap_usd": m["brief"]["monthly_spend_cap_usd"],
                  "month_spend_usd": llm.month_spend()},
        "sections_off": sorted(k for k, v in on.items() if not v),
    }
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    write_registry(ingest, m)
    return out


if __name__ == "__main__":
    w = build()
    f = w["feeds"]
    print(f"  week.json: week {w['week']}, {len(w['cards'])} cards, {len(w['risks'])} risks, {len(w['wins'])} wins, "
          f"{len(w['battlecards'])} battlecards; feeds {f['live']}/{f['configured']} live; went empty: {', '.join(f['went_empty']) or 'none'}; "
          + "; ".join(f"{k} {v['status']}" for k, v in f["pillars"].items()))

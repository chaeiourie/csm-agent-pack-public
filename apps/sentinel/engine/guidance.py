"""Template text: the floor under every card, risk and win, and under the week's headline.

When the model step did not run (no key, offline replay, spend cap reached) or a model line failed its check, the
brief carries these lines instead, marked "template" so a reader can tell them apart. They are built only from the
item's own facts (vendor, title, tests, products, pillar) and the market configuration (your company and product
names, pillar names). They state no figure, price, date or roadmap, and name no vendor but the item's own.

The sentinel never knows a CSM's accounts, so the wording is generic by design.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market as mk

FIELDS = ("why_it_matters", "talk_track", "customer_question", "next_step")
CHANGE = {"replace": "take over work a customer relies on {co} for",
          "reduce": "absorb something a customer may be paying {co} for",
          "conflict": "touch settings or workflows that {co} also handles",
          "grow": "open room for something {co} could add alongside it"}


def clip(s: str, n: int = 110) -> str:
    s = re.sub(r"\s+", " ", s or "").strip().rstrip(".")
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "..."


def joined(xs) -> str:
    xs = [x for x in xs if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def area(m, products=None, pillar: str = "") -> str:
    prods = [p for p in (products or []) if p][:3]
    if prods:
        return joined(prods)
    names = [mk.pillar_name(m, p.strip()) for p in (pillar or "").split(",") if p.strip()]
    return joined(names) or f"the work {mk.company(m)} supports"


def change_phrase(m, tests) -> str:
    for t in ("replace", "reduce", "conflict", "grow"):
        if t in (tests or []):
            return CHANGE[t].format(co=mk.company(m))
    return "change how a customer's tools fit together"


def item_guidance(m, vendor: str, title: str, tests=None, products=None, pillar: str = "") -> dict:
    """The four guidance fields as plain generic text. Always complete."""
    co = mk.company(m)
    v = (vendor or "the vendor").strip()
    t = clip(title or "its latest announcement")
    a = area(m, products, pillar)
    c = change_phrase(m, tests)
    own = v == co
    if own:
        return {
            "why_it_matters": (f"{co} published \"{t}\", in the area of {a}. "
                               + ("It may change how customers' current set-ups behave. " if "conflict" in (tests or []) else "")
                               + f"Check whether customers who rely on {a} have heard about it from you first."),
            "talk_track": f"I wanted you to hear this from me: we published \"{t}\". Before we look at what it means for you, how does your team use {a} today?",
            "customer_question": f"How does your team use {a} today, and would \"{t}\" change anything for you?",
            "next_step": f"This week, read the note on \"{t}\", list which of your customers use {a}, and tell one of them about it in your next call.",
        }
    return {
        "why_it_matters": (f"{v}'s \"{t}\" could {c}, in the area of {a}. How much it matters depends on how much a customer has "
                           f"built on {v} or on {co} there, so treat it as a prompt for a conversation and not as a finding about any one account."),
        "talk_track": (f"I noticed that {v} announced \"{t}\". Rather than compare products, I would like to understand how your team "
                       f"handles {a} today and what would change if this applied to you. I will listen first, and then we can look "
                       f"together at where {co} fits and where it does not."),
        "customer_question": f"How does your team handle {a} today, and what would change for you if {v}'s \"{t}\" applied to your work?",
        "next_step": (f"This week, read the {v} announcement, note which part of {a} it touches, and raise the question with one "
                      f"customer who relies on that area. Record what they say and flag anything that sounds like a replace, reduce or conflict case."),
    }


def risk_line(m, row: dict) -> str:
    return f"{row['vendor']}: \"{clip(row['title'], 90)}\" could {change_phrase(m, row.get('tests'))} ({area(m, row.get('products'), row.get('pillar'))})."


def win_line(m, row: dict) -> str:
    co = mk.company(m)
    if row["vendor"] == co:
        return f"{co}: \"{clip(row['title'], 90)}\" gives you a reason to call customers who use {area(m, row.get('products'), row.get('pillar'))}."
    return f"{row['vendor']}: \"{clip(row['title'], 90)}\" may open a conversation about {area(m, row.get('products'), row.get('pillar'))}."


def week_text(m, cards: list[dict], risks: list[dict], wins: list[dict], stats: dict | None = None) -> dict:
    """Template headline, summary and decision for the week. With no feed answered, it says so plainly."""
    if stats is not None and not stats.get("feeds_ok"):
        waiting = [str(x.get("name")) for x in m.get("_without_feeds") or [] if isinstance(x, dict) and x.get("name")]
        polled = stats.get("feeds_polled") or 0
        why = (f"No feeds are confirmed yet for: {joined(waiting)}." if waiting and not mk.all_sources(m) else
               "No feeds are confirmed yet." if not mk.all_sources(m) else
               f"No source answered this week ({stats.get('not_read') or f'0 of {polled} feeds answered'}).")
        return {"headline": f"No market brief for {mk.company(m)} this week: no source answered.",
                "summary": why + (f" Not watched yet: {joined(waiting)}." if waiting and mk.all_sources(m) else "")
                + " There are no cards, risks or wins, and nothing from this week can be used in a customer signal.",
                "decision": "No decision is needed from this brief this week. Add a feed for each competitor you want watched (the market tool can find one from a web address), then run the live sweep."}
    if not cards:
        return {"headline": "No tracked vendor published a qualifying change this week.",
                "summary": "The sweep ran, but no item inside this week's window passed the four tests. Risks and wins below look back over the month.",
                "decision": "No decision is needed from this brief this week."}
    top = cards[0]
    movers = joined([c["vendor"] for c in cards[:4]]) + (f" and {len(cards) - 4} more" if len(cards) > 4 else "")
    hl = f"{len(cards)} vendor{'s' if len(cards) != 1 else ''} moved this week; the strongest move is {top['vendor']} ({top['priority']} priority): \"{clip(top['title'], 80)}\"."
    sm = (f"Vendors that moved: {movers}. "
          + (f"Top risk: {risks[0]['vendor']}. " if risks else "No risk line this month. ")
          + (f"Top opening: {wins[0]['vendor']}." if wins else "No opening this month."))
    dc = f"This week, decide which customers who rely on {area(m, top.get('products'), top.get('pillars'))} should hear from you about {top['vendor']}'s move first."
    return {"headline": hl, "summary": sm, "decision": dc}

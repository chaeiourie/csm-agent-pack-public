#!/usr/bin/env python3
"""One place that says how old the weekly brief is, what its week is called, and whether a later step may use it.

Every brief step (fetch_brief, brief_match, the weekly page, the battle cards) asks this module; none of them works out
an age of its own. Age is counted from the Monday of the brief's week to the run date (common.today), never from built_at:
a six-week-old week can carry a fresh built_at.

  state     current  the run date is inside the week (or at most EARLY_DAYS before its Monday)
            old      the week started 7 or more days ago
            future   the week starts more than EARLY_DAYS after the run date
            unknown  the week is missing or is not a date

fetch_brief writes state/brief/status.json (write_status). When the newest week was refused, or had a problem, the older brief
still sitting in the inbox must not be used in its place: blocked_reason() says so and common.brief() then returns None, so
every later step says "not assessed" and names the reason. A new file put into the inbox, or a successful fetch, lifts the block.

Also here: brief_active() (no competitor website configured means the brief is not active) and propose_sites() (likely
addresses for the CSM to confirm; guesses from names, no network).

Usage: python3 scripts/brief_age.py [--week YYYY-MM-DD]      print the label and state for the inbox brief (or the week given)
       python3 scripts/brief_age.py sites ["<competitor>" ...]  set-up: print likely websites for each competitor name (the names
                                                                given, else config/company.json competitors) as proposals for the
                                                                CSM to confirm; nothing is fetched, written or stored
"""
import json, re, sys
from datetime import date, timedelta
from pathlib import Path
from common import ROOT, today, load_json, brief_inbox

EARLY_DAYS = 3
STATUS = "state/brief/status.json"
MONTHS = "January February March April May June July August September October November December".split()

def label(week):
    """'Week of 16 November 2026' for a Monday date string, or None when it is not a date."""
    try: d = date.fromisoformat(str(week))
    except ValueError: return None
    return f"Week of {d.day} {MONTHS[d.month - 1]} {d.year}"

def _human(d): return f"{d.day} {MONTHS[d.month - 1]} {d.year}"

def age(week, run_date=None):
    """{week, label, state, days, weeks_old, banner}. banner is None for a current brief, else one plain sentence to show above it."""
    run_date = run_date or today()
    try: start = date.fromisoformat(str(week))
    except ValueError:
        return {"week": week, "label": None, "state": "unknown", "days": None, "weeks_old": None,
                "banner": "The brief has no readable week, so its age is not available. Do not treat it as this week's market."}
    days = (run_date - start).days; lab = label(week)
    if days < -EARLY_DAYS:
        st, ban, wk = "future", f"This brief is dated for the week of {_human(start)}, which has not started yet (today is {_human(run_date)}). Check its date before you use it.", 0
    elif days >= 7:
        wk = days // 7
        st, ban = "old", f"Out of date: this brief is for the week of {_human(start)}, {wk} week{'s' if wk != 1 else ''} before today ({_human(run_date)}). Do not treat it as this week's market."
    else:
        st, ban, wk = "current", None, 0
    return {"week": str(week), "label": lab, "state": st, "days": days, "weeks_old": wk, "banner": ban}

def heading(week, run_date=None):
    """What a page calls the brief: 'This week's market brief' only when it is current, else its own week label."""
    a = age(week, run_date)
    if a["state"] == "current": return "This week's market brief"
    return f"Market brief, {(a['label'] or 'week not available').replace('Week of', 'week of')}"

def phrase(week, run_date=None):
    """'this week's brief' for a current brief, else 'the brief for the week of 5 October 2026': what running text calls the brief."""
    a = age(week, run_date)
    if a["state"] == "current": return "this week's brief"
    return f"the brief for the {a['label'].replace('Week of', 'week of')}" if a["label"] else "the brief (its week is not available)"

def fyi_title(week, default, run_date=None):
    """The 'for your information' heading: the default only for a current brief, else it names the brief's own week."""
    a = age(week, run_date)
    return default if a["state"] == "current" else f"For your information: the market in the {a['label'].replace('Week of', 'week of')}" if a["label"] else "For your information: the market (week not available)"

# ---- the status file fetch_brief writes ----

def write_status(result, week=None, reason="", inbox_week=None, copied=False, source=None):
    """result: used | checked | refused | problem | not_connected | no_week. Written on every fetch_brief exit."""
    rec = {"schema": "csm.brief_status/1", "run_date": today().isoformat(), "result": result, "week": week, "age": age(week) if week else None,
           "reason": reason, "copied": copied, "source": source, "inbox_week_kept": inbox_week}
    dest = ROOT / STATUS; dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8"); return rec

def read_status():
    try: s = load_json(STATUS)
    except (ValueError, OSError): return None
    return s if isinstance(s, dict) else None

def blocked_reason(inbox_week=None):
    """None, or the reason the brief in the inbox must not be used: the newest week was refused (or had a problem) and the inbox still
    holds an older one. A different week in the inbox than the one the status recorded means someone replaced it: not blocked."""
    s = read_status()
    if not s or s.get("result") not in ("refused", "problem"): return None
    if inbox_week is None:
        w = None
        try: w = (load_json(f"{brief_inbox()}/brief/week.json") or {}).get("week")
        except (ValueError, OSError): pass
        inbox_week = w
    if inbox_week and inbox_week != s.get("inbox_week_kept"): return None      # put there after the refusal (also into an inbox that was empty)
    held = f" The brief still in the inbox is for {label(inbox_week).replace('Week of', 'the week of') if label(inbox_week) else 'an earlier week'} and is not used in its place." if inbox_week else ""
    return f"this week's brief (week {s.get('week')}) was refused: {(s.get('reason') or 'no detail').rstrip('.')}.{held}"

# ---- is the brief switched on at all? ----

def brief_active(market=None):
    """(True, "") when at least one competitor website or feed is configured in config/market.json, else (False, why).
    No competitor website means the sweep has nothing to read: the brief is not active, and says so."""
    mk = market if market is not None else (load_json("config/market.json") or {})
    srcs = [s for v in mk.get("vendors") or [] for s in v.get("sources") or []]
    srcs += [s for p in mk.get("publications") or [] for s in p.get("sources") or []]
    if srcs: return True, ""
    names = [v.get("name") for v in mk.get("vendors") or [] if v.get("name")]
    who = f" for {', '.join(names[:5])}" if names else ""
    return False, f"brief not active: no competitor website is set{who}. Add one for each competitor you want watched (set-up proposes likely addresses for you to confirm)."

def propose_sites(names):
    """Likely addresses for each competitor name, for the CSM to confirm. A guess from the name alone: nothing is fetched and nothing is
    stored until the CSM says yes. [{name, candidates: [https://...], confirmed: False, note}]"""
    out = []
    for n in names:
        slug = re.sub(r"[^a-z0-9]", "", str(n).lower())
        if not slug: continue
        out.append({"name": n, "candidates": [f"https://{slug}.com", f"https://www.{slug}.com", f"https://{slug}.io"], "confirmed": False,
                    "note": "a guess from the name: ask the CSM 'is it " + f"{slug}.com?' before it is used"})
    return out

def sites_text(names):
    """The proposals as lines the assistant shows to the CSM. Guesses from the name alone, marked as such; nothing is fetched or stored."""
    props = propose_sites(names)
    if not props: return "no competitor names given: nothing to propose. Ask the CSM for the competitors first."
    out = ["Proposed websites (guesses from the name, not checked, nothing fetched or stored; each needs the CSM's yes):"]
    for i, p in enumerate(props, 1):
        out.append(f"  {i}. {p['name']}: " + " or ".join(p["candidates"][:2]) + f" (also possible: {p['candidates'][2]})  [proposed by claude, unconfirmed]")
    out.append("Ask about each one: keep, change or drop. The CSM's own address wins. With none confirmed the brief stays 'not active' and says so.")
    return "\n".join(out)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "sites":
        names = sys.argv[2:] or [c.get("name") for c in (load_json("config/company.json") or {}).get("competitors") or [] if c.get("name")]
        print(sites_text(names)); sys.exit(0)
    w = sys.argv[sys.argv.index("--week") + 1] if "--week" in sys.argv else (load_json(f"{brief_inbox()}/brief/week.json") or {}).get("week")
    a = age(w); print(f"{a['label']}: {a['state']}" + (f". {a['banner']}" if a["banner"] else ""))
    ok, why = brief_active()
    if not ok: print(why)

"""Facts for a business-review deck (WP2 of the deck plan): success-plan objectives, monthly series, a support summary by category.

Called last by draft_lib.fact_sheet, so no earlier fact id changes. Every fact is a plain statement of the record, never a slide sentence; the
engagement-drafter picks which to cite and words the slide itself. Nothing is computed here that a script upstream has not already computed:
  success plan  data/accounts/<id>.json success_plan (overdue: data/metrics/<id>.json success_plan_overdue, computed by compute_metrics.py)
  monthly       data/trends/<id>.json series.<key>.monthly (compute_trends.py), the snapshot count from the same series
  support       scripts/cluster_tickets.py (the labelled tickets of the last 90 days)
A missing column or source reads "not available"; too few snapshots read "not assessed: <n> snapshots". Which facts a customer may see is set per fact (customer_safe).
"""
from datetime import date
from common import ROOT, company, vocab, usage_settings, active_in, load_json, parse_date
import cluster_tickets

DONE = ("achieved", "complete", "completed", "closed")
SAFE_STATUS = DONE + ("on track",)      # wording a customer would use about their own plan; anything else (at risk, off track, blocked ...) is the CSM's read

def _fmt(d):
    d = d if hasattr(d, "toordinal") else parse_date(d)
    return f"{d.day} {d.strftime('%B')} {d.year}" if d else ""

def _month(m): return date(int(m[:4]), int(m[5:7]), 1).strftime("%B %Y")

def _val(v, pct):
    if pct: return (f"{v:.1f}" if isinstance(v, (int, float)) else str(v)) + "%"
    return str(int(v)) if isinstance(v, float) and v == int(v) else str(v)

def success_plan_facts(aid, a, m, day, add):
    sp = a.get("success_plan"); src = f"data/accounts/{aid}.json success_plan"
    if sp is None:
        add("Success plan: not available (no success-plan export; this does not mean there is no plan)", src, safe=False,
            why="a missing source is not the same as no plan: say 'not checked' to the CSM, never 'none'", kind="success_plan", plan="not_available"); return
    if not sp:
        add(f"Success plan: no objectives on record for this account (as of {_fmt(day)})", src, safe=False,
            why="a negative claim about the account's plan: for the CSM's preparation, not for the customer", kind="success_plan", plan="empty"); return
    overdue = set(m.get("success_plan_overdue") or []); has_owner = any("owner" in o for o in sp)
    for i, o in enumerate(sp, 1):
        name = (o.get("objective") or "").strip() or "objective not available"
        due = _fmt(o.get("due_date")) or "not available"
        meta = {"kind": "success_objective", "objective_no": i, "objective": name}
        add(f"Success-plan objective {i} of {len(sp)}: {name}. Measure: {o.get('metric') or 'not available'}. Target: {o.get('target') or 'not available'}. Due: {due}.", src, **meta)
        status = (o.get("status") or "").strip()
        late = o.get("objective") in overdue and o.get("objective") is not None
        text = f"Success-plan objective {i} ({name}): status {status or 'not available'} in the export" + (f"; past its due date ({due}) and not closed, per the metrics" if late else "")
        ok = status.lower() in SAFE_STATUS and not late
        add(text, src, safe=ok, why="" if ok else "the plan's status wording or a missed date is the CSM's read of the plan: discuss it with the customer, never print it as a verdict",
            kind="success_status", objective_no=i)
        owner = (o.get("owner") or "").strip()
        add(f"Success-plan objective {i} ({name}): owner {owner or ('not available' if has_owner else 'not available (the export has no owner column)')}", src, safe=False,
            why="a person's name from the CS platform: for the CSM's preparation; name an owner to the customer only after the CSM confirms who it is", kind="success_owner", objective_no=i)

def monthly_facts(aid, a, m, tr, cfg, add, facts):
    V = vocab(cfg); src = f"data/trends/{aid}.json"
    def cur_safe(suffix):
        f = next((f for f in facts if str(f["source"]).endswith(suffix)), None)
        return f["customer_safe"] if f else True
    if not isinstance(tr, dict):
        add("Monthly series: not available (no trend file for this account: run scripts/compute_trends.py)", src, safe=False, why="a missing source", kind="monthly", trend_key="all"); return
    series = tr.get("series") or {}
    volume_only = (cfg.get("usage") or {}).get("value_basis") == "volume"
    items = [("activation_pct", V.Live_share, True, "snapshots", cur_safe("activation_pct"), ""),
             ("active_30d_pct", (f"The share of licensed {V.units} active {active_in()} (derived)" if m.get("active_30d_basis") else f"The share of {V.live_word} {V.units} active {active_in()}"), True, "snapshots", cur_safe("active_30d_pct"), "")]
    if volume_only:      # a company priced on volume has no seat counts: say so once per series, never an empty 'not assessed'
        for key, label, *_ in items:
            add(f"{label} by month: not applicable (this company is priced on usage volume, not on a count of {V.units})", f"{src} series.{key}", safe=False, why="not a figure", kind="monthly", trend_key=key, applicable=False)
        items = []
    if "usage_volume" in series: items.append(("usage_volume", f"Usage volume ({usage_settings(cfg)['unit']})", False, "snapshots", True, ""))
    items.append(("tickets_opened", "Support tickets opened", False, "periods", False, "internal support count"))
    for key, label, pct, noun, safe, why in items:
        sr = series.get(key)
        if not isinstance(sr, dict):
            add(f"{label} by month: not available (the trend file has no {key} series)", f"{src} series.{key}", safe=False, why="a missing source", kind="monthly", trend_key=key); continue
        n = sr.get("points") or 0
        if sr.get("status") != "assessed" or not sr.get("monthly"):
            add(f"{label}{'' if key == 'tickets_opened' else ' by month'}: not assessed: {n} {noun if n != 1 else noun.rstrip('s')} ({str(sr.get('status') or '').replace('not assessed: ', '') or 'no reading'})", f"{src} series.{key}",
                safe=False, why="not assessed: no figure to show", kind="monthly", trend_key=key, assessed=False, points=n); continue
        if safe and sr.get("customer_safe") is False: safe, why = False, sr.get("not_safe_because") or "the trend script marks it not customer-safe"
        if not safe and not why: why = "the matching current figure is not customer-safe"
        rows = sr["monthly"]; per = key == "tickets_opened"
        parts = "; ".join((f"the 30 days to {_fmt(r['date'])}: " if per else f"{_month(r['month'])}: ") + f"{_val(r['value'], pct)}" + ("" if per else f" (on {_fmt(r['date'])})") for r in rows)
        text = (f"{label}, {'one count per 30-day period' if per else 'latest reading in each month'}: {parts}. {n} {noun} over {sr.get('span_days')} days."
                + (" The record has gaps." if sr.get("gaps") else "") + (" Built from daily uploads." if (sr.get("origin") or {}).get("snapshot") else ""))
        add(text, f"{src} series.{key}.monthly", safe=safe, why=why, kind="monthly", trend_key=key, assessed=True, points=n, label=sr.get("label", "derived"))

def support_facts(aid, a, cfg, day, now, add):
    src = "scripts/cluster_tickets.py"
    if a.get("tickets") is None:
        add("Support summary: not available (no ticket export)", f"data/accounts/{aid}.json tickets", safe=False, why="a missing source is not the same as no tickets", kind="support_summary", assessed=False); return
    names = cfg.get("ticket_category_names") or {}; mine = [c for c in cluster_tickets.recent_cases(now) if c.get("account_id") == aid]
    by = (cluster_tickets.clusters(now, cfg).get(aid) or {})
    win = cluster_tickets.WINDOW
    if not mine:
        add(f"Support summary: no tickets created in the last {win} days on record (as of {_fmt(day)})", src, safe=False, why="a negative claim about support: the export's coverage may be partial", kind="support_summary", assessed=True, total=0); return
    rows = sorted(by.items(), key=lambda kv: (-kv[1]["count"], kv[0])); labelled = sum(c["count"] for _, c in rows)
    left = len(mine) - labelled; guess = any(any(s.startswith("keyword") for s in c["label_sources"]) for _, c in rows)
    parts = "; ".join([f"{names.get(cat, cat.replace('_', ' '))} {c['count']}" for cat, c in rows] + ([f"not yet categorised {left}"] if left else []))
    text = f"Support tickets created in the last {win} days by category: {parts}. {len(mine)} in all, as of {_fmt(day)}."
    if guess: text += " Some categories are keyword guesses the expansion-scout has not yet confirmed (derived)."
    ok = not guess and not left
    add(text, f"{src} (labels: signals/expansion/{day}.ticket_labels.json)", safe=ok,
        why="" if ok else "some tickets have a keyword guess or no category yet: the counts may move once the scout has read them", kind="support_summary", assessed=True, total=len(mine),
        categories={cat: c["count"] for cat, c in rows}, **({"label": "derived"} if guess else {}))

def add_review_facts(aid, a, m, tr, day, now, add, facts):
    cfg = company() or {}
    for fn, args in ((success_plan_facts, (aid, a, m, day, add)), (monthly_facts, (aid, a, m, tr, cfg, add, facts)), (support_facts, (aid, a, cfg, day, now, add))):
        try: fn(*args)
        except Exception as e:      # one family failing never breaks the sheet; it says so
            add(f"{fn.__name__.replace('_facts', '').replace('_', ' ').capitalize()} facts: not available ({type(e).__name__})", "scripts/review_facts.py", safe=False, why="the fact family could not be built", kind="review_error")

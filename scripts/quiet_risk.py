#!/usr/bin/env python3
"""Quiet-risk indicators (docs/GREEN_CHURN.md section 2): Q-01 to Q-12, the signs of a green account going quiet, and (section 7) five shadow signs
Q-13 to Q-17 that are computed with evidence but not counted until promoted.

A watch overlay, never a status change. Every indicator is computed here from data/accounts, data/metrics and (for the active share, Q-07,
and the health score, Q-10) the history store, read the way win_triggers.py reads it (the store when history is on and the account has a
file, else the account record). A missing or unreadable field is "not assessed: <field>", never a fire and never a crash. The run date
is today() (the pinned date in the dummy profile), never the system clock.

Writes signals/quiet/<date>.candidates.jsonl (one candidate per fired indicator, kind "watch", severity "info") and one summary per account
in data/metrics/quiet/<account>.json: points, families, fired, not_assessed, account age, would_watch (points, families and age only: whether
the account is green is decided later by health_status.py) and why_not.

Shadow signs (Q-13 sponsor departed, Q-14 seats going dark, Q-15 admins stopped changing things, Q-16 paying late, Q-17 contract exposure): each
needs a field today's exports may not carry; without it the sign is "not assessed: <field>" (in the summary's shadow_not_assessed). A shadow sign that
fires is written to the summary under shadow_fired and shadow_signals (candidate-shaped rows, "shadow": true), never to the candidates file, and never
counted in points, families or would_watch. Q-17 is a modifier: it fires only when a sign from another area already exists.
--count-shadow Q-13,Q-14 (or all) counts the named shadow signs as if promoted (the replay uses it): they are then written as candidates and counted.
A sign is also counted when it is left out of quiet.shadow in config/history.json.

Usage: python3 scripts/quiet_risk.py [--account <id>] [--accounts DIR] [--metrics DIR] [--out FILE] [--count-shadow Q-13,Q-14|all]
With --account the candidates file is not overwritten (only with an explicit --out); the account's summary is written.
"""
import json, sys
from collections import Counter
from functools import lru_cache
from datetime import timedelta
from pathlib import Path
from common import label_evidence, ROOT, company, today, parse_date, load_json, num, vocab, usage_settings
from common import plural as count_noun
from compute_trends import store_root, history_on, raw_from_store, raw_from_record

V = vocab()

DEFAULTS = {"min_points": 6, "min_families": 2, "min_account_days": 120, "per_day": 3, "cooldown_days": 45,
            "contact_recent_days": 90, "sponsor_quiet_days": 120, "support_prior_min": 3, "support_quiet_days": 90, "support_prior_days": 365,
            "nps_stale_days": 365, "two_way_quiet_days": 60, "active_fall_points": 10, "flat_within": 2.0, "active_window_days": 91,
            "active_min_span_days": 28, "active_min_seats": 20, "min_licensed_units": 10, "family_cap": 4, "core_unused_min": 2, "renewal_floor_days": 120, "renewal_lead_days": 240,
            "health_slide_points": 10, "health_window_days": 120, "health_green_line": 75,
            "sponsor_left_days": 180, "active_7d_fall_points": 10, "current_version_min": 60, "admin_drop_ratio": 0.3, "admin_prior_min": 5, "invoice_overdue_days": 30,
            "count_no_success_plan": False, "q12_needs_text": True, "invoice_late_paid_days": 15, "admin_prior_days": 90, "admin_prior_tolerance_days": 20, "shadow": ["Q-13", "Q-14", "Q-15", "Q-16", "Q-17"]}
POINTS = {"Q-01": 3, "Q-02": 3, "Q-03": 2, "Q-04": 2, "Q-05": 2, "Q-06": 2, "Q-07": 3, "Q-08": 2, "Q-09": 3, "Q-10": 2, "Q-11": 2, "Q-12": 2,
          "Q-13": 3, "Q-14": 3, "Q-15": 2, "Q-16": 3, "Q-17": 1}
FAMILY = {"Q-01": "relationship", "Q-02": "relationship", "Q-03": "relationship", "Q-04": "engagement", "Q-05": "engagement", "Q-06": "engagement",
          "Q-07": "usage", "Q-08": "usage", "Q-09": "commercial", "Q-10": "commercial", "Q-11": "commercial", "Q-12": "commercial",
          "Q-13": "relationship", "Q-14": "usage", "Q-15": "usage", "Q-16": "commercial", "Q-17": "commercial"}
IDS = [f"Q-{i:02d}" for i in range(1, 13)]                  # counted today
SHADOW_IDS = ["Q-13", "Q-14", "Q-15", "Q-16", "Q-17"]       # computed in shadow (docs/GREEN_CHURN.md section 7)
LEFT_WORDS = ("left", "inactive", "no longer at company", "departed", "former", "gone")
SENIOR = ("economic buyer", "executive sponsor")
NPS_DATE_FIELDS = ("nps_date", "nps_survey_date")
KNOWN_ROLES = {"economic buyer": "Economic Buyer", "executive sponsor": "Executive Sponsor", "champion": "Champion", "admin": "Admin", "technical contact": "Technical Contact"}
CLIMB_WINS, CLIMB_TRENDS = ("W-01", "W-02", "W-06"), ("T-02", "T-08")
_detail = {}        # dated facts the fact sheet formats (days figures computed here, never by a drafter): filled by the indicators of the account being evaluated

def quiet_config():
    q = (load_json("config/history.json") or {}).get("quiet") or {}
    q = dict(q)
    if "min_fleet_seats" in q: q.setdefault("min_licensed_units", q.pop("min_fleet_seats"))      # the older key name is still read
    return {**DEFAULTS, **{k: v for k, v in q.items() if k != "points"}}, {**POINTS, **{k: v for k, v in (q.get("points") or {}).items() if k in POINTS}}

def arg(flag, default):
    p = sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv and sys.argv.index(flag) + 1 < len(sys.argv) else default
    return None if p is None else (Path(p) if Path(p).is_absolute() else ROOT / p)

def parse_promote():
    """--count-shadow Q-13,Q-14 | all -> the shadow ids to count as if promoted; a name that is not a shadow sign stops the run."""
    if "--count-shadow" not in sys.argv: return ()
    i = sys.argv.index("--count-shadow")
    v = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
    ids = SHADOW_IDS if v.strip().lower() == "all" else [x.strip().upper() for x in v.split(",") if x.strip()]
    bad = [x for x in ids if x not in SHADOW_IDS]
    if bad or not ids: sys.exit(f"STOP: --count-shadow takes all or a list from {', '.join(SHADOW_IDS)} (got {v or 'nothing'})")
    return tuple(ids)

def lst(x):
    return [i for i in x if isinstance(i, dict)] if isinstance(x, list) else None

def cname(c):
    n = " ".join(str(c.get(k) or "").strip() for k in ("first_name", "last_name")).strip()
    return n or str(c.get("email") or "an unnamed contact")

def crid(c):
    return str(c.get("email") or cname(c))

def role(c):
    return " ".join(str(c.get("role") or "").split()).lower()

def nrole(c):
    """The role as shown: spacing collapsed, case normalised for the known roles ("economic  BUYER" -> "Economic Buyer")."""
    r = " ".join(str(c.get("role") or "").split())
    return KNOWN_ROLES.get(r.lower(), r)

def longdate(d):
    return f"{d.day} {d.strftime('%B %Y')}"

def contacts(a):
    """The account's contacts, one per email (case-insensitive; the newest last_activity wins); None when the list is missing. Contacts without an email are kept as they are."""
    cs = lst(a.get("contacts"))
    if cs is None: return None
    out, at = [], {}
    for x in cs:
        e = str(x.get("email") or "").strip().lower()
        if not e: out.append(x); continue
        if e in at:
            dp, dx = parse_date(out[at[e]].get("last_activity")), parse_date(x.get("last_activity"))
            if dx and (not dp or dx > dp): out[at[e]] = x
            continue
        at[e] = len(out); out.append(x)
    _detail["_merged"] = len(cs) - len(out)
    return out

def after_run(cs, now):
    return [x for x in cs if (parse_date(x.get("last_activity")) or now) > now]

def future_na(fut):
    """A fire that would not survive counting the future-dated contact(s) as recently active is not assessed: a date after the run date is bad data, not silence."""
    return "na", "contact date after the run date (" + ", ".join(cname(x) for x in fut) + ")", None

@lru_cache(maxsize=None)
def _rows_by_account(folder, day, reviewed_first):
    """{account_id: [rows not dismissed]} from signals/<folder>/<day>.jsonl (reviewed) when asked and present, else the candidates file."""
    names = ([f"{day}.jsonl"] if reviewed_first else []) + [f"{day}.candidates.jsonl"]
    out = {}
    for n in names:
        p = ROOT / "signals" / folder / n
        if p.is_file():
            for l in p.read_text(encoding="utf-8").splitlines():
                try: r = json.loads(l)
                except ValueError: continue
                if isinstance(r, dict) and r.get("status") != "dismissed": out.setdefault(r.get("account_id"), []).append(r)
            break
    return out

def todays(folder, aid, now, reviewed_first=True):
    return _rows_by_account(folder, now.isoformat(), reviewed_first).get(aid, [])

def active(c):
    return str(c.get("status") or "").strip().lower() == "active"

def contact_dates(contacts, now):
    """[(contact, date)] for contacts with a usable last_activity. A future date is not usable (not assessed for that contact)."""
    out = []
    for c in contacts:
        d = parse_date(c.get("last_activity"))
        if d and d <= now: out.append((c, d))
    return out

def units_on_record(m):
    """Units on record: activated, else licensed; None when neither is known (then the account's size never blocks an indicator)."""
    for k in ("activated", "licensed"):
        v = num(m.get(k))
        if v is not None: return v
    return None

def small_account(m, c):
    f = units_on_record(m)
    return f if f is not None and f < c["min_licensed_units"] else None

def has_gainsight(g):
    """A Gainsight record is a source only when it holds something besides the account key: a split Salesforce pair has no Gainsight at all."""
    return isinstance(g, dict) and any(v not in (None, "") for k, v in g.items() if k not in ("gsid", "account_id", "sfdc_account_id"))

def ev(source, rid, d, quote):
    return {"source": source, "record_id": str(rid), "date": d.isoformat() if hasattr(d, "isoformat") else str(d), "quote": quote[:200]}

def raw_for(a, now):
    sf = store_root() / "accounts" / f"{a['account_id']}.json"
    if history_on() and sf.is_file():
        try: return raw_from_store(json.loads(sf.read_text(encoding="utf-8")))
        except (ValueError, KeyError, TypeError): pass
    return raw_from_record(a, now)

def tel_extra_rows(a):
    """[{date, activated, checked, os, admin}] from the account record's telemetry history, filled in from the history store's points of the same date
    (the store wins) when history is on. A field the export did not carry is None on every row."""
    by = {}
    def take(rows):
        for r in rows or []:
            if not isinstance(r, dict): continue
            d = parse_date(r.get("date"))
            if not d: continue
            x = by.setdefault(d, {"date": d, "activated": None, "checked": None, "os": None, "admin": None})
            for k, f in (("activated", "activated"), ("checked", "active_7d"), ("os", "current_version_pct"), ("admin", "admin_changes_30d")):
                v = num(r.get(f))
                if v is not None: x[k] = v
    take((a.get("telemetry") or {}).get("history") if isinstance(a.get("telemetry"), dict) else None)
    try:
        sf = store_root() / "accounts" / f"{a['account_id']}.json"
        if history_on() and sf.is_file(): take(((json.loads(sf.read_text(encoding="utf-8")).get("series") or {}).get("telemetry")))
    except (ValueError, KeyError, TypeError, OSError): pass
    return sorted(by.values(), key=lambda r: r["date"])

# ---- the twelve indicators: each returns ("fire", summary, evidence) | ("no", None, None) | ("na", field, None) ----------------------------
def q01(a, m, raw, now, c):
    cs = contacts(a)
    if not cs: return "na", "contacts", None
    if small_account(m, c) is not None: return "na", f"under {c['min_licensed_units']} {V.units} (single-threaded by size)", None
    dated = contact_dates(cs, now)
    if not dated: return "na", "contacts[].last_activity", None
    recent = [(x, d) for x, d in dated if active(x) and (now - d).days <= c["contact_recent_days"]]
    if len(recent) > 1: return "no", None, None
    evd = [ev("salesforce", crid(x), d, f"{cname(x)} ({nrole(x) or 'role blank'}), Active, last activity {d.isoformat()}") for x, d in recent]
    fut = after_run(cs, now)
    if len(recent) + sum(1 for x in fut if active(x)) > 1: return future_na(fut)     # counting them as recent would stop the fire
    note = (f" {len(fut)} contact's date is after the run date and was not counted." if len(fut) == 1 else f" {len(fut)} contacts' dates are after the run date and were not counted.") if fut else ""
    if not evd:
        d, x = max(((d, x) for x, d in dated), key=lambda t: t[0])
        evd = [ev("salesforce", crid(x), d, f"newest contact activity: {cname(x)}, {d.isoformat()}")]
    if len(cs) <= 1:     # one fact, one indicator: Q-02 is not counted separately (see evaluate)
        sen = any(role(x) in SENIOR for x in cs)
        return "fire", f"One contact on record ({nrole(cs[0]).lower() or 'role blank'}) and " + ("it is the only senior contact." if sen else "no Economic Buyer or Executive Sponsor.") + note, evd
    return "fire", f"At most one Active contact has had activity in the last {c['contact_recent_days']} days ({len(recent)} of {len(cs)} contacts)." + note, evd

def q02(a, m, raw, now, c):
    cs = contacts(a)
    if not cs: return "na", "contacts", None
    if small_account(m, c) is not None: return "na", f"under {c['min_licensed_units']} {V.units} (single-threaded by size)", None
    sen = [x for x in cs if role(x) in SENIOR]
    if sen and not contact_dates(sen, now): return "na", "contacts[].last_activity (Economic Buyer / Executive Sponsor)", None
    if not sen and not any(str(x.get("role") or "").strip() for x in cs): return "na", "contacts[].role (all blank)", None
    recent = [(x, d) for x, d in contact_dates(sen, now) if (now - d).days <= c["sponsor_quiet_days"]]
    if recent: return "no", None, None
    fut = after_run(sen, now)
    if fut: return future_na(fut)       # a future-dated senior contact counted as recent would stop the fire
    if not sen:
        _detail["Q-02"] = {"senior": [], "contacts_on_record": len(cs)}
        return "fire", f"No Economic Buyer or Executive Sponsor is on record ({len(cs)} contacts).", [ev("salesforce", a["account_id"], now, f"{len(cs)} contacts, none with role Economic Buyer or Executive Sponsor")]
    dsen = sorted(contact_dates(sen, now), key=lambda t: t[1], reverse=True)
    evd = [ev("salesforce", crid(x), d, f"{cname(x)} ({nrole(x)}), last in touch {d.isoformat()} ({(now - d).days} days ago)") for x, d in dsen]
    _detail["Q-02"] = {"senior": [{"name": cname(x), "role": nrole(x), "last_activity": d.isoformat(), "days_ago": (now - d).days} for x, d in dsen]}
    said = "; ".join(f"{cname(x)} ({nrole(x)}) was last in touch on {longdate(d)} ({(now - d).days} days ago)" for x, d in dsen[:2])
    return "fire", f"No Economic Buyer or Executive Sponsor has had activity in the last {c['sponsor_quiet_days']} days: {said}.", evd

def q03(a, m, raw, now, c):
    ca = num(m.get("trained_admins")) if m.get("trained_admins") is not None else num((a.get("gainsight") or {}).get("trained_admins"))
    if ca is None: return "na", "trained_admins", None
    cs = contacts(a)
    if cs is None: return "na", "contacts", None
    if small_account(m, c) is not None: return "na", f"under {c['min_licensed_units']} {V.units}", None
    if ca > 0 or any(active(x) and role(x) == "admin" for x in cs): return "no", None, None
    return "fire", "No trained admin and no Active contact with the role Admin.", [ev("gainsight", a["account_id"], now, "trained_admins 0; no Active Admin contact")]

def q04(a, m, raw, now, c):
    if not raw.get("tickets_known"): return "na", "tickets", None
    ds = sorted((t["created"], t.get("id")) for t in raw["tickets"] if t.get("created") and t["created"] <= now)
    recent = [x for x in ds if (now - x[0]).days <= c["support_quiet_days"]]
    prior = [x for x in ds if c["support_quiet_days"] < (now - x[0]).days <= c["support_prior_days"]]
    if recent or len(prior) < c["support_prior_min"]: return "no", None, None
    d, tid = prior[-1]
    _detail["Q-04"] = {"last_ticket_date": d.isoformat(), "last_ticket_days_ago": (now - d).days, "prior_count": len(prior), "quiet_days": c["support_quiet_days"], "prior_days": c["support_prior_days"]}
    return "fire", f"No ticket in the last {c['support_quiet_days']} days (the last was on {longdate(d)}, {(now - d).days} days ago); {len(prior)} in the {c['support_prior_days'] - c['support_quiet_days']} days before.", \
        [ev("case", tid, d, f"newest ticket {d.isoformat()}; {len(prior)} tickets in days {c['support_quiet_days'] + 1} to {c['support_prior_days']}")]

def q05(a, m, raw, now, c):
    g = a.get("gainsight")
    if not has_gainsight(g): return "na", "gainsight (no Gainsight record for this account)", None
    if "nps" not in g: return "na", "nps (no NPS column in the export: not assessed)", None      # a blank is 'no response'; no column is 'not given'
    nps = num(g.get("nps"))
    if nps is None: return "fire", "No NPS response on record.", [ev("gainsight", a["account_id"], now, "nps blank in the Gainsight record")]
    d = next((parse_date(g.get(k)) for k in NPS_DATE_FIELDS if parse_date(g.get(k))), None)
    if d is None or d > now: return "na", "nps_date (the response date is not in the export)", None
    if (now - d).days <= c["nps_stale_days"]: return "no", None, None
    return "fire", f"The latest NPS response is more than {c['nps_stale_days']} days old.", [ev("gainsight", a["account_id"], d, f"latest NPS {int(nps) if nps == int(nps) else nps} dated {d.isoformat()}")]

def q06(a, m, raw, now, c):
    cs = contacts(a)
    if not cs: return "na", "contacts", None
    dated = contact_dates(cs, now)
    if not dated: return "na", "contacts[].last_activity", None
    x, d = max(dated, key=lambda t: t[1])
    if (now - d).days <= c["two_way_quiet_days"]: return "no", None, None
    fut = after_run(cs, now)
    if fut: return future_na(fut)       # a future-dated contact counted as recent would be the newest and stop the fire
    _detail["Q-06"] = {"name": cname(x), "role": nrole(x), "last_activity": d.isoformat(), "days_ago": (now - d).days}
    return "fire", f"The newest contact activity is more than {c['two_way_quiet_days']} days old ({longdate(d)}, {(now - d).days} days ago).", [ev("salesforce", crid(x), d, f"newest last_activity across {len(cs)} contacts: {cname(x)}, {d.isoformat()}")]

def q07(a, m, raw, now, c):
    rows = sorted((r for r in raw["tel"] if r["date"] and r["date"] <= now and (now - r["date"]).days <= c["active_window_days"]
                   and r.get("activated") and r.get("active") is not None and r.get("licensed")), key=lambda r: r["date"])
    if len(rows) < 2: return "na", f"telemetry history (two readings with {V.live_word}, active and licensed in the window)", None
    f, l = rows[0], rows[-1]
    if (l["date"] - f["date"]).days < c["active_min_span_days"]: return "na", "telemetry history (readings span under the minimum days)", None
    if min(f["activated"], l["activated"]) < c["active_min_seats"]: return "na", f"under {c['active_min_seats']} {V.live_word} {V.units}", None
    share = lambda r: round(100 * r["active"] / r["activated"], 1)
    enr = lambda r: round(100 * r["activated"] / r["licensed"], 1)
    fall, move = round(share(f) - share(l), 1), round(abs(enr(l) - enr(f)), 1)
    if fall < c["active_fall_points"] or move >= c["flat_within"]: return "no", None, None
    _detail["Q-07"] = {"first": {"date": f["date"].isoformat(), "share": share(f), "active": int(f["active"]), "activated": int(f["activated"])},
                       "last": {"date": l["date"].isoformat(), "share": share(l), "active": int(l["active"]), "activated": int(l["activated"])}, "fall_points": fall, "activation_moved_points": move}
    return "fire", f"Active share of {V.live_word} {V.units} fell {fall} points ({share(f)}% on {longdate(f['date'])} to {share(l)}% on {longdate(l['date'])}) while {V.live_share} moved {move} points.", \
        [ev("telemetry", a["account_id"], r["date"], f"active {int(r['active'])} of {int(r['activated'])} {V.live_word} ({share(r)}%), {V.live_share} {enr(r)}%") for r in (f, l)]

def q08(a, m, raw, now, c):
    nu, core = m.get("products_owned_not_used"), m.get("core_features_not_in_use")
    if small_account(m, c) is not None: return "na", f"under {c['min_licensed_units']} {V.units}", None
    if not isinstance(nu, list) and not isinstance(core, list): return "na", "products_owned_not_used and core_features_not_in_use", None
    nu, core = nu if isinstance(nu, list) else [], core if isinstance(core, list) else []
    asof = parse_date(m.get("as_of")) or now
    if nu: return "fire", f"A product owned is not used: {', '.join(map(str, nu))}.", [ev("telemetry", a["account_id"], asof, f"products owned but not used: {', '.join(map(str, nu))}")]
    if len(core) >= c["core_unused_min"]:
        return "fire", f"{len(core)} core features are not in use.", [ev("telemetry", a["account_id"], asof, f"core features not in use: {', '.join(map(str, core))}")]
    return "no", None, None

def q09(a, m, raw, now, c, fired):
    days = num(m.get("days_to_renewal"))
    if days is None: return "na", "renewal date", None
    if not (c["renewal_floor_days"] < days <= c["renewal_lead_days"]): return "no", None, None
    ops = lst(a.get("opportunities"))
    if ops is None: return "na", "opportunities", None
    if fired.get("Q-02") is None: return "na", "Q-02 not assessed", None
    if not fired["Q-02"] or any("renew" in str(o.get("type") or "").lower() and "lost" not in str(o.get("stage") or "").lower() for o in ops): return "no", None, None
    rd = (a.get("renewal") or {}).get("date"); rdd = parse_date(rd)
    asof = parse_date(m.get("as_of")); asof = asof if asof and asof <= now else now        # the record that shows the absence is dated by the export, never by the renewal
    _detail["Q-09"] = {"renewal_date": rdd.isoformat() if rdd else None, "days_to_renewal": int(days), "opportunities": len(ops), "no_renewal_opportunity": True, "records_as_of": asof.isoformat()}
    return "fire", f"Renewal{' on ' + longdate(rdd) if rdd else ''} is {int(days)} days away, no renewal opportunity is open, and no senior contact is active.", \
        [ev("salesforce", a["account_id"], asof, f"no renewal opportunity on record as of {asof.isoformat()}")]

def q10(a, m, raw, now, c):
    rows = sorted((r for r in raw["scores"] if r["date"] and r["date"] <= now and (now - r["date"]).days <= c["health_window_days"] and r.get("health") is not None), key=lambda r: r["date"])
    if len(rows) < 2: return "na", "health score history (two readings in the window)", None
    top = max(rows, key=lambda r: (r["health"], r["date"])); last = rows[-1]
    fall = round(top["health"] - last["health"], 1)
    if fall < c["health_slide_points"]: return "no", None, None
    g = lambda v: int(v) if v == int(v) else v
    gl = c.get("health_green_line")      # config quiet.health_green_line: the claim "still above the green line" is made only when the last reading is at or above it
    above = f", still above the green line of {g(gl)}" if isinstance(gl, (int, float)) and last["health"] >= gl else ""
    return "fire", f"Health score fell {g(fall)} points from its highest reading ({g(top['health'])}) in the last {c['health_window_days']} days{above}.", \
        [ev("gainsight", a["account_id"], r["date"], f"health score {g(r['health'])}") for r in (top, last)]

def q11(a, m, raw, now, c):
    n, od = m.get("success_plan_objectives"), m.get("success_plan_overdue")
    if n is None and not isinstance(od, list): return "na", "success_plan", None
    if n is not None and num(n) == 0 and c.get("count_no_success_plan"):
        return "fire", "No success-plan objective is on record.", [ev("gainsight", a["account_id"], now, "success plan has 0 objectives")]
    # WI-50: "no success plan" was on 31 of 36 accounts, so it told the CSM nothing about any one of them. It no longer counts here (a white-glove account
    # without a plan is A-08; an overdue objective below still fires). quiet.count_no_success_plan: true restores it.
    if isinstance(od, list) and od:
        names = [str(o.get("objective") or o.get("name") or o.get("id") or o) if isinstance(o, dict) else str(o) for o in od]
        due = next((parse_date(o.get("due_date")) for o in od if isinstance(o, dict) and parse_date(o.get("due_date"))), None) or now
        return "fire", f"{len(od)} success-plan objective(s) overdue.", [ev("gainsight", a["account_id"], due, f"overdue objective(s): {'; '.join(names)}")]
    return "no", None, None

def q12(a, m, raw, now, c):
    cp = a.get("competitors_present")
    if not isinstance(cp, list): return "na", "competitors_present", None
    cp = [str(x) for x in cp if str(x).strip()]
    if not cp: return "no", None, None
    if c.get("q12_needs_text", True):
        # WI-50: a competitor listed in the CRM was on 15 accounts and said nothing about the customer. It counts only when a call, ticket or note names it
        # (said by the customer side, not a place name); the CRM field alone is background.
        import keyword_hits
        try: hs = keyword_hits.hits_for(a, company(), keyword_hits.cases_by_account())
        except (Exception, SystemExit) as ex: return "na", f"the calls, tickets and notes could not be read ({type(ex).__name__}): Q-12 not assessed", None      # never a silent "no"
        named = [h for h in hs if h["group"] == "competitor" and h["speaker"] != "us" and not h.get("name_clash")]
        if not named: return "no", None, None
        h = named[0]; words = sorted({k for x in named for k in x["keywords"]})
        d = parse_date(h.get("date")) or now
        return "fire", f"A competitor is named in {h['source'].replace('csm_note', 'a CSM note').replace('tickets', 'a ticket').replace('transcript', 'a call')} {h['record_id']}: {', '.join(words)}.", \
            [ev(h["source"], h["record_id"], d if d <= now else now, h["quote"])]
    return "fire", f"A competitor is present on site: {', '.join(cp)}.", [ev("salesforce", a["account_id"], now, f"competitors_present: {', '.join(cp)}")]

# ---- the five shadow indicators (docs/GREEN_CHURN.md section 7) -----------------------------------------------------------------------------
def q13(a, m, raw, now, c):
    cs = contacts(a)
    if not cs: return "na", "contacts", None
    sen = [x for x in cs if role(x) in SENIOR]
    flagged = any(x.get("email_bounced") is not None for x in cs)
    left_any = any(str(x.get("status") or "").strip().lower() in LEFT_WORDS for x in sen)
    gone, undated, replaced, covered = [], [], [], []
    r04 = {str(e.get("record_id") or "").strip().lower() for r in todays("risk", a["account_id"], now) if r.get("trigger_id") == "R-04" for e in (r.get("evidence") or []) if isinstance(e, dict)}
    for x in sen:
        left, bounced = str(x.get("status") or "").strip().lower() in LEFT_WORDS, x.get("email_bounced") is True
        if not (left or bounced): continue
        bd, ld = parse_date(x.get("email_bounced_date")), parse_date(x.get("last_activity"))
        d = next((t for t in ((bd if bounced else None), ld) if t and t <= now), None)
        if d is None: undated.append(x); continue
        if (now - d).days > c["sponsor_left_days"]: continue
        if crid(x).strip().lower() in r04: covered.append(x); continue
        if any(y is not x and role(y) == role(x) and active(y) and y.get("email_bounced") is not True for y in cs): replaced.append(x); continue
        why = "email bounced" if bounced and not left else f"marked {str(x.get('status')).strip()}" + (", email bounced" if bounced else "")
        gone.append((x, d, why, bd if bounced and bd and bd <= now else None))
    if not gone:
        if covered: _detail["_aside"] = f"Q-13 set aside: R-04 open for {', '.join(cname(x) for x in covered)}"
        if covered or replaced: return "no", None, None
        if undated: return "na", "contacts[].last_activity (departed sponsor: no date to place it in the window)", None
        return ("no", None, None) if (flagged or left_any) else ("na", "contacts[].email_bounced", None)
    said = "; ".join(f"{cname(x)} ({nrole(x)}) {why}, dated {longdate(d)} ({(now - d).days} days ago)" for x, d, why, _ in gone[:2])
    ds = "the bounce date" if gone[0][3] else "the contact's last activity (the export has no departure date)"
    _detail["Q-13"] = {"contacts": [{"name": cname(x), "role": nrole(x), "status": x.get("status"), "email_bounced": x.get("email_bounced") is True, "date": d.isoformat(), "days_ago": (now - d).days} for x, d, _, _ in gone]}
    return "fire", f"An Economic Buyer or Executive Sponsor has gone, with no other Active contact in the role: {said}. The date is {ds}.", \
        [ev("salesforce", crid(x), d, f"{cname(x)} ({nrole(x)}) {why}; dated {d.isoformat()}") for x, d, why, _ in gone]

def q14_usage(a, m, c):
    """The usage-volume part of Q-14: usage over the latest 30-day window fell by at least the check-in fall line (active_7d_fall_points, read as a
    percentage) against the window before. Windows are added up by compute_metrics.py. None when there is no usage measure."""
    ch, u = m.get("usage_change_pct_30d"), usage_settings()["unit"]
    if ch is None or m.get("telemetry_stale"): return None
    if -ch < c["active_7d_fall_points"]: return ("no", None, None)
    g = lambda v: f"{v:,}" if isinstance(v, int) else v
    return ("part", f"{u} fell {abs(ch)}% ({g(m['usage_prev_30d'])} to {g(m['usage_30d'])}, {m.get('usage_window')})",
            [ev("telemetry", a["account_id"], m.get("usage_prev_as_of") or now_iso(m), f"{u} {g(m['usage_prev_30d'])} in the earlier window"),
             ev("telemetry", a["account_id"], m.get("usage_as_of") or now_iso(m), f"{u} {g(m['usage_30d'])} in the latest window")])

def now_iso(m): return m.get("as_of") or ""

def q14(a, m, raw, now, c):
    allr = tel_extra_rows(a)
    rows = [r for r in allr if r["date"] <= now and (now - r["date"]).days <= c["active_window_days"]]
    use = q14_usage(a, m, c)
    if not any(r["checked"] is not None for r in allr) and not any(r["os"] is not None for r in allr):
        if use is None: return "na", "telemetry.active_7d, telemetry.current_version_pct", None
        if use[0] == "no": return "no", None, None
        _detail["Q-14"] = {"usage": {"change_pct": m.get("usage_change_pct_30d"), "window": m.get("usage_window")}}
        return "fire", f"{V.Units} are going dark: {use[1]}.", use[2]
    ci = [r for r in rows if r["activated"] and r["checked"] is not None]
    osr = [r for r in rows if r["os"] is not None]
    span = lambda v: len(v) >= 2 and (v[-1]["date"] - v[0]["date"]).days >= c["active_min_span_days"]
    ok_ci, ok_os = span(ci), span(osr)
    if not ok_ci and not ok_os: return "na", "telemetry history (two readings of active_7d or current_version_pct, far enough apart, in the window)", None
    f = units_on_record(m)
    if ok_ci and min(ci[0]["activated"], ci[-1]["activated"]) < c["active_min_seats"]: ok_ci = False
    if f is not None and f < c["active_min_seats"]: ok_ci = ok_os = False
    if not ok_ci and not ok_os: return "na", f"under {c['active_min_seats']} {V.live_word} {V.units}", None
    share = lambda r: round(100 * r["checked"] / r["activated"], 1)
    g = lambda v: int(v) if v == int(v) else v
    parts, evd, det = [], [], {}
    if ok_ci:
        fa, la = ci[0], ci[-1]; fall = round(share(fa) - share(la), 1)
        if fall >= c["active_7d_fall_points"]:
            parts.append(f"the share of {V.live_word} {V.units} that logged in within 7 days fell {g(fall)} points ({share(fa)}% on {longdate(fa['date'])} to {share(la)}% on {longdate(la['date'])})")
            evd += [ev("telemetry", a["account_id"], r["date"], f"logged in within 7 days: {g(r['checked'])} of {g(r['activated'])} {V.live_word} ({share(r)}%)") for r in (fa, la)]
            det["checkin"] = {"first_date": fa["date"].isoformat(), "first_share": share(fa), "last_date": la["date"].isoformat(), "last_share": share(la), "fall_points": fall}
    if ok_os:
        fo, lo = osr[0], osr[-1]; fall = round(fo["os"] - lo["os"], 1)
        if lo["os"] < c["current_version_min"] and fall >= c["active_7d_fall_points"]:
            parts.append(f"the share on the latest app version is {g(lo['os'])}% (under {g(c['current_version_min'])}%) and fell {g(fall)} points from {g(fo['os'])}% on {longdate(fo['date'])}")
            evd += [ev("telemetry", a["account_id"], r["date"], f"share of {V.units} on a current app version: {g(r['os'])}%") for r in (fo, lo)]
            det["os"] = {"first_date": fo["date"].isoformat(), "first_pct": fo["os"], "last_date": lo["date"].isoformat(), "last_pct": lo["os"], "fall_points": fall}
    if use and use[0] == "part":
        parts.append(use[1]); evd += use[2]; det["usage"] = {"change_pct": m.get("usage_change_pct_30d"), "window": m.get("usage_window")}
    if not parts: return "no", None, None
    _detail["Q-14"] = det
    return "fire", f"{V.Units} are going dark: " + "; ".join(parts) + ".", evd

def q15(a, m, raw, now, c):
    rows = [r for r in tel_extra_rows(a) if r["admin"] is not None and r["date"] <= now]
    if not rows: return "na", "telemetry.admin_changes_30d", None
    last = rows[-1]
    if (now - last["date"]).days > c["active_window_days"]: return "na", "telemetry history (no admin_changes_30d reading in the window)", None
    want, tol = c["admin_prior_days"], c["admin_prior_tolerance_days"]
    near = [r for r in rows if abs((last["date"] - r["date"]).days - want) <= tol]
    if not near: return "na", f"telemetry history (an admin_changes_30d reading about {want} days before the latest)", None
    prior = min(near, key=lambda r: abs((last["date"] - r["date"]).days - want))
    if prior["admin"] < c["admin_prior_min"] or last["admin"] > c["admin_drop_ratio"] * prior["admin"]: return "no", None, None
    g = lambda v: int(v) if v == int(v) else v
    days = (last["date"] - prior["date"]).days
    _detail["Q-15"] = {"prior_date": prior["date"].isoformat(), "prior": g(prior["admin"]), "last_date": last["date"].isoformat(), "last": g(last["admin"]), "days_between": days}
    return "fire", f"Admins stopped changing things: {g(last['admin'])} configuration changes in the 30 days to {longdate(last['date'])}, against {g(prior['admin'])} in the 30 days to {longdate(prior['date'])} ({days} days earlier).", \
        [ev("telemetry", a["account_id"], r["date"], f"admin changes in the last 30 days: {g(r['admin'])}") for r in (prior, last)]

def q16(a, m, raw, now, c):
    inv = lst(a.get("invoices"))
    if inv is None: return "na", "invoice (finance/invoices.csv)", None
    rows = []
    for i in inv:
        due = parse_date(i.get("due_date"))
        st = str(i.get("status") or "").strip().lower()
        if not due or due > now or st in ("void", "voided", "cancelled", "canceled", "draft"): continue
        pd = parse_date(i.get("paid_date"))
        rows.append({"id": str(i.get("invoice_id") or "an invoice"), "due": due, "paid": pd if pd is not None and pd <= now else None, "marked": st in ("paid", "settled"), "amount": num(i.get("amount"))})
    g = lambda v: int(v) if v == int(v) else v
    amt = lambda r: f", amount {g(r['amount'])}" if r["amount"] is not None else ""
    unpaid = sorted((r for r in rows if r["paid"] is None and not r["marked"] and (now - r["due"]).days > c["invoice_overdue_days"]), key=lambda r: r["due"])
    if unpaid:
        _detail["Q-16"] = {"overdue": [{"invoice_id": r["id"], "due_date": r["due"].isoformat(), "days_overdue": (now - r["due"]).days} for r in unpaid]}
        r0 = unpaid[0]
        return "fire", f"{len(unpaid)} invoice{'s' if len(unpaid) != 1 else ''} unpaid more than {c['invoice_overdue_days']} days past due; the oldest, {r0['id']}, was due on {longdate(r0['due'])} ({(now - r0['due']).days} days ago).", \
            [ev("finance", r["id"], r["due"], f"invoice {r['id']} due {r['due'].isoformat()}, unpaid, {(now - r['due']).days} days past due{amt(r)}") for r in unpaid[:3]]
    paid = sorted((r for r in rows if r["paid"] is not None), key=lambda r: r["due"])[-3:]
    late = [r for r in paid if (r["paid"] - r["due"]).days > c["invoice_late_paid_days"]]
    if len(paid) >= 3 and len(late) >= 2:
        _detail["Q-16"] = {"late_paid": [{"invoice_id": r["id"], "due_date": r["due"].isoformat(), "paid_date": r["paid"].isoformat(), "days_late": (r["paid"] - r["due"]).days} for r in late]}
        return "fire", f"{len(late)} of the last 3 paid invoices were paid more than {c['invoice_late_paid_days']} days late.", \
            [ev("finance", r["id"], r["paid"], f"invoice {r['id']} due {r['due'].isoformat()}, paid {r['paid'].isoformat()} ({(r['paid'] - r['due']).days} days late){amt(r)}") for r in late]
    return "no", None, None

OFF_WORDS, ON_WORDS = {"false", "no", "n", "0", "off", "f"}, {"true", "yes", "y", "1", "on", "t"}

def q17(a, m, raw, now, c):
    """The contract alone; evaluate() lets it fire only when a sign from another area exists (a modifier, never alone)."""
    rn = a.get("renewal") if isinstance(a.get("renewal"), dict) else {}
    ar = str(rn.get("auto_renew") or "").strip().lower()
    if ar not in OFF_WORDS | ON_WORDS: return "na", "renewal.auto_renew", None
    tm = num(rn.get("term_months"))
    if tm is None: return "na", "renewal.term_months", None
    if ar in ON_WORDS or tm > 12: return "no", None, None
    cy = num(rn.get("contract_year"))
    if cy is not None and cy * 12 < tm: return "no", None, None       # not yet in the final year of the term
    _detail["Q-17"] = {"auto_renew": ar, "term_months": int(tm), "contract_year": int(cy) if cy is not None else None}
    return "fire", f"Contract exposure: auto-renew is off on a {int(tm)}-month term" + (f" in contract year {int(cy)}" if cy is not None else " (its only year)") + ".", \
        [ev("salesforce", a["account_id"], now, f"auto_renew {rn.get('auto_renew')}; term_months {int(tm)}; contract_year {int(cy) if cy is not None else 'not available'}")]

FUNCS = {"Q-13": q13, "Q-14": q14, "Q-15": q15, "Q-16": q16, "Q-17": q17, "Q-01": q01, "Q-02": q02, "Q-03": q03, "Q-04": q04, "Q-05": q05, "Q-06": q06, "Q-07": q07, "Q-08": q08, "Q-10": q10, "Q-11": q11, "Q-12": q12}

def capped_points(by_id, c):
    """Points per family are capped at quiet.family_cap, so one loud family cannot reach the line with one small indicator from another."""
    fam = Counter()
    for q, p in by_id.items(): fam[FAMILY[q]] += p
    cap = c.get("family_cap")
    return sum(min(v, cap) if isinstance(cap, (int, float)) and cap > 0 else v for v in fam.values())

def quiet_support_reason(aid, now):
    """Q-04 (support stopped) reads as settled, not as a warning, when usage is climbing (a seat win or a T-02 / T-08 trend candidate today) or W-03 (support calmer) fired. None otherwise."""
    wins = {r.get("trigger_id") for r in todays("wins", aid, now)}
    trends = {r.get("trigger_id") for r in todays("trend", aid, now, reviewed_first=False)}
    up = sorted((wins & set(CLIMB_WINS)) | (trends & set(CLIMB_TRENDS)))
    if up: return f"usage climbing ({', '.join(up)})"
    if "W-03" in wins: return "support calmer (W-03)"
    return None

def lead_play(ids):
    """Docs/GREEN_CHURN.md section 3: Q-02 or Q-09 -> multi-thread; else Q-01 or Q-06 -> green-check-in; else green-check-in."""
    if "Q-02" in ids or "Q-09" in ids: return "multi-thread"
    return "green-check-in"

def evaluate(a, m, now, c, pts, raw=None, promote=()):
    """(summary, candidates) for one account. summary is the data/metrics/quiet/<id>.json content.
    promote: shadow ids counted as if promoted (--count-shadow); a shadow id left out of quiet.shadow is counted too."""
    aid = a["account_id"]; fired, na, out = {}, {}, {}; dup = None; aside = {}; _detail.clear()
    counted_sh = {q for q in SHADOW_IDS if q in set(promote) or q not in (c.get("shadow") or [])}
    sh_out, sh_na, sh_notes = {}, {}, {}
    try: raw = raw or raw_for(a, now)
    except Exception: raw = {"tel": [], "scores": [], "tickets": [], "tickets_known": False}
    for q in IDS:
        try:
            r = q09(a, m, raw, now, c, {"Q-02": {"fire": True, "no": False}.get(fired.get("Q-02"))}) if q == "Q-09" else FUNCS[q](a, m, raw, now, c)
        except Exception as e:      # an odd record is never a fire and never a crash
            r = ("na", f"unreadable field ({type(e).__name__})", None)
        if q == "Q-04" and r[0] == "fire":
            why_aside = quiet_support_reason(aid, now)
            if why_aside: r = ("no", None, None); aside["Q-04"] = f"Q-04 set aside: {why_aside}"
        if q == "Q-02" and r[0] == "fire" and len(contacts(a) or []) <= 1:
            r = ("no", None, None); dup = "one contact on record: counted once, in Q-01"       # the same fact as Q-01
        if r[0] == "na": na[q] = r[1]
        elif r[0] == "fire": out[q] = (r[1], r[2])
        fired[q] = r[0]
    for q in SHADOW_IDS:        # the five shadow signs; Q-17 last, because it needs to see the others
        if q == "Q-17":
            seen = set(out) | (set(sh_out) if q not in counted_sh else set())      # a counted Q-17 looks at counted signs only
            if not any(FAMILY[x] != FAMILY["Q-17"] for x in seen):
                try: r17 = FUNCS[q](a, m, raw, now, c)
                except Exception as e: r17 = ("na", f"unreadable field ({type(e).__name__})", None)
                r = r17 if r17[0] == "na" else ("no", None, None)
                if r17[0] == "fire": sh_notes[q] = "Q-17 not fired: no sign from another area, and Q-17 never counts alone"
            else: r = None
        else: r = None
        if r is None:
            try: r = FUNCS[q](a, m, raw, now, c)
            except Exception as e: r = ("na", f"unreadable field ({type(e).__name__})", None)
        if q == "Q-13" and _detail.get("_aside"): (aside if q in counted_sh else sh_notes).update({q: _detail["_aside"]})
        _detail.pop("_aside", None)
        if r[0] == "na": (na if q in counted_sh else sh_na)[q] = r[1]
        elif r[0] == "fire": (out if q in counted_sh else sh_out)[q] = (r[1], r[2])
        if q in counted_sh: fired[q] = r[0]
    ids = sorted(out)
    fams = sorted({FAMILY[q] for q in ids})
    raw_points = sum(pts[q] for q in ids)
    points = capped_points({q: pts[q] for q in ids}, c)
    age = m.get("days_since_contract_start")
    age = int(age) if isinstance(age, (int, float)) and not isinstance(age, bool) else None
    guessed = str(m.get("contract_start_source") or "").startswith(("estimated", "minimum")) or bool(m.get("days_is_minimum"))
    # an age worked out from the first usage reading is only a minimum: it never excludes an account (said as not available), only a real start date does
    eligible = age is not None and (age >= c["min_account_days"] or guessed)
    why = []
    if age is None: why.append("contract start not available")
    elif guessed and age < c["min_account_days"]: why.append(f"account age not available (at least {age} days, from the first usage reading): not used to exclude")
    elif not eligible: why.append(f"younger than {c['min_account_days']} days")
    if not ids: why.append("no indicator fired")
    else:
        if points < c["min_points"]: why.append(f"under {c['min_points']} points")
        if len(fams) < c["min_families"]: why.append(f"fewer than {c['min_families']} families")
    would = eligible and points >= c["min_points"] and len(fams) >= c["min_families"]
    play = lead_play(ids)
    cs_ = contacts(a) or []; merged = _detail.get("_merged", 0)
    also = {}
    if "Q-08" in out:
        ao = sorted({r.get("trigger_id") for r in todays("adoption", aid, now) if r.get("trigger_id") in ("A-11", "A-06")})
        if ao: also["Q-08"] = ao
    clist = []
    for x in sorted(cs_, key=lambda x: (role(x) not in SENIOR, -(parse_date(x.get("last_activity")) or now).toordinal())):
        d = parse_date(x.get("last_activity"))
        clist.append({"name": cname(x), "email": x.get("email"), "role": nrole(x), "status": x.get("status"), "last_activity": d.isoformat() if d else None,
                      "days_ago": (now - d).days if d and d <= now else None, "after_run_date": bool(d and d > now)})
    def cand(q, d):
        return {"signal_id": f"quiet-{q}-{aid}-{now.isoformat()}", "dedupe_key": f"{aid}:{q}", "account_id": aid, "account_name": a.get("name"),
                "segment": a.get("segment", "scale"), "segment_source": a.get("segment_source"), "agent": "quiet-script", "kind": "watch", "trigger_id": q,
                "family": FAMILY[q], "points": pts[q], "severity": "info", "summary": d[q][0], "evidence": d[q][1], "confidence": 1.0, "uncertainty": "",
                "needs_judgement": [], "data_freshness_ok": not m.get("telemetry_stale", False), "recommended_play": play, "status": "candidate",
                **({"also_open": also[q]} if q in also else {})}
    shadow_rows = [{**cand(q, sh_out), "shadow": True} for q in sorted(sh_out)]
    summary = {"account_id": aid, "as_of": now.isoformat(), "points": points, "points_uncapped": raw_points, "families": fams, "fired": ids, "not_assessed": na,
               "account_age_days": age, "eligible_by_age": eligible, "would_watch": would, "suppressed": {"Q-02": dup} if dup else {}, "set_aside": aside, "also_open": also, "contacts": clist, "contacts_merged_by_email": merged,
               "watch_facts": {q: _detail[q] for q in ids if q in _detail}, "why_not": [] if would else why, "play": play if ids else None,
               "shadow_fired": sorted(sh_out), "shadow_signals": shadow_rows, "shadow_not_assessed": sh_na, "shadow_notes": sh_notes,
               "shadow_facts": {q: _detail[q] for q in sh_out if q in _detail}, "counted_shadow": sorted(counted_sh)}
    cands = [cand(q, out) for q in ids]
    return summary, cands

def main():
    adir, mdir = arg("--accounts", "data/accounts"), arg("--metrics", "data/metrics")
    only = sys.argv[sys.argv.index("--account") + 1] if "--account" in sys.argv and sys.argv.index("--account") + 1 < len(sys.argv) else None
    now, (c, pts) = today(), quiet_config()
    promote = parse_promote()
    if not adir.is_dir(): sys.exit(f"STOP: no account records in {adir}. Run python3 scripts/ingest.py first.")
    qdir = mdir / "quiet"; qdir.mkdir(parents=True, exist_ok=True)
    sigs, seen, summaries = [], set(), []
    for f in sorted(adir.glob("*.json")):
        try: a = json.loads(f.read_text(encoding="utf-8"))
        except ValueError: print(f"not assessed: {f.name} is not readable JSON"); continue
        if not isinstance(a, dict) or not a.get("account_id") or (only and a["account_id"] != only): continue
        try: m = json.loads((mdir / f.name).read_text(encoding="utf-8")) if (mdir / f.name).is_file() else {}
        except ValueError: m = {}
        if not isinstance(m, dict): m = {}
        s, cs = evaluate(a, m, now, c, pts, promote=promote)
        (qdir / f"{a['account_id']}.json").write_text(json.dumps(s, indent=1) + "\n", encoding="utf-8")
        sigs += cs; summaries.append(s); seen.add(a["account_id"])
    if only and not seen: sys.exit(f"STOP: account {only} not found in {adir}")
    if not only:
        for f in qdir.glob("*.json"):       # a summary of an account no longer in the data is stale
            if f.stem not in seen: f.unlink()
    out = arg("--out", None if only else f"signals/quiet/{now.isoformat()}.candidates.jsonl")
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(json.dumps(s) + "\n" for s in label_evidence(sigs)), encoding="utf-8")
    by = Counter(s["trigger_id"] for s in sigs)
    watched = [s for s in summaries if s["would_watch"]]
    print(f"{len(sigs)} quiet-risk candidates across {len(summaries)} accounts" + (f" -> {out}" if out else " (candidates file not written with --account)") + f": {dict(sorted(by.items()))}")
    sh = Counter(q for s in summaries for q in s.get("shadow_fired", []))
    if promote: print(f"counting shadow signs as if promoted: {', '.join(promote)}")
    if sh: print(f"shadow signs (not counted): {dict(sorted(sh.items()))}")
    print(f"{count_noun(len(watched), 'account')} would be watched if green (points, families, age): " + (", ".join(f"{s['account_id']} ({s['points']} points, {len(s['families'])} families)" for s in watched) or "none"))
    na = Counter(q for s in summaries for q in s["not_assessed"])
    if na: print("not assessed (accounts): " + ", ".join(f"{q} {n}" for q, n in sorted(na.items())))
    return sigs

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    main()

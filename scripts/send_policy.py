#!/usr/bin/env python3
"""When may an automatic scale email go out, and to whom, and how many.

One place for the send rules, used by the guard hook (enforcement) and by the
orchestrator (planning). Rules live in config/send_policy.json.

  cadence_tiers(accounts)        ARR rank -> minimum days between sends per account
  daily_cap(day, policy)         today's ceiling: weekday shape, jitter, warm-up
  local_ok(country, now, policy) is it a working day and inside a send window there?
  decide(...)                    everything together, for one message

CLI: python3 scripts/send_policy.py plan     today's cap, tiers, which countries are open now
"""
import hashlib, json, re, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

def csm_zone():
    """The CSM's own time zone, from config/company.json csm.timezone (UTC when unset)."""
    cfg = Path(__file__).resolve().parents[1] / "config"
    tz = None
    for name in ("company.json", "company.local.json"):      # the CSM's overlay (set-up) over the shipped file; this module stays free of other imports (the guard hook loads it)
        try: tz = ((json.loads((cfg / name).read_text(encoding="utf-8")).get("csm") or {}).get("timezone")) or tz
        except Exception: pass
    try: return ZoneInfo(tz or "UTC")
    except Exception: return ZoneInfo("UTC")

ROOT = Path(__file__).resolve().parents[1]
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

def load_policy(root=ROOT):
    return json.loads((root / "config/send_policy.json").read_text(encoding="utf-8"))

def cadence_tiers(accounts, policy):
    """accounts: [{account_id, arr, segment}]. Scale accounts only; ranked by ARR, largest first."""
    scale = sorted((a for a in accounts if a.get("segment") == "scale"), key=lambda a: a.get("arr") or 0, reverse=True)
    out, n = {}, len(scale)
    for i, a in enumerate(scale):
        for t in policy["cadence_by_arr"]["tiers"]:
            limit = t["top_share_of_accounts"] * n
            if "max_accounts" in t: limit = min(limit, t["max_accounts"])
            if i < limit:
                out[a["account_id"]] = {"tier": t["tier"], "min_days_between_sends": t["min_days_between_sends"], "arr_rank": i + 1}; break
    return out

def daily_cap(day, policy):
    """Ceiling for one day. Zero until sending has been started by a person."""
    started = policy.get("auto_send_started")
    if not started: return 0
    started = date.fromisoformat(started)
    if day < started: return 0
    base = policy["base_per_weekday"][DAYS[day.weekday()]]
    if base == 0: return 0
    # Deterministic jitter: the same date always gives the same cap, so a rerun cannot draw a bigger number.
    h = int(hashlib.sha256(day.isoformat().encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    cap = base * (1 + (h * 2 - 1) * policy["daily_jitter_pct"] / 100)
    w = policy["warm_up"]
    sending_days = sum(1 for k in range((day - started).days + 1) if policy["base_per_weekday"][DAYS[(started + timedelta(days=k)).weekday()]] > 0)
    if sending_days <= w["sending_days"]:
        cap *= w["start_factor"] + (1 - w["start_factor"]) * (sending_days - 1) / max(w["sending_days"] - 1, 1)
    return max(1, min(round(cap), policy["hard_ceiling_per_day"]))

def _in_period(md, start, end):
    return start <= md <= end if start <= end else (md >= start or md <= end)   # periods may wrap the new year

def local_ok(country, now_utc, policy):
    c = policy["countries"].get(country or "")
    local = now_utc.astimezone(ZoneInfo(c["tz"] if c else "UTC"))
    if policy.get("require_verified_calendar") and local.year not in policy.get("calendar_verified_for_years", []):   # checked first: it holds every country, listed or not
        return False, f"the {local.year} holiday calendar has not been verified (config/send_policy.json)"
    if not c: return False, (f"no send calendar for country '{country}': add '{country}' (spelled as on the account record) to countries in BOTH config/send_policy.json "
                             "(its calendar) and config/compliance.json (its rule)" if country else "no country on the account record, so no send calendar applies")
    md, iso = local.strftime("%m-%d"), local.date().isoformat()
    if local.weekday() not in c["workdays"]: return False, f"not a working day in {country}"
    if md in c["fixed_holidays"] or iso in policy.get("dated_holidays", {}).get(country, []): return False, f"public holiday in {country}"
    for s, e in c.get("quiet_periods", []):
        if _in_period(md, s, e): return False, f"quiet period in {country} ({s} to {e})"
    hm = local.strftime("%H:%M")
    if not any(s <= hm <= e for s, e in policy["local_send_windows"]):
        return False, f"outside send windows in {country} (local time {hm})"
    return True, "ok"

PENDING_WORDS = re.compile(r"(?i)pending|not reviewed|not yet|to be|tbd|tbc|todo|draft|waiting|unsigned|name and role|yyyy|placeholder|example|withdrawn|revoked")

def compliance_signed(comp):
    """(True, '') when config/compliance.json carries a real legal sign-off: an object with who signed ('by') and a real date ('date'), and no
    word that says it is not done ('pending - not reviewed yet', the blank template, 'withdrawn'). Anything else is (False, why). WI-16: a
    string 'pending - not reviewed yet' counted as signed because only truthiness was checked."""
    s = (comp or {}).get("legal_signoff")
    if not s: return False, "config/compliance.json has no legal sign-off"
    if not isinstance(s, dict): return False, f"config/compliance.json legal_signoff is {str(s)[:60]!r}, not a filled-in sign-off (by, date)"
    by, day = str(s.get("by") or "").strip(), str(s.get("date") or "").strip()
    if not by or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day): return False, "config/compliance.json legal_signoff needs who signed (by) and the date (YYYY-MM-DD)"
    try: datetime.strptime(day, "%Y-%m-%d")
    except ValueError: return False, f"config/compliance.json legal_signoff date {day!r} is not a real date"
    bad = [str(v) for v in s.values() if isinstance(v, str) and PENDING_WORDS.search(v)]
    if bad: return False, f"config/compliance.json legal_signoff says it is not done ({bad[0][:60]!r})"
    return True, ""

def signoff_digest(comp, country, mtype):
    """A fingerprint of what a release relied on: the sign-off and the one country rule. A release ticket carries it; the guard refuses the send
    when it no longer matches (sign-off withdrawn or changed, the country's rule changed), so tickets expire when sign-off changes."""
    rule = ((comp or {}).get("countries") or {}).get(country) or {}
    return hashlib.sha256(json.dumps({"signoff": (comp or {}).get("legal_signoff"), "country": country, "rule": rule.get(mtype), "type": mtype}, sort_keys=True, default=str).encode()).hexdigest()

def decide(recipient, entry, now_utc, sends, policy, root=ROOT):
    """entry: the approved-recipient record {segment, account_id, country, min_days_between_sends}.
    sends: prior auto-sends [{at, recipients, account_ids}] from the audit log."""
    if (root / policy["pause_file"]).exists(): return False, "automatic sending is paused (state/SEND_PAUSE exists); a person must clear it"
    ok, why = local_ok(entry.get("country"), now_utc, policy)
    if not ok: return False, why
    stamp = lambda s: datetime.fromisoformat(s["at"])
    day_start = now_utc - timedelta(hours=24)                      # rolling 24 hours, as Google counts
    today_n = sum(1 for s in sends if stamp(s) >= day_start)
    cap = daily_cap(now_utc.astimezone(csm_zone()).date(), policy)
    if today_n >= cap: return False, f"today's ceiling of {cap} automatic sends is reached"
    if sum(1 for s in sends if stamp(s) >= now_utc - timedelta(hours=1)) >= policy["max_per_hour"]:
        return False, f"hourly ceiling of {policy['max_per_hour']} reached; the next run may continue"
    gap = entry.get("min_days_between_sends")
    if not gap or not entry.get("account_id"): return False, "recipient has no cadence tier or account on the approved list"
    last = [stamp(s) for s in sends if entry["account_id"] in s.get("account_ids", []) or recipient in s.get("recipients", [])]
    if last and (now_utc - max(last)).days < gap:
        return False, f"this account was sent to {(now_utc - max(last)).days} days ago; its cadence is one message per {gap} days"
    return True, "ok"

if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]): print((__doc__ or "").strip()); sys.exit(0)      # usage, before anything is read or written
    if sys.argv[1:] != ["plan"]: sys.exit("usage: send_policy.py plan")
    pol = load_policy(); now = datetime.now(timezone.utc)
    accounts = []
    for f in sorted((ROOT / "data/accounts").glob("*.json")):
        a = json.loads(f.read_text(encoding="utf-8")); accounts.append({"account_id": a["account_id"], "arr": (a.get("arr") or {}).get("amount"), "segment": a["segment"], "name": a["name"]})
    tiers = cadence_tiers(accounts, pol)
    print(f"auto-send started: {pol.get('auto_send_started') or 'no (cap is 0 until a person sets auto_send_started)'}")
    print(f"today's cap: {daily_cap(now.astimezone(csm_zone()).date(), pol)}")
    for t in ("A", "B", "C"):
        members = [a["name"] for a in accounts if tiers.get(a["account_id"], {}).get("tier") == t]
        gap = next(x["min_days_between_sends"] for x in pol["cadence_by_arr"]["tiers"] if x["tier"] == t)
        print(f"tier {t}: at most one message every {gap} days, {len(members)} accounts")
    for c in pol["countries"]:
        ok, why = local_ok(c, now, pol); print(f"  {c:<12} {'open' if ok else 'closed: ' + why}")

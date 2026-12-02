#!/usr/bin/env python3
"""Match the weekly brief to accounts.

The brief comes from the market sentinel (apps/sentinel: store/week-of-<monday>.week.json, schema
sentinel.week/1); scripts/fetch_brief.py copies it into the inbox and common.normalise_brief adapts it.
Three kinds of item are matched: cards (each with its tests), and the brief's own "risks" lines (what
could hurt: read as test reduce) and "wins" lines (openings: read as test grow).

A brief item matches an account when its vendor is on the account's competitors_present ("vendor"),
compared through the names and aliases in config/company.json so "Corvane Shield" on the record meets
"Corvane Shield" in the brief; or, for an item about your own company or a platform you build on (platform_names), when its modules
include a product the account owns ("module"). A third-party item that only shares a module is not a
match: every customer owns the core product, so that rule would match everybody.

  risk (R-12):      tests include replace or reduce, vendor match
  risk (R-13):      your company's item whose tests include conflict, module match; a platform's item only for an account whose record
                    names that platform (integrations, platforms or competitors field). Otherwise a platform's change is one internal
                    portfolio notice (portfolio_notices), with the date quoted from its text, never a signal on every account.
  expansion (E-06): your company's item whose tests include grow, module match (a competitor's or platform's news is never growth)
  none:             an item flagged as a possible injected instruction (common.normalise_brief), and a vendor's own incident
Each match says which owned product the vendor competes with ("exposed_products"), so the CSM can see
at once which accounts this week's brief is about.

Relevance (what the CSM sees first): relevance() says, for every item, which accounts it relates to and why, or that it
relates to none. A card relates to an account when its vendor is in the account's competitors field ("vendor"), or, for a
card about your own company or a platform you build on, its module is a product the account owns ("module_owned") or, for a grow card, one
it lacks ("module_lacks"). A card that relates to nobody is "not relevant to this portfolio this week": an expected
outcome (the brief is about the market, not about one portfolio), never a gap, and never forced into an account's
signals, digest or draft. Each card row also carries the card's text (customer_question, talk_track, counter_arguments, why_it_matters, next_step, link, sources, text_source),
copied word for word, for the battle-card blocks (scripts/battlecard.py). The result is also written to state/brief/<date>.match.json for the agents and a later front end.
The brief is external: nothing from the customer data is written into it, and this script only reads it.

Usage: python3 scripts/brief_match.py [--account <id>]        relevance summary, then matches by account
       python3 scripts/brief_match.py --by-vendor               this week's vendors and the accounts each one touches
"""
import hashlib, json, re, sys
from common import company, accounts, brief, today, load_json, source_map, fold_text
from common import plural as count_noun
import brief_age

norm = fold_text

def canonical(name, cfg):
    """The configured competitor a name refers to, or the name itself when nobody listed it."""
    n = norm(name)
    for c in cfg["competitors"]:
        keys = [norm(c["name"])] + [norm(a) for a in c["aliases"]]
        if n in keys or any(len(k) >= 4 and re.search(rf"(^| ){re.escape(k)}( |$)", n) for k in keys): return c["name"]
    return name

def platform_names(cfg=None):
    """Vendors whose releases your product depends on (a platform, not a competitor), normalised: config/company.json
    "platform_vendors" and every vendor with role "platform" in config/market.json. A card about one of them is read like
    a card about your own company (R-13, E-06 on a module match), never as a competitor."""
    cfg = cfg or company(); names = list(cfg.get("platform_vendors") or [])
    mk = load_json("config/market.json") or {}
    names += [v.get("name") for v in mk.get("vendors") or [] if (v.get("role") or "").lower() == "platform"]
    return {norm(n) for n in names if n}

def own_side(cfg=None):
    """Your own company and the platforms you build on, normalised: the vendors whose cards are matched by module."""
    cfg = cfg or company(); return {norm(cfg["company"])} | platform_names(cfg)

def competitor(name, cfg):
    return next((c for c in cfg["competitors"] if c["name"] == canonical(name, cfg)), None)

def excluded_entries(cfg=None):
    """config/company.json "excluded_vendors" as dicts. An entry is a plain name (permanent) or
    {"name", "since", "until": "next_monthly_sweep", "why"} (time-limited: sync_competitors.py --add-pillar-vendors lifts it)."""
    return [x if isinstance(x, dict) else {"name": x} for x in (cfg or company()).get("excluded_vendors") or [] if (x.get("name") if isinstance(x, dict) else x)]

def excluded_label(cfg=None):
    return [e["name"] for e in excluded_entries(cfg)]

def excluded_names(cfg=None):
    """Vendors the owner does not want (config/company.json "excluded_vendors", either form), normalised."""
    return {norm(e["name"]) for e in excluded_entries(cfg)}

def is_excluded(name, cfg=None):
    return bool(name) and norm(name) in excluded_names(cfg)

def _all_items(week):
    out = [dict(c, kind="card") for c in (week or {}).get("cards", [])]
    for key in ("risks", "wins"): out += [dict(r, kind=key[:-1] + "_line") for r in (week or {}).get(key) or []]
    return out

def excluded_items(week, cfg=None):
    """The brief's cards, risk lines and win lines whose vendor is excluded."""
    return [i for i in _all_items(week) if is_excluded(i.get("vendor"), cfg)]

def excluded_line(left_out):
    """One line saying how many cards were left out and which vendors, e.g. '1 card about an excluded vendor (Ombrix) was left out'."""
    n = len(left_out); names = sorted({i.get("vendor") for i in left_out})
    return f"{n} {'card' if n == 1 else 'cards'} about an excluded vendor ({', '.join(names)}) {'was' if n == 1 else 'were'} left out"

def items(week, cfg=None):
    """Cards, risk lines and win lines as one list of matchable items. Items whose vendor is excluded are dropped."""
    cfg = cfg or company()
    out = [dict(c, kind="card") for c in (week or {}).get("cards", []) if not is_excluded(c.get("vendor"), cfg)]
    wk = (week or {}).get("week")
    for kind, key, tests in (("risk_line", "risks", ["reduce"]), ("win_line", "wins", ["grow"])):
        for n, r in enumerate((week or {}).get(key) or [], 1):
            if is_excluded(r.get("vendor"), cfg): continue      # the id keeps its place in the list, so ids do not shift
            full = lambda m: m if m.lower().startswith(company()["company"].lower()) else f"{company()['company']} {m}"
            out.append({**r, "id": f"brief-{wk}-{key[0]}{n}", "kind": kind, "tests": tests, "modules": [full(m) for m in r.get("modules") or []],
                        "why_it_matters": r.get("why_it_matters") or r.get("line"), "text_source": r.get("text_source") or r.get("line_source"),
                        "sources": list(r["sources"].values()) if isinstance(r.get("sources"), dict) else (r.get("sources") or ([r["link"]] if r.get("link") else [])),
                        # a line cites the week's summary_sources ("[S3]"), or its own keyed sources if a future brief gives it some
                        "source_map": source_map(r["sources"]) if r.get("sources") else {str(k): v for k, v in ((week or {}).get("summary_sources") or {}).items()}})
    return out

def is_platform(vendor, cfg=None):
    """A platform you build on (not your own company): its notices are matched only to accounts that use it."""
    cfg = cfg or company(); return norm(vendor) in platform_names(cfg) and norm(vendor) != norm(cfg["company"])

def uses_platform(a, vendor, cfg):
    """True when the account's record names the platform (an "integrations" or "platforms" list, or its competitors field)."""
    named = list(a.get("integrations") or []) + list(a.get("platforms") or []) + list(a.get("competitors_present") or [])
    return any(norm(x) == norm(vendor) or canonical(x, cfg) == canonical(vendor, cfg) for x in named)

def match(card, a, cfg):
    comps = {canonical(c, cfg) for c in a.get("competitors_present") or []}
    owned = {p["product"] for p in a.get("products_owned") or []}
    vendor = card.get("vendor") or ""
    if is_platform(vendor, cfg):
        # a platform's notice touches only the accounts that use that platform; without that on record it is one portfolio notice
        # (portfolio_notices), never a signal on every account that owns the module (brief UAT finding 9)
        return "platform_used" if uses_platform(a, vendor, cfg) and (owned & set(card.get("modules") or []) or not card.get("modules")) else None
    if vendor and canonical(vendor, cfg) in comps: return "vendor"
    if norm(vendor) in own_side(cfg) and owned & set(card.get("modules") or []): return "module"
    return None

def kinds(card, how):
    """Every trigger one matched item raises. A card can test replace and grow at once. An item flagged as a possible injected
    instruction, and a vendor's own incident (internal context), raise none."""
    if card.get("injection_flags") or card.get("internal_only"): return []
    tests, out = set(card.get("tests") or []), []
    if how == "platform_used":
        return ["R-13"] if tests & {"conflict", "reduce"} else []     # a platform's change is friction to check, never growth
    if how == "vendor" and tests & {"replace", "reduce"}: out.append("R-12")
    if how == "module" and "conflict" in tests: out.append("R-13")
    # A competitor's own news is not this customer's growth: E-06 is only for an item about your company or a platform you build on
    # that touches a product the account owns. Vendor-matched growth items stay in the digest's brief section as context.
    if "grow" in tests and how == "module": out.append("E-06")
    return out

def matches(a, cfg=None, week=None):
    cfg = cfg or company(); week = week if week is not None else brief()
    owned = {p["product"] for p in a.get("products_owned") or []}; out = []
    for card in items(week, cfg):
        how = match(card, a, cfg)
        comp = competitor(card.get("vendor"), cfg) or {}
        for tid in kinds(card, how) if how else []:
            out.append({"trigger_id": tid, "matched_on": how, "card": card, "week": week.get("week"), "published": week.get("published"), "vendor": canonical(card.get("vendor"), cfg),
                        "exposed_products": sorted(owned & set(comp.get("competes_with", []))), "competes_with": comp.get("competes_with", [])})
    return out

def about(a, cfg=None, week=None):
    """Every brief item on a vendor this account lists, whatever its tests (a card with no tests still prepares the CSM)."""
    cfg = cfg or company(); week = week if week is not None else brief()
    mine = {canonical(c, cfg) for c in a.get("competitors_present") or []}
    return [dict(c, vendor_canonical=canonical(c.get("vendor"), cfg)) for c in items(week, cfg) if canonical(c.get("vendor"), cfg) in mine]

def slim(c):
    return {"id": c["id"], "kind": c["kind"], "vendor": c.get("vendor"), "title": c.get("title"), "tests": c.get("tests") or [], "modules": c.get("modules") or [],
            "customer_question": c.get("customer_question") or None}

def openers(a, product, cfg=None, week=None):
    """Brief items that open the conversation an expansion signal points to: about a vendor the account lists, and either naming
    the product in question or filed as a growth item. An opener is preparation for the CSM. It is never evidence about the customer."""
    out = []
    for c in about(a, cfg, week):
        if (product and product in (c.get("modules") or [])) or (not product and "grow" in (c.get("tests") or [])): out.append(slim(c))
    return out

def decision_list(cfg=None, week=None, accs=None):
    """The join the brief's decision line asks for: accounts that own a product a vendor in this week's brief competes with, and list that vendor."""
    out = []
    for v in by_vendor(cfg, week, accs):
        for x in v["accounts"]:
            if x["exposed"]: out.append({"vendor": v["vendor"], "account_id": x["account_id"], "name": x["name"], "segment": x["segment"], "owns": x["exposed"], "items": len(v["items"])})
    return out

def by_vendor(cfg=None, week=None, accs=None):
    """For each vendor in this week's brief: is it on the keyword list, and which accounts does it touch."""
    cfg = cfg or company(); week = week if week is not None else brief(); accs = accs or accounts(); out = {}
    for card in items(week, cfg):
        v = canonical(card.get("vendor"), cfg)
        if norm(v) in own_side(cfg): continue
        e = out.setdefault(v, {"vendor": v, "known": competitor(card.get("vendor"), cfg) is not None, "competes_with": (competitor(card.get("vendor"), cfg) or {}).get("competes_with", []), "items": [], "accounts": []})
        e["items"].append({"kind": card["kind"], "title": card.get("title"), "tests": card.get("tests")})
    for aid, a in accs.items():
        owned = {p["product"] for p in a.get("products_owned") or []}
        for c in {canonical(c, cfg) for c in a.get("competitors_present") or []}:
            if c in out: out[c]["accounts"].append({"account_id": aid, "name": a["name"], "segment": a["segment"], "exposed": sorted(owned & set(out[c]["competes_with"]))})
    return list(out.values())

CARD_FIELDS = ("customer_question", "talk_track", "counter_arguments", "why_it_matters", "next_step", "link", "sources", "source_map", "text_source", "field_sources",
               "published", "reported_by", "vendor_claims", "claims_label", "internal_only", "injection_flags")

def positioning_for(card, week, cfg=None):
    """The brief's battlecard from your own positioning pages that answers this card's vendor (lines with their [P1] citations,
    the page links and titles), copied word for word; or None. week.json battlecards[] is the only source: nothing is written here."""
    if not week: return None
    cfg = cfg or company(); v = canonical(card.get("vendor"), cfg)
    for b in week.get("battlecards") or []:
        if canonical(b.get("vendor"), cfg) == v:
            return {"vendor": b.get("vendor"), "lines": list(b.get("lines") or []), "sources": dict(b.get("sources") or {}), "source_titles": dict(b.get("source_titles") or {}),
                    "text_source": b.get("text_source"), "answers": b.get("answers"), **({"injection_flags": b["injection_flags"]} if b.get("injection_flags") else {})}
    return None

def positioning_note(card, week):
    """Why a card has no battlecard, in plain words."""
    if not (week or {}).get("battlecards") and (week or {}).get("battlecards_note"): return week["battlecards_note"]
    return f"no battlecard: none of your positioning pages mentions {card.get('vendor')} or the products this move touches"

def battle_card(card):
    """The card's own text, copied word for word from week.json (None when the card lacks the field), so the weekly page, the board and
    the prep sheet can show it next to the accounts it touches. Nothing is shortened, reworded or added. The brief is external: this only reads it."""
    out = {k: (card.get(k) if card.get(k) not in ("", [], {}) else None) for k in CARD_FIELDS}
    out["field_sources"] = card.get("field_sources") if isinstance(card.get("field_sources"), dict) and card.get("field_sources") else None   # model / model_retry / template, per field
    return out

NOT_RELEVANT = "not relevant to this portfolio this week"

def relevance(week, accs, cfg=None):
    """Per brief item: the accounts it relates to and why, or relevant=False. Reads accounts; writes nothing."""
    cfg = cfg or company(); out = []
    for card in items(week, cfg):
        v = canonical(card.get("vendor"), cfg); own = norm(card.get("vendor")) in own_side(cfg)
        comp = competitor(card.get("vendor"), cfg) or {}; rows = []
        for aid, a in accs.items():
            owned = {p["product"] for p in a.get("products_owned") or []}; mods = set(card.get("modules") or [])
            base = {"account_id": aid, "name": a["name"], "segment": a["segment"]}
            if is_platform(card.get("vendor"), cfg):
                if match(card, a, cfg) == "platform_used":
                    rows.append({**base, "reason": "platform_used", "detail": f"the account's record names {v}, the platform this notice is about", "exposed_products": []})
            elif not own:
                if v in {canonical(c, cfg) for c in a.get("competitors_present") or []}:
                    rows.append({**base, "reason": "vendor", "detail": f"{v} is in the account's competitors field",
                                 "exposed_products": sorted(owned & set(comp.get("competes_with", [])))})
            else:
                got = sorted(owned & mods)
                if got: rows.append({**base, "reason": "module_owned", "detail": f"the card's module is a product the account owns: {', '.join(got)}", "exposed_products": []})
                elif mods and "grow" in (card.get("tests") or []) and a.get("products_owned") is not None:
                    rows.append({**base, "reason": "module_lacks", "detail": f"a growth card on {', '.join(sorted(mods))}, which the account does not own", "exposed_products": []})
        pos = positioning_for(card, week, cfg) if card["kind"] == "card" and not own else None
        out.append({"id": card["id"], "kind": card["kind"], "vendor": card.get("vendor"), "title": card.get("title"), "tests": card.get("tests") or [],
                    "modules": card.get("modules") or [], "score": card.get("score"), "priority": card.get("priority"), "relevant": bool(rows), "accounts": rows,
                    **({} if rows else {"note": NOT_RELEVANT}), **battle_card(card),
                    "positioning": pos, **({} if pos or own or card["kind"] != "card" else {"positioning_note": positioning_note(card, week)})})      # the text is kept for every item, also one that touches nobody (for your information)
    return out

def relevance_report(week, accs, cfg=None):
    rel = relevance(week, accs, cfg); cards = [r for r in rel if r["kind"] == "card"]; lines = [r for r in rel if r["kind"] != "card"]
    touched = sorted({(x["account_id"], x["name"]) for r in rel for x in r["accounts"]}, key=lambda t: t[1])
    no_comp = sorted(a["name"] for a in accs.values() if a.get("competitors_present") is None)
    return {"schema": "csm.brief_match/1", "date": today().isoformat(), "fingerprint": fingerprint(accs, week), "brief_sha256": content_hash(week), "week": week.get("week"), "label": week.get("label"), "age": brief_age.age(week.get("week")), "portfolio_accounts": len(accs),
            "accounts_without_competitors_field": no_comp,
            "injected_items": list((week or {}).get("injected_items") or []), "portfolio_notices": portfolio_notices(week, accs, cfg),
            "incidents": [{k: i.get(k) for k in ("vendor", "title", "link", "published", "reported_by", "line")} for i in (week or {}).get("incidents") or []],
            "summary": {"cards": len(cards), "cards_relevant": sum(r["relevant"] for r in cards), "cards_not_relevant": sum(not r["relevant"] for r in cards),
                        "lines": len(lines), "lines_relevant": sum(r["relevant"] for r in lines),
                        "accounts_touched": [{"account_id": a, "name": n} for a, n in touched]},
            "items": rel}

DATE_IN_TEXT = re.compile(r"\b(\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December)(?: \d{4})?|"
                          r"(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}(?:, \d{4})?|\d{4}-\d{2}-\d{2})\b")

def portfolio_notices(week, accs, cfg=None):
    """A platform's change (deprecation, breaking change, retirement) that no account's record ties to the platform: one internal
    notice for the portfolio, never a signal on each account. The date is quoted from the item's own text, never computed."""
    cfg = cfg or company(); out = []
    for card in items(week, cfg):
        if not is_platform(card.get("vendor"), cfg) or not set(card.get("tests") or []) & {"conflict", "reduce"} or card.get("injection_flags"): continue
        users = [aid for aid, a in accs.items() if uses_platform(a, card.get("vendor"), cfg)]
        mods = set(card.get("modules") or []); owning = sum(1 for a in accs.values() if mods & {p["product"] for p in a.get("products_owned") or []})
        when = DATE_IN_TEXT.search(f"{card.get('title') or ''} {card.get('summary') or ''}")
        out.append({"id": card["id"], "vendor": card.get("vendor"), "title": card.get("title"), "link": card.get("link"), "date_quoted": when.group(1) if when else None,
                    "accounts_with_platform_on_record": len(users), "accounts_owning_module": owning,
                    "action": (f"Internal: check {('before ' + when.group(1)) if when else 'this week'} which customers use {card.get('vendor')} for "
                               f"{', '.join(sorted(mods)) or 'your product'}, and record it on their accounts. Not a customer talking point."),
                    "internal_only": True})
    return out

def fingerprint(accs, week):
    """What a match file was built from: a hash of the sorted account ids of the portfolio, and the brief week.
    A reader compares this with the portfolio and brief it has now (load_report) before it shows any account."""
    ids = sorted(accs)
    return {"accounts_sha256": hashlib.sha256("\n".join(ids).encode()).hexdigest(), "accounts": len(ids), "brief_week": (week or {}).get("week")}

def content_hash(week):
    """A hash of the brief's content, so a match file built from an earlier cut of the same week (same week label, fewer fields) is not served as current.
    Kept apart from fingerprint(), which is unchanged."""
    return hashlib.sha256(json.dumps(week, sort_keys=True, default=str).encode()).hexdigest()

def match_path(day):
    from common import ROOT
    return ROOT / "state/brief" / f"{day}.match.json"

def write_report(rep):
    dest = match_path(rep["date"]); dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8"); return dest

DIFFERENT_RUN = "Brief match is from a different run: run python3 scripts/brief_match.py"

def scrub(rep, accs):
    """The report without any account row whose id is not in data/accounts/ (a card left with no account row is no longer relevant)."""
    items = []
    for it in rep.get("items") or []:
        rows = [a for a in it.get("accounts") or [] if a.get("account_id") in accs]
        it = dict(it, accounts=rows, relevant=bool(rows))
        if not rows: it["note"] = NOT_RELEVANT
        else: it.pop("note", None)
        items.append(it)
    keep = [x for x in (rep.get("summary") or {}).get("accounts_touched") or [] if x.get("account_id") in accs]
    return dict(rep, items=items, summary=dict(rep.get("summary") or {}, accounts_touched=keep))

def load_report(day, rebuild=True):
    """(report, status) for state/brief/<day>.match.json, safe to show. status: "missing" (no file for that day, report None), "ok",
    "rebuilt" (the file was built for another portfolio or brief week, so it was rebuilt now with relevance_report: no model),
    or "different_run" (it was, and it cannot be rebuilt here: no brief or rebuild off; report None). Whatever is returned
    never names an account that is not in data/accounts/."""
    rep = load_json(f"state/brief/{day}.match.json")
    if not rep or rep.get("date") != day: return None, "missing"
    accs = accounts(); wk = brief(); status = "ok"
    if wk is None: return None, "different_run"
    if rep.get("fingerprint") != fingerprint(accs, wk) or rep.get("brief_sha256") != content_hash(wk):
        if not rebuild: return None, "different_run"
        rep = relevance_report(wk, accs)
        if rep["date"] != day: return None, "different_run"
        write_report(rep); status = "rebuilt"
    return scrub(rep, accs), status

def print_relevance(rep):
    s = rep["summary"]
    print(f"Brief week {rep['week']}: {s['cards_relevant']} of {count_noun(s['cards'], 'card')} {'relates' if s['cards_relevant'] == 1 else 'relate'} to at least one of the {rep['portfolio_accounts']} accounts in this portfolio; {s['cards_not_relevant']} {'relates' if s['cards_not_relevant'] == 1 else 'relate'} to none.")
    for r in rep["items"]:
        if r["kind"] != "card": continue
        if r["relevant"]:
            who = "; ".join(f"{x['name']} ({x['reason'].replace('_', ' ')}: {x['detail']})" for x in r["accounts"])
            print(f"  relevant     {r['id']} {r['vendor']}: {r['title']} -> {who}")
        else: print(f"  not relevant {r['id']} {r['vendor']}: {r['title']} -> {NOT_RELEVANT} (expected, not a gap)")
    if s["lines"]: print(f"  the brief's risk and win lines: {s['lines_relevant']} of {s['lines']} relate to an account")
    if s["accounts_touched"]: print("  accounts touched: " + ", ".join(a["name"] for a in s["accounts_touched"]))
    else: print("  accounts touched: none")
    for n in rep.get("injected_items") or []:
        print(f"  possible injected instruction in the brief ({n['where']} {n.get('id') or ''} {n.get('vendor') or ''}, matched: {', '.join(n['matched'])}): its text is not shown and it raises nothing. Not followed.")
    for n in rep.get("portfolio_notices") or []:
        print(f"  portfolio notice (internal) {n['id']} {n['vendor']}: {n['title']} -> {n['action']}")
    for i in rep.get("incidents") or []:
        print(f"  internal context, never for customers: {i['vendor']}: {i['title']} (reported by {i.get('reported_by') or i['vendor']})")
    if rep["accounts_without_competitors_field"]: print(f"  not checked by vendor (no competitors field on record): {count_noun(len(rep['accounts_without_competitors_field']), 'account')}")

def unknown_account(only, accs):
    """True when --account named an id that is not in data/accounts. The caller prints one line with no other customer's name and exits 1."""
    return bool(only) and only not in accs

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    if "--account" in sys.argv and (sys.argv.index("--account") + 1 >= len(sys.argv) or sys.argv[sys.argv.index("--account") + 1].startswith("--")):
        print("--account needs an account id"); sys.exit(1)
    only = sys.argv[sys.argv.index("--account") + 1] if "--account" in sys.argv else None
    if unknown_account(only, accounts()):      # before anything is printed or written: no portfolio, no other customer's name
        print(f"unknown account: {only}"); sys.exit(1)
    week = brief()
    if week is None:
        held = brief_age.blocked_reason()
        if held: sys.exit(f"not assessed: {held}")
        from common import brief_inbox, load_json, brief_for_other_company
        other = brief_for_other_company(load_json(f"{brief_inbox()}/brief/week.json"))
        if other: sys.exit(f"not assessed: the brief in the inbox (brief/week.json) was built for {other}, not this company; it is never matched. Run python3 scripts/fetch_brief.py for this company's week")
        sys.exit("not assessed: no weekly brief (brief/week.json) in the inbox")
    accs = accounts()
    if "--by-vendor" in sys.argv:
        print(f"Brief week {week.get('week')}: {week.get('headline', '')}")
        if excluded_items(week): print(excluded_line(excluded_items(week)))
        if week.get("decision"): print(f"The brief's decision line: {week['decision']}")
        for v in by_vendor(week=week, accs=accs):
            who = "; ".join(f"{x['name']} ({x['segment']}" + (f", owns {', '.join(x['exposed'])}" if x["exposed"] else "") + ")" for x in v["accounts"]) or "no account lists this vendor"
            print(f"{v['vendor']}" + ("" if v["known"] else " [not on your competitor list: calls that name it are not picked up]") + f": {count_noun(len(v['items']), 'item')}; {who}")
        sys.exit(0)
    rep = relevance_report(week, accs)
    if rep["age"]["banner"]: print(rep["age"]["banner"])
    rk = [c["id"] for c in week.get("cards") or [] if c.get("id_rekeyed")]
    if rk: print(f"note: {count_noun(len(rk), 'card')} in the file repeated an id and were given new ones, so no card shows another's text: {', '.join(rk)}")
    if not only: print_relevance(rep)      # the portfolio summary names other customers: never in one account's output
    if not only:
        from common import ROOT
        dest = write_report(rep); print(f"  written to {dest.relative_to(ROOT)}")
    print()
    if only and only in accs:      # everything the brief says about vendors this account lists, including items that raise no trigger
        ab = about(accs[only], week=week)
        print(f"{count_noun(len(ab), 'brief item')} on vendors {accs[only]['name']} lists (preparation for the CSM; an item raises a trigger only where a line below says so):")
        for c in ab: print(f"  {c['id']} [{c['kind'].replace('_', ' ')}; tests: {', '.join(c.get('tests') or []) or 'none'}] {c.get('vendor')}: {c.get('title')}")
    for aid, a in accs.items():
        if only and aid != only: continue
        for m in matches(a, week=week):
            print(f"{aid} {a['name']}: {m['trigger_id']} via {m['matched_on']} match with {m['card']['kind'].replace('_', ' ')} {m['card']['id']} ({m['card']['vendor']}: {m['card']['title']})" +
                  (f"; {m['vendor']} competes with {', '.join(m['exposed_products'])}, which the account owns" if m["exposed_products"] else ""))

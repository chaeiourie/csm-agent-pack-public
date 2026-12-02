"""The market configuration (config/market.json, schema sentinel.market/1): loading, defaults, checks, look-ups.

Nothing about a company, product, pillar or vendor is written in the engine's code. Everything the engine knows
about the market comes from this file through the functions below. The schema is documented in the file's own
"_about" and in apps/sentinel/README.md.

    python3 engine/market.py                  print a one-screen summary of the configured market
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

SCHEMA = "sentinel.market/1"
KINDS = ("rss", "atom", "html_index")
TIERS = ("primary", "secondary", "watch")
ROLES = ("competitor", "platform")
AUDIENCES = ("csm", "csm_and_manager")
SECTIONS = ("headline", "decision", "summary", "risks", "wins", "vendor_cards", "battlecards",
            "week_over_week", "feed_health", "month_view")
TARGETS = ("none", "github_pages")
MODEL_JOBS = ("summary", "cards", "battlecards", "discovery")
TESTS = ("replace", "reduce", "conflict", "grow")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

DEFAULT_BRIEF = {
    "audience": "csm",
    "sections": {s: True for s in SECTIONS},
    "max_cards": 8, "max_risks": 3, "max_wins": 3,
    "delivery": {"day": "monday", "time": "07:30", "timezone": "UTC"},
    "tone": "Plain words, short sentences. Never promise a price, discount, contract term or roadmap date.",
    "models": {"summary": "claude-opus-5-5", "cards": "claude-sonnet-5-5", "battlecards": "claude-sonnet-5-5",
               "discovery": "claude-haiku-5-5"},
    "model_prices_usd_per_mtok": {"claude-opus-5-5": {"input": 4.0, "output": 20.0},
                                  "claude-sonnet-5-5": {"input": 2.0, "output": 10.0},
                                  "claude-haiku-5-5": {"input": 0.1, "output": 0.5}},
    "monthly_spend_cap_usd": 5.0,
    "publish": {"target": "none"},
}
DEFAULT_SCORING = {
    "tests": {
        "replace": {"points": 40, "markers": ["replace", "replacement", "migrat", "switch from", "move from", "alternative to"]},
        "reduce": {"points": 30, "markers": ["bundle", "included at no", "at no extra", "no extra cost", "free tier", "free plan",
                                             "pricing", "per-seat", "per seat", "licen", "consolidat", "acquire", "acquisition"]},
        "conflict": {"points": 25, "markers": ["compatib", "breaking", "known issue", "deprecat", "retire", "end of life",
                                               "no longer", "minimum version", "removed"]},
        "grow": {"points": 20, "markers": ["integration", "api", "compliance", "audit", "automat", "reporting", "analytics",
                                           "vulnerab", "cve-", "outage", "degraded", "price increase"]},
    },
    "vulnerability_bonus": 20,
    "flaw_markers": ["cve-", "vulnerab", "outage", "degraded", "breach", "incident report"],
    # a vendor's own incident or regulatory trouble: internal context only (no talk track, no customer question, never a
    # risk or an opening on your accounts). Merged with flaw_markers.
    "incident_markers": ["security incident", "data incident", "cyberattack", "cyber attack", "ransomware", "hacked", "data leak",
                         "exposed records", "warning letter", "recall", "consent decree", "fined", "fine of", "penalt", "lawsuit",
                         "sued", "class action", "enforcement action", "under investigation", "sanction", "regulator"],
    # a vendor's own compliance or certification claim: shown as "the vendor's own claim, not verified", never repeated as fact
    "claim_markers": ["certified", "certification", "certifies", "compliant", "soc 2", "soc2", "hipaa", "part 11", "iso 27001",
                      "iso/iec", "fedramp", "accredit", "fda approved", "fda-approved", "fda cleared", "fda-cleared", "fda clearance"],
    # price moves and AI launches are what customers ask about: they count toward a card even with no other marker
    "move_markers": {"points": 20, "markers": ["price increase", "price rise", "raises prices", "raises its prices", "new pricing",
                                               "price change", "ai agent", "ai assistant", "copilot", "generative ai", "agentic"]},
    # pillar keywords count toward the score (an item in a watched category is not "no effect found")
    "pillar_points": 10,
    "marketing_only": ["webinar", "register now", "join us", "ebook", "whitepaper", "podcast", "award", "case study", "customer story"],
    "movement_words": ["announc", "introduc", "launch", "release", "now available", "generally available", "deprecat", "retire",
                       "adds", "new ", "update", "unveil", "expands", "is here", "outage", "acquire", "cve-"],
    "tier_weights": {"primary": 1.5, "secondary": 1.2, "watch": 1.0},
    "levels": {"critical": 70, "high": 40, "medium": 18},
    "this_week_days": 7,
    "sweep_window_days": 35,
    "min_sources_answered": 0.6,
}

norm = lambda s: re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def read_raw(path=None) -> dict:
    import sentinel_paths as sp
    p = Path(path or sp.MARKET)
    return json.loads(p.read_text(encoding="utf-8"))


def load(path=None) -> dict:
    """The market with every default filled in. Raises when the file is missing or not JSON."""
    m = read_raw(path)
    m["brief"] = _merge(DEFAULT_BRIEF, m.get("brief") or {})
    raw_sc = m.get("scoring") or {}
    m["scoring"] = _merge(DEFAULT_SCORING, raw_sc)
    # the incident, claim and move words a market file names are added to the defaults, never in place of them
    # (set-up's reviewed scoring_changes answer writes only the words the CSM added)
    for k in ("incident_markers", "claim_markers"):
        if isinstance(raw_sc.get(k), list):
            m["scoring"][k] = list(dict.fromkeys(DEFAULT_SCORING[k] + [str(x).lower() for x in raw_sc[k]]))
    mv = raw_sc.get("move_markers")
    if isinstance(mv, (list, dict)):
        extra = mv if isinstance(mv, list) else mv.get("markers") or []
        m["scoring"]["move_markers"] = {"points": (mv.get("points") if isinstance(mv, dict) and mv.get("points") is not None else DEFAULT_SCORING["move_markers"]["points"]),
                                        "markers": list(dict.fromkeys(DEFAULT_SCORING["move_markers"]["markers"] + [str(x).lower() for x in extra]))}
    for key in ("products", "pillars", "vendors", "publications", "own_sources", "positioning_sources", "bundles"):
        m.setdefault(key, [])
    for v in m["vendors"]:
        v.setdefault("aliases", []); v.setdefault("exact_case_aliases", []); v.setdefault("competes_with", [])
        v.setdefault("sources", []); v.setdefault("tier", "watch"); v.setdefault("role", "competitor")
    for p in m["products"]:
        p.setdefault("keywords", []); p.setdefault("short", short_name(p["name"], m.get("company", "")))
    return m


def short_name(product: str, company: str) -> str:
    """'<Company> <Product>' -> '<Product>' (the agent pack adds the company name back)."""
    if company and product.lower().startswith(company.lower() + " "):
        return product[len(company) + 1:]
    return product


# ---------------------------------------------------------------- look-ups
def company(m) -> str:
    return m.get("company") or "your company"


def product_names(m) -> list[str]:
    return [p["name"] for p in m["products"]]


def product_by_name(m, name: str):
    return next((p for p in m["products"] if p["name"] == name or p["short"] == name), None)


def pillar(m, pid: str):
    return next((p for p in m["pillars"] if p["id"] == pid), None)


def pillar_name(m, pid: str) -> str:
    p = pillar(m, pid)
    return p["name"] if p else (pid or "")


def vendor(m, name: str):
    """The configured vendor a name (or one of its aliases) refers to, or None."""
    n = norm(name)
    for v in m["vendors"]:
        if n in [norm(v["name"])] + [norm(a) for a in v["aliases"]] + [norm(a) for a in v["exact_case_aliases"]]:
            return v
    return None


def _alias_patterns(m):
    """(vendor, compiled pattern) for every name and alias; exact-case aliases keep their capitals."""
    out = []
    for v in m["vendors"]:
        exact = set(v["exact_case_aliases"])
        loose = sorted({v["name"], *v["aliases"]} - exact, key=len, reverse=True)
        for a in loose:
            if len(norm(a)) >= 3:
                out.append((v, re.compile(r"(?<![A-Za-z0-9])" + re.escape(a) + r"(?![A-Za-z0-9])", re.I)))
        for a in v["exact_case_aliases"]:
            out.append((v, re.compile(r"(?<![A-Za-z0-9])" + re.escape(a) + r"(?![A-Za-z0-9])")))
    return out


def vendors_named(m, text: str) -> list[dict]:
    """Every configured vendor whose name or alias appears in the text, in order of first appearance."""
    found = []
    for v, rx in _alias_patterns(m):
        hit = rx.search(text or "")
        if hit:
            found.append((hit.start(), v))
    seen, out = set(), []
    for _, v in sorted(found, key=lambda x: x[0]):
        if v["name"] not in seen:
            seen.add(v["name"]); out.append(v)
    return out


def all_sources(m) -> list[dict]:
    """Every feed the sweep polls, with who it belongs to: vendors, publications and the company's own feeds."""
    out = []
    for v in m["vendors"]:
        for s in v["sources"]:
            out.append({**s, "vendor": v["name"], "role": v["role"], "pillar": v.get("pillar"), "tier": v["tier"]})
    for p in m["publications"]:
        for s in p.get("sources") or []:
            out.append({**s, "vendor": p["name"], "role": "publication", "pillar": None, "tier": "watch"})
    for s in m["own_sources"]:
        out.append({**s, "vendor": company(m), "role": "self", "pillar": None, "tier": "primary"})
    return out


def source_id(src: dict) -> str:
    """A stable, readable name for one feed: vendor plus a short hash of its address."""
    import hashlib
    return f"{norm(src['vendor']).replace(' ', '-')}-{hashlib.sha1(src['url'].encode()).hexdigest()[:6]}"


# ---------------------------------------------------------------- checks
def _url_ok(u) -> bool:
    return isinstance(u, str) and re.match(r"^https?://[^\s/]+\.[^\s/]+", u) is not None


def problems(m: dict) -> list[str]:
    """Plain-language problems with a raw (not default-filled) market file. Empty when it is usable."""
    out = []
    if not isinstance(m, dict):
        return ["the file is not a JSON object"]
    if m.get("schema") not in (None, SCHEMA):
        out.append(f"schema is {m.get('schema')!r}; this engine reads {SCHEMA!r}")
    if not (m.get("company") or "").strip():
        out.append("company is missing: name your company")
    prods = m.get("products") or []
    if not prods:
        out.append("products is empty: list at least one of your products (name and one line on what it does)")
    names = set()
    for i, p in enumerate(prods, 1):
        if not (p.get("name") or "").strip():
            out.append(f"product {i} has no name"); continue
        if p["name"] in names: out.append(f"product {p['name']!r} is listed twice")
        names.add(p["name"])
        if not (p.get("what") or "").strip():
            out.append(f"product {p['name']!r} has no one-line description ('what')")
    pills = m.get("pillars") or []
    if not pills:
        out.append("pillars is empty: name at least one market category to watch")
    pids = set()
    for i, p in enumerate(pills, 1):
        if not p.get("id"):
            out.append(f"pillar {i} has no id"); continue
        if p["id"] in pids: out.append(f"pillar id {p['id']!r} is used twice")
        pids.add(p["id"])
        if not p.get("name"): out.append(f"pillar {p['id']!r} has no name")
        if not p.get("keywords"): out.append(f"pillar {p['id']!r} has no keywords, so nothing can be matched to it")
    vnames = set()
    for i, v in enumerate(m.get("vendors") or [], 1):
        label = v.get("name") or f"vendor {i}"
        if not v.get("name"): out.append(f"vendor {i} has no name")
        elif norm(v["name"]) in vnames: out.append(f"vendor {label!r} is listed twice")
        vnames.add(norm(v.get("name")))
        if not v.get("pillar"): out.append(f"vendor {label!r} has no pillar")
        elif v["pillar"] not in pids: out.append(f"vendor {label!r} names pillar {v['pillar']!r}, which is not in pillars")
        if v.get("tier", "watch") not in TIERS: out.append(f"vendor {label!r} has tier {v.get('tier')!r}; use one of {', '.join(TIERS)}")
        if v.get("role", "competitor") not in ROLES: out.append(f"vendor {label!r} has role {v.get('role')!r}; use one of {', '.join(ROLES)}")
        for pr in v.get("competes_with") or []:
            if pr not in names:
                out.append(f"vendor {label!r} competes with {pr!r}, which is not one of your products ({', '.join(sorted(names)) or 'none listed'})")
        if v.get("role", "competitor") == "competitor" and not v.get("competes_with") and v.get("pillar") in pids:
            pass   # a vendor watched for context (competes with nothing of yours) is allowed
        if norm(v.get("name")) == norm(m.get("company")):
            out.append(f"vendor {label!r} is your own company; put your own feeds under own_sources")
        out += _source_problems(v.get("sources"), f"vendor {label!r}", need=True)
    for i, p in enumerate(m.get("publications") or [], 1):
        out += _source_problems(p.get("sources"), f"publication {p.get('name') or i!r}", need=True)
    out += _source_problems(m.get("own_sources"), "own_sources", need=False)
    for i, s in enumerate(m.get("positioning_sources") or [], 1):
        if not _url_ok(s.get("url")): out.append(f"positioning source {i} has no usable url")
    b = m.get("brief") or {}
    if b.get("audience", "csm") not in AUDIENCES: out.append(f"brief.audience is {b.get('audience')!r}; use csm or csm_and_manager")
    for s in (b.get("sections") or {}):
        if s not in SECTIONS: out.append(f"brief.sections has an unknown section {s!r}; known: {', '.join(SECTIONS)}")
    for k in ("max_cards", "max_risks", "max_wins"):
        if k in b and (not isinstance(b[k], int) or b[k] < 0): out.append(f"brief.{k} must be a whole number of 0 or more")
    if "monthly_spend_cap_usd" in b and (not isinstance(b["monthly_spend_cap_usd"], (int, float)) or b["monthly_spend_cap_usd"] < 0):
        out.append("brief.monthly_spend_cap_usd must be a number of 0 or more (0 means the model never runs)")
    day = ((b.get("delivery") or {}).get("day") or "monday").lower()
    if day not in DAYS: out.append(f"brief.delivery.day is {day!r}; use a weekday name")
    for job in (b.get("models") or {}):
        if job not in MODEL_JOBS: out.append(f"brief.models has an unknown job {job!r}; known: {', '.join(MODEL_JOBS)}")
    if (b.get("publish") or {}).get("target", "none") not in TARGETS:
        out.append(f"brief.publish.target is {(b.get('publish') or {}).get('target')!r}; use none or github_pages")
    for t in ((m.get("scoring") or {}).get("tests") or {}):
        if t not in TESTS: out.append(f"scoring.tests has an unknown test {t!r}; the four tests are {', '.join(TESTS)}")
    return out


def _source_problems(sources, who: str, need: bool) -> list[str]:
    out = []
    if need and not sources:
        out.append(f"{who} has no sources: add a feed (python3 apps/sentinel/discover_sources.py can find one)")
    for j, s in enumerate(sources or [], 1):
        if s.get("kind") not in KINDS: out.append(f"{who} source {j} has kind {s.get('kind')!r}; use one of {', '.join(KINDS)}")
        if not _url_ok(s.get("url")): out.append(f"{who} source {j} has no usable url ({s.get('url')!r})")
    return out


def warnings(m: dict) -> list[str]:
    """Things that are allowed but worth saying (a raw market file)."""
    out = []
    if not m.get("positioning_sources"):
        out.append("no positioning_sources: the brief will have no battlecards (they are written only from your own public pages)")
    pids = {p.get("id") for p in m.get("pillars") or []}
    used = {v.get("pillar") for v in m.get("vendors") or []}
    waiting = [w for w in m.get("_without_feeds") or [] if isinstance(w, dict) and w.get("name")]   # named in set-up, no confirmed feed yet
    for p in sorted(pids - used - {None}):
        named = sorted(w["name"] for w in waiting if w.get("pillar") == p)
        out.append(f"pillar {p!r} has no vendor with a feed: it will show as not watched" + (f" ({', '.join(named)} named, no feed confirmed yet)" if named else ""))
    covered = {pr for v in m.get("vendors") or [] for pr in v.get("competes_with") or []}
    for p in m.get("products") or []:
        if p.get("name") and p["name"] not in covered:
            named = sorted(w["name"] for w in waiting if p["name"] in (w.get("competes_with") or []))
            out.append(f"no vendor with a feed competes with {p['name']!r}: no card can put it at risk"
                       + (f" until a feed is confirmed for {', '.join(named)}" if named else ""))
    import score as _sc
    for p in m.get("products") or []:
        gen = [k for k in p.get("keywords") or [] if str(k).strip().lower() in _sc.GENERIC_WORDS]
        if gen:
            out.append(f"product {p.get('name')!r} has generic keyword(s) {', '.join(repr(k) for k in gen)}: they are ignored, because they would make every competitor item a replace; use words only your product's area uses")
    if not m.get("own_sources"):
        out.append("no own_sources: the brief cannot report your own company's changes (conflict and grow cards about your products)")
    return out


def summary(m: dict) -> str:
    srcs = all_sources(m)
    lines = [f"{company(m)}: {len(m['products'])} product(s), {len(m['pillars'])} pillar(s), {len(m['vendors'])} vendor(s), "
             f"{len(m['publications'])} publication(s), {len(srcs)} feed(s), {len(m['positioning_sources'])} positioning page(s)"]
    for p in m["pillars"]:
        vs = [v["name"] for v in m["vendors"] if v.get("pillar") == p["id"]]
        lines.append(f"  {p['id']}: {p['name']} ({len(vs)} vendor(s): {', '.join(vs) or 'none'})")
    return "\n".join(lines)


if __name__ == "__main__":
    mk = load()
    print(summary(mk))
    for p in problems(read_raw()):
        print("  problem:", p)

#!/usr/bin/env python3
"""Make the company pack describe your company: product names, add-ons, bundles, competitors, ticket categories, the CSM.

Usage: python3 scripts/setup_company.py <answers.json> [--check]
       <answers.json> is the small format below or the interview's own state/setup/answers.json (so one company interview can be
       reused for a team: docs/TEAM_ROLLOUT.md). The profile is set to "own" unless the file names another one.
       (example: config/company_answers.example.json, an invented company)
Reads a small answers file and replaces only the vocabulary sections of config/company.json: company, csm name and
time zone, core_product, products, competitors, ticket categories, the product and category of the two ticket-pattern
expansion triggers (one per add-on that answers a ticket category: E-02, E-03, then E-12 to E-15), the speaker marker for your own staff in transcripts, trigger names that carry the
old company name, and, when given, the core features and the platform-capability phrases. Optional keys (written by
the set-up interview, scripts/setup_interview.py): unit {singular, plural, live_word, live_noun}, expiring_dependencies
[{id, name, field, playbook, column}], speaker_marker, segment {rule: top_n|column|list, ...}, bundling_suites,
platform_vendors, plan_tiers, edit_capture {enabled, source} (optional; off unless the CSM said yes), telemetry_cadence (daily|weekly|monthly -> adoption.telemetry_cadence), usage {volume_unit,
value_basis, has_allowance, drop_pct_30d, rise_pct_30d} (value shown by a usage volume -> the usage block), profile (a value other than
"dummy" also drops the pinned demo date), and threshold_changes
{"section.key": number}: the only numbers that may move, because the CSM typed them. Every other threshold, point,
window and limit is kept; the script refuses to write if any other number would change.
It also writes what config names and the pack does not ship: a pitch playbook per add-on trigger (from playbooks/_templates/addon-pitch.md)
and a renewal playbook per expiring dependency (playbooks/_templates/dependency-renewal.md) when no file of that name exists, drops the
demo's own unused ones (kept in demo/playbooks when the interview archived the demo), and, for a real company, blanks the demo links in
config/resources.json. A company with no add-on has no add-on expansion triggers.
Then it lists every file that still names the old company or products (playbooks, resources, skills, agents,
commands, scripts) for a person to review. With --check it reports and writes nothing.
"""
import copy, json, re, shutil, sys
from pathlib import Path
from zoneinfo import ZoneInfo
from common import ROOT, kw_regex, tickets_of, load_company_raw, update_company, COMPANY_OVERLAY_REL
from common import plural as count_noun
import cluster_tickets

CFG = ROOT / "config/company.json"
SCAN = ["playbooks/*.md", "config/*.json", "config/*.md", ".claude/skills/*/*.md", ".claude/agents/*.md", ".claude/commands/*.md", "scripts/*.py"]
SKIP = {"config/company.json", "config/company_answers.example.json", "config/company_answers.json", "scripts/setup_company.py"}

TICKET_TRIGGER_IDS = ["E-02", "E-03", "E-12", "E-13", "E-14", "E-15"]      # E-04 to E-11 are other expansion triggers
GENERIC_BUYERS = ["Administrator", "Admin", "Owner", "Head of", "Director", "Manager"]      # contact titles matched for a new pitch; change them in config expansion.buyer_titles
TEMPLATES = "playbooks/_templates"

def slug(s, sep="-"):
    """An ASCII id from a name; a name with no Latin letters or digits gets a short stable code, never one shared "x"."""
    return re.sub(r"[^a-z0-9]+", sep, (s or "").lower()).strip(sep) or "x" + __import__("hashlib").sha1(str(s or "").encode("utf-8")).hexdigest()[:6]

def pitch_play(addon, company, taken=()):
    """The play slug for an add-on's pitch: its name without the company's, then -pitch (Acme Insights -> insights-pitch). Unique among `taken`."""
    n = re.sub(r"^\s*" + re.escape(company or "") + r"\s+", "", addon, flags=re.I) if company else addon
    base = slug(n) + "-pitch"; out, i = base, 2
    while out in taken: out, i = f"{base}-{i}", i + 1
    return out

def ticket_triggers(exp):
    """[(id, rule)] of the ticket-pattern triggers in an expansion section (a product and a play)."""
    return [(k, v) for k, v in (exp or {}).items() if isinstance(v, dict) and v.get("product") and v.get("play")]

def numbers(node, path=()):
    """Every number in the config by its path: the thresholds that must not move."""
    if isinstance(node, bool) or node is None: return {}
    if isinstance(node, (int, float)): return {path: node}
    items = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else []
    out = {}
    for k, v in items: out.update(numbers(v, path + (k,)))
    return out

def validate(ans, old):
    errs = []
    for k in ("company", "core_product", "competitors", "csm"):
        if not ans.get(k): errs.append(f"answers: '{k}' is missing")
    if not isinstance(ans.get("addons"), list): errs.append("answers: 'addons' is missing (a list; empty when the company sells none)")
    if errs: return errs
    products = [ans["core_product"]] + [a.get("name") for a in ans["addons"]] + list(ans.get("bundles") or [])
    cats = ans.get("ticket_categories") or old["ticket_categories"]
    with_cat = [a for a in ans["addons"] if a.get("ticket_category")]
    if len(with_cat) > len(TICKET_TRIGGER_IDS): errs.append(f"answers: at most {len(TICKET_TRIGGER_IDS)} add-ons can each answer a ticket category")
    used = [a["ticket_category"] for a in with_cat]
    if len(set(used)) != len(used): errs.append("answers: each ticket category can be answered by one add-on only (two add-ons on one category would pitch twice for one pattern)")
    for a in ans["addons"]:
        if not a.get("name"): errs.append("answers: an add-on has no name")
        if a.get("ticket_category") and a["ticket_category"] not in cats: errs.append(f"answers: add-on {a.get('name')} answers ticket category '{a['ticket_category']}', which is not in the ticket categories")
    for c in ans["competitors"]:
        bad = [p for p in c.get("competes_with") or [] if p not in products]
        if not c.get("name") or not c.get("competes_with"): errs.append(f"answers: competitor {c.get('name')} needs a name and competes_with")
        if bad: errs.append(f"answers: competitor {c.get('name')} competes with {', '.join(bad)}, which is not one of your products ({', '.join(products)})")
    keep = set()      # the pre-labeller reads its words from the company's own categories now, so no category id is required
    if ans.get("ticket_categories") and keep - set(ans["ticket_categories"]):
        errs.append(f"answers: ticket categories must keep the ids the keyword pre-labeller can suggest ({', '.join(sorted(keep - set(ans['ticket_categories'])))}). "
                    "Redefine them in your own words instead of dropping them, until scripts/cluster_tickets.py's keyword list is rewritten for your products")
    for k, v in (ans.get("ticket_categories") or {}).items():
        if not isinstance(v, dict) or not v.get("definition"): errs.append(f"answers: ticket category '{k}' needs a definition")
        elif "keywords" in v and not (isinstance(v["keywords"], list) and all(isinstance(w, str) and w.strip() for w in v["keywords"])):
            errs.append(f"answers: ticket category '{k}': keywords must be a list of words or phrases (an empty list means the pre-labeller never guesses it)")
    try: ZoneInfo(ans["csm"].get("timezone") or "")
    except Exception: errs.append(f"answers: csm.timezone '{ans['csm'].get('timezone')}' is not an IANA time zone (for example Europe/London)")
    if not ans["csm"].get("name"): errs.append("answers: csm.name is missing")
    u = ans.get("unit")
    if u is not None and not all(isinstance(u.get(k), str) and u.get(k).strip() for k in ("singular", "plural", "live_word", "live_noun")):
        errs.append("answers: unit needs singular, plural, live_word and live_noun (for example seat, seats, activated, activation)")
    deps = ans.get("expiring_dependencies")
    if deps is not None:
        if len(deps) > 3: errs.append("answers: at most three expiring dependencies (A-14, A-15, A-16)")
        for d in deps:
            if not (d.get("id") and d.get("name") and str(d.get("field", "")).endswith("_expiry") and d.get("playbook")):
                errs.append(f"answers: expiring dependency {d.get('name')} needs id, name, field (ending in _expiry) and playbook")
    u = ans.get("usage")
    if u is not None:
        if not str(u.get("volume_unit") or "").strip(): errs.append("answers: usage needs volume_unit (what the usage volume is called, for example API calls)")
        if u.get("value_basis", "volume") not in ("volume", "both"): errs.append("answers: usage.value_basis must be volume or both")
        for k, top in (("drop_pct_30d", 100), ("rise_pct_30d", 500)):
            v = u.get(k)
            if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= top): errs.append(f"answers: usage.{k} must be a whole number from 1 to {top}")
    if ans.get("telemetry_cadence") not in (None, "", "daily", "weekly", "monthly"): errs.append("answers: telemetry_cadence must be daily, weekly or monthly")
    seg = ans.get("segment")
    if seg is not None and seg.get("rule") not in ("top_n", "column", "list", "arr_min"): errs.append("answers: segment.rule must be top_n, arr_min, column or list")
    qp = ans.get("quiet_periods")
    if qp is not None:
        for x in qp:
            if not (isinstance(x, dict) and x.get("name") and re.fullmatch(r"(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])", str(x.get("from"))) and re.fullmatch(r"(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])", str(x.get("to")))):
                errs.append(f"answers: quiet period {x} needs a name and from/to as MM-DD (for example 12-20 and 01-06)")
            elif x.get("accounts") is not None and not (isinstance(x["accounts"], list) and all(isinstance(a, str) and a for a in x["accounts"])):
                errs.append(f"answers: quiet period {x.get('name')}: accounts must be a list of account names (leave it out for every account)")
    n_cat = len(with_cat)
    for k, v in (ans.get("threshold_changes") or {}).items():
        mt = re.fullmatch(r"expansion\.(E-\d+)\.min_tickets_90d", k)
        if mt:      # the ticket count of an add-on pitch: any trigger this company has, so it is checked against the add-ons given, not the config being replaced
            if mt.group(1) not in TICKET_TRIGGER_IDS[:n_cat]: errs.append(f"answers: threshold_changes names '{k}', but you have {count_noun(n_cat, 'add-on')} with a ticket category")
            elif isinstance(v, bool) or not isinstance(v, int) or v < 1: errs.append(f"answers: threshold_changes '{k}' needs a whole number above zero")
            continue
        cur = old
        for part in k.split("."): cur = cur.get(part) if isinstance(cur, dict) else None
        if isinstance(cur, bool) or not isinstance(cur, (int, float)): errs.append(f"answers: threshold_changes names '{k}', which is not a number in the config")
        elif isinstance(v, bool) or not isinstance(v, (int, float)): errs.append(f"answers: threshold_changes '{k}' needs a number")
    return errs

def _min_tickets(old, i):
    """The ticket count line of the i-th ticket trigger: the shipped one when there is one, else the first shipped one (a threshold is never invented)."""
    rules = ticket_triggers(old["expansion"])
    if not rules:
        demo = ROOT / "demo/config/company.json"
        rules = ticket_triggers(json.loads(demo.read_text(encoding="utf-8"))["expansion"]) if demo.is_file() else []
    if not rules: raise SystemExit("STOP: no ticket-pattern expansion trigger in the config to take the ticket count line from")
    return (rules[i] if i < len(rules) else rules[0])[1]["min_tickets_90d"]

def build_expansion(new, old, ans):
    """One ticket-pattern trigger per add-on that answers a ticket category, each with its own pitch play; none for a company with no add-on.
    The threshold of each is the shipped one. buyer_titles and promotional_plays follow the play slugs."""
    co = ans["company"]; names = new.get("ticket_category_names") or old.get("ticket_category_names") or {}
    old_rules = ticket_triggers(old["expansion"]); old_plays = {r["play"] for _, r in old_rules}
    taken, rules = set(), {}
    for i, a in enumerate([a for a in ans["addons"] if a.get("ticket_category")]):
        play = pitch_play(a["name"], co, taken); taken.add(play)
        cat = a["ticket_category"]
        rules[TICKET_TRIGGER_IDS[i]] = {"category": cat, "min_tickets_90d": _min_tickets(old, i), "product": a["name"], "play": play,
                                        "plain_title": f"Offer help with {tickets_of(names.get(cat, cat.replace('_', ' ')))}"}
    ex = {}; put = False
    for k, v in old["expansion"].items():
        if k in {t for t, _ in old_rules}:
            if not put: ex.update(rules); put = True
            continue
        ex[k] = v
    if not put: ex.update(rules)
    buyers = {k: v for k, v in (ex.get("buyer_titles") or {}).items() if k not in old_plays}
    if ans.get("profile") not in (None, "dummy"):      # the demo's buyers are its own field-service roles; another company's contact roles are not, so the generic buyer roles stand in until the CSM edits expansion.buyer_titles
        buyers = {k: (list(GENERIC_BUYERS) if any(re.search(r"\bIT\b|CIO|CISO|Security|Identity|Service Manager|Operations Director|Managing Director|COO|Health and Safety|Compliance Manager|Customer Service", x) for x in v) else v) for k, v in buyers.items()}
    ex["buyer_titles"] = {**{r["play"]: list(GENERIC_BUYERS) for r in rules.values()}, **buyers}
    ex["promotional_plays"] = [r["play"] for r in rules.values()] + [p for p in ex.get("promotional_plays") or [] if p not in old_plays]
    new["expansion"] = ex
    hx = (new.get("health") or {}).get("expansion")      # the account status counts a signal only if its trigger id has points: a further add-on trigger is worth what the first ticket trigger is
    first = next(iter(old_rules), (None, None))[0]
    if hx and first and first in (hx.get("points") or {}):
        for tid in rules:
            if tid not in hx["points"]: hx["points"][tid] = hx["points"][first]
            if first in (hx.get("customer_evidence_triggers") or []) and tid not in hx["customer_evidence_triggers"]: hx["customer_evidence_triggers"].append(tid)

def build(ans, old):
    new = copy.deepcopy(old); co, oldco = ans["company"], old["company"]
    olds = [oldco, old["products"]["core"], *old["products"]["addons"], *old["products"]["bundles"], *old.get("_replaced_names", [])]
    new["company"] = co
    new["csm"] = {**old["csm"], "name": ans["csm"]["name"], "timezone": ans["csm"]["timezone"], **({"email": ans["csm"]["email"]} if ans["csm"].get("email") else {})}
    new["core_product"] = ans["core_product"]
    new["products"] = {"core": ans["core_product"], "addons": [a["name"] for a in ans["addons"]], "bundles": list(ans.get("bundles") or []),
                       "_note": "Written by scripts/setup_company.py from the answers file. Product and plan names change: re-read your own public pages before real use."}
    new["competitors"] = [{"name": c["name"], "aliases": c.get("aliases") or [c["name"]], **({"exact_case_aliases": c["exact_case_aliases"]} if c.get("exact_case_aliases") else {}),
                           "competes_with": c["competes_with"]} for c in ans["competitors"]]
    if ans.get("ticket_categories"):
        new["ticket_categories"] = {k: v["definition"] for k, v in ans["ticket_categories"].items()}
        new["ticket_category_names"] = {k: v.get("name") or k.replace("_", " ") for k, v in ans["ticket_categories"].items()}
        # keywords the CSM gave (or the interview derived) steer the pre-labeller; the demo's keywords never carry over to another company's categories
        new["ticket_category_keywords"] = {k: v["keywords"] for k, v in ans["ticket_categories"].items() if isinstance(v.get("keywords"), list)}
        new.pop("ticket_category_fallback", None)
    build_expansion(new, old, ans)
    new["risk"]["employee_speaker_markers"] = [f"({co})"]
    word = kw_regex([oldco])
    for t in new["risk"]["triggers"].values(): t["name"] = word.sub(co, t["name"])
    if ans.get("core_features"): new["adoption"]["core_features"] = list(ans["core_features"])
    if ans.get("core_features") or "feature_names" in ans: new["adoption"]["feature_names"] = dict(ans.get("feature_names") or {})   # plain names for your feature ids
    if ans.get("platform_capability"): new["risk"]["keywords"]["platform_capability"] = list(ans["platform_capability"])
    if "unit" in ans: new["unit"] = {k: ans["unit"][k] for k in ("singular", "plural", "live_word", "live_noun")}
    if ans.get("channel"): new["channel"] = {"default": {"mixed": "unknown"}.get(ans["channel"], ans["channel"]), "company_channel": ans["channel"]}      # direct or partner_led: the default for an account with no channel; mixed: unknown (treated as partner-led for anything commercial) until the export says
    else: new.pop("channel", None)
    if ans.get("data_handling"): new["data_handling"] = dict(ans["data_handling"])      # the approval answer and where approved data may be kept
    else: new.pop("data_handling", None)
    if ans.get("edit_capture"): new["edit_capture"] = {**(new.get("edit_capture") or {}), "enabled": True, "source": "files"}      # optional, the CSM said yes; otherwise the shipped "off" stays
    if "plan_tiers" in ans: new["plan_tiers"] = list(ans["plan_tiers"])      # context only: tiers are not add-ons and create no pitch play
    # How value shows by usage volume, and how often the usage export refreshes. These key names are the only ones: ingest, compute_metrics,
    # the triggers and profile_data read them through scripts/common.py (usage_settings, telemetry_max_age). Not given = not written (shipped behaviour).
    new.pop("usage", None); new.setdefault("adoption", {}).pop("telemetry_cadence", None)
    if ans.get("usage"):
        u = ans["usage"]
        new["usage"] = {"volume_unit": u["volume_unit"], "value_basis": u.get("value_basis", "volume"), "has_allowance": bool(u.get("has_allowance")),
                        **{k: u[k] for k in ("drop_pct_30d", "rise_pct_30d") if u.get(k) is not None}}
    if ans.get("telemetry_cadence"): new["adoption"]["telemetry_cadence"] = ans["telemetry_cadence"]
    new["adoption"].pop("quiet_periods", None)
    if ans.get("quiet_periods"): new["adoption"]["quiet_periods"] = [dict(x) for x in ans["quiet_periods"]]      # seasons the CSM named: month-day, every year
    if "expiring_dependencies" in ans: new["adoption"]["expiring_dependencies"] = [dict(d) for d in ans["expiring_dependencies"]]
    if "speaker_marker" in ans: new["risk"]["employee_speaker_markers"] = [ans["speaker_marker"]] if ans["speaker_marker"] else []      # "none" stays none: no tag is invented
    if ans.get("segment"):
        seg = ans["segment"]; s2 = {k: v for k, v in new["segment"].items() if k not in ("rule", "column", "white_glove_values", "white_glove_accounts", "white_glove_min_arr")}
        s2["rule"] = seg["rule"]
        if seg["rule"] == "column": s2.update({"column": seg["column"], "white_glove_values": list(seg["white_glove_values"])})
        if seg["rule"] == "list": s2["white_glove_accounts"] = list(seg["accounts"])
        if seg["rule"] == "arr_min": s2["white_glove_min_arr"] = seg["min"]
        new["segment"] = s2
    if "bundling_suites" in ans:   # the demo's suite names go; the generic phrases stay
        demo_words = {c["name"].split()[0].lower() for c in old.get("competitors") or []}
        keep = [k for k in new["risk"]["keywords"]["bundling"] if not any(w in k.lower().split() for w in demo_words)]
        new["risk"]["keywords"]["bundling"] = keep + [x for x in ans["bundling_suites"] if x not in keep]
    if "platform_vendors" in ans: new["platform_vendors"] = list(ans["platform_vendors"])
    for k, v in (ans.get("threshold_changes") or {}).items():
        cur = new; parts = k.split(".")
        for part in parts[:-1]: cur = cur[part]
        cur[parts[-1]] = v
    if ans.get("profile"):
        new["profile"] = ans["profile"]
        if ans["profile"] != "dummy":   # a real company: today is today, and the demo's vendor notes go
            new.pop("today_override", None)
            new["excluded_vendors"] = []
            new["_excluded_vendors_note"] = ("Vendors you do not want: scripts/sync_competitors.py never proposes or adds them, and the brief matcher leaves their cards out. "
                                             "An entry is a plain name (permanent) or {name, since, until: next_monthly_sweep, why}. Compared by name, ignoring case and punctuation.")
            new["_competitors_note"] = ("aliases are the words searched for in calls and tickets, and the names matched against the weekly brief. competes_with says which of your "
                                        "products each one puts at risk. exact_case_aliases are searched with their capital letters kept, for a vendor whose name is also an ordinary word.")
            if not ans["csm"].get("email"): new["csm"]["email"] = ""
    gone = [n for n in dict.fromkeys(olds) if n and n not in ([co, ans["core_product"]] + new["products"]["addons"] + new["products"]["bundles"])]
    if ans.get("profile") and ans["profile"] != "dummy": new.pop("_replaced_names", None)   # the demo's names are kept in demo/config, not here
    else: new["_replaced_names"] = gone
    return new, gone

def moved_numbers(base, new, changes):
    """Numbers that differ from the shipped config other than the ones the CSM changed: {path: (was, would be)}."""
    allowed = {tuple(k.split(".")) for k in changes}
    dropped = {t for t, _ in ticket_triggers(base["expansion"])} - {t for t, _ in ticket_triggers(new["expansion"])}      # a company with fewer add-ons has fewer triggers
    nb, nn = numbers(base), numbers(new)
    # the usage lines (usage.drop_pct_30d, usage.rise_pct_30d) have no shipped value: they exist only because the CSM typed them, so a new answer replaces them
    return {".".join(map(str, k)): (v, nn.get(k)) for k, v in nb.items() if nn.get(k) != v and k not in allowed and not (k[0] == "expansion" and k[1] in dropped) and k[0] != "usage"}

def rename_pairs(old, new):
    """(old text, new text) for every demo name with a counterpart in the new config, longest first; addresses too."""
    pairs = [(old["core_product"], new["core_product"])]
    pairs += [(o["product"], n["product"]) for (_, o), (_, n) in zip(ticket_triggers(old["expansion"]), ticket_triggers(new["expansion"]))]
    ob, nb = old["products"].get("bundles") or [], new["products"].get("bundles") or []
    pairs += list(zip(ob, nb)) + [(b, new["core_product"]) for b in ob[len(nb):]]
    pairs += [(old["company"], new["company"])]
    so, sn = re.sub(r"[^a-z0-9]", "", old["company"].lower()), re.sub(r"[^a-z0-9]", "", new["company"].lower())
    pairs += [(f"{so}.example", f"{sn}.example"), (so, sn)]
    return sorted({(a, b) for a, b in pairs if a and b and a != b}, key=lambda p: -len(p[0]))

def still_naming(gone, new, old):
    """Files (and the new config itself) that still name the old company or products, with line numbers."""
    demo = ROOT / "demo/config/company.json"
    if demo.is_file():   # after set-up the demo's names live in demo/config: keep looking for them
        d = json.loads(demo.read_text(encoding="utf-8")); gone = list(dict.fromkeys(list(gone) + [n for n in [d["company"], d["core_product"], *d["products"]["addons"], *d["products"]["bundles"]] if n not in json.dumps(new)]))
    if not gone: return [], []
    pat = kw_regex(gone); out = []
    texts = [("config/company.json (as it would be written)", json.dumps({k: v for k, v in new.items() if k != "_replaced_names"}, indent=1))]
    for g in SCAN:
        for p in sorted(ROOT.glob(g)):
            rel = str(p.relative_to(ROOT))
            if rel not in SKIP: texts.append((rel, p.read_text(errors="replace", encoding="utf-8")))
    for rel, text in texts:
        lines = [i for i, l in enumerate(text.splitlines(), 1) if pat.search(l)]
        if lines: out.append((rel, lines))
    words = {w.lower() for n in gone for w in re.findall(r"[A-Za-z]+", n) if w.lower() != old["company"].lower() and len(w) > 3}
    plays = sorted({p for p in [t.get("play") for t in old["risk"]["triggers"].values()] + [v.get("play") for v in old["expansion"].values() if isinstance(v, dict)] + list(old["expansion"].get("buyer_titles", {}))
                    if p and any(w in p.split("-") for w in words)})
    return out, plays

def _display(name):
    """A name as it reads inside a sentence: first letter lower case unless the name starts with an acronym or a capitalised word pair."""
    return name[:1].lower() + name[1:] if len(name) > 1 and name[1].islower() else name

def _plain(s):
    """Text from the CSM's own answer, made safe to write into a play: no placeholder braces, one line."""
    return re.sub(r"\s+", " ", str(s or "").replace("{", "(").replace("}", ")")).strip()

def write_playbooks(new, old, archive=None, root=None, ans=None):
    """Make the playbooks config names exist, and drop the shipped ones nothing names any more.
    Creates playbooks/<play>.md for every ticket-pattern trigger and every expiring dependency that has no file (from playbooks/_templates/);
    never overwrites a file. Removes the demo's own pitch and renewal playbooks the new config no longer names, only when the config being
    replaced was the demo (a later re-run leaves an earlier set-up's files alone); with `archive` they are moved there, else deleted
    (they stay in git history). Returns (created names, removed names, kept-but-unused names)."""
    root = Path(root) if root else ROOT; pb = root / "playbooks"; created, removed, unused = [], [], []
    def make(play, tpl, subs):
        f = pb / f"{play}.md"
        if f.is_file(): return
        t = (root / TEMPLATES / tpl).read_text(encoding="utf-8")
        for k, v in subs.items(): t = t.replace(f"[[{k}]]", v)
        f.write_text(t, encoding="utf-8"); created.append(play)
    about = {a.get("name"): a.get("about") or a.get("what") for a in (ans or {}).get("addons") or []}
    for tid, r in ticket_triggers(new["expansion"]):      # each pitch says what its own add-on does and which ticket category it answers
        cat = r.get("category"); name = (new.get("ticket_category_names") or {}).get(cat) or str(cat).replace("_", " ")
        dfn = (new.get("ticket_categories") or {}).get(cat) or name
        make(r["play"], "addon-pitch.md", {"play": r["play"], "trigger": tid, "about": _plain(about.get(r["product"])) or "not given at set-up: add one line here",
                                           "category_definition": _plain(dfn)})
    for d in (new.get("adoption") or {}).get("expiring_dependencies") or []:
        n = d["name"]; make(d["playbook"], "dependency-renewal.md", {"play": d["playbook"], "trigger": d["id"], "dependency": _display(n), "Dependency": n[:1].upper() + n[1:]})
    now = {r["play"] for _, r in ticket_triggers(new["expansion"])} | {d["playbook"] for d in (new.get("adoption") or {}).get("expiring_dependencies") or []}
    was = [r["play"] for _, r in ticket_triggers(old["expansion"])] + [d["playbook"] for d in (old.get("adoption") or {}).get("expiring_dependencies") or []]
    for play in dict.fromkeys(was):
        f = pb / f"{play}.md"
        if play in now or not f.is_file(): continue
        if old.get("profile") == "dummy":
            if archive: Path(archive).mkdir(parents=True, exist_ok=True); shutil.move(str(f), str(Path(archive) / f.name))
            else: f.unlink()
            removed.append(play)
        else: unused.append(play)
    return created, removed, unused

def blank_resource_links(root=None):
    """Remove the demo's links from config/resources.json (every one is a placeholder on a .example address): the url becomes empty and the entry says
    "add your own link". An entry with no link is not offered to a drafter (it is "not available") and a link written from memory is not in the file, so
    draft check D14 fails it: no invented link reaches a customer draft. Returns how many entries were blanked."""
    p = (Path(root) if root else ROOT) / "config/resources.json"
    if not p.is_file(): return 0
    d = json.loads(p.read_text(encoding="utf-8")); n = 0
    for r in d.get("resources") or []:
        if r.get("url") and (r.get("dummy") or ".example" in r["url"]):
            r["url"] = ""; r["link_needed"] = LINK_NEEDED; r.pop("dummy", None); n += 1
    d["_about"] = ("The only links an agent may put in customer-facing text, apart from the customer's own site. An entry with an empty url has no link yet and is not offered: "
                   "add your own full https:// address in its url (and delete its link_needed line) to switch it on. scripts/check_links.py refuses any link that is not in this file. "
                   "Mark a dead link broken: true; never replace it by guesswork. {{company}}, {{core_product}} and the other placeholders resolve from config/company.json.")
    p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"); return n

LINK_NEEDED = "add your own link here (a full https:// address), then delete this line"

def company_resources(new, old, root=None):
    """Replace the demo's resource entries (guides to the demo's own features and expiring items) with empty entries for THIS company: one per
    core feature, expiring item and add-on, plus the three every company has (a go-live checklist, a starter course, a how-to index). Each has
    no link yet, so nothing is offered to a draft until the CSM adds one. Only when the config being replaced was the demo, and an entry whose
    link the CSM already added is kept. Returns (entries written, demo entries dropped)."""
    p = (Path(root) if root else ROOT) / "config/resources.json"
    if not p.is_file() or old.get("profile") != "dummy" or new.get("profile") == "dummy": return 0, 0
    d = json.loads(p.read_text(encoding="utf-8")); was = d.get("resources") or []
    keep = [r for r in was if r.get("url") and not r.get("dummy") and ".example" not in r["url"]]      # a link the CSM added themselves
    def entry(rid, title, topics, product="{{core_product}}"):
        return {"id": rid, "title": title, "url": "", "link_needed": LINK_NEEDED, "type": "guide", "product": product, "topics": topics, "level": "admin"}
    slug = lambda s_: re.sub(r"[^a-z0-9]+", "-", str(s_).lower()).strip("-") or "x"
    names = (new.get("adoption") or {}).get("feature_names") or {}
    out = [entry("res-go-live-checklist", "{{Live_noun}} checklist", ["provisioning-troubleshooting", "onboarding-stall", "activation-plan"]),
           entry("res-starter-course", "Starter course for a new administrator", ["training-invite", "education-pack"]),
           entry("res-how-to", "How-to guides for {{core_product}}", ["education-pack", "stale-units", "feature-adoption", "deployment-milestone"])]
    for f in (new.get("adoption") or {}).get("core_features") or []:
        out.append(entry(f"res-feature-{slug(f)}", f"Getting started with {names.get(f) or str(f).replace('_', ' ')}", [f, "feature-adoption", "deployment-milestone"]))
    for dep in (new.get("adoption") or {}).get("expiring_dependencies") or []:
        out.append(entry(f"res-renew-{slug(dep['name'])}", f"Renewing the {dep['name']}", [dep["playbook"]]))
    for _, rule in ticket_triggers(new.get("expansion") or {}):
        out.append(entry(f"res-addon-{slug(rule['product'])}", f"Getting started with {rule['product']}", [rule["play"], "activate-product", rule.get("category")], product=rule["product"]))
    have = {r["id"] for r in keep}
    d["resources"] = keep + [r for r in out if r["id"] not in have]
    p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(d["resources"]), len(was) - len(keep)

DEMO_EXPIRY_FIELDS = ("accounting_sync_expiry", "payroll_key_expiry", "maps_key_expiry")
def company_contract(new, old, root=None):
    """config/data_contract.json ships with the demo's own expiring items written in (three expiry fields and the A-14 to A-16 use cases) and
    with aliases that carry a demo product's name. common.contract() already replaces them at read time from config; this writes the same
    into the file, so a person or an agent who opens it does not read the demo's story. Only when the config being replaced was the demo.
    Aliases are header spellings: none is removed except those that hold a demo product word. Returns a list of what changed."""
    p = (Path(root) if root else ROOT) / "config/data_contract.json"
    if not p.is_file() or old.get("profile") != "dummy" or new.get("profile") == "dummy": return []
    c = json.loads(p.read_text(encoding="utf-8")); done = []
    deps = {d_["id"]: d_ for d_ in (new.get("adoption") or {}).get("expiring_dependencies") or []}
    gs = (c.get("sources") or {}).get("gs_company", {}).get("fields", {})
    gone = [f for f in DEMO_EXPIRY_FIELDS if f in gs and f not in {d_["field"] for d_ in deps.values()}]
    for f in gone: gs.pop(f)
    for d_ in deps.values():
        if d_["field"] not in gs:
            gs[d_["field"]] = {"need": "useful", "sparse_ok": False, "aliases": [x for x in dict.fromkeys([d_.get("column"), *(d_.get("aliases") or [])]) if x],
                               "note": "An expiry date configured in adoption.expiring_dependencies."}
    if gone or deps: done.append(f"expiring items: {count_noun(len(gone), 'demo field')} removed, {len(deps)} of yours written")
    uc = []
    for u in c.get("use_cases") or []:
        if u.get("id") in ("A-14", "A-15", "A-16"):
            d_ = deps.get(u["id"])
            if not d_: continue
            u = {**u, "name": f"{d_['name']} expired or expiring", "requires": [f"gs_company.{d_['field']}"]}
        uc.append(u)
    c["use_cases"] = uc
    words = {w for n in [old.get("core_product"), *((old.get("products") or {}).get("addons") or [])] for w in str(n or "").split()[1:]}      # Dispatch, Access, Assure
    n_al = 0
    for src in (c.get("sources") or {}).values():
        for fld in (src.get("fields") or {}).values():
            al = fld.get("aliases")
            if not isinstance(al, list): continue
            kept = [a for a in al if not any(re.search(rf"(?<![A-Za-z]){re.escape(w)}(?![a-z])", str(a)) for w in words)]
            if len(kept) != len(al): n_al += len(al) - len(kept); fld["aliases"] = kept
    pv = gs.get("product_version")
    if pv is not None: pv["aliases"] = list(dict.fromkeys((pv.get("aliases") or []) + ["Product_Version__gc", "Product Version", "Version"]))
    if n_al: done.append(f"{n_al} {'alias' if n_al == 1 else 'aliases'} that carried a demo product name removed")
    p.write_text(json.dumps(c, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return done

def from_interview(d):
    """The answers file in the set-up interview's own format (state/setup/answers.json: {"answers": {id: {"value": ...}}}) turned into the
    shape this script reads, by the same function /setup's apply uses. STOP with the question still open when an answer is missing."""
    import setup_interview as si
    try: return si.setup_company_answers(si.values(d))
    except KeyError as e:
        sys.exit(f"STOP: nothing written. The interview answers are not complete: the question '{e.args[0]}' has no answer (python3 scripts/setup_interview.py next).")

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args: sys.exit("usage: setup_company.py <answers.json> [--check]")
    check = "--check" in sys.argv
    ap = Path(args[0]) if Path(args[0]).is_absolute() else ROOT / args[0]
    ans, old = json.loads(ap.read_text(encoding="utf-8")), load_company_raw()
    if isinstance(ans.get("answers"), dict) and "company" not in ans: ans = from_interview(ans)      # the interview's own answers.json
    ans.setdefault("profile", "own")      # an answers file is a real company's: the profile is set, so the demo's pinned date and generators step aside
    errs = validate(ans, old)
    if errs: sys.exit("STOP: nothing written.\n" + "\n".join(f"  - {e}" for e in errs))
    new, gone = build(ans, old)
    moved = moved_numbers(old, new, ans.get("threshold_changes") or {})
    if moved: sys.exit(f"STOP: nothing written. A threshold would change, which this script never does: {moved}")
    changed = [k for k in new if new[k] != old.get(k)] + [f"{s}.{k}" for s in ("expansion", "risk", "adoption") for k in new[s] if new[s][k] != old[s].get(k)]
    print(f"{'CHECK (nothing written)' if check else 'WRITE'}: {old['company']} -> {ans['company']}; core {old['core_product']} -> {ans['core_product']}; "
          f"add-ons {', '.join(new['products']['addons'])}; {count_noun(len(new['competitors']), 'competitor')}; {len(new['ticket_categories'])} ticket categories")
    print(f"sections replaced: {', '.join(c for c in changed if c not in ('expansion', 'risk', 'adoption'))}")
    trig = ticket_triggers(new["expansion"])
    print("; ".join(f"{t} -> {r['product']} on {r['category']} tickets (play {r['play']})" for t, r in trig) if trig else "no add-on expansion trigger (no add-on answers a ticket category)")
    print(f"thresholds kept: all {len(numbers(old))} numbers unchanged")
    if len([a for a in ans["addons"] if not a.get("ticket_category")]):
        print("note: an add-on with no ticket category has no ticket-pattern trigger; it is listed as an add-on only")
    files, plays = still_naming(gone, new, old)
    print(f"\nStill naming the old company or products ({', '.join(gone) or 'none'}): {count_noun(len(files), 'file')} for a person to review")
    for rel, lines in files: print(f"  {rel}: {count_noun(len(lines), 'line')}, first at {', '.join(map(str, lines[:5]))}")
    if plays: print(f"Play ids named after old products (kept: playbooks/<id>.md and the ranking are keyed by them): {', '.join(plays)}")
    if check: return
    created, removed, unused = write_playbooks(new, old, ans=ans)
    had_overlay = (ROOT / COMPANY_OVERLAY_REL).is_file()
    update_company(lambda c: new, ROOT)      # the overlay when set-up wrote one (config/company.json stays as shipped), else config/company.json as before
    print(f"\nwrote {COMPANY_OVERLAY_REL if had_overlay else CFG.relative_to(ROOT)}." + ("" if had_overlay else " The previous version is in git history."))
    if created: print(f"created playbooks: {', '.join(created)} (from playbooks/_templates; read and adjust them)")
    if removed: print(f"removed the shipped demo playbooks nothing names now: {', '.join(removed)} (in git history)")
    if unused: print(f"playbooks nothing names any more, left in place: {', '.join(unused)}")
    if new.get("profile") not in (None, "dummy"):
        import setup_interview
        print(setup_interview.set_permissions_profile(new["profile"], ROOT))      # WI-15: the permissions profile follows, so the scribe's guard gate applies
        print(f"config/resources.json: {count_noun(blank_resource_links(), 'demo link')} blanked; add your own links there")
        n_res, n_drop = company_resources(new, old)
        if n_res: print(f"config/resources.json: {count_noun(n_drop, 'demo entry')} replaced by {n_res} for your own features, expiring items and add-ons (no link yet)")
        for line in company_contract(new, old): print(f"config/data_contract.json: {line}")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""What a person or an agent reads must be generic.

Playbooks, skills, agent files and commands ship for any B2B tech company. They must not name the demo company's customers, vendors,
products or people, and outside a fenced example they must not use the vocabulary of one kind of company (identity and device
administration). Company words in a playbook come only from the {{...}} placeholders that scripts/render_playbook.py fills; skills,
agents and commands are read raw, so they use neutral words, point at config for names and numbers, and keep any example inside a code
fence or on a line that says "Example (invented".

Also: every playbook renders with no unresolved placeholder for the demo and for a company with no add-on and a different unit.
Run: python3 tests/test_generic_content.py
"""
import copy, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_playbooks
from common import render_vocab, VOCAB_TOKEN

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   [{detail}]" if not ok and detail else ""))
    if not ok: fails.append(name)

def cfg_of(p):
    return json.loads((ROOT / p).read_text(encoding="utf-8"))
demo = cfg_of("demo/config/company.json") if (ROOT / "demo/config/company.json").is_file() else cfg_of("config/company.json")

names = {demo.get("company"), demo.get("core_product")}
names |= set((demo.get("products") or {}).get("addons") or []) | set((demo.get("products") or {}).get("bundles") or [])
for c in demo.get("competitors") or []: names |= {c.get("name")} | set(c.get("aliases") or []) | set(c.get("exact_case_aliases") or [])
# the demo's people, customers and domains (fictional), kept here so the check holds even after set-up replaced the config
names |= {"Tallyroot", "Wrenchly", "Crewvane", "Orbitask", "Tessaloom", "Hopframe", "Plexivo", "Bramblefy", "Skiffworks", "Quillvane", "Corvane",
          "Brightmoor", "Cindervale", "Wardloop", "Keypost", "Palomint", "Arbolux", "Moorwatch", "Lumenkeep", "Sam Rivera", "Sandalwood",
          "Mangrove Fibre Installs", "Driftwood", "Harbourline", "Kestrel Grammar", "Lumen Kite", "Field Suite"}
names = sorted(n for n in names if n and len(n) > 3)
NAME_RE = re.compile("|".join(re.escape(n) for n in names), re.I)
ID_RE = re.compile(r"001TR\w*|\bDUMMY\b|tallyroot\.example")

# one kind of company's vocabulary (identity and device administration, field crews, resellers)
PHRASES = ["sso certificate", "accounting-sync connection", "directory-sync", "directory sync", "scim", "identity provider", "crew group", "field crew",
           "reseller", "hardware delivery", "enrolment", "enrolled", "managed device", "release rule", "push certificate", "mobile os",
           "tablet", "chromebook", "certified admin", "certified administrator", "online booking built in", "zero-touch"]
PHRASE_RE = re.compile("|".join(re.escape(p) for p in PHRASES), re.I)
# the demo's own expiring-item plays (replaced at set-up from the template) may name what the demo's customers have to renew
DEMO_OWN_PLAYS = {"accounting-sync-renewal", "payroll-key-renewal", "maps-key-renewal"}

def outside_fences(text):
    """Lines that are not inside a ``` fence and not an example line or the bullets right after one ('Example (invented' up to a blank line)."""
    out, fenced, example = [], False, False
    for line in text.splitlines():
        if line.strip().startswith("```") or line.strip().startswith("````"):
            fenced = not fenced; continue
        if fenced: continue
        if "Example (invented" in line: example = True
        elif not line.strip(): example = False
        if not example: out.append(line)
    return out

targets = {}
for sub in ("playbooks", ".claude/skills", ".claude/agents", ".claude/commands"):
    for f in sorted((ROOT / sub).rglob("*.md")): targets[f] = f.relative_to(ROOT).as_posix()

bad_names, bad_ids, bad_phrases = [], [], []
for f, rel in targets.items():
    text = f.read_text(encoding="utf-8")
    for m in NAME_RE.finditer(text): bad_names.append(f"{rel}: {m.group(0)}")
    for m in ID_RE.finditer(text): bad_ids.append(f"{rel}: {m.group(0)}")
    if f.parent.name == "playbooks" and f.stem in DEMO_OWN_PLAYS: continue
    for line in outside_fences(text):
        m = PHRASE_RE.search(line)
        if m: bad_phrases.append(f"{rel}: '{m.group(0)}' in: {line.strip()[:80]}")
check("no demo customer, vendor, product or person is named in a playbook, skill, agent or command", not bad_names, "; ".join(bad_names[:6]))
check("no demo account id or demo domain appears there", not bad_ids, "; ".join(bad_ids[:6]))
check("no identity or device-world phrase appears outside a fenced example", not bad_phrases, "; ".join(bad_phrases[:6]))
check(f"the check covered {len(targets)} files", len(targets) > 80)

# the ticket pre-labeller carries no keywords of its own
src = (ROOT / "scripts/cluster_tickets.py").read_text(encoding="utf-8")
check("scripts/cluster_tickets.py has no built-in keyword rules (they come from config)", not re.search(r"audit\||password|sync token|\bsso\b", src))

# placeholders: the demo, then a company with no add-on, a different unit and a different word for live
alt = copy.deepcopy(demo)
alt.update({"company": "Ferrocline", "core_product": "Ferrocline Gateway", "unit": {"singular": "workspace", "plural": "workspaces", "live_word": "live", "live_noun": "go-live"}})
alt["products"] = {"core": "Ferrocline Gateway", "addons": [], "bundles": []}
alt["expansion"] = {k: ({kk: vv for kk, vv in v.items() if kk not in ("product", "play")} if isinstance(v, dict) else v) for k, v in alt["expansion"].items()}
alt["adoption"]["expiring_dependencies"] = []
MERGE = check_playbooks.FIELDS
for label, cfg in (("the demo", demo), ("a company with no add-on and unit 'workspace'", alt)):
    left, odd, demo_words = [], [], []
    for f in sorted((ROOT / "playbooks").glob("*.md")):
        addon, pattern = (None, None)
        for _, e in [(k, e) for k, e in (cfg.get("expansion") or {}).items() if isinstance(e, dict) and e.get("product") and e.get("play")]:
            if e["play"] == f.stem: addon, pattern = e["product"], (cfg.get("ticket_category_names") or {}).get(e.get("category"), e.get("category"))
        out = render_vocab(check_playbooks.resolve_conditions(f.read_text(encoding="utf-8"), cfg), cfg=cfg, addon=addon, pattern=pattern)
        left += [f"{f.stem}: {t}" for t in VOCAB_TOKEN.findall(out)]
        odd += [f"{f.stem}: {{{{{t}}}}}" for t in re.findall(r"\{\{(\w+)\}\}", out) if t not in MERGE]
        plain = re.sub(r"\{\{\w+\}\}|\b[a-z]+(?:-[a-z]+)+\b", " ", out)       # merge fields and play ids such as stale-units are names, not words a customer reads
        if cfg is alt and f.stem not in DEMO_OWN_PLAYS | {"access-pitch", "assure-pitch"} and re.search(r"\bseats?\b|activat|Tallyroot", plain, re.I):
            demo_words.append(f.stem)
    check(f"every playbook renders with no unresolved placeholder for {label}", not left and not odd, "; ".join((left + odd)[:6]))
    if cfg is alt: check("rendered for a company with unit 'workspace', no play still says seat, activation or the demo's name", not demo_words, ", ".join(demo_words))

# the pre-labeller: keywords from config, a wrong guess never preferred over 'unlabelled'
import cluster_tickets as ct
pay = {"ticket_categories": {"pay_run": "Pay runs that fail or run late", "bank": "Bank file exports"}, "ticket_category_names": {"pay_run": "pay run", "bank": "bank export"},
       "ticket_category_keywords": {"pay_run": ["pay run"], "bank": ["bank export", "bank file"]}}
check("a payroll company's keywords label its own tickets", ct.guess("Pay run failed for three sites", pay) == "pay_run" and ct.guess("Bank export file failing", pay) == "bank")
check("a ticket no keyword matches is 'unlabelled', not how_to", ct.guess("Something else entirely", pay) == "unlabelled")
derived = {"ticket_categories": {"billing": "Invoices, refunds, payment terms"}, "ticket_category_names": {"billing": "billing"}}
check("a category with no keywords gets words derived from its name and definition", ct.guess("Question about my invoices", derived) == "billing" and ct.guess("hello", derived) == "unlabelled")
check("the demo's results are unchanged (fallback how_to)", ct.guess("Pay run failed", demo) == "how_to" and ct.guess("Audit evidence request", demo) == "safety_compliance" and ct.guess("Jobs not syncing to the crews", demo) == "job_sync")

# the agent and command files describe what the scripts do at the seams
ed_ = (ROOT / ".claude/agents/engagement-drafter.md").read_text(encoding="utf-8"); rs_ = (ROOT / ".claude/agents/risk-sentinel.md").read_text(encoding="utf-8"); su_ = (ROOT / ".claude/commands/setup.md").read_text(encoding="utf-8")
cl_ = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
check("engagement-drafter: a white-glove draft with no contact gets [CONFIRM: recipient] and is never sendable", "[CONFIRM: recipient]" in ed_ and "NO RECIPIENT YET" in ed_)
check("risk-sentinel: instruction-like text the script missed is reported (X-INJECTION) and nothing it asks is added", "no X-INJECTION row covers it" in rs_ and "add nothing" in rs_)
check("setup.md and CLAUDE.md name the same resume greeting as the script (RESUME), and setup.md covers 'I don't know' and flagged answers",
      "RESUME" in su_ and "RESUME" in cl_ and "I don't know" in su_ and "NOTE" in su_ and 'print("RESUME")' in (ROOT / "scripts/setup_interview.py").read_text(encoding="utf-8"))

# the active count's window follows the export (c2c D-20): a weekly export's weekly active count is never worded "30 days"
import common as _cm
_wk = {"sources": {"telemetry": {"fields": {"active_30d": {"column": "licences_active"}}}}, "telemetry_cadence": {"inferred": "weekly", "configured": None}}
check("active window: a weekly export whose active column names no period is 'in the last week', never '30 days'", _cm.active_in({}, _wk) == "in the last week" and _cm.active_short({}, _wk) == "in the week")
check("active window: a column that says its period wins ('Active Users 7d' -> 7 days; the demo's active_30d_seats -> 30 days)",
      _cm.active_in({}, {**_wk, "sources": {"telemetry": {"fields": {"active_30d": {"column": "Active Users 7d"}}}}}) == "in the last 7 days"
      and _cm.active_in({}, {**_wk, "sources": {"telemetry": {"fields": {"active_30d": {"column": "active_30d_seats"}}}}}) == "in the last 30 days")
check("active window: a monthly export reads 'in the last month'; config adoption.active_window overrides", _cm.active_in({}, {**_wk, "telemetry_cadence": {"inferred": "monthly"}}) == "in the last month"
      and _cm.active_in({"adoption": {"active_window": "week"}}, {}) == "in the last week")
_at = (ROOT / "scripts/adoption_triggers.py").read_text(encoding="utf-8")
check("A-04 (active) and A-05 word the window from it, not a fixed '30 days'", "were active {ACTIVE_IN}" in _at and "active {ACTIVE_SHORT}" in _at and "active in the last 30 days" not in _at)

print("\nall passed" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""Format check for playbooks/: every play has the same headings, a message type, and an exit condition.

Also checks that a play the guard never auto-sends (config/permissions.json, blocked_plays) and
every commercial or promotional play says "never sent automatically", and that no play carries ready-made customer wording:
the "Drafting guidance" section is prose for the drafting agent to weigh, never a fenced block, a Subject line, a greeting or a sign-off.   Usage: python3 scripts/check_playbooks.py
"""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import licence_words, render_vocab, play_context, addon_for, expansion_triggers, VOCAB_TOKEN, company
from common import plural as count_noun
ROOT = Path(__file__).resolve().parents[1]
HEADINGS = ["Trigger", "Goal", "Check first", "Steps for the CSM", "Internal tasks", "Drafting guidance", "Do not", "Exit condition"]
FIELDS = {"first_name", "account_name", "csm_name", "product", "date", "days", "count", "activated", "licensed", "pct", "resource_link", "topic", "partner_name"}
FIRST_SET = ["onboarding-stall", "provisioning-troubleshooting", "activation-plan", "usage-drop-check", "stale-units", "activate-product", "success-plan-review",
             "build-success-plan", "competitive-defence", "bundling-defence", "budget-defence", "champion-change", "re-engage", "support-escalation", "renewal-t120",
             "licence-true-up", "platform-extend", "new-entity", "plan-consolidation", "qbr"]      # the pitch plays come from config expansion.E-xx.play
WINS_SET = ["momentum-recognise", "deployment-milestone", "support-win", "advocacy-ask", "success-story", "headroom-plan",
            "renewal-date-passed", "deal-slip-check", "licence-contraction-check", "support-surge", "score-usage-mismatch", "qbr-win-story"]
WATCH_SET = ["green-check-in", "multi-thread", "exec-reconnect"]      # docs/GREEN_CHURN.md section 3

CAUSE_PHRASES = ["down to", "because of", "thanks to", "led to", "resulted in", "caused", "fixed"]
CAUSE_RE = re.compile(r"\b(" + "|".join(re.escape(p) for p in CAUSE_PHRASES) + r")\b", re.I)

WORDING_RES = [(r"```", "holds a fenced block: ready-made wording is not allowed"),
               (r"(?im)^\s*subject:", "holds a Subject line: the drafter writes its own"),
               (r"(?im)^\s*(hi|hello|dear)\b.*[,:]\s*$", "holds a greeting line"),
               (r"(?im)^\s*(best|kind|warm)?\s*(regards|wishes)\b|^\s*customer success,", "holds a sign-off line"),
               (r"\{\{(first_name|account_name|csm_name|count|date|days|pct|resource_link|topic|partner_name|activated|licensed|product)\}\}", "holds a fill-in slot for a per-account value")]

def wording_problems(guidance):
    """What would make the guidance a fill-in template: a fenced block, a Subject line, a greeting, a sign-off or a per-account slot."""
    if not (guidance or "").strip(): return ["is empty"]
    return [msg for pat, msg in WORDING_RES if re.search(pat, guidance)]

VOLUME_BLOCK = re.compile(r"\{\{([#^])volume\}\}\n?(.*?)\{\{/volume\}\}\n?", re.S)

def volume_basis(cfg=None, measure=None):
    """The usage volume's name when the company's value shows as a volume (config usage.value_basis = volume), else None. A company that counts units,
    or counts units and a volume, reads the unit wording."""
    cfg = cfg if cfg is not None else (company() or {})
    u = cfg.get("usage") or {}
    name = str(u.get("volume_unit") or "").strip() or "usage"
    if u.get("value_basis") == "volume": return name
    return name if u.get("value_basis") == "both" and measure == "volume" else None      # seats AND a volume: the volume wording only for a play about the volume measure

def resolve_conditions(text, cfg=None, measure=None):
    """Plays that talk about units going live have a second wording for a company whose value is a usage volume.
    {{#volume}}...{{/volume}} is kept only for such a company, {{^volume}}...{{/volume}} only for any other; {{volume_unit}} and {{Volume_unit}} are its name
    ("API calls"). A block may sit on its own lines or inside a line. Nothing here changes a number or a rule."""
    vol = volume_basis(cfg, measure)
    text = VOLUME_BLOCK.sub(lambda m: m.group(2) if (m.group(1) == "#") == bool(vol) else "", text)
    name = vol or "usage"
    lw, tu, _ = licence_words(cfg, measure)      # a company that counts use against an allowance says allowance, not licence (common.licence_words)
    text = text.replace("{{licence_word}}", lw).replace("{{Licence_word}}", lw.capitalize()).replace("{{true_up_word}}", tu).replace("{{True_up_word}}", tu.capitalize())
    return text.replace("{{volume_unit}}", name).replace("{{Volume_unit}}", name[:1].upper() + name[1:])

def parse(path, raw=False, cfg=None, measure=None):
    """A playbook as sections. The vocabulary placeholders ({{units}}, {{addon}}...) are resolved from config/company.json unless raw=True
    (or from `cfg`, for a check on another company's words); per-account merge fields ({{first_name}}...) are left for the drafter."""
    text = path.read_text(encoding="utf-8"); sections = {}
    if not raw:
        addon, pattern = play_context(path.stem, cfg); text = render_vocab(resolve_conditions(text, cfg, measure), cfg, addon=addon, pattern=pattern)
    for m in re.finditer(r"^## (.+?)\n(.*?)(?=^## |\Z)", text, re.S | re.M): sections[m.group(1).strip()] = m.group(2).strip()
    mt = re.search(r"\| Message type \| (\w+) \|", text); au = re.search(r"\| Automatic sending \| (.+?) \|", text)
    return {"name": path.stem, "sections": sections, "message_type": mt.group(1) if mt else None, "auto": au.group(1) if au else "",
            "guidance": sections.get("Drafting guidance", ""), "text": text}

def load(name, cfg=None, measure=None):
    """A play with the company's words; `measure` ('units' or 'volume') picks the licence or the allowance wording for a company that counts both."""
    p = ROOT / "playbooks" / f"{name}.md"
    return parse(p, cfg=cfg, measure=measure) if p.is_file() else None

def pitch_plays():
    """The plays named by the company's ticket-pattern expansion triggers (config expansion.E-xx.play)."""
    return [e["play"] for _, e in expansion_triggers()]

def tagged(name, tag):
    """The lines of a play's Internal tasks that carry [tag] (e.g. 'inside 90 days'), tag removed."""
    pb = load(name)
    return [re.sub(r"^\[[^\]]+\]\s*", "", l.lstrip("- ").strip()) for l in (pb["sections"].get("Internal tasks", "").splitlines() if pb else []) if l.lstrip("- ").startswith(f"[{tag}]")]

def problems():
    out = []; cfg = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
    blocked = set(json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8"))["limits"]["scale_send"]["blocked_plays"])
    files = sorted((ROOT / "playbooks").glob("*.md")); names = {f.stem for f in files}
    deps = [d["playbook"] for d in (cfg.get("adoption") or {}).get("expiring_dependencies") or [] if d.get("playbook")]      # the renewal play of each expiring dependency
    for n in FIRST_SET + pitch_plays() + deps + WINS_SET + WATCH_SET:
        if n not in names: out.append(f"{n}: playbook missing")
    vol_cfg = {**cfg, "usage": {"volume_unit": "API calls", "value_basis": "volume"}}      # the second wording of a play is checked like the first
    both_cfg = {**cfg, "usage": {"volume_unit": "API calls", "value_basis": "both", "has_allowance": True}}      # seats AND a volume: each measure is read in its own words
    variants = [(f, None, None) for f in files] + [(f, vol_cfg, None) for f in files if "{{#volume}}" in f.read_text(encoding="utf-8")] \
        + [(f, both_cfg, m) for f in files if "{{#volume}}" in f.read_text(encoding="utf-8") or "{{licence_word}}" in f.read_text(encoding="utf-8") for m in ("units", "volume")]
    for f, vc, ms in variants:
        p = parse(f, cfg=vc, measure=ms); raw = parse(f, raw=True)
        if raw["text"].count("{{#volume}}") + raw["text"].count("{{^volume}}") != raw["text"].count("{{/volume}}"): out.append(f"{p['name']}: a {{{{#volume}}}} or {{{{^volume}}}} block is not closed")
        label = p["name"] + ((f" ({ms} wording, unit count and volume)" if ms else " (usage-volume wording)") if vc else "")
        if list(p["sections"]) != HEADINGS: out.append(f"{label}: headings must be exactly {HEADINGS}, found {list(p['sections'])}")
        for h in HEADINGS:
            if not p["sections"].get(h): out.append(f"{label}: section '{h}' is empty")
        if p["message_type"] not in ("service", "commercial", "promotional", "internal"): out.append(f"{label}: message type must be service, commercial, promotional or internal")
        never = p["auto"].startswith("never")
        if (p["name"] in blocked or p["message_type"] != "service") and not never: out.append(f"{label}: must say 'never sent automatically' (blocked play or non-service message)")
        for why in wording_problems(p["guidance"]): out.append(f"{label}: Drafting guidance {why}")
        for tok in sorted(set(re.findall(r"\{\{(addon:\w+)\}\}", raw["text"]))):      # a pitch play must name a ticket category that some add-on answers
            if p["name"] in pitch_plays() and not addon_for(tok.split(":", 1)[1]): out.append(f"{p['name']}: {{{{{tok}}}}} names a ticket category that no add-on in config expansion answers")
    return out, len(files)

if __name__ == "__main__":
    out, n = problems()
    for o in out: print(o)
    print(f"{n} playbooks: " + ("format ok" if not out else f"{count_noun(len(out), 'problem')}"))
    sys.exit(1 if out else 0)

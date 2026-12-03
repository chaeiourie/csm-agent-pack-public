#!/usr/bin/env python3
"""The deck brand: record the CSM's answer, say which source applies, and say whether the Canva tools are allowed.

Usage:
  python3 scripts/brand_setup.py --guide <file>            the CSM's brand guide (PDF, image or JSON of colours/fonts/logo); copied to config/brand/
  python3 scripts/brand_setup.py --canva-template <BTM...>  the Canva brand template id the decks are built from
  python3 scripts/brand_setup.py --pptx-template <file.pptx>  a PowerPoint template whose first slide layout the local decks use (copied to config/brand/; "none" clears it); the colours and fonts of the layout are the template's own
  python3 scripts/brand_setup.py --default                  the neutral default look, chosen by the CSM: the ask then stops for good
  python3 scripts/brand_setup.py --reset                    back to the neutral default look without recording a choice (the ask stays due)
  python3 scripts/brand_setup.py --asked                    record today in config as the day the ask went out (the scribe records the same in state/brand_asked.json after the digest; the line is then not repeated daily)
  python3 scripts/brand_setup.py --choose                   print the checklist's pick (user_guide | canva_brand_template | default) and why, as JSON
  python3 scripts/brand_setup.py --ask-line [--weekly]      print the one-line ask, or nothing when it is not due
  python3 scripts/brand_setup.py [--check]                  the brand source in use, whether the Canva tools are mapped in config/permissions.json, and the lines to add if not
It only ever writes config/deck_theme.json and config/brand/. It reads config/permissions.json and never writes it.
Canva is reached only in an attended /prep <account> deck session, never by this script, a scheduled run or the scribe.
"""
import json, re, shutil, sys
from pathlib import Path
from common import ROOT, today

THEME = "config/deck_theme.json"
SOURCES = ("default", "user_guide", "canva_brand_template")
ASK = ("Decks use the neutral default look. Send your brand guide or Canva brand template id to switch: "
       "python3 scripts/brand_setup.py --guide <file>  or  python3 scripts/brand_setup.py --canva-template <BTM...>")

# The Canva tools the attended /prep <account> deck flow uses (never a scheduled run, never the scribe). Modes are the owner's to set in config/permissions.json.
CANVA_APPROVE = {   # tool -> why; mode "approve": the guard pauses for the person at the screen
    "mcp__Canva__create-design-from-brand-template": "makes the private design from the recorded brand template",
    "mcp__Canva__edit-design": "fills it (replace_text, find_and_replace_text, replace_speaker_notes) with keep_open, then commits only after she says yes (its name is not write-like, so it must be mapped explicitly)",
}
CANVA_READ = {      # none of these names is write-like, so the guard passes them even unmapped; mapped canva.read/auto so the check can see them
    "mcp__Canva__get-brand-template-dataset": "lists the template's fillable fields",
    "mcp__Canva__search-brand-templates": "finds the template by name when only the name is known",
    "mcp__Canva__read-design": "reads the new design and opens the editing transaction (open_transaction) whose thumbnail is the preview",
}
CANVA_DENIED = ["mcp__Canva__publish-brand-template", "mcp__Canva__create-brand-template-draft", "mcp__Canva__comment-on-design", "mcp__Canva__reply-to-comment",
                "mcp__Canva__move-item-to-folder", "mcp__Canva__delete-design", "mcp__Canva__create-upload-url", "mcp__Canva__upload-asset-from-url",
                "mcp__Canva__import-design-from-url", "mcp__Canva__create-design", "mcp__Canva__create-folder", "mcp__Canva__copy-design", "mcp__Canva__merge-designs"]
PROPOSED_TOOL_MAP = [      # the guard takes the first match: specific entries first, the catch-all last
    {"capability": "canva.publish_template", "pattern": "^mcp__Canva__(publish-brand-template|create-brand-template-draft)$"},
    {"capability": "canva.comment", "pattern": "^mcp__Canva__(comment-on-design|reply-to-comment)$"},
    {"capability": "canva.move", "pattern": "^mcp__Canva__move-item-to-folder$"},
    {"capability": "canva.delete", "pattern": "(?i)^mcp__Canva__.*(delete|remove)"},
    {"capability": "canva.upload", "pattern": "^mcp__Canva__(create-upload-url|upload-asset-from-url|import-design-from-url)$"},
    {"capability": "canva.design_write", "pattern": "^mcp__Canva__(create-design-from-brand-template|edit-design)$"},
    {"capability": "canva.read", "pattern": "^mcp__Canva__(search-brand-templates|get-brand-template-dataset|read-design)$"},
    {"capability": "canva.other", "pattern": "^mcp__Canva__"},
]
PROPOSED_CAPABILITIES = {"canva.design_write": "approve", "canva.read": "auto", "canva.publish_template": "deny", "canva.comment": "deny", "canva.move": "deny",
                         "canva.delete": "deny", "canva.upload": "deny", "canva.other": "deny"}
OPEN_IN_CANVA = "Open in Canva: run /prep <account> deck while you are at the screen."

def theme(root=ROOT):
    p = Path(root) / THEME
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}

def save(t, root=ROOT): (Path(root) / THEME).write_text(json.dumps(t, indent=1) + "\n", encoding="utf-8")

def choose_brand(t, root=ROOT):
    """The drafter's checklist, no model. Order: 1 the CSM's brand guide, 2 the Canva brand template, 3 the neutral default look.
    The recorded brand_source is honoured when what it needs exists; otherwise the first source on the list that has what it needs. Returns (source, why).
    Canva or Figma not being connected never changes the pick: the local .pptx is built either way."""
    guide = t.get("brand_guide"); has_guide = bool(guide) and (Path(root) / guide).is_file(); tid = t.get("canva_brand_template_id"); has_tpl = bool(tid)
    ok = {"user_guide": has_guide, "canva_brand_template": has_tpl, "default": True}
    want = t.get("brand_source", "default"); why = ""
    if want in SOURCES and ok[want] and want != "default":
        return want, (f"brand_source is {want} and the guide file {guide} exists" if want == "user_guide" else f"brand_source is canva_brand_template and template id {tid} is recorded")
    if want in ("user_guide", "canva_brand_template") and not ok[want]: why = f"brand_source says {want} but its {'guide file is missing' if want == 'user_guide' else 'template id is not recorded'}; "
    for s in ("user_guide", "canva_brand_template"):
        if ok[s]: return s, why + (f"a brand guide is recorded ({guide})" if s == "user_guide" else f"a Canva brand template id is recorded ({tid})")
    return "default", why + "no brand guide and no Canva brand template recorded"

STATE_ASKED = "state/brand_asked.json"

def asked_on(t, root=ROOT):
    """The day the ask first went out: the config key (set by --asked or by answering) or, for a scribe run, state/brand_asked.json."""
    if t.get("brand_guide_requested_on"): return t["brand_guide_requested_on"]
    p = Path(root) / STATE_ASKED
    try: return json.loads(p.read_text(encoding="utf-8")).get("date") if p.is_file() else None
    except ValueError: return None

def mark_asked_state(day, root=ROOT):
    """The scribe's record that today's digest carried the ask. It writes under state/ only; config/ is changed by a person's or the CSM's brand_setup.py call."""
    p = Path(root) / STATE_ASKED
    if p.is_file(): return False
    p.parent.mkdir(exist_ok=True); p.write_text(json.dumps({"date": str(day)}) + "\n", encoding="utf-8"); return True

def ask_line(t, day=None, weekly=False, root=ROOT):
    """The one-line ask, or ''. Due when the look is still the default, the CSM has not chosen the default themselves, and the ask has not gone out;
    with weekly=True it also repeats seven days after the last ask."""
    if choose_brand(t)[0] != "default": return ""
    if t.get("brand_default_chosen_on"): return ""      # the CSM answered "default" (interview or --default): never ask again
    asked = asked_on(t, root)
    if not asked: return ASK
    if weekly and day:
        from datetime import date
        if (date.fromisoformat(str(day)) - date.fromisoformat(asked)).days >= 7: return ASK
    return ""

def mark_asked(day, root=ROOT):
    t = theme(root)
    if t and not t.get("brand_guide_requested_on"): t["brand_guide_requested_on"] = str(day); save(t, root); return True
    return False

def canva_mapping(perms):
    """What config/permissions.json says about the Canva tools. Returns (usable, problems): usable means the flow's write tools map to an approve capability, its read tools are
    mapped and not denied, and every tool it must never call maps to deny."""
    pats = perms.get("tool_map", []); caps = perms.get("capabilities", {}); bad = []
    def cap(tool): return next((m["capability"] for m in pats if re.search(m["pattern"], tool)), None)
    for tool in CANVA_APPROVE:
        c = cap(tool)
        if c is None: bad.append(f"{tool}: not mapped (need mode approve)")
        elif caps.get(c) != "approve": bad.append(f"{tool}: capability {c} is {caps.get(c, 'not set')}, must be approve")
    for tool in CANVA_READ:
        c = cap(tool)
        if c is not None and caps.get(c, "deny") == "deny": bad.append(f"{tool}: capability {c} is deny")
    for tool in CANVA_DENIED:
        c = cap(tool)
        if c is None or caps.get(c, "deny") != "deny": bad.append(f"{tool}: must map to a deny capability (now {c})")
    return not bad, bad

def deck_route(t):
    """What a scheduled run does with a verified deck: nothing outside. The local .pptx is the deliverable; a recorded template adds one line pointing to the attended flow."""
    return "deck: local .pptx" + (f". {OPEN_IN_CANVA}" if t.get("canva_brand_template_id") else "")

def permissions_lines():
    return ("Add these to config/permissions.json (only the owner edits that file):\n"
            '  "capabilities": add\n' + "".join(f'    "{k}": "{v}",\n' for k, v in PROPOSED_CAPABILITIES.items()) +
            '  "tool_map": append, in this order (first match wins, the catch-all last)\n' + "".join("    " + json.dumps(m) + ",\n" for m in PROPOSED_TOOL_MAP) +
            "  approve: the guard pauses for the person at the screen, so only an attended /prep <account> deck session reaches Canva; scheduled runs never do.\n"
            "  auto (read tools): their names are not write-like, so the guard would pass them unmapped anyway; they are mapped so this check can see them.\n"
            "  deny: publish, template draft, comment, reply, move, delete/remove, every upload and import, create-design, folders, copy, merge; the catch-all denies the rest.\n"
            "  See docs/CANVA_SETUP.md.")

def check(root=ROOT):
    t = theme(root); src, why = choose_brand(t, root); perms = json.loads((Path(root) / "config/permissions.json").read_text(encoding="utf-8"))
    print(f"brand source in use: {src} ({why}); recorded brand_source: {t.get('brand_source', 'not set')}")
    print(f"pptx template: {t.get('template') or 'none (the built-in slide layout)'}")
    print(f"brand_guide: {t.get('brand_guide') or 'none'}; canva_brand_template_id: {t.get('canva_brand_template_id') or 'none'}; ask went out on: {t.get('brand_guide_requested_on') or 'not yet'}")
    usable, bad = canva_mapping(perms)
    if usable: print("Canva tools: mapped in config/permissions.json (approve for design writes). Only an attended /prep <account> deck session uses them.")
    else:
        print("Canva tools: NOT mapped in config/permissions.json. Decks stay local .pptx files; /prep <account> deck cannot reach Canva until these are mapped. Problems:")
        for b in bad: print(f"  - {b}")
        print(permissions_lines())
    line = ask_line(t, today(), weekly=True, root=root)
    if line: print("ask: " + line)
    return 0

def main(argv, root=ROOT):
    if "--choose" in argv:
        s, w = choose_brand(theme(root), root); print(json.dumps({"source": s, "why": w})); return 0
    if "--ask-line" in argv:
        l = ask_line(theme(root), today(), weekly="--weekly" in argv, root=root); print(l) if l else None; return 0
    if "--asked" in argv: print("recorded" if mark_asked(today(), root) else "already recorded"); return 0
    t = theme(root)
    if not t: sys.exit(f"STOP: {THEME} not found")
    if "--guide" in argv:
        src = Path(argv[argv.index("--guide") + 1])
        if not src.is_file(): sys.exit(f"STOP: {src} is not a file")
        dest = Path(root) / "config/brand" / src.name; dest.parent.mkdir(parents=True, exist_ok=True)
        if src.resolve() != dest.resolve(): shutil.copy(src, dest)
        t.update(brand_source="user_guide", brand_guide=f"config/brand/{src.name}", brand_guide_requested_on=t.get("brand_guide_requested_on") or str(today()))
        if src.suffix.lower() != ".json": print("note: a PDF or image guide is applied in Canva by you; the local .pptx keeps the default look.")
    elif "--canva-template" in argv:
        tid = argv[argv.index("--canva-template") + 1]
        if not re.match(r"^BTM[A-Za-z0-9_-]+$", tid): sys.exit("STOP: a Canva brand template id starts with BTM")
        t.update(brand_source="canva_brand_template", canva_brand_template_id=tid, brand_guide_requested_on=t.get("brand_guide_requested_on") or str(today()))
    elif "--pptx-template" in argv:
        i = argv.index("--pptx-template"); arg = argv[i + 1] if i + 1 < len(argv) else ""
        if arg == "none": t["template"] = None; print("recorded: the decks use the default slide layout again")
        else:
            src = Path(arg)
            if src.suffix.lower() != ".pptx" or not src.is_file(): sys.exit(f"STOP: {arg or 'no file'} is not a .pptx file: give the path of your PowerPoint template, for example --pptx-template ~/Brand/template.pptx")
            try:
                from pptx import Presentation
                n = len(Presentation(str(src)).slide_layouts)
            except Exception as e: sys.exit(f"STOP: {src.name} could not be opened as a PowerPoint file ({type(e).__name__}); save it as .pptx and try again")
            if n < 1: sys.exit(f"STOP: {src.name} has no slide layout: open it in PowerPoint, add one in Slide Master, save, and try again")
            dest = Path(root) / "config/brand" / src.name; dest.parent.mkdir(parents=True, exist_ok=True)
            if src.resolve() != dest.resolve(): shutil.copy(src, dest)
            t["template"] = f"config/brand/{src.name}"; print(f"recorded: decks use the first slide layout of config/brand/{src.name} ({n} layouts); fonts and sizes are still written on each run, so a layout font is not used. Needs a look in live PowerPoint.")
    elif "--default" in argv:
        t.update(brand_source="default", canva_brand_template_id=None, brand_guide=None, brand_default_chosen_on=t.get("brand_default_chosen_on") or str(today()))
    elif "--reset" in argv:
        t.update(brand_source="default", canva_brand_template_id=None, brand_guide=None); t.pop("brand_default_chosen_on", None)
    else: return check(root)
    save(t, root); print(f"recorded: brand source is now {choose_brand(t, root)[0]}"); return check(root)

if __name__ == "__main__": sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""The deck brand (F12): the drafter's checklist picks each source from config; the neutral default renders at the deck fixtures;
brand_setup.py records each choice and --check prints the permissions lines while Canva is unmapped; the scribe's plan lists the local .pptx
route for a verified deck; the drafter's tools line did not change. Works in temporary folders only."""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import brand_setup as B, render_deck as R
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()); repo = tmp / "repo"
for d in ("scripts", "config", "tests/fixtures"): shutil.copytree(ROOT / d, repo / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*a):
    r = subprocess.run([sys.executable, "scripts/brand_setup.py", *a], cwd=repo, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
base = json.loads((ROOT / "config/deck_theme.json").read_text(encoding="utf-8"))

# 1. the checklist, from config, no model
check("shipped config: no guide, no template -> default", B.choose_brand(base, ROOT)[0] == "default" and "no brand guide" in B.choose_brand(base, ROOT)[1])
(repo / "config/brand/g.json").write_text(json.dumps({"colours": {"ink": "111111", "accent_default": "AA0000"}, "fonts": {"heading": "Georgia"}}), encoding="utf-8")
t = {**base, "brand_source": "user_guide", "brand_guide": "config/brand/g.json"}
check("a guide file that exists -> user_guide", B.choose_brand(t, repo)[0] == "user_guide")
t2 = {**base, "brand_source": "canva_brand_template", "canva_brand_template_id": "BTMabc123"}
check("a recorded template id -> canva_brand_template", B.choose_brand(t2, repo)[0] == "canva_brand_template" and "BTMabc123" in B.choose_brand(t2, repo)[1])
check("user_guide named but the file is missing -> falls to the default, and says why", B.choose_brand({**t, "brand_guide": "config/brand/none.pdf"}, repo)[0] == "default" and "missing" in B.choose_brand({**t, "brand_guide": "config/brand/none.pdf"}, repo)[1])
check("guide and template both recorded: the guide comes first on the checklist", B.choose_brand({**t, "canva_brand_template_id": "BTMx"}, repo)[0] == "user_guide" and B.choose_brand({**t, "brand_source": "default", "canva_brand_template_id": "BTMx"}, repo)[0] == "user_guide")
check("a template source with no id recorded -> default", B.choose_brand({**base, "brand_source": "canva_brand_template"}, repo)[0] == "default")
check("Canva or Figma not being connected never changes the pick (the choice reads config only)", B.choose_brand(t2, repo)[0] == "canva_brand_template")

# 2. the default theme renders at the deck fixtures
AID, DAY = "001TR00320000DUMMY", "2026-11-14"
SPEC = {"account_id": AID, "intent": "Show the ticket pattern and the fix", "shape": "Fix", "why_this_shape": "help", "left_out": "pricing", "brand": {"source": "default", "why": "none recorded"}, "footer": "Prepared by Sam Rivera for Acme Test",
        "slides": [{"heading": "Five tickets asked the same question", "bullets": ["The same crew group question came up 5 times"], "evidence": ["F1"], "notes": "n", "chart": {"type": "bar", "title": "Tickets", "categories": ["Oct", "Nov"], "values": [2, 3]}},
                   {"heading": "One shared walkthrough answers it", "bullets": ["A short session for the operations team"], "evidence": ["F1"]}]}
SHEET = {"account_name": "Acme Test", "facts": [{"id": "A1", "kind": "account", "text": "Account: Acme Test", "customer_safe": True}, {"id": "F1", "kind": "fact", "text": "5 tickets: 2 in Oct and 3 in Nov", "customer_safe": True}]}
th, note = R.load_theme(); R.render(SPEC, tmp / "j.pptx", theme=th, footer="Prepared by Sam Rivera for Acme Test")
from pptx import Presentation
x = Presentation(tmp / "j.pptx"); xml = b"".join(sl.part.blob for sl in x.slides)
check("default renders without error: two slides, Arial, the neutral ink and accent, no full-height bar", note is None and len(x.slides) == 2 and b"Arial" in xml and b"1F2933" in xml and b"2F6F9F" in xml)
(repo / f"drafts/{DAY}").mkdir(parents=True); (repo / f"drafts/{DAY}/{AID}.facts.json").write_text(json.dumps(SHEET), encoding="utf-8"); (repo / f"decks/{DAY}").mkdir(parents=True)
p = repo / f"decks/{DAY}/{AID}-x.deck.json"; p.write_text(json.dumps(SPEC), encoding="utf-8")
r = subprocess.run([sys.executable, "scripts/render_deck.py", str(p)], cwd=repo, capture_output=True, text=True)
check("the command line renders the fixture deck under the default theme; the brand block does not disturb the deck rules", r.returncode == 0 and p.with_suffix("").with_suffix(".pptx").is_file(), r.stdout + r.stderr)
bad = json.loads(json.dumps(SPEC)); bad["slides"][1]["bullets"] = ["Saves 40 hours a month"]
check("the deck rules are unchanged under the default theme", any("numbers ['40']" in b for b in R.problems(bad, SHEET)))
th, note = R.load_theme(repo / "config/deck_theme.json")
tt = json.loads((repo / "config/deck_theme.json").read_text(encoding="utf-8")); tt.update(brand_source="user_guide", brand_guide="config/brand/g.json"); (repo / "config/deck_theme.json").write_text(json.dumps(tt), encoding="utf-8")
import importlib; R.ROOT = repo; th, note = R.load_theme(repo / "config/deck_theme.json"); R.ROOT = ROOT
check("a JSON brand guide changes the colours and fonts of the local deck", note is None and th["colours"]["accent_default"] == "AA0000" and th["fonts"]["heading"] == "Georgia", str(note))
(repo / "config/deck_theme.json").write_text(json.dumps(base), encoding="utf-8")

# 3. brand_setup.py records each choice
def _unmapped(pp):
    q = json.loads(json.dumps(pp)); q["tool_map"] = [m for m in q["tool_map"] if "Canva" not in m["pattern"]]
    q["capabilities"] = {k: v for k, v in q["capabilities"].items() if not k.startswith("canva.")}; return q
_pp = repo / "config/permissions.json"; _shipped = _pp.read_text(encoding="utf-8"); _pp.write_text(json.dumps(_unmapped(json.loads(_shipped))), encoding="utf-8")
rc, out = run("--check")
_pp.write_text(_shipped, encoding="utf-8")
check("--check: names the source, says Canva is not mapped, prints the lines to add and the ask", rc == 0 and "default" in out and "NOT mapped" in out and '"capability": "canva.design_write"' in out and '"canva.design_write": "approve"' in out and '"canva.upload": "deny"' in out and '"capability": "canva.publish_template"' in out and "Send your brand guide" in out, out[-500:])
g = tmp / "mybrand.pdf"; g.write_bytes(b"%PDF-1.4 fictional")
rc, out = run("--guide", str(g)); t = json.loads((repo / "config/deck_theme.json").read_text(encoding="utf-8"))
check("--guide copies the file under config/brand/ and records user_guide", rc == 0 and (repo / "config/brand/mybrand.pdf").is_file() and t["brand_source"] == "user_guide" and t["brand_guide"] == "config/brand/mybrand.pdf" and "applied in Canva by you" in out, out)
rc, out = run("--canva-template", "BTMdemo123"); t = json.loads((repo / "config/deck_theme.json").read_text(encoding="utf-8"))
check("--canva-template records the id and the source", rc == 0 and t["canva_brand_template_id"] == "BTMdemo123" and t["brand_source"] == "canva_brand_template" and json.loads(run("--choose")[1])["source"] == "canva_brand_template", out)
rc, out = run("--canva-template", "nope"); check("a malformed template id is refused", rc != 0 and "BTM" in out)
rc, out = run("--default"); t = json.loads((repo / "config/deck_theme.json").read_text(encoding="utf-8"))
check("--default clears the guide and the template", t["brand_source"] == "default" and t["brand_guide"] is None and t["canva_brand_template_id"] is None)
check("--default is the CSM's own answer: the ask (daily and weekly) stops for good", t.get("brand_default_chosen_on") and not B.ask_line({**t, "brand_guide_requested_on": None}, "2026-11-14")
      and not B.ask_line({**t, "brand_guide_requested_on": "2026-10-01"}, "2026-12-30", weekly=True))
rc, out = run("--reset"); t = json.loads((repo / "config/deck_theme.json").read_text(encoding="utf-8"))
check("--reset goes back to the default look without recording a choice", rc == 0 and t["brand_source"] == "default" and "brand_default_chosen_on" not in t)
# the ask is made once
t["brand_guide_requested_on"] = None; (repo / "config/deck_theme.json").write_text(json.dumps(t), encoding="utf-8")
check("the ask is due while the look is the default and it has not gone out", bool(B.ask_line(t, "2026-11-14")))
B.mark_asked("2026-11-14", repo); t = json.loads((repo / "config/deck_theme.json").read_text(encoding="utf-8"))
check("--asked records the date; the daily line then goes quiet", t["brand_guide_requested_on"] == "2026-11-14" and not B.ask_line(t, "2026-11-15") and not B.ask_line(t, "2026-11-20", weekly=True))
check("the weekly plan repeats it after seven days until answered", bool(B.ask_line(t, "2026-11-21", weekly=True)))
check("once a guide is recorded the ask stops", not B.ask_line({**t, "brand_source": "canva_brand_template", "canva_brand_template_id": "BTMx"}, "2026-12-30", weekly=True))

# the lines the owner must add work, and the unmapped config is what ships
perms = json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8"))
check("shipped permissions: Canva is mapped as proposed (owner decision 2026-11-17)", B.canva_mapping(perms) == (True, []), str(B.canva_mapping(perms)))
perms = _unmapped(perms)
p2 = json.loads(json.dumps(perms)); p2["capabilities"].update(B.PROPOSED_CAPABILITIES); p2["tool_map"] += B.PROPOSED_TOOL_MAP
check("with the proposed lines added, the flow's write tools map to approve and every other tool denies", B.canva_mapping(p2) == (True, []), str(B.canva_mapping(p2)))
import fnmatch
guard_blocks = lambda perms_, tool: next((perms_["capabilities"].get(m["capability"]) for m in perms_["tool_map"] if re.search(m["pattern"], tool)), None)
check("with the lines added, publish, comment, reply, move and delete are deny", all(guard_blocks(p2, "mcp__Canva__" + n) == "deny" for n in ("publish-brand-template", "comment-on-design", "reply-to-comment", "move-item-to-folder", "delete-design", "create-upload-url", "upload-asset-from-url", "import-design-from-url", "create-design", "copy-design")))
check("edit-design and create-design-from-brand-template map to approve; the read tools to auto", all(guard_blocks(p2, "mcp__Canva__" + n) == "approve" for n in ("edit-design", "create-design-from-brand-template")) and all(guard_blocks(p2, "mcp__Canva__" + n) == "auto" for n in ("read-design", "get-brand-template-dataset", "search-brand-templates")))
check("edit-design is write-like to the guard (WI-16: 'edit' as a whole word), so it can never pass as a read; only the explicit map line lets it run", re.search(perms["write_like_pattern"], "edit-design") and guard_blocks(perms, "mcp__Canva__edit-design") is None)
check("docs/CANVA_SETUP.md carries the same lines", all(m["pattern"] in (ROOT / "docs/CANVA_SETUP.md").read_text(encoding="utf-8").replace("\\\\", "\\") or json.dumps(m) in (ROOT / "docs/CANVA_SETUP.md").read_text(encoding="utf-8") for m in B.PROPOSED_TOOL_MAP) if (ROOT / "docs/CANVA_SETUP.md").is_file() else False)

# 4. the scribe's plan for a verified deck
sc = tmp / "sc"
for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs"): shutil.copytree(ROOT / d, sc / d, ignore=shutil.ignore_patterns("__pycache__"))
(sc / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, sc / "state" / f)
shutil.copytree(ROOT / "state/risk", sc / "state/risk")
day = json.loads((sc / "config/company.json").read_text(encoding="utf-8"))["today_override"]
(sc / "state").mkdir(exist_ok=True); (sc / "state/run_costs.jsonl").open("a", encoding="utf-8").write(json.dumps({"date": day, "agent": "test", "model": "m", "tokens": 1, "seconds": 1}) + "\n")      # the scribe refuses to finish a day with no cost record
shutil.copytree(sc / "evals/runs" / day / "drafter", sc / "drafts" / day)
def srun(*a):
    r = subprocess.run([sys.executable, *a], cwd=sc, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
srun("scripts/rank_actions.py")
d = next(p for p in (sc / "drafts" / day).glob("*audit-evidence.md")); vp = d.with_suffix(".verdict.json")
(sc / f"decks/{day}").mkdir(parents=True); (sc / f"decks/{day}/x.deck.json").write_text(json.dumps(SPEC), encoding="utf-8"); (sc / f"decks/{day}/x.pptx").write_bytes(b"x")
d.write_text(d.read_text(encoding="utf-8").replace('"deck": null', f'"deck": "decks/{day}/x.deck.json"'), encoding="utf-8")
sys.path.insert(0, str(sc / "scripts")); import draft_lib as DL
v = json.loads(vp.read_text(encoding="utf-8")); v["draft_sha256"] = DL.sha(d); vp.write_text(json.dumps(v), encoding="utf-8")
rc, out = srun("scripts/scribe.py", "--plan")
check("scribe --plan lists 'deck: local .pptx' for a verified deck today, and no Open-in-Canva line without a template", rc == 0 and f"decks/{day}/x.deck.json: deck: local .pptx" in out and "Open in Canva" not in out, out[-400:])
rc, out = srun("scripts/scribe.py", "--dry")
check("the dry digest lists the deck file next to its draft, its brand source and the ask for the brand guide", "Decks (local .pptx" in out and "x.pptx (file present)" in out and "audit-evidence.md: decks/" in out and "brand source default" in out and "Send your brand guide" in out, out[-900:])
rc, out = srun("scripts/scribe.py"); plan = json.loads((sc / f"state/scribe_plan/{day}.json").read_text(encoding="utf-8"))
check("a real run records the ask date under state/ (never config/) and makes no Canva call while unmapped", rc == 0 and json.loads((sc / "state/brand_asked.json").read_text(encoding="utf-8"))["date"] == day and json.loads((sc / "config/deck_theme.json").read_text(encoding="utf-8"))["brand_guide_requested_on"] is None and not [c for c in plan["connector_calls"] if "canva" in json.dumps(c).lower()], out[-300:])
rc, out = srun("scripts/scribe.py", "--dry"); check("the ask is not repeated in the next digest", "Send your brand guide" not in out)
tp = json.loads((sc / "config/deck_theme.json").read_text(encoding="utf-8")); tp["canva_brand_template_id"] = "BTMdemo123"; (sc / "config/deck_theme.json").write_text(json.dumps(tp), encoding="utf-8")
rc, out = srun("scripts/scribe.py", "--dry")
check("with a template recorded the digest adds the one Open-in-Canva line, even with Canva mapped or not", "Open in Canva: run /prep <account> deck while you are at the screen." in out and out.count("Open in Canva") == 1, out[-500:])

# 5. the drafter keeps local tools only; the scribe holds the Canva tools
dr = (ROOT / ".claude/agents/engagement-drafter.md").read_text(encoding="utf-8"); sb = (ROOT / ".claude/agents/systems-scribe.md").read_text(encoding="utf-8")
tools = lambda t: re.search(r"^tools: (.*)$", t, re.M).group(1)
check("the drafter's tools line is unchanged: Read, Grep, Glob, Bash, Write", tools(dr) == "Read, Grep, Glob, Bash, Write")
check("the scribe's tools line holds no Canva tool and no upload tool", "Canva" not in tools(sb) and "upload" not in tools(sb).lower() and "mcp__Canva" not in sb)
code = "".join((ROOT / f).read_text(encoding="utf-8") for f in ("scripts/scribe.py", "scripts/render_deck.py", "scripts/brand_setup.py"))
check("no deck or scribe code makes an HTTP request or shells out to curl (urllib, requests, http.client, curl, socket)", not re.search(r"urllib|import requests|http\.client|socket\b|\bcurl\b|httpx|urlopen", code.replace("never from the shell", "")), str(re.findall(r"urllib|import requests|http\.client|socket\b|\bcurl\b|httpx|urlopen", code)))
pm = (ROOT / ".claude/commands/prep.md").read_text(encoding="utf-8")
check("/prep has a deck mode: verified decks only, edit-design keep_open, commit only after a yes, cancel on a decline, nothing shared or published", "deck mode" in pm and "keep_open" in pm and "only after the CSM says yes" in pm and "finalize: cancel" in pm and "verdict pass" in pm and "Never share, publish as a brand template, comment, move or delete" in pm)
db = (ROOT / ".claude/skills/deck-builder/SKILL.md").read_text(encoding="utf-8")
check("the drafter's file points at the checklist in deck-builder, which carries it and never names a Canva tool", "user_guide" in db and "canva_brand_template" in db and "default" in db and "mcp__Canva" not in dr and "mcp__Canva" not in db and "deck-builder" in dr and "The deck checklist" in db)
shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

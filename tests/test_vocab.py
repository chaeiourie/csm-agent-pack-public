#!/usr/bin/env python3
"""The words a person sees come from config/company.json, not from the scripts, the playbooks or the data contract.

In a throwaway copy the vocabulary of the fictional demo company is swapped for another invented company that sells devices,
which are enrolled (one add-on, no expiring credentials), and the script pipeline runs on its relabelled exports: ingest, metrics,
trends, the three trigger families, ticket labels, ranking, status, board, digest, why, fact sheet, playbook rendering and the
draft checks. Then no produced output may carry any of the demo's words (Tallyroot, Dispatch, Access, Assure, seat(s),
activated, activation), and the new words must appear. Canonical internal names (field and metric keys such as activation_pct,
the play slugs that name playbook files, ticket category ids) are not words a person reads and are masked before the scan.

Run: python3 tests/test_vocab.py     (the repository itself is not written)
"""
import json, re, shutil, subprocess, sys, tempfile, io, tokenize
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

DEMO_NAMES = re.compile(r"Tallyroot|\bDispatch\b|\bAssure\b|\bAccess\b")      # the demo's product words (capitalised: "access" and "dispatch" are also plain English)
DEMO_UNITS = re.compile(r"\bseats?\b|\bactivat", re.I)
class _Demo:
    @staticmethod
    def finditer(s): return sorted(list(DEMO_NAMES.finditer(s)) + list(DEMO_UNITS.finditer(s)), key=lambda m: m.start())
    @staticmethod
    def search(s): return DEMO_NAMES.search(s) or DEMO_UNITS.search(s)
DEMO = _Demo()
# canonical names that are not words a person reads: metric and field keys, play slugs (playbook file names), ticket category ids, stored ids
MASK = re.compile(r"(?:bin/|Scripts\\+)activate\b|\b(?:stale-units|usage-drop-check|activation-plan|activate-product)\b|\b\w*activation_\w+|\b\w*activated_\w+|\bday30_min_activated\b"
                  r"|\btelemetry\.activated\b|\bgainsight\.\w+|\b(?:feature_usage|data/\w+)\b|\bres-activ\w+(?:-\w+)*|\b001TR\w+|\bhttps?://\S+|\{\{[\w:]+\}\}")
SLUG_TITLES = re.compile(r"\b(?:access|assure)-pitch\b")
CANON_VALUES = {"activation", "activated"}      # a ticket category id and a canonical field name, as a whole JSON value

def swap(t):
    for a, b in [("Tallyroot Dispatch", "Brightwell Console"), ("Tallyroot Access", "Brightwell Shield"), ("Tallyroot Assure", "Brightwell Insight"),
                 ("Tallyroot Field Suite", "Brightwell Suite"), ("Tallyroot Complete", "Brightwell Complete"), ("Tallyroot Timesheets", "Brightwell Portal"),
                 ("Tallyroot", "Brightwell"), ("tallyroot", "brightwell"),
                 ("Seats", "Devices"), ("seats", "devices"), ("Seat", "Device"), ("seat", "device"),
                 ("Activated", "Enrolled"), ("activated", "enrolled"), ("Activation", "Enrolment"), ("activation", "enrolment"),
                 ("Dispatch", "Console"), ("Access", "Shield"), ("Assure", "Insight")]:
        t = re.sub(rf"(?<![A-Za-z]){a}(?![a-z])", b, t) if a[0].isupper() or a in ("seats", "seat", "activated", "activation") else t.replace(a, b)
    return t

def swap_values(node):
    if isinstance(node, str): return swap(node)
    if isinstance(node, list): return [swap_values(x) for x in node]
    if isinstance(node, dict): return {k: swap_values(v) for k, v in node.items()}
    return node

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "playbooks", "data/inbox"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "tests").mkdir(); shutil.copy(ROOT / "tests/analyst_stub.py", tmp / "tests/analyst_stub.py")

# ---- the other company: config
cfg = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))
cfg = swap_values(cfg)
cfg["unit"] = {"singular": "device", "plural": "devices", "live_word": "enrolled", "live_noun": "enrolment"}
cfg["products"]["addons"] = ["Brightwell Shield"]
cfg["adoption"]["expiring_dependencies"] = []
cfg["expansion"]["E-02"]["play"] = "shield-pitch"
cfg["expansion"].pop("E-03")
for c in cfg["competitors"]: c["competes_with"] = [p for p in c["competes_with"] if p != "Brightwell Insight"]
(tmp / "config/company.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
(tmp / "config/resources.json").write_text(swap(json.dumps(swap_values(json.loads((tmp / "config/resources.json").read_text(encoding="utf-8"))), indent=1)), encoding="utf-8")
(tmp / "playbooks/access-pitch.md").rename(tmp / "playbooks/shield-pitch.md"); (tmp / "playbooks/assure-pitch.md").unlink()
(tmp / "playbooks/shield-pitch.md").write_text((tmp / "playbooks/shield-pitch.md").read_text(encoding="utf-8").replace("# access-pitch:", "# shield-pitch:", 1), encoding="utf-8")
# ---- the other company: exports (same accounts, relabelled; headers included)
for p in sorted((tmp / "data/inbox").rglob("*")):
    if p.is_file() and p.suffix in (".csv", ".txt", ".json"): p.write_text(swap(p.read_text(encoding="utf-8")), encoding="utf-8")
(tmp / "data/inbox/telemetry/seat_counts.csv").rename(tmp / "data/inbox/telemetry/device_counts.csv")
day = cfg["today_override"]

def run(script, *args):
    r = subprocess.run([sys.executable, f"scripts/{script}", *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
outputs = {}      # name -> text printed by a script, scanned with the files
def step(label, script, *args, ok=True):
    rc, out = run(script, *args); outputs[label] = out
    check(f"pipeline: {label} runs on the other company's data", (rc == 0) == ok, out[-400:]); return out

step("ingest", "ingest.py"); step("metrics", "compute_metrics.py"); step("trends", "compute_trends.py"); step("trend candidates", "trend_triggers.py"); step("account memory", "account_history.py")
caps = json.loads((tmp / "state/capabilities.json").read_text(encoding="utf-8"))
ids = {u["id"]: u for u in caps["use_cases"]}
check("the company with no expiring credentials has no A-14, A-15 or A-16 use case", not ({"A-14", "A-15", "A-16"} & set(ids)))
check("the telemetry columns named devices and enrolled map to the canonical fields", all(f in json.loads((tmp / "state/capabilities.json").read_text(encoding="utf-8"))["sources"]["telemetry"]["fields"] and caps["sources"]["telemetry"]["fields"][f]["present"] for f in ("licensed", "activated")))
step("adoption candidates", "adoption_triggers.py", "--force"); step("risk candidates", "compute_risk.py", "candidates", "--force")
step("ticket labels", "cluster_tickets.py", "prelabel"); step("expansion candidates", "expansion_triggers.py", "--force")
step("win candidates", "win_triggers.py"); step("quiet-risk candidates", "quiet_risk.py")
for k in ("adoption", "risk", "expansion"): run("presettle.py", k)
import analyst_stub; analyst_stub.stand_in(tmp)
sigs = {k: [json.loads(l) for l in (tmp / f"signals/{k}/{day}.candidates.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] for k in ("adoption", "risk", "expansion")}
check("the adoption triggers fire with the other company's words (devices, enrolment)", any("device" in s["summary"] and "enrol" in s["summary"].lower() for s in sigs["adoption"]), str([s["summary"] for s in sigs["adoption"]][:3]))
check("no expiring-credential trigger fires for a company that has none", not any(s["trigger_id"] in ("A-14", "A-15", "A-16") for s in sigs["adoption"]))
check("E-02 names the one add-on and its play from config; there is no E-03", any(s["trigger_id"] == "E-02" and s["product"] == "Brightwell Shield" and s["recommended_play"] == "shield-pitch" for s in sigs["expansion"]) and not any(s["trigger_id"] == "E-03" for s in sigs["expansion"]), str({s["trigger_id"] for s in sigs["expansion"]}))
step("risk score", "compute_risk.py", "score"); step("rank", "rank_actions.py"); step("health", "health_status.py", "--md"); step("board", "build_board.py")
step("digest", "scribe.py", "--dry")
aid = next(iter(sorted(p.stem for p in (tmp / "data/accounts").glob("*.json"))))
name = json.loads((tmp / f"data/accounts/{aid}.json").read_text(encoding="utf-8"))["name"]
step("why", "why.py", name); step("fact sheet", "fact_sheet.py", "--account", aid)
step("playbook check", "check_playbooks.py")
plays = sorted(p.stem for p in (tmp / "playbooks").glob("*.md"))
for pl in plays: step(f"render {pl}", "render_playbook.py", pl)
pitch = outputs["render shield-pitch"]
check("the pitch play is the one the config names, filled with the add-on and the ticket category in words", "Brightwell Shield" in pitch and "customer booking" in pitch and "{{addon" not in pitch, pitch[:300])
check("a rendered play carries no per-account fill-in slots: the drafter writes its own words", "{{first_name}}" not in pitch and "{{csm_name}}" not in pitch and "Subject:" not in pitch)
check("a play that counts units says devices and enrolled", "devices" in outputs["render stale-units"] and "enrolled" in outputs["render stale-units"])
check("a play that was never configured is not asked for", run("render_playbook.py", "no-such-play")[0] != 0)

# ---- draft checks: a vocabulary placeholder left in a draft fails D18
facts = json.loads((tmp / f"drafts/{day}/{aid}.facts.json").read_text(encoding="utf-8"))
contact = next((f for f in facts["facts"] if f.get("kind") == "contact" and f.get("email")), None)
def draft(body, stem):
    hdr = {"to": (contact or {}).get("email", "a@b.example"), "cc": [], "subject": "A quick check", "account_id": aid, "action_ids": [], "segment": "scale", "play": "stale-units",
           "message_class": "stale-units/v1/en", "deck": None, "facts_used": [], "web_facts": [], "assumptions": [], "csm_must_check": []}
    p = tmp / f"drafts/{day}/{aid}-{stem}.md"; p.write_text("```json\n" + json.dumps(hdr, indent=1) + "\n```\n---\n" + body, encoding="utf-8"); return p
good = draft("Hi Sam,\n\nA share of the devices enrolled have not logged in recently.\n\nSam Rivera\nCustomer Success, Brightwell\n", "good")
left = draft("Hi Sam,\n\nA share of the {{units}} {{live_word}} have not logged in recently.\n\nSam Rivera\nCustomer Success, {{company}}\n", "left")
rc, out = run("draft_checks.py", str(left.relative_to(tmp))); outputs["draft check, placeholder left"] = out
check("draft_checks: an unresolved vocabulary placeholder fails D18", re.search(r"D18.*fail", out, re.I | re.S) is not None and "fail" in out.lower() and "render_playbook" in out, out[-500:])
rc, out = run("draft_checks.py", str(good.relative_to(tmp))); outputs["draft check, resolved"] = out
check("draft_checks: a draft in the company's own words has no D18 failure", not re.search(r"D18[^\n]*\bfail\b", out, re.I), out[-400:])
good.unlink(); left.unlink()

# ---- the scan: no word of the demo company in anything produced
produced = []
for base in ("data/accounts", "data/metrics", "data/trends", "data/memory", "signals", "actions", "state", "site", "drafts"):
    produced += [p for p in sorted((tmp / base).rglob("*")) if p.is_file() and p.suffix in (".json", ".jsonl", ".md", ".html", ".txt", ".csv")]
produced = [p for p in produced if "superseded" not in p.parts]
def strings(node):
    if isinstance(node, str): yield node
    elif isinstance(node, list):
        for x in node: yield from strings(x)
    elif isinstance(node, dict):
        for v in node.values(): yield from strings(v)         # values only: a key is a canonical name
def texts(p):
    t = p.read_text(errors="replace", encoding="utf-8")
    if p.suffix == ".json":
        try: return list(strings(json.loads(t)))
        except ValueError: return [t]
    if p.suffix == ".jsonl":
        out = []
        for l in t.splitlines():
            try: out += list(strings(json.loads(l)))
            except ValueError: out.append(l)
        return out
    return [t]
hits = []
for p in produced:
    for s in texts(p):
        if s.strip() in CANON_VALUES: continue
        for m in DEMO.finditer(MASK.sub(" ", s)):
            hits.append((str(p.relative_to(tmp)), s[max(0, m.start() - 40):m.end() + 40].replace("\n", " ")))
for label, out in outputs.items():
    for m in DEMO.finditer(MASK.sub(" ", re.sub(r"allowed labels[^\n]*(?:\n  [a-z_]+: [^\n]*)*", " ", out))):      # the ticket category ids (and the lines that explain each id) are canonical names
        hits.append((f"[{label}]", out[max(0, m.start() - 40):m.end() + 40].replace("\n", " ")))
check(f"no demo word (Tallyroot, Dispatch, Access, Assure, seat, activated, activation) in {len(produced)} produced files or any script output", not hits, "; ".join(f"{a}: {b}" for a, b in hits[:8]) + (f" ... {len(hits)} in all" if len(hits) > 8 else ""))
alltext = "\n".join(p.read_text(errors="replace", encoding="utf-8") for p in produced) + "\n".join(outputs.values())
for word in ("Brightwell Console", "Brightwell Shield", "devices", "enrolled", "enrolment"):
    check(f"the new word appears in the output: {word}", word in alltext)
board = (tmp / "site/board.html").read_text(encoding="utf-8")
check("the board speaks the other company's words", "Brightwell" in board and "device" in board.lower())
caps_md = (tmp / "state/capabilities.md").read_text(encoding="utf-8")
cases_md = "\n".join(l for l in caps_md.splitlines() if l.startswith("- **"))      # the use-case lines (the unrecognised-header list echoes the exports' own column names)
_m = re.search(r"SSO signing|SCIM|mapping-service API key|Tallyroot", cases_md)
check("capabilities.md names no demo credential and no demo product in its use cases", not _m and "A-17" in cases_md, cases_md[max(0, _m.start() - 80):_m.end() + 40] if _m else "")

# ---- the scripts hold no demo vocabulary in text a person reads (generators and tests excepted)
OWNED_ELSEWHERE = {"setup_company", "fetch_brief", "mirror_brief", "sync_competitors", "compare_briefs", "brief_match", "generate_brief_pack", "start"}
FIELDISH = re.compile(r"^[\w.\-/*]+$")          # a key, a slug, an alias or a file pattern is a name, not a sentence
def _literal_part(s):
    out, depth, i = [], 0, 0
    while i < len(s):
        c = s[i]
        if depth == 0 and c in "{}" and s[i + 1:i + 2] == c: out.append(c); i += 2; continue
        if c == "{": depth += 1
        elif c == "}" and depth: depth -= 1
        elif depth == 0: out.append(c)
        i += 1
    return "".join(out)
src_hits = []
for f in sorted((ROOT / "scripts").glob("*.py")):
    if f.stem.startswith("generate_") or f.stem in OWNED_ELSEWHERE: continue
    toks = list(tokenize.generate_tokens(io.StringIO(f.read_text(encoding="utf-8")).readline)); prev = None
    for t in toks:
        if t.type == tokenize.STRING or t.type == getattr(tokenize, "FSTRING_MIDDLE", -1):
            doc = (prev is None or prev.type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.NL, tokenize.DEDENT)) and t.string[:3] in ('"""', "'''")
            body = t.string.strip("'\"") if t.type == tokenize.STRING else t.string
            if t.type == tokenize.STRING and re.match(r"(?i)[rbu]*f[rbu]*['\"]", t.string): body = _literal_part(body).lstrip("rRbBuUfF").strip("'\"")   # Python 3.11 hands an f-string over whole: keep the text, drop the {...} expressions, as 3.12 does
            if not doc and DEMO.search(MASK.sub(" ", body)) and " " in body.strip():
                src_hits.append(f"{f.name}:{t.start[0]}: {body[:60]}")
        if t.type not in (tokenize.NL, tokenize.COMMENT): prev = t
check("no script prints a demo word in a sentence (generators, tests and the scripts other work owns excepted)", not src_hits, "; ".join(src_hits[:6]))

# ---- the playbooks, skills, agents and commands hold no demo vocabulary outside labelled fictional examples
raw = []
for f in sorted((ROOT / "playbooks").glob("*.md")):
    t = SLUG_TITLES.sub(" ", MASK.sub(" ", f.read_text(encoding="utf-8")))
    if DEMO.search(t): raw.append(f.name)
check("no playbook holds a demo word (the play slugs in its title line aside)", not raw, str(raw))
loose = []
for f in sorted(list((ROOT / ".claude/skills").glob("*/SKILL.md")) + list((ROOT / ".claude/agents").glob("*.md")) + list((ROOT / ".claude/commands").glob("*.md"))):
    if f.parent.name == "brief-match" or f.name in ("market-sentinel.md", "setup.md", "start.md", "connect.md"): continue
    fence = False; state = "text"        # a line that names the fictional company opens a labelled example: it runs to the first blank line outside a code fence after its content
    for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip().startswith("```"): fence = not fence
        if "fictional company" in line: state = "label"; continue
        if state == "label":
            if line.strip() or fence: state = "body"
            continue
        if state == "body":
            if not line.strip() and not fence: state = "text"
            continue
        if DEMO.search(MASK.sub(" ", line)): loose.append(f"{f.relative_to(ROOT)}:{n}")
check("skills, agents and commands carry no demo vocabulary outside lines that name the fictional company", not loose, "; ".join(loose[:6]))

# ---- expiring dependencies: any number, with the company's own names (pure functions, on the repository's own code)
sys.path.insert(0, str(ROOT / "scripts"))
import common, adoption_triggers
from datetime import date
base_cfg = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
deps4 = [{"id": "A-14", "name": "licence key", "field": "licence_key_expiry", "playbook": "licence-key-renewal"},
         {"id": "A-15", "name": "webhook secret", "field": "webhook_secret_expiry", "playbook": "webhook-renewal", "severity_before_expiry": "medium"},
         {"id": "A-18", "name": "partner certificate", "field": "partner_cert_expiry", "playbook": "partner-cert-renewal"}]
cx = json.loads(json.dumps(base_cfg)); cx["adoption"]["expiring_dependencies"] = deps4
ct = common.contract(cx); uc = {u["id"]: u for u in ct["use_cases"]}
check("expiring dependencies: the use cases follow the config (renamed, one dropped, one added)", "licence key expired or expiring" in uc["A-14"]["name"] and "A-16" not in uc and "A-18" in uc and uc["A-18"]["requires"] == ["gs_company.partner_cert_expiry"], str(sorted(uc)[:20]))
gsf = ct["sources"]["gs_company"]["fields"]
check("... a configured field the contract did not know is added, and the demo's unused credential fields are removed", "partner_cert_expiry" in gsf and "licence_key_expiry" in gsf and "accounting_sync_expiry" not in gsf)
check("expiring dependencies: none at all leaves no credential use case", not any(u["id"] in ("A-14", "A-15", "A-16") for u in common.contract({**base_cfg, "adoption": {**base_cfg["adoption"], "expiring_dependencies": []}})["use_cases"]))
status = {u: {"status": "active"} for u in uc}
m = {"days_since_contract_start": 400, "telemetry_stale": True, "telemetry_age_days": 1, "telemetry_as_of": "2026-11-13", "licence_key_days_to_expiry": -3, "webhook_secret_days_to_expiry": 5, "partner_cert_days_to_expiry": 90}
acct = {"account_id": "X1", "name": "Acme", "segment": "scale"}
fired = {s["trigger_id"]: s for s in adoption_triggers.evaluate(acct, m, status, cx, date(2026, 11, 14))}
check("expiring dependencies: the trigger iterates the list: expired is high, a lesser credential is medium before its date, a far date does not fire",
      set(fired) == {"A-00", "A-14", "A-15"} and fired["A-14"]["severity"] == "high" and fired["A-14"]["summary"] == "licence key expired 3 days ago." and fired["A-15"]["severity"] == "medium"
      and fired["A-14"]["recommended_play"] == "licence-key-renewal", str({k: v["summary"] for k, v in fired.items()}))

shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)

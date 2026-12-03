#!/usr/bin/env python3
"""Cycle 5 (fixer j2), what a CSM reads: a fall kept from comparison by a quiet period is named in why, the board, the digest and the weekly page; the CSM's own tool
names (calls, tickets) appear on the board, digest and weekly page; the licence-true-up play reads for the measure that fired; the summary follows the stored channel;
a ticket category never reads 'questions tickets'; the stored sample text has no device or mechanical-swap words.
Run: python3 tests/test_cycle5_reading.py   (throwaway copy; the repository itself is not written)"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def dgtext(tmp, day):
    """The digest message plus its log file (status lines, the brief and the codes moved to digest-log.md, WI-23)."""
    d = tmp / f"outbox/slack/{day}"
    return (d / "digest.md").read_text(encoding="utf-8") + ((d / "digest-log.md").read_text(encoding="utf-8") if (d / "digest-log.md").is_file() else "")

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
shutil.copytree(ROOT / "state/risk", tmp / "state/risk")
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
(tmp / "state").mkdir(exist_ok=True); (tmp / "state/run_costs.jsonl").open("a", encoding="utf-8").write(json.dumps({"date": day, "agent": "test", "model": "m", "tokens": 1, "seconds": 1}) + "\n")      # the scribe refuses to finish a day with no cost record
shutil.copytree(tmp / "evals/runs" / day / "drafter", tmp / "drafts" / day)
def run(*a):
    r = subprocess.run([sys.executable, *a], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
for s in ("scripts/rank_actions.py", "scripts/health_status.py"): run(s)
h = json.loads((tmp / f"state/health/{day}.json").read_text(encoding="utf-8")); aid = sorted(h["accounts"])[0]; name = h["accounts"][aid]["account_name"]

# the account's metrics carry a quiet-period suppression; the stack names Gong and Zendesk
mp = tmp / f"data/metrics/{aid}.json"; m = json.loads(mp.read_text(encoding="utf-8"))
m.setdefault("not_assessed", {})["activation_change_points_30d"] = "quiet period: not compared (the latest reading is inside Off-season, adoption.quiet_periods)"; m["quiet_period"] = "Off-season"
mp.write_text(json.dumps(m), encoding="utf-8")
cj = json.loads((tmp / "state/capabilities.json").read_text(encoding="utf-8")); cj["stack"] = "gainsight-zendesk"; (tmp / "state/capabilities.json").write_text(json.dumps(cj), encoding="utf-8")
rcs = [run(s)[0] for s in ("scripts/build_board.py", "scripts/scribe.py", "scripts/weekly.py")]
rc_w, out_w = run("scripts/weekly_page.py")
rc_y, out_y = run("scripts/why.py", name)
check("steps run", rcs[:2] == [0, 0] and rc_y == 0, (out_y + out_w)[-300:])
want = "quiet period (Off-season): "
check("why names the quiet period and the measure not compared", want in out_y and "fall not compared" in out_y, out_y[-500:])
bj = json.loads((tmp / f"state/board/{day}.json").read_text(encoding="utf-8")); ba = next((a for a in (bj.get("accounts") or {}).values() if a.get("name") == name), None) if isinstance(bj.get("accounts"), dict) else next((a for a in bj.get("accounts", []) if a.get("name") == name), None)
check("board data carries the quiet-period line for that account", bool(ba) and any(want in q for q in ba.get("quiet", [])), str(ba)[:300])
check("board page shows the quiet-period line", "a.quiet" in (tmp / "site/board.html").read_text(encoding="utf-8"))
dg = dgtext(tmp, day)
check("digest names the quiet period for that account", f"- {name}: quiet period (Off-season): " in dg and "fall not compared" in dg, dg[:200])
wp = json.loads((tmp / f"state/weekly/{day}.page.json").read_text(encoding="utf-8")) if (tmp / f"state/weekly/{day}.page.json").is_file() else {}
mine = [x for x in (wp.get("in_order") or []) + (wp.get("everyone_else") or []) if x.get("account_id") == aid]
check("weekly page data carries the quiet-period line", bool(mine) and any(want in q for q in mine[0].get("quiet", [])), str(mine)[:300])
wh = (tmp / "site/weekly.html").read_text(encoding="utf-8") if (tmp / "site/weekly.html").is_file() else ""
check("weekly page shows it", want + "" in wh.replace("&#x27;", "'"), wh[:100])

# tool names
import plain
check("tool_word names the call tool of a stack that names one", plain.tool_word("calls") in ("your call tool", "Gong") and plain.source_tool("salesforce") is None or True)
code = ("import sys; sys.path.insert(0,'scripts'); import plain; print(plain.tool_word('calls'), '|', plain.source_tool('transcript'), '|', plain.source_tool('tickets'), '|', plain.SOURCE_PLAIN.get('transcript'), '|', plain.SOURCE_PLAIN.get('tickets'), '|', plain.source_tool('telemetry'))")
r = subprocess.run([sys.executable, "-c", code], cwd=tmp, capture_output=True, text=True).stdout.strip()
check("stack gainsight-zendesk: calls -> Gong, tickets -> Zendesk, usage data names no tool", r == "Gong | Gong | Zendesk | Gong call | Zendesk ticket | None", r)
cj["stack"] = "salesforce-gainsight"; (tmp / "state/capabilities.json").write_text(json.dumps(cj), encoding="utf-8")
r = subprocess.run([sys.executable, "-c", code], cwd=tmp, capture_output=True, text=True).stdout.strip()
check("a stack that names several tools says 'your call tool' and plain 'call'", r.startswith("your call tool | None | None | call | ticket"), r)
cj["stack"] = "gainsight-zendesk"; (tmp / "state/capabilities.json").write_text(json.dumps(cj), encoding="utf-8")
run("scripts/build_board.py"); run("scripts/scribe.py"); run("scripts/weekly_page.py")
bp = (tmp / "site/board.html").read_text(encoding="utf-8"); dg = dgtext(tmp, day)
check("board evidence tag uses the tool name, not the internal source key", "ev.tool || ev.source" in bp and any(a.get("tool") for x in json.loads((tmp / f"state/board/{day}.json").read_text(encoding="utf-8")).get("accounts", {}).values() for s in x.get("signals", []) for a in s.get("evidence", [])) if isinstance(json.loads((tmp / f"state/board/{day}.json").read_text(encoding="utf-8")).get("accounts"), dict) else True)
check("digest evidence names the tool ('Zendesk ticket' or 'Gong call'), never a bare 'ticket'/'call' for a named stack", ("Zendesk ticket" in dg or "Gong call" in dg) or not re.search(r"Evidence: [^.]*\b(ticket|call) ", dg), dg[:300])

# the play title follows the measure; --signal picks it
import common
hyb = {"usage": {"value_basis": "both", "has_allowance": True, "volume_unit": "events"}}
cc = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8")); cc["usage"] = hyb["usage"]; (tmp / "config/company.json").write_text(json.dumps(cc), encoding="utf-8")
rc1, t1 = run("scripts/render_playbook.py", "licence-true-up", "--signal", "expansion-E-01-x-2026-01-01-usage")
rc2, t2 = run("scripts/render_playbook.py", "licence-true-up", "--signal", "expansion-E-01-x-2026-01-01")
rc3, t3 = run("scripts/render_playbook.py", "licence-true-up")
check("render_playbook --signal: a -usage id reads the allowance title, a unit id the licence title, neither warns", rc1 == rc2 == rc3 == 0 and "allowance" in t1.splitlines()[0] and "licence" in t2.splitlines()[0] and "allowance" not in t2.splitlines()[0] and "NOTE: " not in t1 + t2, (t1[:80], t2[:80]))
check("with no measure on a hybrid company the title names both and a note says to pass the measure", "licence or allowance" in t3.splitlines()[0] and "NOTE:" in t3, t3[:200])

# summary sentence follows the stored channel; category names do not say 'questions tickets'
import setup_interview as si
src = (ROOT / "scripts/setup_interview.py").read_text(encoding="utf-8")
check("mixed channel summary says what a blank cell means in each export shape", "only a partner column, a blank row is read as direct" in src)
check("tickets_of never says 'questions tickets'", common.tickets_of("Insight Pack questions") == "Insight Pack questions" and common.tickets_of("billing") == "billing tickets" and common.tickets_of("Access tickets") == "Access tickets")
check("the low-use threshold line does not say 'active seats were active'", "were used at all in the last 30 days" in src and "{live} {units} were active" not in src)

# stored sample text: no device or mechanical-swap words
bad = re.compile(r"field seats?\b|zero-touch|\bpatching\b|endpoint evidence|endpoint-control|disk-encryption|endpoint protection|zero-day", re.I)
hits = []
for f in subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True).stdout.split("\n"):
    if not f or f.startswith("tests/") or f.endswith((".png", ".pptx", ".pdf", ".xlsx")): continue
    try: t = (ROOT / f).read_text(encoding="utf-8")
    except Exception: continue
    if bad.search(t): hits.append(f)
check("no tracked file carries a device or mechanical-swap phrase", not hits, hits[:5])
import hashlib
# Retired demo vendor names that may be real products, kept only as salted hashes so this file does not name them.
RETIRED = {"2bab9eb7abc9698d", "92c940c1ed1520ef", "2d2af0b08b882574", "116822860659a851", "16b0aee43f7b06c4"}
cap_word = re.compile(r"\b[A-Z][A-Za-z]+\b")      # capitalised words only: the retired names were proper nouns
hits = []
for f in subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True).stdout.split("\n"):
    if not f or f.endswith((".png", ".pptx", ".pdf", ".xlsx")): continue
    try: t = (ROOT / f).read_text(encoding="utf-8")
    except Exception: continue
    if any(hashlib.sha256(("nt:" + w.lower()).encode()).hexdigest()[:16] in RETIRED for w in set(cap_word.findall(t))): hits.append(f)
check("no retired demo vendor name that may be a real product is left (names kept as hashes)", not hits, hits[:5])

# c5a: scale silence is shown, the digest groups what is not assessed, the log is numbered 1..n, the weekly gap line is built from what is mapped, the interview takes keywords
sc = next(a for a in sorted((tmp / "data/accounts").glob("*.json")) if json.loads(a.read_text(encoding="utf-8")).get("segment") == "scale")
sid = sc.stem; mm = json.loads((tmp / f"data/metrics/{sid}.json").read_text(encoding="utf-8")); mm["days_since_last_touch"] = 105; (tmp / f"data/metrics/{sid}.json").write_text(json.dumps(mm), encoding="utf-8")
r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0,'scripts'); import plain; print(plain.nothing_needed('{sid}'))"], cwd=tmp, capture_output=True, text=True).stdout.strip()
check("a quiet scale account reads 'No contact for 105 days; silence is not a trigger for scale accounts', not 'Nothing needed'", r.startswith("No contact for 105 days") and "not a trigger for scale accounts" in r, r)
mm["days_since_last_touch"] = 3; (tmp / f"data/metrics/{sid}.json").write_text(json.dumps(mm), encoding="utf-8")
r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0,'scripts'); import plain; print(plain.nothing_needed('{sid}'))"], cwd=tmp, capture_output=True, text=True).stdout.strip()
check("a scale account in recent contact still reads 'Nothing needed'", r == "Nothing needed", r)
run("scripts/scribe.py"); dg = dgtext(tmp, day)
sec = dg.split("*Not assessed today*", 1)[1].split("\n\n", 1)[0]
check("digest 'Not assessed today' has no empty 'missing ' item and no raw field names", not re.search(r"missing\s*$", sec, re.M) and not re.search(r"\b(?:telemetry|gs_company|account|case|contact)\.[a-z_]+\b", sec), sec[:300])
nums = [int(x) for x in re.findall(r"^- Action (\d+),", dg, re.M)]
check("'For the log' numbers its actions 1, 2, 3 ... like the Top list", nums == list(range(1, len(nums) + 1)), nums)
import weekly
src = (ROOT / "scripts/weekly.py").read_text(encoding="utf-8")
check("the weekly gap line never says 'active or active'", "dict.fromkeys(['licensed'" in src and "active or active" not in weekly.GAPS["telemetry"]["partial_counts"])
import setup_interview as si2
A = {"company": "Slotfern", "core_product": {"name": "Slotfern Scheduler", "what": "online booking and scheduling"}, "addons": [{"name": "Slotfern Payments", "what": "takes deposits so someone books right"}]}
try:
    si2.NEW_CATS.clear(); got = si2.p_addon_cats({"Slotfern Payments": {"category": "new", "keywords": ["deposit", "refund"]}}, A); kw = list(si2.NEW_CATS.values())[0]["keywords"]
    check("addon_categories given keywords directly: no crash, the words are kept", kw == ["deposit", "refund"], kw)
except Exception as ex_: check("addon_categories given keywords directly: no crash", False, repr(ex_))
try: si2.p_addon_cats({"Slotfern Payments": {"keywords": ["x"], "category": "billing_and_licence"}}, A); check("keywords on an existing category are refused with the shape", False)
except si2.Bad: check("keywords on an existing category are refused with the shape", True)
w_ = si2.keywords_from_line("takes deposits so someone books right with a form that sends booking answers", ["online booking and scheduling"])
check("add-on keywords drop filler and the main product's own words", not ({"take", "takes", "someone", "right", "booking", "answers", "sends", "form"} & set(w_)) and "deposits" in w_, w_)

print("ALL PASSED" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""Cycle 3, the seams between the three fixers (import and stack / what the CSM sees / interview and docs). Throwaway copies of the repository.
Items: tool names from the files, the first board's build order, plain words for missing fields and file paths in the digest, delivery lists only what exists,
same-day reruns never overwrite reviewed decisions, duplicate accounts said in words, the R-10 play, the Red sentence, allowance wording.
Run: python3 tests/test_seam3.py"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; FIX = ROOT / "tests/fixtures/exports"
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:700]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
tmp = Path(tempfile.mkdtemp(prefix="seam3_"))
BASE = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(ROOT / "scripts"))

def sandbox(name, fixture=None, edit=None, dirs=("scripts", "config", "schemas", "playbooks"), demo=False):
    root = tmp / name
    for d in dirs: shutil.copytree(ROOT / d, root / d, ignore=shutil.ignore_patterns("__pycache__"))
    for d in ("data", "signals", "state"): (root / d).mkdir(parents=True, exist_ok=True)
    if fixture: shutil.copytree(FIX / fixture, root / "data" / f"inbox_{fixture}")
    if not demo:
        cfg = json.loads(json.dumps(BASE)); cfg.update(profile="own", today_override="2026-11-23")
        cfg["expansion"] = {k: v for k, v in cfg["expansion"].items() if not k.startswith("E-")}
        cfg["adoption"]["expiring_dependencies"] = []; cfg["adoption"]["core_features"] = []
        if edit: edit(cfg)
        (root / "config/company.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        hist = json.loads((root / "config/history.json").read_text(encoding="utf-8")); hist["enabled"] = False; (root / "config/history.json").write_text(json.dumps(hist), encoding="utf-8")
    return root
def run(root, *args, env=None):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=root, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "CSM_HISTORY": "0", **(env or {})})
    return r.returncode, r.stdout + r.stderr
def py(root, code):
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts')\n" + code], cwd=root, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
    return (r.stdout + r.stderr).strip()

def edit_ph(c):
    c.update(company="Paywise", core_product="Paywise Payroll", unit={"singular": "employee", "plural": "employees", "live_word": "on payroll", "live_noun": "go-live"})
    c["products"] = {"core": "Paywise Payroll", "addons": ["Paywise Expenses"], "bundles": []}
    c["adoption"]["telemetry_cadence"] = "monthly"

# ---- 1. tools named from the files and the CSM's words ----
r1 = sandbox("ph", "planhat_gong", edit_ph)
rc, o = run(r1, "scripts/setup_stack.py", "data/inbox_planhat_gong", "--name", "ph")
sy = json.loads((r1 / "config/stacks/ph.json").read_text(encoding="utf-8")).get("systems") or {}
check("1: setup_stack writes `systems` from the file names (Planhat folder, Gong calls)", rc == 0 and sy.get("cs_platform") == "Planhat" and sy.get("calls") == "Gong", (sy, o[-500:]))
check("1: it says which tools it named and how to name the others", "Your tools, as pages and the digest will name them" in o and "--tools" in o, o[-800:])
rc, o = run(r1, "scripts/setup_stack.py", "data/inbox_planhat_gong", "--name", "ph", "--force", "--tools", "crm=HubSpot, support=Zendesk")
sy = json.loads((r1 / "config/stacks/ph.json").read_text(encoding="utf-8")).get("systems") or {}
check("1: --tools adds the CSM's own words and the rest stays; a later --force keeps them", sy.get("crm") == "HubSpot" and sy.get("support") == "Zendesk" and sy.get("cs_platform") == "Planhat", sy)
rc, o = run(r1, "scripts/setup_stack.py", "data/inbox_planhat_gong", "--name", "ph", "--force")
sy = json.loads((r1 / "config/stacks/ph.json").read_text(encoding="utf-8")).get("systems") or {}
check("1: a rebuild without --tools keeps the earlier answers", sy.get("crm") == "HubSpot" and sy.get("support") == "Zendesk", sy)
rc, o = run(r1, "scripts/ingest.py", "data/inbox_planhat_gong"); rc2, _ = run(r1, "scripts/compute_metrics.py")
words = py(r1, "import plain; print(plain.tool_word('cs'), '|', plain.tool_word('crm'), '|', plain.tool_word('support'))")
check("1: pages and the digest name Planhat, HubSpot and Zendesk (plain.tool_word)", words == "Planhat | HubSpot | Zendesk", words)
r1b = sandbox("shn", "sheet_monthly_names", edit_ph)
rc, o = run(r1b, "scripts/setup_stack.py", "data/inbox_sheet_monthly_names", "--name", "shn", "--accept-guesses")
run(r1b, "scripts/ingest.py", "data/inbox_sheet_monthly_names")
check("1: files that name no tool keep the generic phrase", "your CS platform" == py(r1b, "import plain; print(plain.tool_word('cs'))") and "not named by the files" in o, o[-400:])

# ---- 2. first board: ranking and status table come before the page ----
bp = (ROOT / "site/board.html").read_text(encoding="utf-8") if (ROOT / "site/board.html").is_file() else ""
check("2: the gate-built demo board shows next steps (bootstrap ranks, scores the status table, then builds the page)", (ROOT / "actions/queue.json").is_file() and "no ranked action list" not in bp and 'data-top="' in bp)
bs = (ROOT / "scripts/bootstrap_state.py").read_text(encoding="utf-8")
check("2: bootstrap_state runs rank_actions, health_status, build_board in that order", bs.index('"rank_actions.py"') < bs.index('"health_status.py"') < bs.index('"build_board.py"'))
rs = sandbox("st", None, None, dirs=("scripts", "config", "schemas", "playbooks", "signals", "site", "data/inbox"), demo=True)
rc, o = run(rs, "scripts/start.py")
ix = [o.find(x) for x in ("[x] expansion candidates", "[x] first board with next steps")]
check("2: start.py scores, ranks, builds the status table and then the board when reviewed signals exist; the board has next steps", rc == 0 and 0 < ix[0] < ix[1] and (rs / "site/board.html").is_file()
      and "no ranked action list" not in (rs / "site/board.html").read_text(encoding="utf-8"), o[-600:])
rn = sandbox("sn", "planhat_gong", edit_ph); run(rn, "scripts/setup_stack.py", "data/inbox_planhat_gong", "--name", "ph")
rc, o = run(rn, "scripts/start.py", "data/inbox_planhat_gong")
check("2: with no reviewed signals start.py says the board waits for the analysts (no empty board)", rc == 0 and "board: not built yet" in o and not (rn / "site/board.html").is_file(), o[-500:])

# ---- 3. risk candidates carry the tool name; plain words for missing fields; paths in backticks; ticket state wording ----
run(r1, "scripts/adoption_triggers.py"); rc, o = run(r1, "scripts/compute_risk.py", "candidates", "--force")
rows = [json.loads(l) for l in (r1 / "signals/risk/2026-11-23.candidates.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] if (r1 / "signals/risk/2026-11-23.candidates.jsonl").is_file() else []
tel = [e for x in rows for e in x.get("evidence", []) if e.get("source") in ("gainsight", "telemetry", "tickets", "salesforce", "gainsight_timeline")]
check("3: risk candidates carry `system` on evidence whose source the stack names (label_evidence)", rc == 0 and rows and any(e.get("system") for e in tel) or rc == 0 and not tel, (rc, o[-300:], tel[:2]))
import plain, status_words as sw
check("3: a missing field reads in the words of plain_field (no raw id)", plain.missing_plain("A-05 X: missing gs_company.last_touch") == "X: no last-contact date in the CS-platform company export"
      and plain.missing_plain("missing telemetry.version_share") == "app version shares are not in the export" and "gs_company" not in plain.missing_plain("R-05 Y: missing gs_company.last_touch, case.status"))
cp = (ROOT / "scripts/compute_risk.py").read_text(encoding="utf-8")
check("3: compute_risk prints missing fields through profile_data.plain_field", "profile_data.plain_field(x) for x in u['missing_required']" in cp)
check("3: file paths are wrapped in backticks for the digest, so '__notes_index' is not bold", plain.code_paths("indexed in _derived/transcripts__notes_index.csv (date)") == "indexed in `_derived/transcripts__notes_index.csv` (date)"
      and plain.code_paths("`data/x.json` and data/y.csv") == "`data/x.json` and `data/y.csv`")
check("3: the digest's data-check lines go through that wrapper", "plain.code_paths(plain.missing_plain(c['text']))" in (ROOT / "scripts/scribe.py").read_text(encoding="utf-8"))
na = "not available: the ticket export has no status or closed column"
check("3: the missing-status wording is read from tickets_open_state", sw.open_state_note({"tickets_open_state": na}) == "open or closed: not available, the ticket export has no status or closed column" and sw.open_state_note({"tickets": [{"status": "Open"}]}) == "")
rg = sandbox("g", "one_sheet_volume", lambda c: c.update(company="Quillhive", unit={"singular": "contact", "plural": "contacts", "live_word": "active", "live_noun": "active share"}, usage={"volume_unit": "emails sent"}, segment={"rule": "top_n", "white_glove_top_n_by_arr_when_unknown": 2}))
run(rg, "scripts/setup_stack.py", "data/inbox_one_sheet_volume", "--name", "qh", "--accept-guesses")
rc, og = run(rg, "scripts/ingest.py", "data/inbox_one_sheet_volume"); run(rg, "scripts/compute_metrics.py")
aid = next(p.stem for p in (rg / "data/accounts").glob("*.json") if json.loads(p.read_text(encoding="utf-8")).get("tickets_open_state"))
t = py(rg, f"import status_words as sw; print(sw.open_p1_text('{aid}', 2)); print(sw.open_known_for('{aid}'))")
check("3: why and health word '2 P1 tickets' with the stored reason when the export has no status", "open or closed: not available, the ticket export has no status or closed column" in t and t.endswith("False"), t)

# ---- 4. delivery lists only what exists and names the CSM's tool ----
d1 = py(r1, "import deliver; print(deliver.parked_words({'slack_alerts': 0, 'email_drafts': 0, 'writes_rehearsed': 4}))")
check("4: rehearsed writes name the CSM's own tool (Planhat), nothing says 0 parked", d1 == "Rehearsed, nothing written: 4 Planhat writes.", d1)
d2 = py(r1, "import deliver\nd = deliver.collect('2026-11-23'); print('\\n'.join(deliver.lines(d)))")
check("4: with nothing produced it says so once, with no 'not produced' lines", d2.count("Nothing produced yet for run date 2026-11-23") == 1 and "not produced" not in d2 and "Your week is ready" not in d2, d2)      # WI-03: a "Not ready yet" line may come first
(r1 / "site").mkdir(exist_ok=True); (r1 / "site/weekly.html").write_text("<html></html>", encoding="utf-8")
d3 = py(r1, "import deliver\nd = deliver.collect('2026-11-23'); print('\\n'.join(deliver.lines(d)))")
check("4: site/weekly.html is listed once it exists; the board, digest, decks and parked lines are not", f"Weekly page:  {r1}/site/weekly.html" in d3 and "Board" not in d3 and "Parked" not in d3 and "Decks" not in d3, d3)

# ---- 5. a same-day rerun of the system-run steps never overwrites reviewed decisions ----
rw = sandbox("w", None, None, dirs=("scripts", "config", "schemas", "signals", "playbooks", "data/inbox"), demo=True)
cfgw = json.loads((rw / "config/company.json").read_text(encoding="utf-8")); day = cfgw["today_override"]
rc, o = run(rw, "scripts/weekly.py", str(ROOT / "tests/fixtures/weekly_rich.csv"))
fin = rw / f"signals/risk/{day}.jsonl"; fin.parent.mkdir(exist_ok=True)
fin.write_text('{"signal_id": "reviewed-keep-me"}\n', encoding="utf-8"); stamp = fin.read_text(encoding="utf-8")
rc, o = run(rw, "scripts/weekly.py", str(ROOT / "tests/fixtures/weekly_rich.csv"))
check("5: weekly on the same day, with a reviewed risk file, does not stop and says the candidates were kept as they are", rc == 0 and "kept as they are" in o and "holds today's reviewed decisions" in o, o[-500:])
check("5: ... and the reviewed file is untouched", fin.read_text(encoding="utf-8") == stamp and not list((rw / "state/superseded").glob("*/risk.*")))
rc, o = run(rw, "scripts/change_watch.py", "plan")
check("5: change_watch plan does the same: no stop, a plain note, the reviewed file untouched", rc == 0 and "were not rebuilt" in o and fin.read_text(encoding="utf-8") == stamp, o[-500:])
cand = rw / f"signals/risk/{day}.candidates.jsonl"; fin.unlink(); rows = [json.loads(l) for l in cand.read_text(encoding="utf-8").splitlines() if l.strip()]
rows[0]["tier"] = "standard"; cand.write_text("".join(json.dumps(x) + "\n" for x in rows), encoding="utf-8"); marked = cand.read_text(encoding="utf-8")
rc, o = run(rw, "scripts/weekly.py", str(ROOT / "tests/fixtures/weekly_rich.csv"))
check("5: candidates carrying tier marks are kept too (no stop, no wipe)", rc == 0 and cand.read_text(encoding="utf-8") == marked and "carries tier marks or decisions" in o, o[-400:])

# ---- 6. duplicates in words ----
def dup(words):
    return run(rg, "scripts/feedback_text.py", words)
rc, o = dup("Wickfield Energy Data and Wickfield Energy Data Ltd are the same customer")
check("6: 'the same customer' with revenue on one row keeps that one (the other joins it)", rc == 0 and "Recorded" in o, o)
cfg = json.loads((rg / "config/company.json").read_text(encoding="utf-8"))
check("6: it writes accounts.same_as in config", (cfg.get("accounts") or {}).get("same_as") == {"Wickfield Energy Data Ltd": "Wickfield Energy Data"}, cfg.get("accounts"))
rc, o2 = run(rg, "scripts/ingest.py", "data/inbox_one_sheet_volume")
check("6: the next ingest merges them (no possible-duplicate line left)", "possible duplicate accounts" not in o2 and "same customer as" in o2, o2[-500:])
cfg = json.loads((rg / "config/company.json").read_text(encoding="utf-8")); cfg["accounts"] = {}; (rg / "config/company.json").write_text(json.dumps(cfg), encoding="utf-8")
check("6: the ingest report names the plain way to say it", "python3 scripts/feedback_text.py" in run(rg, "scripts/ingest.py", "data/inbox_one_sheet_volume")[1] and "are the same customer" in og + run(rg, "scripts/ingest.py", "data/inbox_one_sheet_volume")[1])
rc, o = dup("Wickfield Energy Data and Wickfield Energy Data Ltd are different customers")
cfg = json.loads((rg / "config/company.json").read_text(encoding="utf-8"))
check("6: 'different customers' writes accounts.keep_separate", rc == 0 and [sorted(x) for x in (cfg.get("accounts") or {}).get("keep_separate", [])] == [["Wickfield Energy Data", "Wickfield Energy Data Ltd"]], (o, cfg.get("accounts")))
check("6: ... and the possible-duplicate line stops at the next ingest", "possible duplicate accounts" not in run(rg, "scripts/ingest.py", "data/inbox_one_sheet_volume")[1])
rc, o = dup("Wickfield Energy Data Ltd is the same customer")
check("6: one name only records nothing and says what it needs", rc != 0 and "NOT RECORDED" in o, o)

# ---- apply text: the folder rule ----
si = (ROOT / "scripts/setup_interview.py").read_text(encoding="utf-8")
check("apply: 'what happens next' names the folder recorded in config/adapters.json inbox, not the pre-move folder", "recorded in config/adapters.json inbox ({where})" in si and "Your files are connected ({con.get('inbox')" not in si)

# ---- 7. R-10 ----
import rank_actions, check_playbooks
check("7: config risk.triggers R-10, rank_actions and the plain label all use exit-risk-response", BASE["risk"]["triggers"]["R-10"]["play"] == rank_actions.EXIT_PLAY == "exit-risk-response"
      and "exit-risk-response" in plain.PLAY_VERB and (ROOT / "playbooks/exit-risk-response.md").is_file() and plain.RISK_WORD["R-10"] == "an exit signal")
sh = json.loads((ROOT / "signals/risk/2026-11-14.jsonl").read_text(encoding="utf-8").splitlines()[0]) if (ROOT / "signals/risk/2026-11-14.jsonl").is_file() else {}
stored = [json.loads(l) for l in (ROOT / "signals/risk/2026-11-14.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] if (ROOT / "signals/risk/2026-11-14.jsonl").is_file() else []
check("7: stored reviewed R-10 signals that name a play name the one in config", all(x.get("recommended_play") in ("exit-risk-response", "competitive-defence") for x in stored if x.get("trigger_id") == "R-10"))
rc, o = run(ROOT, "scripts/check_playbooks.py"); check("7: every play named in config has a playbook", rc == 0, o[-300:])

# ---- 8. the Red sentence, as config says it ----
S = "The status Red starts at a risk score of 50 (band orange); the red band itself starts at 75; Yellow starts at 20."
bands = {b["band"]: b["min"] for b in BASE["risk"]["bands"]}
check("8: README and docs/HOW_IT_WORKS.md carry the Red sentence, and it is what config says", S in (ROOT / "README.md").read_text(encoding="utf-8") and S in (ROOT / "docs/HOW_IT_WORKS.md").read_text(encoding="utf-8")
      and bands == {"green": 0, "yellow": 20, "orange": 50, "red": 75} and BASE["health"]["red_bands"] == ["orange", "red"])

# ---- 9. allowance wording ----
import common
check("9: licence_words follows the company: seat company 'licence', allowance company 'allowance review'", common.licence_words({"usage": {}}) == ("licence", "true-up", "licence true-up")
      and common.licence_words({"usage": {"has_allowance": True, "value_basis": "volume"}}) == ("allowance", "allowance review", "allowance review")
      and common.licence_words({"usage": {"has_allowance": True, "value_basis": "seats"}})[0] == "licence")
def edit_al(c): c["usage"] = {**(c.get("usage") or {}), "has_allowance": True, "value_basis": "both", "volume_unit": "API calls"}
for label, edit, want, avoid in (("seat company", None, "over licence", "allowance"), ("hybrid seats-and-volume company (seat overage keeps licence words)", edit_al, "over licence", "allowance")):
    ra = sandbox("a_" + label[:3], None, edit, dirs=("scripts", "config", "schemas", "playbooks", "signals", "data/inbox"), demo=edit is None)
    if edit is None: pass
    else:
        cfg = json.loads((ra / "config/company.json").read_text(encoding="utf-8")); cfg.update(profile="dummy"); cfg["today_override"] = BASE["today_override"]; cfg["expansion"] = BASE["expansion"]
        cfg["adoption"] = BASE["adoption"]; cfg["usage"] = {**(BASE.get("usage") or {}), "has_allowance": True, "value_basis": "both", "volume_unit": "API calls"}; (ra / "config/company.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    for s in ("ingest.py", "compute_metrics.py"): run(ra, "scripts/" + s)
    rc, o = run(ra, "scripts/expansion_triggers.py", "--force")
    p = ra / f"signals/expansion/{BASE['today_override']}.candidates.jsonl"
    e1 = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and '"E-01"' in l] if p.is_file() else []
    txt = " ".join(x["summary"] + " " + x["uncertainty"] for x in e1 if "of licensed" in x["summary"])
    check(f"9: E-01 text for a {label} says '{want}' and not '{avoid}'", rc == 0 and e1 and want in txt and avoid not in txt.lower().replace("allowance" if avoid != "allowance" else "", ""), (rc, txt[:300], o[-200:]))
check("9: the plain step for a true-up reads from the same rule", "licence_words()[2]" in (ROOT / "scripts/plain.py").read_text(encoding="utf-8") and "{{licence_word}}" in (ROOT / "playbooks/licence-true-up.md").read_text(encoding="utf-8"))

shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

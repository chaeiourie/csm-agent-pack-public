#!/usr/bin/env python3
"""Status, risk and what the board, /why and the digest say (cycle 2, area g2).

A re-filed note row scores as its new trigger; a reviewed open risk is never called "no open risk"; no brief reads "not assessed", not "nothing";
a planted instruction is visible on the board, in /why and in the digest, and changes no status; a name clash ("Beacon Hill") has its own class with
factor 0 and a hint; signal ids are slug-safe; an evidence date is never after the run date.
Run: python3 tests/test_status_honesty.py   (the repository itself is not written)
"""
import copy, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import compute_risk as CR, health_status as H, keyword_hits as KH, validate as V, plain, injection
from common import company
cfg = company(); rk = cfg["risk"]; day = cfg["today_override"]
from datetime import date
now = date.fromisoformat(day)

# ---- 1. a re-filed X-NOTE row scores as its new trigger
def row(tid, **kw):
    return {"signal_id": f"risk-{tid}-a-x-{day}", "account_id": "a", "trigger_id": tid, "severity": "medium", "status": "confirmed", "confidence": 0.75,
            "evidence": [{"source": "csm_note", "record_id": "n1", "date": day, "quote": "q"}], **kw}
base, _ = CR.score_account([row("R-04")], rk, now)
copied, _ = CR.score_account([row("R-04", scores=False, from_candidate="risk-X-NOTE-a-n1-" + day)], rk, now)
check("re-filed row that copied scores:false still scores as its trigger (R-04 > 0)", base > 0 and copied == base, f"{base} {copied}")
unscored, _ = CR.score_account([row("R-09", scores=False)], rk, now)
check("a script row marked scores:false with no from_candidate stays unscored", unscored == 0)
note, _ = CR.score_account([row("X-NOTE", scores=False)], rk, now)
check("the X-NOTE row itself scores nothing", note == 0)

# ---- 2. validate: scores on a re-filed row, slug-safe ids, no future evidence dates
accs = {p.stem for p in (ROOT / "data/accounts").glob("*.json")}; aid = sorted(accs)[0]
ACCNAME = json.loads((ROOT / "data/accounts" / f"{aid}.json").read_text(encoding="utf-8"))["name"]      # a quote must be the record's own words (WI-18)
trig = {"R-04", "R-09", "R-01"}
def vrow(**kw):
    r = {"signal_id": "risk-R-04-x-" + day, "account_id": aid, "segment": "scale", "agent": "risk-sentinel", "trigger_id": "R-04", "severity": "medium", "summary": "s",
         "evidence": [{"source": "csm_note", "record_id": "n1", "date": day, "quote": ACCNAME}], "confidence": 0.75, "status": "confirmed"}
    r.update(kw); return r
check("validate: a clean row passes", V.check(vrow(), accs, trig) == [])
check("validate: a signal id with spaces is rejected", any("slug" in e for e in V.check(vrow(signal_id="risk-R-01-001-2026-11-18 Harbourvale Bank-2026-11-24"), accs, trig)))
fut = "2027-02-28"
check("validate: an evidence date after the run date is rejected", any("after the run date" in e for e in V.check(vrow(evidence=[{"source": "crm_note", "record_id": "o", "date": fut, "quote": "q"}]), accs, trig)))
check("validate: 'not available' is accepted as an evidence date", V.check(vrow(evidence=[{"source": "crm_note", "record_id": "o", "date": "not available", "quote": "q"}]), accs, trig) == [])
d = Path(tempfile.mkdtemp()) / "signals/risk"; d.mkdir(parents=True)
cand = vrow(signal_id="risk-X-NOTE-" + aid + "-n1-" + day, trigger_id="X-NOTE", severity="info", status="candidate", scores=False)
(d / f"{day}.candidates.jsonl").write_text(json.dumps(cand) + "\n", encoding="utf-8")
def vfile(r):
    (d / f"{day}.jsonl").write_text(json.dumps(r) + "\n", encoding="utf-8")
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): rc = V.main([str(d / f"{day}.jsonl")])
    return rc, buf.getvalue()
refiled = vrow(signal_id="risk-R-04-" + aid + "-n1-" + day, from_candidate=cand["signal_id"])
check("validate: a re-filed row with no scores field passes", vfile(refiled)[0] == 0, vfile(refiled)[1])
rc, o = vfile({**refiled, "scores": False})
check("validate: a re-filed row carrying scores:false is rejected, and says to remove it", rc == 1 and "must not carry a 'scores' field" in o, o)
check("compute_risk makes slug-safe ids", CR.slug_id("risk-R-01-001-2026-11-18 Harbourvale Bank-2026-11-24") == "risk-R-01-001-2026-11-18-Harbourvale-Bank-2026-11-24")

# ---- 3. a name clash: its own class, factor 0, a hint, never a dismissal by script
c2 = copy.deepcopy(cfg); c2["competitors"] = c2["competitors"] + [{"name": "Beacon", "aliases": ["Beacon"], "exact_case_aliases": ["Beacon"], "competes_with": []}]
acc = {"account_id": "z", "name": "Z", "calls": [], "timeline": [], "csm_notes": ""}
cases = {"z": [{"id": "4027", "subject": "Beacon Hill office is closing.", "created": "2026-11-10"}, {"id": "4028", "subject": "We are evaluating Beacon for this next year.", "created": "2026-11-11"},
               {"id": "4029", "subject": "Visit Beacon Street and Beacon Hill on the tour; Beacon also called.", "created": "2026-11-11"}]}
hits = {h["record_id"]: h for h in KH.hits_for(acc, c2, cases) if h["group"] == "competitor"}
check("keyword hint: 'Beacon Hill' is flagged as a name clash", hits["4027"].get("name_clash") is True)
check("keyword hint: 'evaluating Beacon' is not flagged", "name_clash" not in hits["4028"])
check("keyword hint is conservative: one bare 'Beacon' in the line means no hint", "name_clash" not in hits["4029"])
check("config: name_clash has factor 0", rk["context_class_factor"].get("name_clash") == 0.0)
nc, _ = CR.score_account([row("R-01", context_class="name_clash")], rk, now)
check("a confirmed R-01 row with class name_clash scores 0", nc == 0)
rk2 = copy.deepcopy(rk); rk2["context_class_factor"].pop("name_clash")
check("an older config with no name_clash entry still scores it 0 (not as unclear)", CR.score_account([row("R-01", context_class="name_clash")], rk2, now)[0] == 0)
check("the other classes are unchanged: unclear still half", CR.score_account([row("R-01", context_class="unclear")], rk, now)[0] == round(rk["triggers"]["R-01"]["points"] * 0.5, 1))
skill = (ROOT / ".claude/skills/risk-triggers/SKILL.md").read_text(encoding="utf-8"); agent = (ROOT / ".claude/agents/risk-sentinel.md").read_text(encoding="utf-8")
check("skill and agent describe name_clash with invented examples; the re-file rule says to drop scores", "| name_clash |" in skill and "name_clash" in agent and "no \"scores\" field" in agent and "re-filed row scores" in skill)

# ---- 4. a CRM note's evidence date is its own, never the deal's future close date
acc2 = {"account_id": "z", "name": "Z", "calls": [], "timeline": [], "csm_notes": "", "crm_notes": [
    {"source": "opportunity", "record_id": "o1", "date": "2027-02-28", "text": "Customer plans to terminate."},
    {"source": "opportunity", "record_id": "o2", "date": None, "text": "Another note."}, {"source": "opportunity", "record_id": "o3", "date": "2026-11-01", "text": "Old note."}]}
dates = {r: dt for s, r, dt, _, _ in KH.documents(acc2, {}) if s == "crm_note"}
check("crm note: a future date and a missing date read 'not available'; a past date is kept", dates == {"crm-opportunity-o1": "not available", "crm-opportunity-o2": "not available", "crm-opportunity-o3": "2026-11-01"}, str(dates))
ing = (ROOT / "scripts/ingest.py").read_text(encoding="utf-8")
check("ingest keeps the deal's last activity as the note's date, not its close date", '"date": note_date(o.get("last_activity"), now)' in ing and '"date": o.get("close_date")' not in ing and '"date": note_date(o.get("close_date")' not in ing)

# ---- 5. a reviewed open risk is never "no open risk"
def st(rows, band="green", risk_present=True):
    r = {"a": {"band": band, "score": 0.0, "pending_band": None, "contributions": []}} if risk_present else None
    return H.status_for("a", r, {}, [], [], None, cfg, rows)
r01 = {"signal_id": "s1", "trigger_id": "R-01", "severity": "medium", "status": "confirmed"}
r09 = {"signal_id": "s2", "trigger_id": "R-09", "severity": "medium", "status": "confirmed", "scores": False}
s = st([r01, r09])
check("status: green band with open R-01 and R-09 says what is open and that the band is below yellow", s["status"] == "green" and "no open risk" not in " ".join(s["why"]) and "R-01 medium" in s["why"][0] and "R-09 medium, not scored" in s["why"][0], str(s["why"]))
check("status: the open list is also on the row (open_risk)", [x["trigger_id"] for x in s["open_risk"]] == ["R-01", "R-09"])
check("status: a dismissed or note-review row is not an open risk", st([{**r01, "status": "dismissed"}, {"signal_id": "n", "trigger_id": "X-NOTE", "severity": "info", "status": "candidate"}])["why"] == [H.NO_RISK])
check("status: no open risk is said only when the review ran and nothing is open", st([])["why"] == [H.NO_RISK])
s = st([], risk_present=False)
check("status: no risk band computed is 'not assessed', never 'no open risk'", "no open risk" not in " ".join(s["why"]) and any("not assessed" in w for w in s["why"]), str(s["why"]))
check("status: open risk does not move the state (rules unchanged)", st([r01, r09])["status"] == "green" and st([r01], band="yellow")["status"] == "yellow")
check("plain: the CSM line names the open risks", plain.why(st([r01])["why"][0], [{"kind": "risk", "trigger_id": "R-01", "severity": "medium", "status": "confirmed", "plain": "x"}]).startswith("risk score below the Yellow line; open: a competitor evaluation"))

# ---- 6. the board, /why and the digest in a throwaway copy
def dgtext(tmp, day):
    """The digest message plus its log file (status lines, the brief and the codes moved to digest-log.md, WI-23)."""
    d = tmp / f"outbox/slack/{day}"
    return (d / "digest.md").read_text(encoding="utf-8") + ((d / "digest-log.md").read_text(encoding="utf-8") if (d / "digest-log.md").is_file() else "")

tmp = Path(tempfile.mkdtemp()) / "repo"
for dd in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs"):
    shutil.copytree(ROOT / dd, tmp / dd, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
shutil.copytree(ROOT / "state/risk", tmp / "state/risk")
shutil.copytree(tmp / "evals/runs" / day / "drafter", tmp / "drafts" / day)
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def js(rel): return json.loads((tmp / rel).read_text(encoding="utf-8"))
wk = tmp / "data/inbox/brief/week.json"
had_brief = wk.is_file()
if had_brief: wk.unlink()
shutil.rmtree(tmp / "data/inbox/brief", ignore_errors=True)
(tmp / "state").mkdir(exist_ok=True); (tmp / "state/run_costs.jsonl").open("a", encoding="utf-8").write(json.dumps({"date": day, "agent": "test", "model": "m", "tokens": 1, "seconds": 1}) + "\n")      # the scribe refuses to finish a day with no cost record
for step in ("rank_actions", "health_status", "build_board", "scribe", "weekly_page"):
    rc, out = run(f"scripts/{step}.py")
    check(f"copy: {step} runs", rc == 0, out[-300:])
page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("board: no brief reads 'brief: not assessed (no brief this week: ...)' and never 'Nothing in this week's brief'", "brief: not assessed (no brief this week:" in page and "Nothing in this week" not in page)
dg = dgtext(tmp, day)
check("digest: no brief reads 'brief: not assessed'", "brief: not assessed (no brief this week:" in dg)
wp = sorted((tmp / "site").glob("weekly*.html")) + sorted((tmp / "site").glob("**/weekly*.html"))
check("weekly page: no brief reads 'not assessed' when it shows the brief block", not wp or "Nothing in this week" not in wp[0].read_text(encoding="utf-8"))

inj = [n for n in injection.notices(day)]
check("fixture: the demo has a planted instruction on record", bool(inj))
n0 = inj[0]; aid0 = n0["account_id"]
os_ = lambda: subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0,'scripts'); import injection; print(len(injection.notices()))"], cwd=tmp, capture_output=True, text=True).stdout.strip()
check("board: a list names the account, record, date and quote and says 'not followed'", "Possible injected instructions" in page and n0["record_id"] in page.split("Possible injected instructions", 1)[1].split("</section>", 1)[0] and "not followed" in page)
row_html = page.split(f'data-account="{aid0}"', 1)[1].split("</tr>", 1)[0]
check("board: the account row carries a marker", "instruction in the data, not followed" in row_html)
check("board: the account detail data carries the notice", js(f"state/board/{day}.json")["accounts"][aid0]["injections"][0]["record_id"] == n0["record_id"])
import why as W
sys.path.insert(0, str(tmp / "scripts"))
rc, out = run("scripts/why.py", n0["account_name"])
check("why: the account's explanation shows the instruction with record, date and quote, 'not followed'", rc == 0 and "Possible injected instruction" in out and n0["record_id"] in out and "not followed" in out, out[-400:])
check("digest: the notice carries the quote and 'not followed'", n0["quote"].split()[0] in dg and "(not followed)" in dg and n0["record_id"] in dg.split("*Notices*", 1)[1].split("\n\n", 1)[0])
h = js(f"state/health/{day}.json")
base_status = {k: v["status"] for k, v in h["accounts"].items()}
check("the notice changed no status", all(base_status[k] == js(f"state/board/{day}.json")["accounts"][k]["status"] for k in base_status))
check("no surface prints 'no open risk' for an account that has an open reviewed risk",
      all("no open risk" not in " ".join(v["why"]) for v in h["accounts"].values() if v.get("open_risk")), str([k for k, v in h["accounts"].items() if v.get("open_risk") and "no open risk" in " ".join(v["why"])]))

# ---- 7. c2c: name-joined tickets, customer-side speakers, gone-quiet fallback, ordering, queued next step, the CSM's own tool names
import common
rows = common.resolve_account_ids([{"account_id": nm, "subject": "x"} for nm in (next(iter(json.loads(p_.read_text(encoding="utf-8"))["name"] for p_ in sorted((ROOT / "data/accounts").glob("*.json")))).upper(), "No Such Company")])
first_id = sorted(p_.stem for p_ in (ROOT / "data/accounts").glob("*.json"))[0]
check("tickets: an export that names the account (any case) is filed under the real account id; an unknown name is left alone",
      rows[0]["account_id"] in {p_.stem for p_ in (ROOT / "data/accounts").glob("*.json")} and rows[1]["account_id"] == "No Such Company", str(rows))
check("compute_risk reports how many ticket rows were read", "tickets read for the keyword scan" in (ROOT / "scripts/compute_risk.py").read_text(encoding="utf-8"))
sp = KH.speaker_guess("Graham Stoddart (Hollowmere): we may leave", cfg)
check("speaker: a tagged line that is not our own staff is the customer side, said to be a guess", sp == ("customer", True), str(sp))
check("speaker: an untagged line stays unknown", KH.speaker_guess("just a line with no tag", cfg) == ("unknown", False))
own = cfg["risk"]["employee_speaker_markers"][0]
check("speaker: our own marker is still us, not a guess", KH.speaker_guess(f"Sam ({own}): hello", cfg) == ("us", False))
import compute_metrics
check("gone quiet: compute_metrics carries the contact and timeline fallback the profile promises", "last_touch_source" in (ROOT / "scripts/compute_metrics.py").read_text(encoding="utf-8"))
import rank_actions as RA
def act(aid, tid, sev, pri): return {"account_id": aid, "trigger_id": tid, "severity": sev, "priority": pri, "education_only": False}
check("ranking: ae_name drops the owner when it is the CSM", RA.ae_name({"ae_owner": cfg["csm"]["name"]}) == "" and RA.ae_name({"ae_owner": "Pat Lee (AE)"}) == "Pat Lee")
bq = js(f"state/board/{day}.json")
nxt = [a["next_step"] for a in bq["accounts"].values()]
q = js("actions/queue.json")
queued_acc = {a["account_id"] for a in q["actions"] if a["state"] == "queued"}
check("board: an account whose only action is queued reads 'queued: <why>', never 'Nothing needed'",
      all(not bq["accounts"][a]["next_step"].startswith("Nothing") for a in queued_acc if a in bq["accounts"] and not any(x["account_id"] == a and x["state"] == "open" for x in q["actions"])))
exits = [a for a in q["actions"] if a["trigger_id"] == "R-10" and a["severity"] != "low" and a["state"] != "cooldown"]
check("ranking: an exit-language action is never budget-queued behind other actions", all(a["state"] != "queued" or "account already has" in a["state_reason"] for a in exits), str([(a["rank"], a["state_reason"]) for a in exits]))
check("tool words: a tool word is never empty", all(plain.tool_word(k) for k in ("crm", "cs", "support")))
import weekly
check("weekly page gaps carry no fixed vendor or device words; expiry names come from the company's own list", not re.search(r"OS checks|Gainsight|Salesforce", json.dumps(weekly.GAPS)), "")

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

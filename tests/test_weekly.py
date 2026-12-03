#!/usr/bin/env python3
"""The weekly path: one CSV -> accounts, honest capabilities, and the brief match, in a throwaway copy of the repository.
Run: python3 tests/test_weekly.py
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

base = Path(tempfile.mkdtemp()); tmp = base / "repo"
for d in ("scripts", "config", "schemas"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "data/inbox/brief").mkdir(parents=True); shutil.copy(ROOT / "data/inbox/brief/week.json", tmp / "data/inbox/brief/week.json")
FIX = ROOT / "tests/fixtures"
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
def snap(): return {str(p.relative_to(tmp)): p.read_bytes() for p in tmp.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
def run(script, *args):
    r = subprocess.run([sys.executable, f"scripts/{script}", *args], cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
def js(p): return json.loads((tmp / p).read_text(encoding="utf-8"))
import brief_match, weekly
cfg = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))

for label, f, n, extra in (("rich", "weekly_rich.csv", 12, {"SSO certificate": 0}), ("thin", "weekly_thin.csv", 6, {})):
    before = snap(); rc, out = run("weekly.py", str(FIX / f))
    check(f"{label}: the weekly command runs to the end with no traceback", rc == 0 and "Traceback" not in out, out[-400:])
    check(f"{label}: it reads {n} accounts and ingests them", f"Accounts read: {n}" in out and len(list((tmp / "data/accounts").glob("*.json"))) == n, out[:200])
    after = snap(); new = {k for k in after if k not in before or after[k] != before[k]}
    check(f"{label}: nothing is written outside data/accounts, data/metrics, signals/ and state/", all(k.split("/")[0] in ("signals", "state") or k.startswith(("data/accounts/", "data/metrics/")) for k in new), str(sorted(k for k in new if not k.startswith(("signals", "state", "data/accounts", "data/metrics")))[:5]))
    check(f"{label}: the inbox, config and scripts are untouched", all(after.get(k) == v for k, v in before.items() if k.startswith(("data/inbox", "config", "scripts"))))
    caps = js("state/capabilities.json"); uc = {u["id"]: u for u in caps["use_cases"]}
    check(f"{label}: capabilities are written and point at the working inbox, not data/inbox", caps["inbox"] == "state/weekly/inbox" and (tmp / "state/capabilities.md").is_file())
    check(f"{label}: a source nobody supplied is not assessed (tickets, SSO certificate expiry), never guessed",
          all(uc[i]["status"] == "inactive" for i in ("A-10", "A-14")) and uc["A-14"]["missing_required"] == ["gs_company.accounting_sync_expiry"], str(uc["A-14"]))
    check(f"{label}: with a notes column the call-based checks run with limits from the CSM's notes only, not 'not assessed'",
          all(uc[i]["status"] == "degraded" and uc[i]["from_notes"] and "CSM's notes" in uc[i]["fallback"] for i in ("R-01", "R-02", "R-03", "R-07", "R-10", "R-11")) and uc["R-09"]["status"] == "degraded", str(uc["R-01"]))
    lim = out.split("full list: state/capabilities.md")[1].split("Brief match")[0].splitlines()
    lim = [l for l in lim if l.strip() and "full detail" not in l]
    check(f"{label}: the 'with limits' lines are at most four plain lines from a table, with no codes or 'None.'", 1 <= len(lim) <= 4 and all(l.strip() in weekly.LIMITS.values() for l in lim) and "None." not in "".join(lim) and "with limits:" not in "".join(lim), "\n".join(lim))
    check(f"{label}: the account record keeps the notes as csm_notes", any(json.loads(p_.read_text(encoding="utf-8")).get("csm_notes") for p_ in (tmp / "data/accounts").glob("*.json")))
    blk = out.split("Not assessed: ")[1].splitlines()[1:]; blk = blk[:next(i for i, l in enumerate(blk) if "full list: state/capabilities.md" in l) + 1]
    check(f"{label}: the summary gives a short plain block (at most 8 lines, then the full list), not one line per missing field", 2 <= len(blk) - 1 <= 8 and "  full list: state/capabilities.md" == blk[-1] and "not assessed:" not in out and not re.search(r"\b[A-Z]-\d\d\b", "\n".join(blk)), "\n".join(blk))
    check(f"{label}: the full detail stays in state/capabilities.md", "accounting_sync_expiry" in (tmp / "state/capabilities.md").read_text(encoding="utf-8") and "A-14" in (tmp / "state/capabilities.md").read_text(encoding="utf-8"))
    check(f"{label}: block wording comes from the GAPS table, most valuable first", all(l.strip() in {v for t in weekly.GAPS.values() for k, v in t.items() if isinstance(v, str) and k != "short"} or l.startswith("  Also missing") or l.startswith("  Partly present") or "full list" in l for l in blk), "\n".join(blk))
    tail = [l for l in blk if l.startswith("  Also missing")]
    check(f"{label}: a source the file provided is never called missing in the tail line", all(not any(w in t_.split("Partly present")[0] for w in ("account details", "contacts", "products owned")) for t_ in tail), str(tail))
    m = js(f"state/brief/{day}.match.json"); cards = [i for i in m["items"] if i["kind"] == "card"]
    check(f"{label}: the brief match marks at least one card relevant and at least one not relevant", any(c["relevant"] for c in cards) and any(not c["relevant"] for c in cards), str([(c["vendor"], c["relevant"]) for c in cards]))
    check(f"{label}: the summary says so in plain words", "cards relate to at least one of the" in out and "not relevant to this portfolio this week (expected, not a gap)" in out)
    accs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/accounts").glob("*.json")}
    wrong = [(c["vendor"], x["name"]) for c in cards for x in c["accounts"] if brief_match.canonical(c["vendor"], cfg) not in {brief_match.canonical(v, cfg) for v in accs[x["account_id"]]["competitors_present"] or []}]
    check(f"{label}: no account gets a card for a vendor it does not name", not wrong and any(c["accounts"] for c in cards), str(wrong))
    unrel = {c["id"] for c in cards if not c["relevant"]}
    blob = "".join(p.read_text(encoding="utf-8") for p in (tmp / "signals").rglob("*") if p.is_file())
    check(f"{label}: a card that relates to no account is in no signal", unrel and not any(i in blob for i in unrel), str(unrel))
    check(f"{label}: the match file carries the reason for each account", all(x["reason"] == "vendor" and "competitors field" in x["detail"] for c in cards for x in c["accounts"]))
    check(f"{label}: nothing from the accounts reaches the brief copy", json.loads((tmp / "state/weekly/inbox/brief/week.json").read_text(encoding="utf-8")) == json.loads((ROOT / "data/inbox/brief/week.json").read_text(encoding="utf-8")))
    shutil.rmtree(tmp / "signals", ignore_errors=True)

# The notes become evidence: rich fixture, fictional brief with a card that has no test
shutil.copy(FIX / "weekly_brief_context.json", tmp / "data/inbox/brief/week.json")
rc, out = run("weekly.py", str(FIX / "weekly_rich.csv"))
cands = [json.loads(l) for l in (tmp / f"signals/risk/{day}.candidates.jsonl").read_text(encoding="utf-8").splitlines()]
rc2, v = run("validate.py", f"signals/risk/{day}.candidates.jsonl"); check("notes: every risk candidate still validates", rc2 == 0, v)
cn = lambda tid, who: [c for c in cands if c["trigger_id"] == tid and c["account_name"] == who]
def from_note(c): return c["trigger_id"] != "X-NOTE" and any(e["source"] == "csm_note" for e in c["evidence"])      # a keyword candidate from the note
for tid, who, word in (("R-01", "Bramble Harbour Freight", "Wrenchly"), ("R-01", "Rookery Public Library", "Hopframe"), ("R-02", "Saltmarsh Credit Union", "consolidation"),
                       ("R-04", "Marlin Point Telecom", "sponsor changed"), ("R-07", "Marlin Point Telecom", "P1"), ("R-02", "Bramble Harbour Freight", "Corvane Max"), ("R-03", "Windrow Civic Services", "budget cut")):
    c = [x for x in cn(tid, who) if from_note(x)]
    e = c[0]["evidence"][0] if c else {}
    check(f"notes: {tid} candidate for {who} from the CSM's note ({word})", len(c) == 1 and word.lower() in e["quote"].lower() and e["record_id"].startswith("timeline-") and e["date"] == day and "not a customer quote" in e["label"] and "CSM's note" in c[0]["summary"], str(c)[:300])
    check(f"notes: {tid} for {who} is labelled, one source, confidence capped at 0.75, judgement still needed", c and c[0]["confidence"] == 0.75 and c[0]["needs_judgement"] == ["context_class"] and c[0]["speakers"] == ["csm_note"] and "fallback" in c[0]["uncertainty"].lower())
check("notes: a note with no keyword (Tidewater, Ferngully) raises no keyword candidate, but one note-review row each", not [c for c in cands if from_note(c) and c["account_name"] in ("Tidewater Learning Trust", "Ferngully Biotech", "Pinecrest Architects")]
      and {c["account_name"] for c in cands if c["trigger_id"] == "X-NOTE"} >= {"Tidewater Learning Trust", "Ferngully Biotech"} and not [c for c in cands if c["trigger_id"] == "X-NOTE" and c["account_name"] in ("Bramble Harbour Freight", "Marlin Point Telecom")])
rn, pt = run("presettle.py", "risk"); mk = [json.loads(l) for l in (tmp / f"signals/risk/{day}.candidates.jsonl").read_text(encoding="utf-8").splitlines()]
check("notes: no CSM-note candidate is settled by rule or tiered small", all(c.get("tier") == "standard" and not c.get("settled_by") for c in mk if from_note(c)) and any(from_note(c) for c in mk), pt)
# renewal without opportunities: the existing gates, degraded and labelled
gates = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["risk"]["renewal_gates_days"]
r9 = {c["account_name"]: c for c in cands if c["trigger_id"] == "R-09"}
mt = {p_.stem: json.loads(p_.read_text(encoding="utf-8")) for p_ in (tmp / "data/metrics").glob("*.json")}; acc = {p_.stem: json.loads(p_.read_text(encoding="utf-8")) for p_ in (tmp / "data/accounts").glob("*.json")}
inside = {acc[i]["name"] for i, m_ in mt.items() if m_.get("days_to_renewal") is not None and 0 <= m_["days_to_renewal"] <= max(gates)}
check("renewal: every account inside the widest existing gate gets a degraded renewal candidate, and no one else", set(r9) == inside and "Saltmarsh Credit Union" in inside and len(inside) >= 4, f"{sorted(r9)} vs {sorted(inside)}")
sc = r9["Saltmarsh Credit Union"]
check("renewal: the candidate carries the plain label, names the gate, never claims a missing motion, keeps the normal R-09 severity (medium inside the 120-day window) and is not scored", "no renewal record in this file: confirm the renewal conversation has started" in sc["summary"].lower() and sc["renewal_gate_days"] == 60 and sc["scores"] is False and sc["severity"] == "medium" and "missing renewal motion" not in sc["summary"].lower() and sc["confidence"] == 0.75, str(sc)[:300])
check("notes: a CSM-note candidate keeps the trigger's normal severity (Saltmarsh R-02 same as the trigger's points give)", all(c["severity"] == next(x["severity"] for x in cfg["risk"]["severity_by_points"] if cfg["risk"]["triggers"][c["trigger_id"]]["points"] >= x["min"]) for c in cands if from_note(c)))
check("renewal: not settled by rule", all(not c.get("settled_by") for c in mk if c["trigger_id"] == "R-09"))
# brief context: a card relevant to an account always reaches the analyst
ctx = [c for c in cands if c["trigger_id"] == "R-12" and c["summary"].startswith("Market context only")]
check("brief context: the test-less Wrenchly card gives a 'Market context only' R-12 row, info and unscored, to both accounts that list Wrenchly", sorted(c["account_name"] for c in ctx) == ["Bramble Harbour Freight", "Saltmarsh Credit Union"] and all(c["severity"] == "info" and c["scores"] is False and c["brief_card"] == "brief-2026w46-01" for c in ctx), str([(c["account_name"], c["summary"][:40]) for c in ctx]))
check("brief context: the Tessaloom card whose test fits is still a scored R-12 (not context only)", sorted(c["account_name"] for c in cands if c["trigger_id"] == "R-12" and not c["summary"].startswith("Market context only")) == ["Marlin Point Telecom", "Tidewater Learning Trust"])
mc = [c for c in mk if c["trigger_id"] == "R-12" and c["summary"].startswith("Market context only")]
check("brief context: the existing presettle rule settles the context rows as confirmed, info", mc and all(c.get("settled_by") == "script" and c["decision"] == {"status": "confirmed", "severity": "info"} for c in mc))
blob = "".join(p_.read_text(encoding="utf-8") for p_ in (tmp / "signals").rglob("*") if p_.is_file())
check("brief context: the Orbitask card, relevant to no account, is attached to nothing", "brief-2026w46-03" not in blob)
# ranking: weaker evidence lowers confidence, not severity, so a renewal inside the gate with a CFO note is not buried (no model: analyst_stub)
import analyst_stub
if not (tmp / "playbooks").is_dir(): shutil.copytree(ROOT / "playbooks", tmp / "playbooks")
check("ranking: the stub confirms the standard candidates unchanged", analyst_stub.stand_in(tmp) > 0)
rs, so = run("compute_risk.py", "score"); rr, ro = run("rank_actions.py")
check("ranking: score and rank_actions run clean", rs == 0 and rr == 0 and "Traceback" not in so + ro, (so + ro)[-300:])
q = js("actions/queue.json"); dig = [a for a in q["actions"] if a["in_digest"]]
salt = [a for a in dig if a["account_name"] == "Saltmarsh Credit Union"]
check("ranking: a Saltmarsh Credit Union action is in the top 3 of the digest", salt and min(a["rank"] for a in salt) <= 3, str([(a["rank"], a["trigger_id"], a["severity"], a["priority"]) for a in dig]))
sa = [a for a in q["actions"] if a["account_name"] == "Saltmarsh Credit Union"]
r9a = [a for a in sa if a["trigger_id"] == "R-09"]
check("ranking: its renewal action (R-09, medium, fallback label) is in the digest", r9a and r9a[0]["severity"] == "medium" and r9a[0]["in_digest"], str([(a["trigger_id"], a["state"], a["in_digest"]) for a in sa]))
check("ranking: every action and printed digest line carries a rank_reason", all(a.get("rank_reason") for a in q["actions"]) and "medium or high severity first" in ro)
shutil.copy(ROOT / "data/inbox/brief/week.json", tmp / "data/inbox/brief/week.json"); shutil.rmtree(tmp / "signals", ignore_errors=True)

# Note review (f7): the thin fixture's notes match no keyword; each still reaches the analyst as one X-NOTE row
rc, out = run("weekly.py", str(FIX / "weekly_thin.csv"))
tc = [json.loads(l) for l in (tmp / f"signals/risk/{day}.candidates.jsonl").read_text(encoding="utf-8").splitlines()]
xn = {c["account_name"]: c for c in tc if c["trigger_id"] == "X-NOTE"}
check("note review: the four thin notes each give one X-NOTE candidate, and accounts without a note give none", sorted(xn) == ["Aspen Reach Logistics", "Cedarfall Mutual", "Driftwood Analytics", "Foxglove Textiles"], str(sorted(xn)))
check("note review: the row carries the whole note as the quote, source csm_note, the label, the competitors field and the renewal date", all(c["evidence"][0]["source"] == "csm_note" and "not a customer quote" in c["evidence"][0]["label"] and c["evidence"][0]["quote"] in ("Asked for a price comparison.", "Quiet since August.", "Mentioned a promotion from a rival.", "Planning SSO review.") for c in xn.values())
      and xn["Driftwood Analytics"]["account_context"] == {"competitors": ["Tessaloom"], "renewal_date": "2027-05-20"} and xn["Cedarfall Mutual"]["account_context"]["competitors"] == [], str(xn["Driftwood Analytics"]))
check("note review: severity info, unscored, confidence 0.75, needs_judgement note_review, no recommended play", all(c["severity"] == "info" and c["scores"] is False and c["confidence"] == 0.75 and c["needs_judgement"] == ["note_review"] and c["recommended_play"] is None for c in xn.values()))
rc2, v = run("validate.py", f"signals/risk/{day}.candidates.jsonl"); check("note review: the candidates file validates", rc2 == 0, v)
rn, pt = run("presettle.py", "risk"); mk = {c["signal_id"]: c for c in map(json.loads, (tmp / f"signals/risk/{day}.candidates.jsonl").read_text(encoding="utf-8").splitlines())}
check("note review: tier standard always, never settled by rule", all(mk[c["signal_id"]].get("tier") == "standard" and not mk[c["signal_id"]].get("settled_by") for c in xn.values()), pt)
# a stand-in analyst: re-file Driftwood's note as R-01 (competitor), dismiss the others
drift = xn["Driftwood Analytics"]
refile = {**{k: v for k, v in drift.items() if k not in ("tier", "decision", "account_context", "scores")}, "signal_id": f"risk-R-01-{drift['account_id']}-{drift['evidence'][0]['record_id']}-{day}",
          "dedupe_key": f"{drift['account_id']}:R-01:{drift['evidence'][0]['record_id']}", "trigger_id": "R-01", "severity": "high", "status": "confirmed", "context_class": "evaluating",
          "from_candidate": drift["signal_id"], "needs_judgement": ["context_class"], "speakers": ["csm_note"], "source_label": drift["source_label"]}
rows = [refile] + [{**{k: v for k, v in c.items() if k not in ("tier", "decision")}, "status": "dismissed", "judgement_reason": "no risk language in the note"} for n_, c in xn.items() if n_ != "Driftwood Analytics"]
rows += [{**{k: v for k, v in c.items() if k not in ("tier", "decision")}, "status": "confirmed"} for c in mk.values() if c.get("tier") == "standard" and c["trigger_id"] != "X-NOTE"]
(tmp / f"signals/risk/{day}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
rm, mo = run("presettle.py", "merge", "risk"); fin = [json.loads(l) for l in (tmp / f"signals/risk/{day}.jsonl").read_text(encoding="utf-8").splitlines()]
check("re-filing: merge treats the re-filed X-NOTE candidate as decided (no 'undecided' line, exit 0)", rm == 0 and "undecided" not in mo, mo)
check("re-filing: the final file has the R-01 row with from_candidate and not a second row for the X-NOTE candidate", sum(1 for r in fin if r.get("from_candidate") == drift["signal_id"]) == 1 and not any(r["signal_id"] == drift["signal_id"] for r in fin))
rv, vo = run("validate.py", f"signals/risk/{day}.jsonl"); check("re-filing: the final file validates", rv == 0, vo)
bad = {**fin[0], "from_candidate": "risk-X-NOTE-nobody", "signal_id": "risk-R-01-bad"}
shutil.copy(tmp / f"signals/risk/{day}.jsonl", tmp / "state/final.keep"); (tmp / f"signals/risk/{day}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in fin + [bad]), encoding="utf-8")
rv, vo = run("validate.py", f"signals/risk/{day}.jsonl"); check("re-filing: a from_candidate that is no note-review candidate of the account is refused", rv != 0 and "from_candidate" in vo, vo)
shutil.copy(tmp / "state/final.keep", tmp / f"signals/risk/{day}.jsonl")
rs, so = run("compute_risk.py", "score")
check("re-filing: score runs, the re-filed R-01 scores through its trigger, dismissed note rows score nothing", rs == 0 and "Traceback" not in so and "Driftwood Analytics: score" in so, so[-300:])
st = js(f"state/risk/{day}.json")["accounts"]; dw = next(v for v in st.values() if v["account_name"] == "Driftwood Analytics"); ce = next(v for v in st.values() if v["account_name"] == "Cedarfall Mutual")
check("re-filing: Driftwood's score comes from the R-01 row; Cedarfall's dismissed note adds nothing", any("R-01" in p["triggers"] for p in dw["contributions"]) and not any("X-NOTE" in p["triggers"] for v in st.values() for p in v["contributions"]) and dw["score"] > 0, str(dw["contributions"]))
# the stand-in analyst dismisses note rows and the whole chain still runs
shutil.rmtree(tmp / "signals", ignore_errors=True); run("weekly.py", str(FIX / "weekly_thin.csv")); run("presettle.py", "risk")
import analyst_stub
if not (tmp / "playbooks").is_dir(): shutil.copytree(ROOT / "playbooks", tmp / "playbooks")
analyst_stub.stand_in(tmp); fin = [json.loads(l) for l in (tmp / f"signals/risk/{day}.jsonl").read_text(encoding="utf-8").splitlines()]
check("note review: with the stand-in analyst every note-review candidate is dismissed with a reason and the file validates", sum(1 for r in fin if r["trigger_id"] == "X-NOTE" and r["status"] == "dismissed" and r["judgement_reason"]) == 4 and run("validate.py", f"signals/risk/{day}.jsonl")[0] == 0)
rr, ro = run("rank_actions.py"); check("note review: no action is made from a note-review row", rr == 0 and not [a for a in js("actions/queue.json")["actions"] if a["trigger_id"] == "X-NOTE"], ro[-200:])
shutil.copy(ROOT / "data/inbox/brief/week.json", tmp / "data/inbox/brief/week.json"); shutil.rmtree(tmp / "signals", ignore_errors=True)

# column mapping details on the rich file (the thin run above has only four columns)
fake = {"sources": {"case": {"present": False}, "call": {"present": False}, "account": {"present": True}},
        "use_cases": [{"id": "X1", "status": "inactive", "missing_required": ["call.call_id"]}, {"id": "X2", "status": "inactive", "missing_required": ["case.created"]},
                      {"id": "X3", "status": "inactive", "missing_required": ["case.subject"]}, {"id": "X4", "status": "inactive", "missing_required": ["account.segment"]}, {"id": "X5", "status": "active", "missing_required": []}]}
gb = weekly.gap_block(fake)
check("gap block: ordered by how many assessments a source blocks (tickets 2, then account and calls 1 each by name)", gb[0].strip() == weekly.GAPS["case"]["absent"] and gb[1].strip() == weekly.GAPS["account"]["partial"] and gb[2].strip() == weekly.GAPS["call"]["absent"] and gb[-1] == "  full list: state/capabilities.md", str(gb))
gbu = weekly.gap_block({"sources": {"telemetry": {"present": True}}, "use_cases": [{"id": "A-02", "status": "inactive", "missing_required": ["telemetry.activated"]}]})
check("gap block: usage counts with plenty of history but no live count never say 'no history ... add dated snapshots' (c3c C3-05)",
      gbu[0].strip() == weekly.GAPS["telemetry"]["partial_counts"] and "dated snapshots" not in gbu[0], str(gbu))
check("gap block: nothing missing says so", "Nothing is missing" in weekly.gap_block({"sources": {}, "use_cases": []})[0])
rc, out = run("weekly.py", str(FIX / "weekly_rich.csv")); un = js("state/unmapped_headers.json")
check("rich: unknown headers go to state/unmapped_headers.json and are listed", un == {"weekly_rich.csv": ["Pipeline Stage", "Region Lead"]} and "Columns not recognised" in out and "Pipeline Stage" in out, str(un))
check("rich: a unit in brackets is not part of the name (ARR (USD) is ARR)", "ARR (USD) -> arr" in out)
a = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/accounts").glob("*.json")}
b = a["BHF-01"]
check("rich: ids from the CSV are kept; products, competitors, seats and contact come through", b["name"] == "Bramble Harbour Freight" and [p["product"] for p in b["products_owned"]] == ["Tallyroot Dispatch", "Tallyroot Assure"] and b["competitors_present"] == ["Wrenchly"] and b["contacts"][0]["email"] == "mei.ong@bramble-harbour.example" and b["telemetry"]["history"][0]["activated"] == 2100.0)
check("rich: an account with no competitors has an empty list, not a guess", a["FGB-03"]["competitors_present"] == [])
check("rich: metrics were computed for every account", len(list((tmp / "data/metrics").glob("*.json"))) == 12)
rc, out = run("weekly.py", str(FIX / "weekly_thin.csv")); t = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/accounts").glob("*.json")}
check("thin: ids are made from the names, and the summary says so", "wk-aspen-reach-logistics" in t and "ids made from the names" in out)
check("thin: values the CSV lacks are 'not available' (null), never filled", all(x["products_owned"] is None and x["telemetry"] is None and x["arr"]["amount"] is None for x in t.values()))
check("thin: the segment is the ARR-rank assumption, labelled", all(x["segment_source"].startswith("assumed") for x in t.values()))
check("thin: a dd/mm/yyyy date was read", t["wk-birchwood-primary-network"]["renewal"]["date"] == "2027-03-15")

# only names and competitors, semicolon-separated with a byte-order mark: still produces the match
(base / "min.csv").write_bytes("﻿Name;Competitors\nOne Ltd;Wrenchly\nTwo Ltd;\n".encode("utf-8"))
rc, out = run("weekly.py", str(base / "min.csv")); m = js(f"state/brief/{day}.match.json")
check("names and competitors only: it still runs and produces the brief match", rc == 0 and m["summary"]["cards_relevant"] == 1 and m["summary"]["cards_not_relevant"] == 2 and "Accounts read: 2" in out, out[-300:])
# unusable input stops with the reason
(base / "bad.csv").write_text("Foo,Bar\n1,2\n", encoding="utf-8"); rc, out = run("weekly.py", str(base / "bad.csv")); check("no name column: it stops and says what it saw", rc != 0 and "no column looks like the account name" in out and "Foo, Bar" in out, out)
rc, out = run("weekly.py", str(base / "missing.csv")); check("a missing file stops with the reason", rc != 0 and "not a file I can find" in out)
(tmp / "state/KILL_SWITCH").write_text("stop", encoding="utf-8"); rc, out = run("weekly.py", str(FIX / "weekly_thin.csv")); check("the kill switch stops it", rc != 0 and "KILL_SWITCH" in out); (tmp / "state/KILL_SWITCH").unlink()
shutil.rmtree(tmp / "data/inbox/brief"); rc, out = run("weekly.py", str(FIX / "weekly_thin.csv"))
check("with no brief the run still ends, saying the brief match is not assessed", rc == 0 and "Brief match: not assessed" in out, out[-300:])
shutil.copytree(ROOT / "data/inbox/brief", tmp / "data/inbox/brief")

# start.py accepts the one CSV and gives the same summary
# (in a copy of its own: in the demo, /start first moves the demo's data aside (WI-01, tests/test_uat_wi01_demo_out.py), which the checks below must not see)
tmp_s = base / "repo_start"; shutil.copytree(tmp, tmp_s)
r = subprocess.run([sys.executable, "scripts/start.py", str(FIX / "weekly_thin.csv")], cwd=tmp_s, capture_output=True, text=True); rc, out = r.returncode, r.stdout + r.stderr
check("start.py <one.csv> runs the weekly path", rc == 0 and "Weekly run on weekly_thin.csv" in out and "Accounts read: 6" in out, out[-300:])
run("weekly.py", str(FIX / "weekly_thin.csv"))      # the same weekly run in this copy, which the brief checks below read

# brief_match: relevance rules, --by-vendor still works, nothing is forced
rc, out = run("brief_match.py", "--by-vendor"); check("brief_match --by-vendor still works", rc == 0 and "Wrenchly" in out and re.search(r"Wrenchly: \d+ items?;", out), out[:200])
week = {"week": "w", "cards": [
    {"id": "c1", "vendor": "Tallyroot", "title": "Tallyroot Assure change", "tests": ["conflict"], "modules": ["Tallyroot Assure"]},
    {"id": "c2", "vendor": "Tallyroot", "title": "Tallyroot Access launch", "tests": ["grow"], "modules": ["Tallyroot Access"]},
    {"id": "c3", "vendor": "Brightmoor", "title": "Brightmoor news", "tests": ["reduce"], "modules": ["Tallyroot Assure"]},
    {"id": "c4", "vendor": "Vendor Nobody Lists", "title": "x", "tests": ["replace"], "modules": ["Tallyroot Dispatch"]}]}
accs = {"a": {"name": "A", "segment": "scale", "competitors_present": [], "products_owned": [{"product": "Tallyroot Assure"}]},
        "b": {"name": "B", "segment": "scale", "competitors_present": ["Moorwatch"], "products_owned": [{"product": "Tallyroot Dispatch"}]},
        "c": {"name": "C", "segment": "scale", "competitors_present": None, "products_owned": None}}
rel = {r["id"]: r for r in brief_match.relevance(week, accs, cfg)}
check("relevance: a card about your own company relates to an account that owns its module", [x["account_id"] for x in rel["c1"]["accounts"]] == ["a"] and rel["c1"]["accounts"][0]["reason"] == "module_owned")
check("relevance: a growth card relates to an account that lacks the module, never one with no product record", [(x["account_id"], x["reason"]) for x in rel["c2"]["accounts"]] == [("a", "module_lacks"), ("b", "module_lacks")])
check("relevance: a competitor card relates only to accounts that list that vendor, even when the module is owned", [x["account_id"] for x in rel["c3"]["accounts"]] == ["b"] and rel["c3"]["accounts"][0]["exposed_products"] == [])
check("relevance: a card nobody matches is relevant=false with the plain note", rel["c4"]["relevant"] is False and rel["c4"]["accounts"] == [] and rel["c4"]["note"] == "not relevant to this portfolio this week")
rep = brief_match.relevance_report(week, accs, cfg)
check("relevance report: counts and the accounts with no competitors field", rep["summary"]["cards"] == 4 and rep["summary"]["cards_relevant"] == 3 and rep["accounts_without_competitors_field"] == ["C"])

# fetch_brief: information, not an instruction
src = (ROOT / "scripts/fetch_brief.py").read_text(encoding="utf-8")
check("fetch_brief: the unmatched-vendor line is information and does not tell anyone to add vendors", "not matched to any account" in src and "Add them to config/company.json" not in src)
shutil.rmtree(base, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)

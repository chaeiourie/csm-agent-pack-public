#!/usr/bin/env python3
"""presettle against the stored example run, in a throwaway copy of the repository.
Run: python3 tests/test_presettle.py   (needs data/accounts and data/metrics; the repo itself is not written)
Every case settled by script must reproduce the stored agent decision (signals/*/<day>.jsonl); nothing with a
transcript is ever settled or small; signal-triage can confirm or escalate and nothing else; the agent evals
still pass when the settled decisions stand in for the agent's.
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
shutil.copytree(ROOT, tmp, ignore=shutil.ignore_patterns(".git", "__pycache__", "deck", "site", "docs", "outbox", "drafts"))
# run state of the working folder is not an input: drop the cost log and the scores of any other run, then rebuild the scores from the stored signals
(tmp / "state/run_costs.jsonl").unlink(missing_ok=True); shutil.rmtree(tmp / "state/risk", ignore_errors=True)
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
subprocess.run([sys.executable, "scripts/bootstrap_state.py"], cwd=tmp, capture_output=True, text=True)
rows = lambda p: [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
cand = lambda k: tmp / f"signals/{k}/{day}.candidates.jsonl"
fin = lambda k: tmp / f"signals/{k}/{day}.jsonl"
stored = {k: {r["signal_id"]: r for r in rows(fin(k))} for k in ("risk", "adoption", "expansion")}
tr = lambda c: any(e.get("source") == "transcript" for e in c["evidence"])

# 1. the example run
counts = {"script": 0, "small": 0, "standard": 0}
for k in ("risk", "adoption", "expansion"):
    rc, out = run("scripts/presettle.py", k); check(f"presettle {k} runs", rc == 0, out[-300:])
    cs = rows(cand(k))
    for c in cs: counts["script" if c.get("settled_by") else c.get("tier", "none")] += 1
    rc, out = run("scripts/validate.py", str(cand(k))); check(f"{k} candidates still validate with the new fields", rc == 0, out[-300:])
    check(f"{k}: every candidate is either settled by script or tiered small or standard", all(bool(c.get("settled_by")) != bool(c.get("tier") in ("small", "standard")) for c in cs))
    bad = [c["signal_id"] for c in cs if c.get("settled_by") and (c["decision"]["status"], c["decision"]["severity"]) != (stored[k][c["signal_id"]]["status"], stored[k][c["signal_id"]]["severity"])]
    check(f"{k}: every settled case reproduces the stored agent decision", not bad, str(bad))
    check(f"{k}: nothing with a transcript is settled or small", not [c for c in cs if tr(c) and (c.get("settled_by") or c.get("tier") != "standard")])
    check(f"{k}: every small candidate is one record with no judgement flag", all(len(c["evidence"]) == 1 and not c["needs_judgement"] for c in cs if c.get("tier") == "small"))
print(f"       example run: {counts['script']} settled by script, {counts['small']} small, {counts['standard']} standard")
check("the example run settles the two E-01 over-licence candidates", counts["script"] >= 2)
s23 = [c for c in rows(cand("risk")) if c.get("context_class_hint") == "mentioned_by_us"]
check("S23: the own-staff hit is in a transcript, so it stays standard for the analyst", s23 and all(c.get("tier") == "standard" for c in s23))

# 2. tickets: from fresh keyword guesses, as prelabel leaves them
lp = tmp / f"signals/expansion/{day}.ticket_labels.json"; agent_labels = json.loads(lp.read_text(encoding="utf-8"))
lp.write_text(json.dumps({i: {**v, "label": v["suggested"], "label_source": "keyword"} for i, v in agent_labels.items()}), encoding="utf-8")
rc, out = run("scripts/presettle.py", "tickets"); check("presettle tickets runs", rc == 0, out[-300:])
L = json.loads(lp.read_text(encoding="utf-8"))
check("tickets: by default no label is settled by script, a model reads every ticket", not [i for i, v in L.items() if v.get("settled_by") == "script"] and all(v.get("tier") == "small" and v.get("suggested") for v in L.values()))
cfgp = tmp / "config/company.json"; cj = json.loads(cfgp.read_text(encoding="utf-8")); cj.setdefault("expansion", {})["auto_label_single_keyword"] = True; cfgp.write_text(json.dumps(cj, indent=1), encoding="utf-8")
lp.write_text(json.dumps({i: {**v, "label": v["suggested"], "label_source": "keyword"} for i, v in agent_labels.items()}), encoding="utf-8")
rc, out = run("scripts/presettle.py", "tickets"); check("presettle tickets runs with the old rule switched on", rc == 0, out[-300:])
L = json.loads(lp.read_text(encoding="utf-8")); settled = {i: v for i, v in L.items() if v.get("settled_by") == "script"}
print(f"       tickets (old rule on): {len(settled)} settled by script, {sum(v.get('tier') == 'small' for v in L.values())} small, of {len(L)}")
check("tickets (old rule on): every label settled by script equals the stored agent label", settled and all(v["label"] == agent_labels[i]["label"] for i, v in settled.items()),
      str([(i, v["label"], agent_labels[i]["label"]) for i, v in settled.items() if v["label"] != agent_labels[i]["label"]]))
check("tickets (old rule on): the rest are small, with their suggested label for triage to confirm", all(v.get("tier") == "small" for i, v in L.items() if i not in settled))
check("a ticket matching two categories is not settled", "48089" not in settled)
L2 = {i: {**v, "label_source": "agent", "label": "how_to"} for i, v in L.items()}; lp.write_text(json.dumps(L2), encoding="utf-8"); run("scripts/presettle.py", "tickets")
check("a label an agent already set is never overwritten", all(v["label"] == "how_to" and v["label_source"] == "agent" for v in json.loads(lp.read_text(encoding="utf-8")).values()))
cj["expansion"].pop("auto_label_single_keyword"); cfgp.write_text(json.dumps(cj, indent=1), encoding="utf-8")
lp.write_text(json.dumps(agent_labels, indent=1), encoding="utf-8")

# 3. synthetic cases
base = next(c for c in rows(cand("risk")) if c.get("context_class_hint") == "mentioned_by_us")
own_ticket = {**base, "signal_id": "risk-R-01-test-ticket", "evidence": [{**base["evidence"][0], "source": "tickets", "record_id": "T1"}]}
for k in ("settled_by", "tier", "decision"): own_ticket.pop(k, None)
ctx = {**own_ticket, "signal_id": "risk-R-12-test-context", "trigger_id": "R-12", "severity": "info", "needs_judgement": [], "speakers": None, "context_class_hint": None,
       "summary": "Market context only: this week's brief has 1 item(s) on X.", "evidence": [{"source": "brief", "record_id": "b1", "date": day, "quote": "x"}]}
with cand("risk").open("a", encoding="utf-8") as f: f.write(json.dumps(own_ticket) + "\n" + json.dumps(ctx) + "\n")
run("scripts/presettle.py", "risk"); got = {c["signal_id"]: c for c in rows(cand("risk"))}
check("an own-staff keyword hit in a ticket is settled: dismissed, mentioned_by_us", got["risk-R-01-test-ticket"].get("decision", {}).get("context_class") == "mentioned_by_us"
      and got["risk-R-01-test-ticket"]["decision"]["status"] == "dismissed" and got["risk-R-01-test-ticket"]["decision"].get("judgement_reason"))
check("the same hit with transcript evidence is never settled", got[base["signal_id"]].get("tier") == "standard" and not got[base["signal_id"]].get("settled_by"))
check("an R-12 marked market context only is settled as confirmed, info", got["risk-R-12-test-context"].get("decision") == {"status": "confirmed", "severity": "info"})
e01 = next(c for c in rows(cand("expansion")) if c.get("settled_by"))
ap = tmp / f"data/accounts/{e01['account_id']}.json"; acc = json.loads(ap.read_text(encoding="utf-8")); ap.write_text(json.dumps({**acc, "csm_notes": "Hardware refresh under way; old seats retire in December."}), encoding="utf-8")
run("scripts/presettle.py", "expansion"); again = {c["signal_id"]: c for c in rows(cand("expansion"))}
check("E-01 with a CSM note on record is not settled", not again[e01["signal_id"]].get("settled_by") and again[e01["signal_id"]]["tier"] == "standard")
ap.write_text(json.dumps(acc), encoding="utf-8"); run("scripts/presettle.py", "expansion")

# 4. signal-triage: confirm or escalate, nothing else
small = [c for c in rows(cand("risk")) if c.get("tier") == "small"]
if len(small) < 2:      # the rules now settle or escalate every real small risk row; make two small ones so the triage rules can still be tested
    syn = [{**next(c for c in rows(cand("risk")) if c.get("tier") == "standard" and not tr(c)), "signal_id": f"risk-R-06-test-small{i}", "tier": "small"} for i in (1, 2)]
    with cand("risk").open("a", encoding="utf-8") as f: f.write("".join(json.dumps(c) + "\n" for c in syn))
    small = [c for c in rows(cand("risk")) if c.get("tier") == "small"]
std = next(c for c in rows(cand("risk")) if c.get("tier") == "standard")
rc, out = run("scripts/presettle.py", "confirm", "risk", std["signal_id"]); check("triage cannot act on a standard candidate", rc != 0 and "small" in out)
rc, out = run("scripts/presettle.py", "escalate", "risk", small[0]["signal_id"], "csm note may explain it")
check("triage can escalate a small one to standard, with its reason", rc == 0 and next(c for c in rows(cand("risk")) if c["signal_id"] == small[0]["signal_id"])["tier"] == "standard")
cs = rows(cand("risk")); x = next(c for c in cs if c["signal_id"] == small[1]["signal_id"]); x["decision"] = {"status": "dismissed", "severity": x["severity"], "by": "signal-triage"}
cand("risk").write_text("".join(json.dumps(c) + "\n" for c in cs), encoding="utf-8"); fin("risk").write_text("", encoding="utf-8")
rc, out = run("scripts/presettle.py", "merge", "risk"); check("merge refuses a risk the small model tried to dismiss", rc != 0 and "may only confirm" in out, out[-200:])

cand("risk").write_text("".join(json.dumps(c) + "\n" for c in rows(cand("risk")) if "-test-" not in c["signal_id"]), encoding="utf-8")

# 4b. adoption rules, small-tier sources, batch triage, atomic writes, related check, tier safety
run("scripts/presettle.py", "adoption"); ad = rows(cand("adoption")); accs_dir = tmp / "data/accounts"
a09 = [c for c in ad if c["trigger_id"] == "A-09"]; a11 = [c for c in ad if c["trigger_id"] == "A-11"]
met = lambda c: json.loads((tmp / f"data/metrics/{c['account_id']}.json").read_text(encoding="utf-8"))
over = [c for c in a09 if met(c)["activated"] > met(c)["licensed"]]; fine = [c for c in a09 if c not in over]
check("A-09 with activated above licensed goes to standard, never 'fully deployed'", over and all(c["tier"] == "standard" and not c.get("settled_by") and "fully deployed" not in c["summary"]
      and "activated above licensed, check licence count" in c["summary"] for c in over))
check("A-09 with activated within licensed and no note is settled: confirmed, info", any(c.get("decision") == {"status": "confirmed", "severity": "info"} for c in fine))
check("A-11 with no note on record is settled: confirmed, low", any(c.get("decision") == {"status": "confirmed", "severity": "low"} for c in a11))
check("a settled adoption row never has a note on the record", all(not json.loads((accs_dir / f"{c['account_id']}.json").read_text(encoding="utf-8")).get("csm_notes", "").strip() for c in ad if c.get("settled_by")))
print(f"       adoption: {sum(1 for c in ad if c.get('settled_by'))} settled, {sum(c.get('tier') == 'small' for c in ad)} small, {sum(c.get('tier') == 'standard' for c in ad)} standard")
for k in ("risk", "adoption"):
    run("scripts/presettle.py", k)
    check(f"{k}: nothing small rests on calls, tickets, opportunities or the brief", all(c["evidence"][0]["source"] in ("telemetry", "gainsight", "feature_usage", "signals/adoption")
          and not any(w in (c.get("uncertainty") or "").lower() for w in ("call", "ticket", "opportunit")) for c in rows(cand(k)) if c.get("tier") == "small"))
# a note on record sends an A-11 back to the small tier (triage reads the note), and a ticket-based row never stays small
x = a11[0]; ap = accs_dir / f"{x['account_id']}.json"; acc0 = ap.read_text(encoding="utf-8"); ap.write_text(json.dumps({**json.loads(acc0), "csm_notes": "Phased rollout, features follow in Q1."}), encoding="utf-8"); run("scripts/presettle.py", "adoption")
check("A-11 with a CSM note is not settled by rule", not next(c for c in rows(cand("adoption")) if c["signal_id"] == x["signal_id"]).get("settled_by")); ap.write_text(acc0, encoding="utf-8")
run("scripts/presettle.py", "adoption")

smalls = [c["signal_id"] for c in rows(cand("adoption")) if c.get("tier") == "small"]
if len(smalls) >= 3:
    rc, out = run("scripts/presettle.py", "confirm", "adoption", *smalls[:2]); check("confirm takes several ids and prints running counts", rc == 0 and "2 confirmed" in out and f"{len(smalls) - 2} small remaining" in out, out[-300:])
    bf = tmp / "batch.json"; bf.write_text(json.dumps([{"id": smalls[2], "action": "escalate", "why": "note may explain it"}] + [{"id": i, "action": "confirm"} for i in smalls[3:]]), encoding="utf-8")
    rc, out = run("scripts/presettle.py", "batch", "adoption", str(bf)); got = {c["signal_id"]: c for c in rows(cand("adoption"))}
    check("batch applies confirms and escalations in one call", rc == 0 and got[smalls[2]]["tier"] == "standard" and all(got[i].get("decision", {}).get("by") == "signal-triage" for i in smalls[:2] + smalls[3:]), out[-300:])
    check("batch prints counts and no small remain", "0 small remaining" in out and "1 escalated" in out, out[-300:])
    bf.write_text(json.dumps([{"id": smalls[0], "action": "dismiss"}]), encoding="utf-8"); rc, out = run("scripts/presettle.py", "batch", "adoption", str(bf)); check("batch refuses any action but confirm or escalate", rc != 0)
check("presettle leaves no temp file behind", not list((tmp / "signals/adoption").glob("*.tmp*")))

fk = rows(cand("adoption")); fin_a = tmp / f"signals/adoption/{day}.jsonl"
fin_a.write_text(json.dumps({**next(c for c in fk if c.get("tier") == "standard"), "status": "confirmed", "related": ["adoption-A-00-not-there"]}) + "\n", encoding="utf-8")
rc, out = run("scripts/presettle.py", "merge", "adoption"); check("merge warns about a related id that is not in the merged file", "WARNING" in out and "adoption-A-00-not-there" in out, out[-300:])

fin_a.unlink(); keep = {f: f.read_bytes() for f in (cand("adoption"), cand("risk"), cand("expansion"))}
for cmd in (["scripts/adoption_triggers.py"], ["scripts/compute_risk.py", "candidates"], ["scripts/expansion_triggers.py"]):
    run("scripts/presettle.py", "adoption" if "adoption" in cmd[0] else "risk" if "risk" in cmd[0] else "expansion")
    f = cand("adoption" if "adoption" in cmd[0] else "risk" if "risk" in cmd[0] else "expansion"); marked = f.read_bytes()
    rc, out = run(*cmd); check(f"{cmd[0].split('/')[-1]} refuses to overwrite tier marks", rc != 0 and out.startswith("STOP") and "--force" in out and f.read_bytes() == marked, out[-200:])
    rc, out = run(*cmd, "--force"); check(f"{cmd[0].split('/')[-1]} --force rebuilds", rc == 0 and "tier" not in f.read_text(encoding="utf-8"), out[-200:])

rc, out = run("scripts/validate_outputs.py"); check("validate_outputs warns, without failing, when no run cost is recorded", "WARNING" in out and "run_costs" in out and "WARNING" not in "".join(l for l in out.splitlines() if l.startswith("PROBLEM")))
(tmp / "state").mkdir(exist_ok=True); (tmp / "state/run_costs.jsonl").write_text(json.dumps({"date": day, "agent": "a", "model": "m", "tokens": 1, "seconds": 1}) + "\n", encoding="utf-8")
rc, out = run("scripts/validate_outputs.py"); check("validate_outputs does not warn once a cost is recorded", "WARNING" not in out, out[-200:])
(tmp / "state/run_costs.jsonl").unlink()
for f, b in keep.items(): f.write_bytes(b)

# 5. the evals with settled (and triage-confirmed) decisions standing in for the agent's
for k in ("risk", "adoption", "expansion"):
    run("scripts/presettle.py", k); cs = rows(cand(k))
    for c in cs:
        if c.get("tier") == "small": run("scripts/presettle.py", "confirm", k, c["signal_id"])
    keep = {c["signal_id"] for c in cs if c.get("tier") == "standard"}
    fin(k).write_text("".join(json.dumps(r) + "\n" for r in stored[k].values() if r["signal_id"] in keep or r["trigger_id"] in ("R-BAND", "X-NEW")), encoding="utf-8")
    rc, out = run("scripts/presettle.py", "merge", k); check(f"{k}: merge fills every candidate the analyst did not write", rc == 0, out[-300:])
    m = rows(fin(k)); check(f"{k}: merged file holds each stored signal once", sorted(r["signal_id"] for r in m) == sorted(stored[k]), str(len(m)))
    rc, out = run("scripts/validate.py", str(fin(k))); check(f"{k}: merged file validates", rc == 0, out[-300:])
    rc, out = run(f"evals/check_{k}_run.py"); check(f"{k}: the agent eval still passes with settled and triaged decisions", rc == 0, "\n".join(l for l in out.splitlines() if l.startswith("FAIL"))[:500])
# 6. faults from the live test cycle
# 6a. a small candidate with something on the record that may bear on it goes straight to standard
run("scripts/bootstrap_state.py"); run("scripts/presettle.py", "adoption")
a05 = next(c for c in rows(cand("adoption")) if c["trigger_id"] == "A-05" and not c["needs_judgement"])
check("A-05 with an open Low Adoption health CTA is standard, not small", any("adoption" in (t.get("reason") or "").lower() for t in json.loads((tmp / f"data/accounts/{a05['account_id']}.json").read_text(encoding="utf-8")).get("open_ctas") or []))
ap = tmp / f"data/accounts/{a05['account_id']}.json"; acc0 = ap.read_text(encoding="utf-8"); ap.write_text(json.dumps({**json.loads(acc0), "open_ctas": []}), encoding="utf-8"); run("scripts/presettle.py", "adoption")
check("the same A-05 without the CTA is small (nothing else on its record)", next(c for c in rows(cand("adoption")) if c["signal_id"] == a05["signal_id"])["tier"] == "small"); ap.write_text(acc0, encoding="utf-8")
# 6b. settle by rule: token expiry with no note, A-01 / A-06 / A-17 with nothing overlapping
run("scripts/presettle.py", "adoption"); ad = rows(cand("adoption"))
for tid in ("A-14", "A-15", "A-16", "A-01", "A-06", "A-17"):
    got = [c for c in ad if c["trigger_id"] == tid]
    if got: check(f"{tid}: settled rows are confirmed with the script's own severity, and match the stored decision", all(c["decision"] == {"status": "confirmed", "severity": c["severity"]} and stored["adoption"][c["signal_id"]]["status"] == "confirmed" for c in got if c.get("settled_by")))
tok = next(c for c in ad if c["trigger_id"] in ("A-14", "A-15") and c.get("settled_by"))
ap = tmp / f"data/accounts/{tok['account_id']}.json"; acc0 = ap.read_text(encoding="utf-8"); ap.write_text(json.dumps({**json.loads(acc0), "csm_notes": "Customer renewed the token last week."}), encoding="utf-8"); run("scripts/presettle.py", "adoption")
check("a token expiry with a CSM note on record is not settled", not next(c for c in rows(cand("adoption")) if c["signal_id"] == tok["signal_id"]).get("settled_by")); ap.write_text(acc0, encoding="utf-8")
a01 = next((c for c in ad if c["trigger_id"] in ("A-01", "A-06", "A-17") and c.get("settled_by")), None)
if a01:
    ap = tmp / f"data/accounts/{a01['account_id']}.json"; acc0 = ap.read_text(encoding="utf-8")
    ap.write_text(json.dumps({**json.loads(acc0), "open_ctas": [{"name": "x", "type": "Risk", "status": "Open", "reason": a01["summary"].split()[0] + " " + a01.get("recommended_play", "").replace("-", " "), "priority": "High"}] + [t for t in json.loads(acc0).get("open_ctas") or []]}), encoding="utf-8"); run("scripts/presettle.py", "adoption")
    check(f"{a01['trigger_id']} with an open CTA whose reason overlaps is not settled", not next(c for c in rows(cand("adoption")) if c["signal_id"] == a01["signal_id"]).get("settled_by")); ap.write_text(acc0, encoding="utf-8")
run("scripts/presettle.py", "adoption"); run("scripts/presettle.py", "risk"); rk = rows(cand("risk")); adm = {c["signal_id"]: c for c in rows(cand("adoption"))}
r06 = [c for c in rk if c["trigger_id"] == "R-06"]
check("R-06 is confirmed exactly when its linked adoption row was settled confirmed by rule, else standard",
      r06 and all(bool(c.get("settled_by")) == bool(adm[c["related"][0]].get("settled_by") == "script") and (c.get("settled_by") or c.get("tier") == "standard") for c in r06))
check("R-06 settled by rule reproduces the stored decision", all(c["decision"]["status"] == stored["risk"][c["signal_id"]]["status"] and c["decision"]["severity"] == stored["risk"][c["signal_id"]]["severity"] for c in r06 if c.get("settled_by")))
check("nothing with transcript, ticket-text or opportunity evidence is settled by the new rules", not [c for c in ad + rk if c.get("settled_by") and any(e.get("source") in ("transcript", "tickets", "opportunities", "salesforce") for e in c["evidence"])])
cr = {c["signal_id"]: c for c in rows(cand("risk"))}; r06s = next((c for c in r06 if c.get("settled_by")), None)
if r06s:
    ad2 = rows(cand("adoption")); lk = r06s["related"][0]
    cand("adoption").write_text("".join(json.dumps({k: v for k, v in c.items() if not (c["signal_id"] == lk and k in ("settled_by", "decision"))}) + "\n" for c in ad2), encoding="utf-8"); run("scripts/presettle.py", "risk")
    check("R-06 goes to standard when its adoption row was not settled", next(c for c in rows(cand("risk")) if c["signal_id"] == r06s["signal_id"]).get("tier") == "standard")
run("scripts/presettle.py", "adoption"); run("scripts/presettle.py", "risk")

# 6c. merge: a related id that lives in another kind's file is not a warning; one found nowhere is
fin("risk").write_text("", encoding="utf-8"); fin("adoption").write_text("", encoding="utf-8")
link = next(c for c in rows(cand("risk")) if c.get("tier") == "standard" and not tr(c))
row = {**link, "status": "confirmed", "related": [next(iter(adm))]}; row.pop("tier", None); fin("risk").write_text(json.dumps(row) + "\n", encoding="utf-8")
rc, out = run("scripts/presettle.py", "merge", "risk"); check("merge does not warn about a related id found in the adoption candidates", "WARNING" not in out, out[-300:])
fin("risk").write_text(json.dumps({**row, "related": ["adoption-A-00-nowhere"]}) + "\n", encoding="utf-8")
rc, out = run("scripts/presettle.py", "merge", "risk"); check("merge still warns about a related id found in no file", "WARNING" in out and "adoption-A-00-nowhere" in out and "adoption-A-00-nowhere" in out.split("WARNING")[1], out[-300:])

# 6d. a rebuild moves the earlier final file aside; nothing else does
fin("risk").write_text(json.dumps(row) + "\n", encoding="utf-8"); fin("adoption").write_text("x\n", encoding="utf-8"); before = fin("adoption").read_bytes()
nsup = lambda k: len(list((tmp / "state/superseded" / day).glob(f"{k}.*.jsonl"))); n_ad, n_rk = nsup("adoption"), nsup("risk")
run("scripts/presettle.py", "adoption"); run("scripts/validate.py", str(cand("adoption")))
check("presettle, validate and readers never move a final file", fin("adoption").read_bytes() == before and nsup("adoption") == n_ad)
rc, out = run("scripts/adoption_triggers.py", "--force")
sup = sorted((tmp / "state/superseded" / day).glob("adoption.*.jsonl"))
check("a forced candidate rebuild moves the day's final file aside and says so in one line", rc == 0 and not fin("adoption").exists() and len(sup) == n_ad + 1 and any(x.read_bytes() == before for x in sup)
      and sum("aside" in l for l in out.splitlines()) == 1, out[-300:])
rc, out = run("scripts/compute_risk.py", "candidates", "--force")
check("a fresh rebuild (no candidates file marked) also starts from no final file", rc == 0 and not fin("risk").exists() and nsup("risk") == n_rk + 1, out[-300:])
rc, out = run("scripts/adoption_triggers.py", "--force"); check("a rebuild with no earlier final file moves nothing and says nothing", rc == 0 and "aside" not in out and nsup("adoption") == n_ad + 1)
# 7. parallel batches: part files are joined by merge, refused on a duplicate id, and moved aside
fin("risk").write_text("", encoding="utf-8")
two = rows(cand("risk"))[:2]
mkrow = lambda c: {**{k: v for k, v in c.items() if k not in ("tier",)}, "status": "confirmed"}
part = lambda n: tmp / f"signals/risk/{day}.part{n}.jsonl"
part("A").write_text(json.dumps(mkrow(two[0])) + "\n", encoding="utf-8"); part("B").write_text(json.dumps(mkrow(two[1])) + "\n", encoding="utf-8")
rc, out = run("scripts/presettle.py", "merge", "risk")
got = {r["signal_id"] for r in rows(fin("risk"))}
check("merge joins every part file into the day file", {c["signal_id"] for c in two} <= got, out[-300:])
check("merge moves the part files to state/superseded/<day>/", not part("A").exists() and not part("B").exists() and (tmp / f"state/superseded/{day}/{day}.partA.jsonl").is_file() and (tmp / f"state/superseded/{day}/{day}.partB.jsonl").is_file(), out[-300:])
fin("risk").write_text("", encoding="utf-8")
part("A").write_text(json.dumps(mkrow(two[0])) + "\n", encoding="utf-8"); part("B").write_text(json.dumps(mkrow(two[0])) + "\n", encoding="utf-8")
rc, out = run("scripts/presettle.py", "merge", "risk")
check("merge refuses a signal id that is in two parts, says which, and changes nothing", rc != 0 and "STOP" in out and two[0]["signal_id"] in out and "partB" in out and part("A").exists() and part("B").exists() and fin("risk").read_text(encoding="utf-8") == "", out[-300:])
part("A").unlink(); part("B").unlink()

shutil.rmtree(tmp.parent)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""The set-up interview records only what the CSM meant (WI-38): a bare yes is refused where there is nothing to accept or the question
is either/or; yes/no questions are literal; a reply with a question in it is stored as nothing so the question is answered first;
"same as before" and "next" are not answers; quiet periods can name a country; a list of ticket categories says it replaces the
defaults; the summary marks defaults; reopen keeps the old answer; value_basis comes before the seat questions, which a
volume-only company is not asked; countries are checked against a shipped list; the ordinary-word check uses a shipped word list.
Run in a throwaway copy: python3 tests/test_setup_meant.py
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", ".claude/skills", ".claude/agents", ".claude/commands"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*a):
    r = subprocess.run([sys.executable, "scripts/setup_interview.py", *a], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def stored(): p = tmp / "state/setup/answers.json"; return json.loads(p.read_text(encoding="utf-8"))["answers"] if p.is_file() else {}
def nxt_for(qid):      # the question as `next` would show it, for one id
    sys.path.insert(0, str(tmp / "scripts")); import importlib, setup_interview as si
    si = importlib.reload(si); return si.question_json(si.QBY[qid], si.load())

run("answer", "company", "Kestrel Labs")
# a bare yes where there is nothing to accept
for qid in ("speaker_marker", "quiet_periods", "customer_languages", "customer_countries", "date_order", "addons"):
    rc, out = run("answer", qid, "yes")
    check(f"a bare yes on {qid} (no default) is refused and stores nothing", rc != 0 and "REJECTED" in out and qid not in stored(), out)
for qid in ("channel", "connect", "value_basis"):
    rc, out = run("answer", qid, "yes")
    check(f"a bare yes on the either/or question {qid} is refused", rc != 0 and "does not say which" in out and qid not in stored(), out)
rc, out = run("answer", "speaker_marker", "none"); check("none is still the way to say there is nothing", rc == 0 and stored()["speaker_marker"]["value"] == "", out)
# yes/no questions are literal
rc, out = run("answer", "edit_capture", "default"); check("'the default' on a yes/no question stores its default (off), never a yes", rc == 0 and stored()["edit_capture"]["value"] is False, out)
rc, out = run("answer", "edit_capture", "yes"); check("yes on a yes/no question means yes", rc == 0 and stored()["edit_capture"]["value"] is True, out)
qj = nxt_for("edit_capture"); check("a yes/no question never offers yes as the way to accept a default", qj.get("accept_default_with") is None and "yes_no" in qj, qj)
qj = nxt_for("speaker_marker"); check("a question with no default says a bare yes is refused", qj.get("accept_default_with") is None and "no_bare_yes" in qj, qj)
qj = nxt_for("brief_delivery"); check("a question with a real default still offers yes", qj.get("accept_default_with") == "yes", qj)
# a question back
rc, out = run("answer", "thresholds", "what is a P1 ticket? otherwise yes")
check("a reply holding a question stores nothing and says to answer the question first", rc != 0 and out.startswith("NOTE") and "thresholds" not in stored(), out)
rc, out = run("answer", "brand", "what's a BTM?"); check("'what's a BTM?' stores nothing (no default taken)", rc != 0 and "brand" not in stored(), out)
rc, out = run("answer", "own_site", "https://kestrel.example/blog?lang=en"); check("a question mark inside a web address is not a question", rc == 0, out)
# words with no meaning at that point
rc, out = run("answer", "expiring", "next"); check("'next' is not an answer (it used to store no expiring items)", rc != 0 and "expiring" not in stored(), out)
rc, out = run("answer", "bundling_suites", "same as before"); check("'same as before' with nothing before is refused", rc != 0 and "no earlier answer" in out, out)
# a sentence in the speaker tag box
rc, out = run("answer", "speaker_marker", "we use Gong"); check("'we use Gong' is refused as the speaker tag", rc != 0 and "sentence" in out and stored()["speaker_marker"]["value"] == "", out)
rc, out = run("answer", "speaker_marker", "we do not record calls"); check("'we do not record calls' is said back as no transcripts", rc == 0 and "no call transcripts" in out, out)
# quiet period for a country
rc, out = run("answer", "quiet_periods", "Golden Week: 29 Apr to 6 May for Japan")
qp = (stored().get("quiet_periods") or {}).get("value") or [{}]
check("'for Japan' is a country, not an account named Japan", rc == 0 and qp[0].get("countries") == ["Japan"] and "accounts" not in qp[0], out)
import common
check("a country quiet period covers only the accounts in that country", common._in_scope(qp[0], {"country": "Japan"}) and not common._in_scope(qp[0], {"country": "France"}) and not common._in_scope(qp[0], {}))
rc, out = run("answer", "quiet_periods", "Harvest: 1 Sep to 30 Sep for Acme, Bolt")
check("'for Acme, Bolt' is still a list of accounts", rc == 0 and stored()["quiet_periods"]["value"][0].get("accounts") == ["Acme", "Bolt"], out)
# countries are real countries
rc, out = run("answer", "customer_countries", "Japan, Taiwan, Atlantis"); check("'Atlantis' is refused as a country", rc != 0 and "Atlantis" in out and "customer_countries" not in stored(), out)
rc, out = run("answer", "customer_countries", "Japan, Taiwan, UK, United States, DE"); check("real countries, common names and two-letter codes are accepted", rc == 0, out)
# ticket categories: a list that replaces the defaults says so
rc, out = run("answer", "ticket_categories", json.dumps(["Billing: invoices and charges", "Login: sign-in trouble"]))
check("a list of two categories says it REPLACES the defaults, with the count stored", rc == 0 and "REPLACES the" in out and "2 are stored" in out and len(stored()["ticket_categories"]["value"]) == 2, out)
# the summary marks defaults
import importlib, setup_interview as si
sm = si.summary_md({"company": "Kestrel Labs", "csm_name": "Kim"})
check("the summary marks an unanswered channel, unit and segment as defaults", sum("default: not answered by you yet" in l for l in sm.splitlines() if l.startswith(("- You sell", "- You count", "- White glove"))) == 3, sm[:900])
sm2 = si.summary_md({"company": "Kestrel Labs", "csm_name": "Kim", "channel": "direct", "segment": {"rule": "top_n", "n": 10}})
check("an answered setting is not marked as a default", not any("default: not answered" in l for l in sm2.splitlines() if l.startswith(("- You sell", "- White glove"))), sm2[:900])
# reopen keeps the old answer until a new one is given
run("answer", "speaker_marker", "(Kestrel)")
rc, out = run("reopen", "speaker_marker")
check("reopen keeps the old answer stored (marked as asked again)", rc == 0 and stored()["speaker_marker"]["value"] == "(Kestrel)" and stored()["speaker_marker"].get("reopened") is True, out)
qj = nxt_for("speaker_marker"); check("the reopened question offers the old answer: yes keeps it", qj.get("you_said_before") == "(Kestrel)" and qj.get("accept_default_with") == "yes", qj)
rc, out = run("answer", "speaker_marker", "yes"); check("yes keeps the old answer", rc == 0 and stored()["speaker_marker"]["value"] == "(Kestrel)" and not stored()["speaker_marker"].get("reopened"), out)
run("reopen", "b"); a = stored()
check("reopening a stage keeps every answer in it", a["quiet_periods"]["value"] and a["ticket_categories"]["value"] and all(a[k].get("reopened") for k in ("quiet_periods", "ticket_categories")))
# value_basis before the seat questions; a volume-only company is not asked them
ids = [q["id"] for q in si.QUESTIONS]
check("value_basis is asked before unit and live", ids.index("value_basis") < ids.index("unit") < ids.index("live"))
rc, out = run("answer", "value_basis", "volume")
a = stored(); check("a volume-only company is not asked the unit or live questions", rc == 0 and str(a["unit"]["raw"]).startswith("not asked") and str(a["live"]["raw"]).startswith("not asked"), out)
si = importlib.reload(si)
rows = si.show(si.QBY["thresholds"], {"value_basis": "volume", "volume_name": "messages"})["thresholds"]
check("a volume-only company is not shown the share-of-units thresholds", not any(r["setting"].startswith("adoption.day60") for r in rows) and any(r["setting"] == "risk.p1_count_90d" for r in rows))
# the shipped word list
src = (ROOT / "scripts/setup_interview.py").read_text(encoding="utf-8")
check("the ordinary-word check no longer depends on /usr/share/dict", "/usr/share/dict" not in src and (ROOT / "scripts/wordlists/english_words.txt").is_file())
check("'Heap' and 'Amplitude' are ordinary words from the shipped list; an invented name is not", si.ordinary_word("Heap") and si.ordinary_word("Amplitude") and not si.ordinary_word("Fennuvo"))
shutil.rmtree(tmp.parent)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

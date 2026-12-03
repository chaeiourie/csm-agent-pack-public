#!/usr/bin/env python3
"""Run profiles, the scan plan, the spending cap (scripts/run_profile.py, scan_plan.py, run_cost.py check, common.company()), the profiles page on the site, and the quick start (greet, /start <file.csv>).
Run: python3 tests/test_run_profiles.py   (throwaway copies; reads the repository, writes nothing in it)
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

def make():
    tmp = Path(tempfile.mkdtemp()) / "repo"
    for d in ("scripts", "config", "schemas", "playbooks", "data/inbox"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    return tmp
def run(tmp, *args, env=None):
    e = {k: v for k, v in os.environ.items() if k not in ("CSM_IGNORE_PERSONAL", "CSM_RUN_PROFILE")}; e.update(env or {})
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env=e); return r.returncode, r.stdout + r.stderr
def cfg_in(tmp, env=None):
    rc, out = run(tmp, "-c", "import sys; sys.path.insert(0,'scripts'); import json, common; c=common.company(); print(json.dumps({'lr': c.get('llm_read'), 'ar': c.get('account_review'), 'dg': c['ranking']['daily_digest'], 'name': c['company']}))", env=env)
    return json.loads(out.strip().splitlines()[-1])

P = json.loads((ROOT / "config/run_profiles.json").read_text(encoding="utf-8"))
check("three profiles, in order lite, standard, full; unset means standard", P["order"] == ["lite", "standard", "full"] and P["default_when_unset"] == "standard")
need = ("title", "summary", "settings", "keeps", "skips", "best_for", "trade_off")
check("every profile names what it runs, what it skips and its trade-off", all(all(P["profiles"][n].get(k) for k in need) for n in P["order"]))
allowed = {"watch.enabled", "llm_read.enabled", "llm_read.max_records_per_run", "account_review.enabled", "account_review.max_accounts", "ranking.daily_digest"}
check("a profile sets only cost-driving keys, never a guard, send or permission key", all(set(p["settings"]) <= allowed for p in P["profiles"].values()), str({n: sorted(set(p["settings"]) - allowed) for n, p in P["profiles"].items()}))
full = P["profiles"]["full"]["settings"]
check("every profile keeps the change-watcher on, so none skips an account untracked", all(P["profiles"][n]["settings"].get("watch.enabled") is True for n in P["order"]) and all("change-watcher" in " ".join(P["profiles"][n]["keeps"]) for n in P["order"]))
check("full equals the shipped defaults (llm_read 40, account_review 25, digest 7)", full["llm_read.max_records_per_run"] == 40 and full["account_review.max_accounts"] == 25 and full["ranking.daily_digest"] == 7 and full["llm_read.enabled"] is True and full["account_review.enabled"] is True)
lite, std = P["profiles"]["lite"]["settings"], P["profiles"]["standard"]["settings"]
check("lite is cheaper than standard, standard than full", lite["llm_read.enabled"] is False and lite["account_review.enabled"] is False and lite["ranking.daily_digest"] < std["ranking.daily_digest"]
      and std["llm_read.max_records_per_run"] < full["llm_read.max_records_per_run"] and std["account_review.max_accounts"] < full["account_review.max_accounts"])

tmp = make(); rc, out = run(tmp, "scripts/ingest.py"); check("the demo exports ingest in the copy", rc == 0, out[-200:])
base = cfg_in(tmp)
check("no choice made: the standard profile applies (10 accounts reviewed, digest 7)", base["lr"]["max_records_per_run"] == 20 and base["ar"]["max_accounts"] == 10 and base["dg"] == 7)
rc, out = run(tmp, "scripts/run_profile.py", "set", "lite")
check("set lite writes config/run_profile.local.json and shows before and after", rc == 0 and (tmp / "config/run_profile.local.json").is_file() and "->" in out, out[-300:])
c = cfg_in(tmp)
check("every script now reads lite: both readers off, digest 5", c["lr"]["enabled"] is False and c["ar"]["enabled"] is False and c["dg"] == 5, str(c))
check("the profile changes only its own keys", c["name"] == base["name"])
rc, out = run(tmp, "scripts/llm_read.py", "plan"); check("llm_read.py plan says it is switched off under lite", "switched off" in out, out[-200:])
rc, out = run(tmp, "scripts/account_review.py", "plan"); check("account_review.py plan says it is switched off under lite", "switched off" in out, out[-200:])
check("CSM_RUN_PROFILE overrides the file for one process", cfg_in(tmp, {"CSM_RUN_PROFILE": "full"})["dg"] == 7)
check("CSM_IGNORE_PERSONAL=1 ignores the file, so the checks never depend on one person's choice", cfg_in(tmp, {"CSM_IGNORE_PERSONAL": "1"})["dg"] == 7)
rc, out = run(tmp, "scripts/run_profile.py", "set", "ultra"); check("an unknown profile is refused", rc != 0 and "STOP" in out)
check("git ignores config/run_profile.local.json", subprocess.run(["git", "check-ignore", "config/run_profile.local.json"], cwd=ROOT, capture_output=True).returncode == 0)
rc, out = run(tmp, "scripts/run_profile.py", "set", "standard"); c = cfg_in(tmp)
check("standard: both on, caps 20 records and 10 accounts", c["lr"]["enabled"] and c["lr"]["max_records_per_run"] == 20 and c["ar"]["max_accounts"] == 10 and c["dg"] == 7, str(c))
rc, out = run(tmp, "scripts/run_profile.py", "show"); check("show names the profile in force", "standard (chosen)" in out, out)
rc, out = run(tmp, "scripts/run_profile.py", "clear"); check("clear returns to the shipped defaults", cfg_in(tmp)["dg"] == 7 and "none chosen" in run(tmp, "scripts/run_profile.py", "show")[1])

# the plan
rc, out = run(tmp, "scripts/scan_plan.py", "--all")
check("scan_plan --all prints the three profiles", rc == 0 and all(f"Profile {n}:" in out for n in P["order"]), out[-300:])
check("every token figure is marked estimate until a run is recorded; no money", out.count("[estimate]") >= 10 and "[measured" not in out and "USD" not in out and "(estimated)" in out)
def total(name, *extra):
    rc, o = run(tmp, "scripts/scan_plan.py", "--brief", "--profile", name, *extra); import re; m = re.search(r"(\d+) to (\d+) agent calls", o); return int(m.group(2)), o
tl, ts, tf = total("lite")[0], total("standard")[0], total("full")[0]
check("the most calls: lite < standard < full on the same accounts", tl < ts < tf, f"{tl} {ts} {tf}")
n_accts = len(list((tmp / "data/accounts").glob("*.json")))
check("the plan counts the real accounts in data/accounts", f"{n_accts} accounts" in total("full")[1])
# a recorded call turns that agent's figure into a measured one
run(tmp, "scripts/run_cost.py", "record", "--agent", "adoption-monitor", "--model", "sonnet", "--tokens", "30000", "--seconds", "120")
rc, out = run(tmp, "scripts/scan_plan.py", "--profile", "lite"); check("a recorded call of an agent is shown as measured for that agent only", "[measured, 1 recorded call(s)]" in out and "[estimate]" in out, out)
tmp2 = make(); rc, out = run(tmp2, "scripts/scan_plan.py"); check("with no accounts the plan stops and says what to run first", rc != 0 and "STOP" in out and "ingest" in out, out)

# the cap
rc, out = run(tmp, "scripts/run_profile.py", "cap", "--tokens", "100000", "--calls", "3", "--usd", "5")
check("cap stores tokens, calls and dollars", rc == 0 and json.loads((tmp / "config/run_profile.local.json").read_text(encoding="utf-8"))["cap"] == {"max_tokens": 100000, "max_agent_calls": 3, "max_usd": 5.0}, out)
rc, out = run(tmp, "scripts/run_profile.py", "cap", "--tokens", "0"); check("a zero or non-number cap is refused", rc != 0)
rc, out = run(tmp, "scripts/run_cost.py", "check"); check("check: within the cap while little is recorded", rc == 0 and "within your cap" in out, out)
for _ in range(2): run(tmp, "scripts/run_cost.py", "record", "--agent", "risk-sentinel", "--model", "sonnet", "--tokens", "1000", "--seconds", "5")
rc, out = run(tmp, "scripts/run_cost.py", "check"); check("check: exit 2 and STOP when the call cap is reached", rc == 2 and out.startswith("STOP") and "3 agent calls" in out, out)
run(tmp, "scripts/run_profile.py", "cap", "--calls", "50"); run(tmp, "scripts/run_cost.py", "record", "--agent", "risk-sentinel", "--model", "sonnet", "--tokens", "90000", "--seconds", "5")
rc, out = run(tmp, "scripts/run_cost.py", "check"); check("check: STOP when the token cap is reached", rc == 2 and "tokens recorded" in out, out)
rc, out = run(tmp, "scripts/scan_plan.py", "--command"); check("--command prints the claude -p line with the dollar cap", 'claude -p "/scan daily" --max-budget-usd 5.0' in out and "Nothing sends on its own" in out, out)
rc, out = run(tmp, "scripts/scan_plan.py", "--brief"); check("the plan notes when its ceiling is over the cap", "Note:" in out and "cap" in out, out)
run(tmp, "scripts/run_profile.py", "cap", "--clear"); rc, out = run(tmp, "scripts/run_cost.py", "check"); check("cleared cap: nothing to check", rc == 0 and "no spending cap" in out)

# the showcase page
SC = ROOT / "showcase"; prof = (SC / "profiles.html").read_text(encoding="utf-8"); home = (SC / "index.html").read_text(encoding="utf-8")
S = json.loads((SC / "examples/profile_samples.json").read_text(encoding="utf-8"))
check("the main page features the profiles and links to the page", "Lite, standard or full" in home and 'href="profiles.html"' in home and home.index("Choose how deep it goes") < home.index("Where to go next"))
check("set-up and what's new link to it", all('href="profiles.html"' in (SC / f).read_text(encoding="utf-8") for f in ("setup.html", "improvements.html")))
check("the page shows all three profiles with what each skips and its trade-off, from config/run_profiles.json", all(P["profiles"][n]["title"] in prof and P["profiles"][n]["trade_off"].split(".")[0].replace("'", "&#x27;") in prof for n in P["order"]))
check("token figures on the page are labelled estimate, speed is not claimed, and there is no money figure", prof.count("(estimate)") >= 9 and "estimates" in prof and "$" not in prof and "USD" not in prof)
check("the page names all three sample companies and only them", all(c in prof for c in ("Tallyroot", "Marrowlake", "Streamwell")))
check("no GitHub link and no login on the page, and no manager page", "github.com" not in prof.lower() and ("chae" + "iourie") not in prof.lower() and "manager" not in prof.lower())
check("the saved counts rise with depth for every company", all(c["plans"]["lite"]["total"]["most"] < c["plans"]["standard"]["total"]["most"] <= c["plans"]["full"]["total"]["most"] for c in S["companies"].values()))
check("the saved estimates carry no measured figure (repeatable)", all(not p["total"]["all_measured"] for c in S["companies"].values() for p in c["plans"].values()))
dev = S["companies"]["device"]["stored_run"]
check("the stored-run facts come from the saved agent files: Marrowlake's reader finding and a reviewer disagreement are quoted", dev and dev["read_findings"] and dev["read_findings"][0]["quote"] in prof and any(not r["agrees"] and r["account"] in prof for r in dev["reviews"]))
check("the page says every profile keeps the change-watcher on and accounts are still tracked", prof.count("The change-watcher: an unchanged account is carried forward") == 3 and "watch.enabled = True" in prof)
check("the plan counts the change-watcher call under every profile", all(any(r["agent"] == "change-watcher" for r in c["plans"][n]["rows"]) for c in S["companies"].values() for n in P["order"]))
check("the page says the profile evidence is two stored runs and nobody has measured what Lite misses", "Nobody has yet measured" in prof)
check("the profiles page makes no model call and loads no script", "<script" not in prof and "anthropic" not in prof.lower())

# quick start (item 13)
import re as _re
sc = ROOT / "scripts/setup_interview.py"
tmpq = make()
for d in ("demo",): pass
rc, out = run(tmpq, "scripts/setup_interview.py", "greet")
check("greet offers the quick start in the same few lines, and still /setup, 30 minutes and the demo", out.startswith("GREET") and "/start <file.csv>" in out and "/setup" in out and "30 minutes" in out and "demo" in out and len(out.strip().splitlines()) <= 4, out)
rc, out = run(tmpq, "scripts/setup_interview.py", "choose", "quick"); check("choose quick is recorded", rc == 0 and "recorded: quick" in out, out)
rc, out = run(tmpq, "scripts/setup_interview.py", "greet"); check("after choosing quick the offer is not repeated", out.startswith("NO GREETING"), out)
rc, out = run(tmpq, "scripts/setup_interview.py", "choose", "nope"); check("an unknown choice is refused", rc != 0)
st = (ROOT / ".claude/commands/start.md").read_text(encoding="utf-8")
check("/start's quick start: one CSV, says the demo's wording applies until /setup, keeps the approval question, offers /setup after", "Quick start" in st and "one CSV file" in st and "demo company's wording" in st and "approval question first" in st and "offer /setup" in st)
check("CLAUDE.md's first-message rule offers quick start and records choose quick", "choose quick" in (ROOT / "CLAUDE.md").read_text(encoding="utf-8") and "quick start" in (ROOT / "CLAUDE.md").read_text(encoding="utf-8"))
rc, out = run(tmpq, "scripts/start.py", "tests/fixtures/weekly_rich.csv") if (tmpq / "tests/fixtures/weekly_rich.csv").is_file() else (1, "no fixture")
if rc == 1 and out == "no fixture":
    shutil.copytree(ROOT / "tests/fixtures", tmpq / "tests/fixtures"); rc, out = run(tmpq, "scripts/start.py", "tests/fixtures/weekly_rich.csv")
check("start.py on one CSV runs the weekly path in the demo copy and prints the page and the agent steps", rc == 0 and "Accounts read: 12" in out and "Next, in this order" in out and "Not ready yet" in out and "Your week is ready (run date" not in out, out[-300:])      # WI-03: a quick start is not a reviewed week
check("the set-up page shows the quick start card, with the honest demo-wording caveat", "Quick start" in (SC / "setup.html").read_text(encoding="utf-8") and "demo company&rsquo;s wording" in (SC / "setup.html").read_text(encoding="utf-8"))
check("README's first week offers the quick start", "Quick start" in (ROOT / "README.md").read_text(encoding="utf-8"))

# the commands carry it
cmd = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / ".claude/commands").glob("*.md")}
check("daily-scan plans first and checks the cap after every record", "scan_plan.py --brief" in cmd["daily-scan"] and "run_cost.py check" in cmd["daily-scan"] and "STOP" in cmd["daily-scan"])
check("/scan plan makes no agent call; /profile and /setup profile exist", "scan_plan.py --all" in cmd["scan"] and "Make no agent call" in cmd["scan"] and "run_profile.py set" in cmd["profile"] and "profile.md" in cmd["setup"])
check("the profile command never picks for the CSM and never turns tokens into money", "never pick a profile or a cap for them" in cmd["profile"] and "do not turn tokens into money" in cmd["profile"])
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""Company-neutral setup: the example answers for an invented company, applied in a throwaway copy of the repo.
Run: python3 tests/test_setup_company.py   (the repository itself is never written)
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import setup_company
real = hashlib.sha256((ROOT / "config/company.json").read_bytes()).hexdigest()
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/inbox", ".claude/skills", ".claude/agents", ".claude/commands"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args):
    env = {**os.environ, "CSM_TODAY": old_pin} if old_pin else None      # the fictional data is dated by the demo's pin, which a real profile drops (WI-45)
    r = subprocess.run([sys.executable, *map(str, args)], cwd=tmp, capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr
cfgp = tmp / "config/company.json"; old = json.loads(cfgp.read_text(encoding="utf-8")); before = cfgp.read_bytes()
old_pin = old.get("today_override")
ans = json.loads((ROOT / "config/company_answers.example.json").read_text(encoding="utf-8"))
products = {ans["core_product"], *[a["name"] for a in ans["addons"]], *ans.get("bundles", [])}

check("the example answers describe an invented company, not the current one", ans["company"] != old["company"] and not products & {old["core_product"], *old["products"]["addons"]}
      and "invented" in ans["_about"])
rc, out = run("scripts/setup_company.py", "config/company_answers.example.json", "--check")
check("--check runs and writes nothing", rc == 0 and cfgp.read_bytes() == before and "nothing written" in out, out[-400:])
check("--check lists what still names the old products: resource entries (the playbooks, skills and agents carry no company name)", "config/resources.json" in out and ".claude/skills/" not in out and "playbooks/access-pitch.md" not in out, out[-600:])
check("--check names the play ids that carry an old product's name", "access-pitch" in out.split("Play ids")[-1] and "assure-pitch" in out.split("Play ids")[-1])
check("--check says which pitch play each add-on will get", "signon-pitch" in out and "audit-pitch" in out, out[-900:])

bad = json.loads(json.dumps(ans)); bad["competitors"][0]["competes_with"] = ["Some Other Product"]; (tmp / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
rc, out = run("scripts/setup_company.py", "bad.json"); check("a competitor that competes with a product not in the answers stops it, nothing written", rc != 0 and "not one of your products" in out and cfgp.read_bytes() == before, out[-300:])
bad = json.loads(json.dumps(ans)); bad["ticket_categories"].pop("activation"); bad["ticket_categories"]["password_login"]["keywords"] = "password"; (tmp / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
rc, out = run("scripts/setup_company.py", "bad.json"); check("keywords that are not a list stop it, nothing written (a category may be dropped: the pre-labeller reads its words from the company's categories)", rc != 0 and "keywords must be a list" in out and "activation" not in out.split("keywords must be")[0].split("answers:")[-1] and cfgp.read_bytes() == before, out[-300:])
bad = json.loads(json.dumps(ans)); bad["ticket_categories"].pop("activation"); (tmp / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
rc, out = run("scripts/setup_company.py", "bad.json", "--check"); check("dropping a category no longer stops it: no category id is built into the pre-labeller", rc == 0 and "ticket categories must keep" not in out and cfgp.read_bytes() == before, out[-300:])
bad = json.loads(json.dumps(ans)); bad["addons"][1]["ticket_category"] = bad["addons"][0]["ticket_category"]; (tmp / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
rc, out = run("scripts/setup_company.py", "bad.json"); check("two add-ons on one ticket category stops it (they would pitch twice for one pattern), nothing written", rc != 0 and "one add-on only" in out and cfgp.read_bytes() == before, out[-300:])
bad = json.loads(json.dumps(ans)); bad.pop("addons"); (tmp / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
rc, out = run("scripts/setup_company.py", "bad.json"); check("an answers file with no 'addons' key stops it (an empty list is how a company says it sells none)", rc != 0 and "addons" in out and cfgp.read_bytes() == before, out[-300:])

rc, out = run("scripts/setup_company.py", "config/company_answers.example.json"); new = json.loads(cfgp.read_text(encoding="utf-8"))
check("without --check it writes config/company.json in the copy", rc == 0 and cfgp.read_bytes() != before, out[-300:])
check("every threshold is unchanged (all numbers in the config)", setup_company.numbers(new) == setup_company.numbers(old))
check("everything outside the vocabulary sections is unchanged", all(new[k] == old[k] for k in old if k not in ("company", "csm", "core_product", "products", "competitors", "ticket_categories", "ticket_category_names", "ticket_category_keywords", "ticket_category_fallback", "expansion", "risk", "adoption", "profile", "today_override", "excluded_vendors", "_excluded_vendors_note", "_competitors_note", "_replaced_names"))
      and {k: v for k, v in new["writes"].items()} == old["writes"] and "today_override" not in new)      # WI-45: an answers file sets the real profile, which drops the demo's pinned date
check("an answers file with no profile sets the real one (own), not dummy", new["profile"] == "own", new.get("profile"))
check("company, core product, add-ons, bundles and CSM come from the answers", new["company"] == ans["company"] and new["products"]["core"] == new["core_product"] == ans["core_product"]
      and new["products"]["addons"] == [a["name"] for a in ans["addons"]] and new["csm"]["name"] == ans["csm"]["name"] and new["csm"]["timezone"] == ans["csm"]["timezone"])
check("no trigger in the config refers to a product that is not in the answers",
      {r["product"] for _, r in setup_company.ticket_triggers(new["expansion"])} <= products and all(set(c["competes_with"]) <= products for c in new["competitors"]))
check("the ticket-pattern triggers point at the category each add-on answers", [(r["product"], r["category"]) for _, r in setup_company.ticket_triggers(new["expansion"])] == [(a["name"], a["ticket_category"]) for a in ans["addons"]])
plays = [r["play"] for _, r in setup_company.ticket_triggers(new["expansion"])]
check("each add-on has its own pitch play, a playbook of that name exists, and the demo's pitch playbooks are gone", plays == ["signon-pitch", "audit-pitch"]
      and all((tmp / "playbooks" / f"{p}.md").is_file() for p in plays) and not (tmp / "playbooks/access-pitch.md").exists() and not (tmp / "playbooks/assure-pitch.md").exists(), plays)
check("buyer_titles and promotional_plays follow the new play slugs", set(plays) <= set(new["expansion"]["buyer_titles"]) and set(plays) <= set(new["expansion"]["promotional_plays"])
      and "access-pitch" not in new["expansion"]["buyer_titles"] and "access-pitch" not in new["expansion"]["promotional_plays"])
rc, out = run("scripts/check_playbooks.py"); check("check_playbooks passes on the generated playbooks", rc == 0, out[-300:])
gone = [old["company"], old["core_product"], *old["products"]["addons"], *old["products"]["bundles"]]
text = json.dumps({k: v for k, v in new.items() if k != "_replaced_names"})
check("the written config no longer names the old company or its products", not any(g in text for g in gone), str([g for g in gone if g in text]))

steps = [("scripts/ingest.py",), ("scripts/compute_metrics.py",), ("scripts/adoption_triggers.py",), ("scripts/compute_risk.py", "candidates", "--force"), ("scripts/cluster_tickets.py", "prelabel"), ("scripts/expansion_triggers.py",)]
for s in steps:
    rc, out = run(*s); check(f"pipeline on the fictional data under the new config: {' '.join(s)}", rc == 0, out[-400:])
day = old["today_override"]
cands = {k: [json.loads(l) for l in (tmp / f"signals/{k}/{day}.candidates.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] if (tmp / f"signals/{k}/{day}.candidates.jsonl").is_file() else None
         for k in ("adoption", "risk", "expansion")}
check("the three candidate files were written", all(v is not None for v in cands.values()), str({k: v is None for k, v in cands.items()}))
ex = cands["expansion"] or []
check("every expansion candidate that names a product names one from the answers", all(c["product"] in products for c in ex if c.get("product")), str({c.get("product") for c in ex}))
check("an add-on from the answers is pitched on a matching ticket pattern (E-02 or E-03 fires on the fictional data)", any(c["trigger_id"] in ("E-02", "E-03") and c["product"] in products for c in ex), str([c["trigger_id"] for c in ex]))
check("no expansion summary names an old add-on or bundle", not any(g in c["summary"] for c in ex for g in [*old["products"]["addons"], *old["products"]["bundles"]]))
shutil.rmtree(tmp.parent)
check("the repository's own config/company.json was never written", hashlib.sha256((ROOT / "config/company.json").read_bytes()).hexdigest() == real)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""Save the facts the run-profiles page shows, from three throwaway copies and the stored agent runs.

Usage: python3 showcase/examples/profile_samples.py <demo copy> <device copy> <usage copy>
  The copies are the ones the README's "Refreshing the samples" makes (run_example.py device|usage; the demo copy after start.py).
  For each sample company it counts the accounts, then runs scripts/scan_plan.py's own plan for lite, standard and full over that
  company's own config (no recorded costs are read, so the figures are repeatable). For Marrowlake and Streamwell it also reads what the
  stored agent run (showcase/examples/agent_runs/<kind>) shows the two steps that lite switches off actually produced: the
  transcript-reader's findings and the account-reviewer's reviews. Nothing is made up and no model is run.
Writes showcase/examples/profile_samples.json. showcase/build.py --profiles-only lays the page out from it.
"""
import copy, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import scan_plan, run_profile
from common import read_jsonl

def accounts_of(copy_dir): return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((copy_dir / "data/accounts").glob("*.json"))}

def stored(kind):
    d = HERE / "agent_runs" / kind
    if not (d / "RUN.json").is_file(): return None
    day = json.loads((d / "RUN.json").read_text(encoding="utf-8"))["run_date"]; out = {"run_date": day, "read_findings": [], "reviews": [], "drafts": 0}
    rf = d / "signals/risk" / f"{day}.jsonl"
    for r in ([json.loads(l) for l in rf.read_text(encoding="utf-8").splitlines() if l.strip()] if rf.is_file() else []):
        if r.get("origin") == "llm_read": out["read_findings"].append({"account": r.get("account_name"), "trigger": r.get("trigger_id"), "quote": r["evidence"][0]["quote"], "record": r["evidence"][0]["record_id"]})
    for p in sorted((d / "account_review" / day).glob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        if r.get("written_by") == "account-reviewer": out["reviews"].append({"account": r["account_name"], "computed": r["computed_status"], "proposed": r["proposed_status"], "agrees": bool(r["agrees"]), "reason": r.get("status_reason")})
    out["drafts"] = sum(1 for p in (d / "draft_files" / day).glob("*.md") if ".plan" not in p.name and ".prep" not in p.name)
    return out

def main():
    if len(sys.argv) != 4: sys.exit(__doc__)
    cos = {"seat": ("Tallyroot", "seat-priced", Path(sys.argv[1]), None), "device": ("Marrowlake", "device-priced", Path(sys.argv[2]), "device"), "usage": ("Streamwell", "usage-priced", Path(sys.argv[3]), "usage")}
    P = run_profile.profiles(); res = {"profiles": P["order"], "companies": {}}
    for key, (name, pricing, folder, kind) in cos.items():
        accts = accounts_of(folder)
        if not accts: sys.exit(f"STOP: no accounts in {folder}/data/accounts (ingest the copy first)")
        cfg0 = json.loads((folder / "config/company.json").read_text(encoding="utf-8"))
        plans = {n: scan_plan.plan(n, accts, copy.deepcopy(cfg0), use_measured=False) for n in P["order"]}
        res["companies"][key] = {"name": name, "pricing": pricing, "kind": kind, "plans": plans, "stored_run": stored(kind) if kind else None}
    (HERE / "profile_samples.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    for k, c in res["companies"].items(): print(k, c["name"], c["plans"]["full"]["facts"], {n: (p["total"]["floor"], p["total"]["most"]) for n, p in c["plans"].items()})

if __name__ == "__main__": main()

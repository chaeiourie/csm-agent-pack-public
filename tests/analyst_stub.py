#!/usr/bin/env python3
"""Stands in for the analysts in tests, so no test needs a model: every standard-tier candidate is copied to the day file
unchanged as confirmed, then presettle merge adds the rule-settled rows.
Run: python3 tests/analyst_stub.py <repo dir>      (the repo dir needs scripts/ and the candidate files)
"""
import json, subprocess, sys
from pathlib import Path

def stand_in(repo):
    repo = Path(repo); n = 0
    sys.path.insert(0, str(repo / "scripts"))
    day = json.loads((repo / "config/company.json").read_text(encoding="utf-8"))["today_override"]
    for kind in ("adoption", "risk", "expansion"):
        cand = repo / f"signals/{kind}/{day}.candidates.jsonl"
        if not cand.is_file(): continue
        rows = [json.loads(l) for l in cand.read_text(encoding="utf-8").splitlines() if l.strip()]
        out = [{**{k: v for k, v in c.items() if k not in ("tier", "decision")}, "status": "confirmed"} for c in rows if c.get("tier") == "standard" and c["trigger_id"] != "X-NOTE"]
        out += [{**{k: v for k, v in c.items() if k not in ("tier", "decision")}, "status": "dismissed", "judgement_reason": "no risk language in the note (test stand-in)"} for c in rows if c["trigger_id"] == "X-NOTE"]
        fin = repo / f"signals/{kind}/{day}.jsonl"
        fin.write_text("".join(json.dumps(r) + "\n" for r in out), encoding="utf-8"); n += len(out)
        subprocess.run([sys.executable, "scripts/presettle.py", "merge", kind], cwd=repo, capture_output=True, text=True)
    return n

if __name__ == "__main__": print(stand_in(sys.argv[1]), "standard candidates confirmed unchanged")

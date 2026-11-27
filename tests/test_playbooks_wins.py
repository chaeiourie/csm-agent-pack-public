#!/usr/bin/env python3
"""The win and gap playbooks: present, in format, and free of cause claims, prices and promises."""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_playbooks as cp

WINS = {"momentum-recognise": "W-01", "deployment-milestone": "W-02", "support-win": "W-03",
        "advocacy-ask": "W-04", "success-story": "W-05", "headroom-plan": "W-06"}
CAUSE = [r"because of", r"thanks to tallyroot", r"\bfixed\b", r"\bcaused\b", r"led to", r"[$€£¥]", r"\d\s?%\s*off", r"% off"]

def main():
    out = []
    problems, _ = cp.problems()
    out += problems
    for n in cp.WINS_SET:
        pb = cp.load(n)
        if pb is None: out.append(f"{n}: missing"); continue
        if pb["template"]:
            for pat in CAUSE:
                if re.search(pat, pb["template"], re.I): out.append(f"{n}: template matches {pat!r}")
    for n, w in WINS.items():
        pb = cp.load(n)
        if pb and w not in pb["sections"]["Trigger"]: out.append(f"{n}: Trigger must name {w}")
    ad = cp.load("advocacy-ask")
    if ad:
        if ad["message_type"] != "commercial": out.append("advocacy-ask must be commercial")
        if not ad["auto"].startswith("never sent automatically"): out.append("advocacy-ask must say never sent automatically")
    ad = cp.load("advocacy-ask")
    if ad:
        txt = ad["text"]
        if "90 days" not in txt or "12 months" not in txt: out.append("advocacy-ask must define the 90-day win and 12-month NPS windows")
        if "smaller ask" not in txt or "case study" not in txt: out.append("advocacy-ask must have both tiers")
        if "ask the AE to bring in marketing" not in txt: out.append("advocacy-ask must reach marketing through the AE")
        if "has done good work" in txt: out.append("advocacy-ask still has the unsupported praise line")
        if "not assessed" not in ad["sections"]["Check first"]: out.append("advocacy-ask must say what happens with fewer than two NPS readings")
    sc = cp.load("support-win")
    if sc and ("W-03" not in sc["sections"]["Steps for the CSM"] or "stay internal" not in sc["sections"]["Steps for the CSM"]): out.append("support-win must say which facts to quote")
    dm = cp.load("deployment-milestone")
    if dm and "Thank you to everyone" in dm["template"]: out.append("deployment-milestone template claims who did the work")
    for n in ("momentum-recognise", "deployment-milestone", "support-win", "advocacy-ask", "success-story", "headroom-plan"):
        pb = cp.load(n)
        if pb and "{{topic}}" in pb["template"] and "{{topic}}" not in pb["sections"]["Steps for the CSM"]: out.append(f"{n}: Steps must say what fills {{{{topic}}}}")
    for n in cp.WINS_SET:      # the reading is stated; no win template says "fully" (60 seats were not activated in a "fully activated" draft)
        pb = cp.load(n)
        if pb and pb["template"] and re.search(r"\bfully\b", pb["template"], re.I): out.append(f"{n}: template says 'fully'")
    if dm and not re.search(r"^Subject: .*\{\{pct\}\}", dm["template"], re.M): out.append("deployment-milestone subject must state the reading with {{pct}}")
    for n in ("momentum-recognise", "deployment-milestone", "support-win", "advocacy-ask", "qbr-win-story"):
        pb = cp.load(n)
        if pb and "P2 ticket" not in pb["text"]: out.append(f"{n}: must hold the win while the recipient has an open P1 or P2 ticket")
    ad = cp.load("advocacy-ask")
    if ad and ("0 to 90 days" not in ad["text"] or "check the ask against the renewal first" not in ad["text"]): out.append("advocacy-ask must hold the ask within 90 days of the renewal")
    if dm and "follow_up" not in dm["sections"]["Steps for the CSM"]: out.append("deployment-milestone Steps must say what a follow_up is")
    hp = cp.load("headroom-plan")
    if hp and ("even when the growth conversation is closed" not in hp["text"] or "ask the AE who sells and supports" not in hp["text"]): out.append("headroom-plan must cover closed-gate planning and the unknown channel")
    import json
    cfg = json.loads((ROOT / "config/company.json").read_text()); res = json.loads((ROOT / "config/resources.json").read_text())["resources"]
    for f in cfg["adoption"]["core_features"]:
        r = [x for x in res if f in x["topics"] and "deployment-milestone" in x["topics"] and ".example" in x["url"] and x.get("dummy")]
        if not r: out.append(f"no deployment-milestone resource for core feature {f}")
    if out:
        print("\n".join(out)); sys.exit(1)
    print("wins playbooks: ok")

if __name__ == "__main__":
    main()

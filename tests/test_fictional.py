#!/usr/bin/env python3
"""The dummy data must be fictional: no real company as a customer or partner, no deliverable address.
Run: python3 tests/test_fictional.py

Competitor product names (Wrenchly, Tessaloom and so on) are allowed in transcripts and the brief:
they are the keywords the system looks for. Customers, partners and contacts must be invented.
"""
import csv, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

# Real organisations that must never appear as a customer, partner or reseller. Extend when a reviewer finds another.
DENY = ["SoftBank", "MegazoneCloud", "Megazone", "Telstra", "Singtel", "Datacom", "CompNow", "Canon", "Fujitsu", "NTT", "Samsung", "LG CNS",
        "Rakuten", "Toyota", "Sony", "DBS", "Grab", "Atlassian", "Canva", "Commonwealth Bank", "Westpac", "ANZ", "Infosys", "Tata", "Wipro",
        "Dicker Data", "Ingram Micro", "Synnex", "Insight Enterprises", "CDW", "SHI", "Econocom", "Computacenter"]
rows = lambda rel: list(csv.DictReader((ROOT / "data/inbox" / rel).open(encoding="utf-8")))
acc, gs = rows("salesforce/accounts.csv"), rows("gainsight/company.csv")
names = [a["Name"] for a in acc] + [a.get("Partner_Name__c", "") for a in acc] + [g.get("Partner_Installer__gc", "") for g in gs]
pat = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(d) for d in DENY) + r")(?![A-Za-z])", re.I)
hits = sorted({n for n in names if n and pat.search(n)})
check("no customer, partner or reseller name is a real company on the deny-list", not hits, str(hits))
partners = sorted({a["Partner_Name__c"] for a in acc if a.get("Partner_Name__c")})
check("every partner name is marked fictional", partners and all("(fictional)" in p for p in partners), str(partners))
check("every account website is on a .example domain", all(a["Website"].rstrip("/").endswith(".example") for a in acc))
check("every contact email is on a .example domain", all(c["Email"].endswith(".example") for c in rows("salesforce/contacts.csv")))
text = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "data/inbox").rglob("*") if p.is_file())
addrs = set(re.findall(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text))
check("no email address anywhere in the exports can receive mail", all(a.endswith(".example") for a in addrs), str(sorted(a for a in addrs if not a.endswith(".example"))[:5]))
urls = set(re.findall(r"https?://[^\s\"',)]+", text))
check("every URL in the exports is on a .example domain", all(re.match(r"https?://[^/]*\.example(/|$)", u) for u in urls), str(sorted(urls)[:3]))
brief = json.loads((ROOT / "data/inbox/brief/week.json").read_text(encoding="utf-8"))
check("the dummy brief says its claims are invented", "invented" in brief["note"] and all("fictional" in c["title"] for c in brief["cards"]))
key = json.loads((ROOT / "data/dummy/SCENARIOS.json").read_text(encoding="utf-8"))["scenarios"]
ids = {a["Id"]: a["Name"] for a in acc}
check("answer key: scenario ids are unique and each names an account that exists", len({s["scenario"] for s in key}) == len(key) and all(ids.get(s["account_id"]) == s["account"] for s in key))
check("answer key: S26 onwards are present", {f"S{n}" for n in range(26, 32)} <= {s["scenario"] for s in key})
by = {s["scenario"]: s for s in key}
a26 = next(a for a in acc if a["Id"] == by["S26"]["account_id"]); a27 = next(a for a in acc if a["Id"] == by["S27"]["account_id"])
check("S26 is partner-led with a named partner", a26["Channel_Model__c"] == "partner_led" and a26["Partner_Name__c"])
check("S27 is year 1 of a 36-month term", a27["Contract_Term_Months__c"] == "36" and a27["Contract_Year__c"] == "1")
check("some accounts have an unknown channel (blank), to exercise the partner-first default", any(a["Channel_Model__c"] == "" for a in acc))
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

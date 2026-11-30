#!/usr/bin/env python3
"""The pack works for a CSM anywhere: names in any script, any file encoding, either date order, a demo that is not one region.

Checked: a name key keeps Japanese, Arabic and Cyrillic names distinct and folds accents on Latin letters; a name with no Latin letters gets its own
short id; every text file the code opens or writes names its encoding (so Windows, which defaults to cp1252, cannot corrupt a name); Windows gets a
time zone database; the import settles day-first against month-first from the column or the CSM's answer and warns when neither can tell; the
set-up asks both questions and they are optional; the demo customers are spread over several regions and the demo CSM is not in Singapore.
Run: python3 tests/test_global_use.py   (the repository is never written)
"""
import ast, csv, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

# ---- names in any script
from common import plain_name, fold_text
check("a Japanese name keeps its letters", plain_name("株式会社青空") == "株式会社青空")
check("an Arabic name keeps its letters", plain_name("شركة النور") == "شركة النور")
check("two different non-Latin names are different keys (they used to both be empty)", plain_name("株式会社青空") != plain_name("株式会社北斗") and plain_name("Иван и Ко") != plain_name("Пётр и Ко"))
check("accents on Latin letters are set aside", plain_name("Café Müller") == plain_name("Cafe Muller") == "cafe muller")
check("ASCII names key exactly as before", plain_name("Harbour & Finch, Ltd.") == "harbour and finch ltd")
check("Japanese voiced marks are not stripped (が and か stay different)", plain_name("が") != plain_name("か"))
check("fold_text of nothing is empty", fold_text(None) == "" and fold_text("  ") == "")
import setup_company, setup_interview
check("a name with no Latin letters gets its own short id in both set-up slug helpers",
      setup_company.slug("株式会社青空") != setup_company.slug("株式会社北斗") and setup_interview.slug("株式会社青空") != setup_interview.slug("株式会社北斗")
      and setup_company.slug("Acme Ltd") == "acme-ltd")
import profile_data
check("a non-Latin column header is not empty and two of them differ", profile_data.norm("顧客名") and profile_data.norm("顧客名") != profile_data.norm("契約終了日") and profile_data.norm("Account Name") == "accountname")

# ---- every text file names its encoding
def text_open(c):
    f = c.func
    if isinstance(f, ast.Name) and f.id == "open":
        mode = None
        if len(c.args) >= 2:
            if not isinstance(c.args[1], ast.Constant): return False
            mode = c.args[1].value
        for k in c.keywords:
            if k.arg == "mode": mode = k.value.value if isinstance(k.value, ast.Constant) else "?"
        return not (isinstance(mode, str) and "b" in mode)
    if isinstance(f, ast.Attribute) and f.attr in ("read_text", "write_text"): return True
    if isinstance(f, ast.Attribute) and f.attr == "open" and not (isinstance(f.value, ast.Name) and f.value.id in ("os", "webbrowser", "zf", "zipfile", "tarfile", "Image", "opener")):
        a0 = c.args[0] if c.args else None
        return a0 is None or (isinstance(a0, ast.Constant) and isinstance(a0.value, str) and set(a0.value) <= set("rwaxt+"))
    return False
tracked = [f for f in subprocess.check_output(["git", "ls-files", "*.py"], cwd=ROOT, text=True).split() if not f.startswith((".claude/", "plugin/guards/"))]  # the plugin copies are byte-for-byte the .claude hooks
bad = []
for f in tracked:
    tree = ast.parse((ROOT / f).read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and text_open(n) and not any(k.arg in ("encoding", None) for k in n.keywords): bad.append(f"{f}:{n.lineno}")
check("every text open, read_text and write_text names its encoding (scripts, apps, evals, tests, showcase)", not bad, bad[:8])
req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
check("requirements give Windows a time zone database", 'tzdata; platform_system == "Windows"' in req)

# ---- date order
import ingest
def col(vals, setting=None, name="renewal_date"):
    rows = [{"id": str(i), name: v} for i, v in enumerate(vals)]; notes = ingest.Notes()
    ingest.settle_date_order("account", rows, notes, setting); return [r[name] for r in rows], notes
v, n = col(["13/04/2026", "03/04/2026"])
check("a day above 12 first settles the column day first: nothing rewritten, nothing to warn", v == ["13/04/2026", "03/04/2026"] and not n, (v, list(n)))
v, n = col(["04/13/2026", "03/04/2026", "11/05/2026 09:30"])
check("a day above 12 second settles the column month first: ambiguous dates are rewritten year first", v == ["04/13/2026", "2026-03-04", "2026-11-05 09:30"], v)
check("the month-first rewrite is told to the CSM", any(m for m in n) and n.meta[list(n)[0]][0] == "date_order_applied", list(n))
v, n = col(["03/04/2026", "05/06/2026"])
check("all-ambiguous with no answer: read day first as before, and warned with the one line to change", v == ["03/04/2026", "05/06/2026"] and len(n) == 1 and n.meta[list(n)[0]][0] == "ambiguous_date_order" and "date_order" in n[0], list(n))
v, n = col(["03/04/2026", "05/06/2026"], "mdy")
check("all-ambiguous with the CSM's answer month first: rewritten year first", v == ["2026-03-04", "2026-05-06"], v)
v, n = col(["03/04/2026"], "dmy")
check("all-ambiguous with the CSM's answer day first: left alone, no warning", v == ["03/04/2026"] and not n, list(n))
v, n = col(["13/04/2026", "04/13/2026", "03/04/2026"])
check("a column that mixes both orders is left cell by cell and warned", v == ["13/04/2026", "04/13/2026", "03/04/2026"] and n.meta[list(n)[0]][0] == "ambiguous_date_order", list(n))
v, n = col(["2026-04-03", "not a date"])
check("year-first dates and text are never touched", v == ["2026-04-03", "not a date"] and not n)
v, n = col(["03/04/26"], "mdy")
check("two-digit years are read too", v == ["2026-03-04"], v)
from common import parse_date
check("after the rewrite the ordinary reader reads the right day", str(parse_date(col(["03/04/2026"], "mdy")[0][0])) == "2026-03-04")

# ---- set-up asks both questions, both optional
ids = [q["id"] for q in setup_interview.QUESTIONS]
q = {x["id"]: x for x in setup_interview.QUESTIONS}
check("set-up asks the date order and the customer countries right after the time zone", ids.index("timezone") + 1 == ids.index("date_order") and ids.index("date_order") + 1 == ids.index("customer_countries"))
check("both are optional and skippable", q["date_order"]["optional"] and q["customer_countries"]["optional"] and q["date_order"]["parse"]("skip", {}) == "" and q["customer_countries"]["parse"]("skip", {}) == [])
P = setup_interview
check("date order is understood in plain words", P.p_date_order("day first", {}) == "dmy" and P.p_date_order("3 April", {}) == "dmy" and P.p_date_order("month first, like the US", {}) == "mdy" and P.p_date_order("mdy", {}) == "mdy")
try: P.p_date_order("whenever", {}); refused = False
except P.Bad: refused = True
check("an unclear date-order answer is a plain question back", refused)
check("countries are listed, trimmed and de-duplicated", P.p_countries("Germany, Brazil; Germany\nNigeria", {}) == ["Germany", "Brazil", "Nigeria"])
check("the answers reach the company config", P.extra_company_answers({"date_order": "mdy", "customer_countries": ["Germany"]}) == {"date_order": "mdy", "customer_countries": ["Germany"]} and P.extra_company_answers({"date_order": ""}) == {})
check("the time zone has no default to a fixed place (only the machine's own, if it names one)", "Singapore" not in (P.d_tz.__doc__ or "") and P.d_tz({}) in (None, __import__("os").environ.get("TZ")))

# ---- the demo is not one region
with (ROOT / "data/inbox/salesforce/accounts.csv").open(newline="", encoding="utf-8") as fh: accs = list(csv.DictReader(fh))
countries = {a["BillingCountry"] for a in accs if a["BillingCountry"]}
REGION = {"Europe": {"United Kingdom", "Ireland", "Germany", "Netherlands", "Spain", "Norway", "Sweden"}, "Americas": {"United States", "Canada", "Brazil", "Mexico", "Argentina"},
          "Africa and Middle East": {"South Africa", "Kenya", "Nigeria", "Saudi Arabia", "United Arab Emirates"}, "Asia-Pacific": {"Singapore", "Australia", "Japan", "India", "Malaysia", "Hong Kong", "South Korea", "Thailand", "Sri Lanka", "New Zealand"}}
hit = {r: len(countries & c) for r, c in REGION.items()}
check("the demo customers are in all four regions", all(hit.values()), hit)
check("Singapore is not the biggest share of the demo", sum(a["BillingCountry"] == "Singapore" for a in accs) <= len(accs) // 6, sum(a["BillingCountry"] == "Singapore" for a in accs))
import json
cfg = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
check("the demo CSM is not set to Singapore time", cfg["csm"]["timezone"] != "Asia/Singapore", cfg["csm"]["timezone"])
check("one account still has no country, so the missing-country hold stays tested", any(not a["BillingCountry"] for a in accs))

print(f"\n{len(fails)} FAILED" if fails else "\nall passed")
sys.exit(1 if fails else 0)

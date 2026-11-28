#!/usr/bin/env python3
"""scripts/generate_history_pack.py, green-churn roles (docs/GREEN_CHURN.md section 5): quiet_churner, quiet_noise and the --outliers option.
Checks the numbers the answer key claims, in all three shapes, and that no other seeded account moved.
Run: python3 tests/test_green_churn_pack.py   (writes only to a temp directory)
"""
import csv, json, subprocess, sys, tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "scripts/generate_history_pack.py"
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(*args):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def rows(p): return list(csv.DictReader(Path(p).open(newline="", encoding="utf-8")))
def tree(base): return {str(p.relative_to(base)): p.read_bytes() for p in sorted(Path(base).rglob("*")) if p.is_file()}

TMP = Path(tempfile.mkdtemp())
cfg = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
TODAY = date.fromisoformat(cfg["today_override"])
ADOPT = cfg["adoption"]
def gen(name, shape, seed, *more):
    out = TMP / name; rc, txt = run(GEN, out, "--shape", shape, "--seed", seed, *more); assert rc == 0, txt; return out
def key(out): return json.loads((out / "ANSWER_KEY.json").read_text(encoding="utf-8"))
def d(x): return date.fromisoformat(x)
def days_ago(x): return (TODAY - d(x)).days
def cid(aid): return aid[3:9]

SHAPES = ("tableau", "split", "daily")
SEEDS = (7, 8, 9)
P = {(s, sh): gen(f"{sh}{s}", sh, s) for s in SEEDS for sh in SHAPES}

# ---- the answer key
for (s, sh), out in P.items():
    k = key(out); ids = {a["id"] for a in k["accounts"]}; tag = f"{sh} seed {s}"
    check(f"{tag}: two quiet churners and two quiet noise controls, none of them a steady control or each other", len(k["green_churn"]) == 2 and len(k["quiet_noise"]) == 2
          and len(set(k["green_churn"]) | set(k["quiet_noise"])) == 4 and not ({*k["green_churn"], *k["quiet_noise"]} & set(k["controls"])) and {*k["green_churn"], *k["quiet_noise"]} <= ids)
    check(f"{tag}: outliers is empty without the flag, and at least five steady controls remain", k["outliers"] == {} and len(k["controls"]) >= 5 and len(k["accounts"]) == 30)
    check(f"{tag}: quiet accounts are labelled by role in the key's accounts", {a["id"]: a["case"] for a in k["accounts"] if a["case"] in ("quiet_churner", "quiet_noise")}
          == {**{i: "quiet_churner" for i in k["green_churn"]}, **{i: "quiet_noise" for i in k["quiet_noise"]}})
    check(f"{tag}: each churner's detail names three or more quiet families where the shape can show them, or two in a tableau extract",
          all(len(v["families_quiet"]) >= (2 if sh == "tableau" else 3) for v in k["green_churn_detail"].values()), str(k["green_churn_detail"]))
    check(f"{tag}: each noise control names exactly one family", all(v["quiet_family"] in ("relationship", "engagement") and v["kind"] for v in k["quiet_noise_detail"].values()))

# ---- existing seeds keep their accounts: the answer key of seed 7, tableau, from before these roles existed
OLD7 = {'slow_decline': '001CL09210000DUMMY', 'recovery_after_task': '001CL21050000DUMMY', 'plateau': '001CL45400000DUMMY', 'seasonal_dip': '001CL42420000DUMMY',
        'tickets_rising': '001CL94840000DUMMY', 'touch_gaps_widening': '001CL74980000DUMMY', 'licence_contraction': '001CL80390000DUMMY', 'licence_growth_headroom': '001CL22110000DUMMY',
        'health_up_activation_down': '001CL12090000DUMMY', 'ai_tagged_note': '001CL42750000DUMMY', 'injection_note': '001CL09970000DUMMY', 'restated_value': '001CL01240000DUMMY',
        'fully_deployed_now': '001CL14410000DUMMY', 'support_calmer': '001CL49880000DUMMY', 'promoter': '001CL88750000DUMMY'}
OLD7_CONTROLS = {'001CL89240000DUMMY', '001CL03250000DUMMY', '001CL68680000DUMMY', '001CL34790000DUMMY', '001CL83830000DUMMY', '001CL74850000DUMMY', '001CL40010000DUMMY',
                 '001CL69390000DUMMY', '001CL34740000DUMMY', '001CL28240000DUMMY'}
k7 = key(P[(7, "tableau")])
check("seed 7 tableau: every earlier role is on the same account as before", {r: c["accounts"][0] for r, c in k7["cases"].items()} == OLD7)
check("seed 7 tableau: the quiet roles took four of the ten earlier controls and nothing else", {*k7["controls"], *k7["green_churn"], *k7["quiet_noise"]} == OLD7_CONTROLS and len(k7["controls"]) == 6)
for sh in SHAPES:
    a, b = key(P[(7, sh)]), key(gen(f"{sh}7o", sh, 7, "--outliers"))
    check(f"seed 7 {sh}: --outliers adds accounts after the base ones and moves no role", [x["id"] for x in b["accounts"][:30]] == [x["id"] for x in a["accounts"]]
          and {r: c["accounts"] for r, c in a["cases"].items()} == {r: c["accounts"] for r, c in b["cases"].items() if r in a["cases"]} and a["green_churn"] == b["green_churn"] and a["quiet_noise"] == b["quiet_noise"])

# ---- the churners, in the files
def sf(out, f): return rows(out / "salesforce" / f)
def contacts_of(out, sh, aid):
    if sh == "split": return [r for r in sf(out, "contacts.csv") if r["AccountId"] == aid]
    last = sorted(p for p in out.iterdir() if p.name.startswith("day-"))[-1]
    return [r for r in rows(last / "salesforce/contacts.csv") if r["AccountId"] == aid]
def tickets_of(out, sh, aid):
    if sh == "tableau": return [r for r in rows(out / "tableau/tickets.csv") if r["Account ID"] == aid]
    return [r for r in sf(out, "cases.csv") if r["AccountId"] == aid]
def account_row(out, sh, aid):
    if sh == "tableau": return next(r for r in rows(out / "tableau/accounts.csv") if r["Account ID"] == aid)
    if sh == "split": return next(r for r in sf(out, "accounts.csv") if r["Id"] == aid)
    last = sorted(p for p in out.iterdir() if p.name.startswith("day-"))[-1]
    return next(r for r in rows(last / "salesforce/accounts.csv") if r["Id"] == aid)
def telemetry(out, sh, aid):
    """(date, licensed, activated, active) oldest first."""
    if sh == "daily":
        return sorted((d(r["snapshot_date"]), int(r["licensed_seats"]), int(r["activated_seats"]), int(r["active_30d_seats"])) for p in out.iterdir() if p.name.startswith("day-")
                      for r in rows(p / "telemetry/seat_counts.csv") if r["account_id"] == aid)
    base = out / "tableau"
    return sorted((d(r["Snapshot Date"]), int(r["Licensed Seats"]), int(r["Activated Seats"]), int(r["Active Seats (30d)"])) for r in rows(base / "adoption_daily.csv") if r["Account ID"] == aid)
def inwin(tel, sh):
    """The readings inside the newest 91 days (a daily series is the whole series); the first weeks of a young account ramp up and are outside it."""
    return tel if sh == "daily" else [x for x in tel if (tel[-1][0] - x[0]).days < 91]
def end_date(out, sh, aid):
    r = account_row(out, sh, aid); return d(r["Renewal Date"] if sh == "tableau" else r["Contract_End_Date__c"])
def start_date(out, sh, aid):
    r = account_row(out, sh, aid); return d(r["Contract Start Date"] if sh == "tableau" else r["Contract_Start_Date__c"])
def competitors(out, sh, aid):
    r = account_row(out, sh, aid); return (r["Competitors"] if sh == "tableau" else r["Competitors__c"]).strip()
def renewal_opps(out, sh, aid):
    if sh == "tableau": return []
    if sh == "split": return [r for r in sf(out, "opportunities.csv") if r["AccountId"] == aid]
    last = sorted(p for p in out.iterdir() if p.name.startswith("day-"))[-1]
    return [r for r in rows(last / "salesforce/opportunities.csv") if r["AccountId"] == aid]

GREEN_LINE = 75
for (s, sh), out in P.items():
    k = key(out)
    for aid in k["green_churn"]:
        tag = f"{sh} seed {s} churner {cid(aid)}"
        end, start = end_date(out, sh, aid), start_date(out, sh, aid)
        check(f"{tag}: renewal 205 to 230 days out with no renewal opportunity row, contract started more than 200 days ago", 205 <= (end - TODAY).days <= 230 and not renewal_opps(out, sh, aid)
              and (TODAY - start).days > 200, f"{(end - TODAY).days} {(TODAY - start).days}")
        check(f"{tag}: no competitor named", competitors(out, sh, aid) == "")
        tel = inwin(telemetry(out, sh, aid), sh); pct = [e / l * 100 for _, l, e, _ in tel]; act = [a / e * 100 for _, _, e, a in tel]
        check(f"{tag}: activation flat (within 2 points), at or above the day-90 line, active share never under the active line", max(pct) - min(pct) <= 2.0 and min(pct) >= ADOPT["day90_min_pct"]
              and min(act) >= ADOPT["active_min_pct"], f"{min(pct):.1f}-{max(pct):.1f} act {min(act):.1f}")
        a0, a1 = tel[0][3] / tel[0][2] * 100, tel[-1][3] / tel[-1][2] * 100
        check(f"{tag}: the active share of activated seats falls 12 points or more over the window", a0 - a1 >= 12, f"{a0:.1f} -> {a1:.1f}")
        if sh in ("split", "daily"):
            cs = contacts_of(out, sh, aid); ages = [(TODAY - d(c["LastActivityDate"])).days for c in cs]
            recent = [c for c in cs if (TODAY - d(c["LastActivityDate"])).days <= 90]
            senior = [(TODAY - d(c["LastActivityDate"])).days for c in cs if c["Role__c"] in ("Economic Buyer", "Executive Sponsor")]
            check(f"{tag}: all contacts Active, exactly one with activity inside 90 days, every other one more than 150 days, buyer and sponsor too", all(c["Status__c"] == "Active" for c in cs)
                  and len(recent) == 1 and sorted(ages)[1] > 150 and senior and min(senior) > 150, str(ages))
        if sh in ("tableau", "split"):
            tk = [days_ago(r["Opened Date" if sh == "tableau" else "CreatedDate"]) for r in tickets_of(out, sh, aid)]
            check(f"{tag}: tickets in months 4 to 12 (four or more), none in the last 90 days", sum(1 for x in tk if 90 < x <= 365) >= 4 and not any(x <= 90 for x in tk), str(sorted(tk)))
        else:
            check(f"{tag}: no ticket in any daily file", not [r for p in out.iterdir() if p.name.startswith("day-") for r in rows(p / "tickets/cases.csv") if r["AccountId"] == aid])
        if sh == "tableau":
            nps = account_row(out, sh, aid)["NPS"]; hs = int(account_row(out, sh, aid)["Health Score"])
            check(f"{tag}: NPS 7 or 8, or missing; health score at or above the green line", nps in ("7", "8", "") and hs >= GREEN_LINE, f"{nps!r} {hs}")
        if sh == "daily":
            gs = {p.name: next(r for r in rows(p / "gainsight/company.csv") if r["SFDC_Account_Id"] == aid) for p in sorted(out.iterdir()) if p.name.startswith("day-")}
            hv = [int(r["Overall_Health_Score"]) for r in gs.values()]
            nps = {r["NPS"] for r in gs.values()}
            check(f"{tag}: health slides 12 points or more from its peak and ends at or above the green line, labelled Green today", max(hv) - hv[-1] >= 12 and hv[-1] >= GREEN_LINE + 3
                  and list(gs.values())[-1]["Health_Label"] == "Green" and hv.index(max(hv)) < len(hv) // 2, str(hv))
            check(f"{tag}: NPS 7 or 8, or missing, the same on every day", len(nps) == 1 and nps <= {"7", "8", ""}, str(nps))
            last = sorted(p for p in out.iterdir() if p.name.startswith("day-"))[-1]
            off = [r["feature"] for r in rows(last / "telemetry/feature_usage.csv") if r["account_id"] == aid and r["product"] == "Tallyroot Dispatch" and r["feature"] in ADOPT["core_features"] and r["in_use"] == "false"]
            check(f"{tag}: at least two core features not in use, no open risk CTA from a low health score", len(off) >= 2 and not [r for p in out.iterdir() if p.name.startswith("day-")
                  for r in rows(p / "gainsight/ctas.csv") if r["Company_Gsid"] == next(a["Gsid"] for a in rows(last / "gainsight/company.csv") if a["SFDC_Account_Id"] == aid) and r["Type"] == "Risk"], str(off))
        else:
            fu = sorted((d(r["As Of Date"]), r["Feature"], r["In Use"]) for r in rows(out / "tableau/feature_usage.csv") if r["Account ID"] == aid and r["Product"] == "Tallyroot Dispatch")
            newest_f = [x for x in fu if x[0] == fu[-1][0] and x[1] in ADOPT["core_features"] and x[2] == "false"]
            check(f"{tag}: at least two core features not in use in the newest feature snapshot", len(newest_f) >= 2, str(newest_f))

# ---- the noise controls: healthy, quiet in one family only
for (s, sh), out in P.items():
    k = key(out)
    for aid, det in k["quiet_noise_detail"].items():
        tag = f"{sh} seed {s} noise {cid(aid)} ({det['kind']})"
        kind = det["kind"]
        check(f"{tag}: renewal beyond 245 days, activation flat, active share flat, no competitor", (end_date(out, sh, aid) - TODAY).days > 245 and not competitors(out, sh, aid), "")
        tel = inwin(telemetry(out, sh, aid), sh); pct = [e / l * 100 for _, l, e, _ in tel]; act = [a / e * 100 for _, _, e, a in tel]
        check(f"{tag}: activation and the active share stay inside a 2-point band", max(pct) - min(pct) <= 2.0 and max(act) - min(act) <= 2.0, f"{max(pct) - min(pct):.1f} {max(act) - min(act):.1f}")
        if sh in ("split", "daily"):
            cs = contacts_of(out, sh, aid)
            if kind == "single_contact": check(f"{tag}: one contact only, active recently", len(cs) == 1 and (TODAY - d(cs[0]["LastActivityDate"])).days <= 90, str(len(cs)))
            else: check(f"{tag}: more than one contact, every one active inside 90 days", len(cs) >= 2 and all((TODAY - d(c["LastActivityDate"])).days <= 90 for c in cs))
        if sh in ("tableau", "split"):
            tk = [days_ago(r["Opened Date" if sh == "tableau" else "CreatedDate"]) for r in tickets_of(out, sh, aid)]
            if kind == "no_recent_tickets": check(f"{tag}: four or more tickets in months 4 to 12 and none in the last 90 days", sum(1 for x in tk if 90 < x <= 365) >= 4 and not any(x <= 90 for x in tk))
            else: check(f"{tag}: a ticket inside the last 90 days", any(x <= 90 for x in tk))
        if sh in ("tableau", "daily"):
            nps = account_row(out, sh, aid)["NPS"] if sh == "tableau" else next(r for r in rows(sorted(p for p in out.iterdir() if p.name.startswith("day-"))[-1] / "gainsight/company.csv") if r["SFDC_Account_Id"] == aid)["NPS"]
            check(f"{tag}: NPS {'missing' if kind == 'no_nps' else '7 or 8'}", (nps == "") if kind == "no_nps" else nps in ("7", "8"), repr(nps))
        if sh == "daily":
            last = sorted(p for p in out.iterdir() if p.name.startswith("day-"))[-1]
            on = [r for r in rows(last / "telemetry/feature_usage.csv") if r["account_id"] == aid and r["product"] == "Tallyroot Dispatch" and r["feature"] in ADOPT["core_features"]]
            hv = [int(next(r for r in rows(p / "gainsight/company.csv") if r["SFDC_Account_Id"] == aid)["Overall_Health_Score"]) for p in sorted(out.iterdir()) if p.name.startswith("day-")]
            check(f"{tag}: every core feature in use, health steady and at or above the green line", on and all(r["in_use"] == "true" for r in on) and max(hv) - min(hv) <= 2 and min(hv) >= GREEN_LINE, str(hv))

# ---- outliers
KINDS = ["tiny_fleet", "huge_fleet", "brand_new", "no_contacts", "no_tickets", "no_nps", "renewal_passed", "blank_roles", "future_activity"]
for sh in SHAPES:
    out = gen(f"{sh}_out", sh, 7, "--outliers"); k = key(out); tag = f"{sh} --outliers"
    byk = {v: a for a, v in k["outliers"].items()}
    check(f"{tag}: nine outliers, one of each kind, appended to the portfolio", sorted(k["outliers"].values()) == sorted(KINDS) and len(k["accounts"]) == 39 and set(k["outliers"]) <= {a["id"] for a in k["accounts"]}
          and not (set(k["outliers"]) & set(k["controls"])), str(k["outliers"]))
    check(f"{tag}: the answer key's accounts labels the outliers; green_churn and quiet_noise are unchanged in size", all(a["case"] == "outlier_" + k["outliers"][a["id"]] for a in k["accounts"] if a["id"] in k["outliers"])
          and len(k["green_churn"]) == 2 and len(k["quiet_noise"]) == 2)
    tl = telemetry(out, sh, byk["tiny_fleet"]); hl = telemetry(out, sh, byk["huge_fleet"])
    check(f"{tag}: tiny fleet has 3 licensed seats, huge fleet 200000", {l for _, l, _, _ in tl} == {3} and {l for _, l, _, _ in hl} == {200000}, str((tl[:1], hl[:1])))
    check(f"{tag}: brand new started 30 days ago", (TODAY - start_date(out, sh, byk["brand_new"])).days == 30)
    check(f"{tag}: the renewal date has passed", end_date(out, sh, byk["renewal_passed"]) < TODAY)
    if sh in ("split", "daily"):
        check(f"{tag}: no contacts at all for one account", not contacts_of(out, sh, byk["no_contacts"]))
        check(f"{tag}: contacts with blank roles for one account", (lambda cs: cs and all(c["Role__c"] == "" for c in cs))(contacts_of(out, sh, byk["blank_roles"])))
        fa = contacts_of(out, sh, byk["future_activity"])
        check(f"{tag}: one contact with a last_activity after the run date", any(d(c["LastActivityDate"]) > TODAY for c in fa) and not any(d(c["LastActivityDate"]) > TODAY for c in contacts_of(out, sh, byk["blank_roles"])))
    if sh in ("tableau", "split"):
        check(f"{tag}: no ticket ever for one account", not tickets_of(out, sh, byk["no_tickets"]))
    else:
        check(f"{tag}: no ticket in any daily file for the no-tickets account", not [r for p in out.iterdir() if p.name.startswith("day-") for r in rows(p / "tickets/cases.csv") if r["AccountId"] == byk["no_tickets"]])
    if sh == "tableau": check(f"{tag}: no NPS for one account", account_row(out, sh, byk["no_nps"])["NPS"] == "")
    if sh == "daily":
        last = sorted(p for p in out.iterdir() if p.name.startswith("day-"))[-1]
        check(f"{tag}: no NPS for one account", next(r for r in rows(last / "gainsight/company.csv") if r["SFDC_Account_Id"] == byk["no_nps"])["NPS"] == "")
    check(f"{tag}: deterministic per seed", tree(out) == tree(gen(f"{sh}_out2", sh, 7, "--outliers")))
    check(f"{tag}: fictional emails and websites only", all(x.endswith(".example") for p in out.rglob("*.csv") for x in __import__("re").findall(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", p.read_text(encoding="utf-8"))))

# ---- a small portfolio keeps its five controls and drops the quiet roles that do not fit
rc, o = run(GEN, TMP / "min25", "--shape", "tableau", "--seed", 3, "--accounts", "25"); k = key(TMP / "min25")
check("25 accounts: five controls, and the quiet roles that do not fit are left out", rc == 0 and len(k["controls"]) == 5 and k["green_churn"] == [] and k["quiet_noise"] == [], o[-200:])
k = key(gen("min27", "tableau", 3, "--accounts", "27"))
check("27 accounts: two churners placed before any noise control, five controls left", len(k["green_churn"]) == 2 and k["quiet_noise"] == [] and len(k["controls"]) == 5)

print("all passed" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)

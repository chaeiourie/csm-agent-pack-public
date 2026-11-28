#!/usr/bin/env python3
"""A fictional cohort for replaying the green-churn watch (docs/GREEN_CHURN.md section 7).

  python3 scripts/generate_backtest_pack.py <dir> --seed <n> [--accounts 80] [--today YYYY-MM-DD] [--world <json>] [--optional yes|no]

Writes <dir>/day-YYYY-MM-DD/ (one export per week, the default shape that scripts/ingest.py reads, the same layout as the daily shape of
generate_history_pack.py), <dir>/outcomes.csv (account_id, renewal_date, outcome: renewed | churned | downsized), <dir>/ANSWER_KEY.json
(what the world put in each account; the replay never reads it) and a README.

The world: renewals fall over the last ~9 months before a fixed "today". Each account's exports begin 330 to 400 days before its renewal
(at least 270 are needed) and end on its renewal date. Every sign of the watch (single contact, silent buyer, two-way silence, support
stopped, active share falling, unused features, renewal silence, health slide, competitor, sponsor left, seats going dark, admin changes
dropping, late invoices, contract exposure, no trained admin, no success plan) appears in churners and in renewers, with the chances written
in evals/green_churn/backtest_world.json (all labelled "assumed"). Signs emerge at random times before renewal; some only inside the last
120 days. The world includes loud churners (an open P1, a competitor, exit words), quiet green churners, churners with no sign, healthy
renewers with one or two signs, and renewers that recovered from trouble. The watch is allowed to miss.

--optional yes (default) writes the fields a plain export lacks: contacts Email Bounced (name set by --bounced-header), seat_counts
active_7d, current_version_pct and admin_changes_30d, and finance/invoices.csv. --optional no leaves them out (the shadow signs are then "not assessed").
Never writes into data/inbox.
"""
import argparse, csv, json, random, shutil, sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_history_pack as ghp

ROOT = ghp.ROOT
WORLD = ROOT / "evals/green_churn/backtest_world.json"
DEFAULT_ACCOUNTS = 80
INVOICE_H = ["account_id", "invoice_id", "due_date", "paid_date", "amount", "status"]
OPT_TEL = ["active_7d", "current_version_pct", "admin_changes_30d"]
LEFT_STATUS = ("Inactive", "Left")
iso = ghp.iso

def clip(x, lo, hi): return max(lo, min(hi, x))
def ramp(d, onset, span, frm, to):
    """frm before onset, to after onset+span, a straight line between."""
    if onset is None or d <= onset: return frm
    if d >= onset + timedelta(days=span): return to
    return frm + (to - frm) * (d - onset).days / span

# ---------------------------------------------------------------- the world
def load_world(path=None):
    w = json.loads(Path(path or WORLD).read_text(encoding="utf-8"))
    if w.get("_label") != "assumed": raise SystemExit("refused: the world file must be labelled \"assumed\"")
    return w

def draw_onset(rng, world, R):
    o = world["onset"]
    days = rng.randint(o["late_min_days"], o["late_max_days"]) if rng.random() < o["late_share"] else rng.randint(o["early_min_days"], o["early_max_days"])
    return R - timedelta(days=days)

def draw_archetype(rng, world, churn):
    mix = world["archetype_mix"]["churn" if churn else "renewer"]
    kinds = list(mix); k = rng.choices(kinds, [mix[x] for x in kinds])[0]
    return ("churner_" if churn else "renewer_") + k

def draw_signs(rng, world, arch, R):
    """{sign: onset date or None for a standing condition}. Independent draws, except a noisy renewer, which gets one or two events."""
    P, static = world["sign_probability"], world["static_signs"]
    dyn = [s for s in P if s not in static and not s.startswith("_")]
    signs = {s: None for s in static if rng.random() < P[s][arch]}
    if arch == "renewer_noisy":
        n = 1 if rng.random() < world["noisy_sign_count"]["one"] else 2
        pool = list(dyn)
        for _ in range(n):
            w = [P[s][arch] for s in pool]; s = rng.choices(pool, w)[0]; pool.remove(s); signs[s] = draw_onset(rng, world, R)
    else:
        for s in dyn:
            if rng.random() < P[s][arch]: signs[s] = draw_onset(rng, world, R)
        if arch == "churner_quiet":                                   # quiet churners are quiet in several ways
            while sum(1 for s in signs if s in dyn) < 2:
                pool = [s for s in dyn if s not in signs]; s = rng.choices(pool, [P[x][arch] for x in pool])[0]; signs[s] = draw_onset(rng, world, R)
    return signs

def make_cohort(seed, n, today, world, optional=True):
    rng = random.Random(f"{seed}:backtest")
    pat_deny = ghp.deny_list()
    import re
    pat = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(x) for x in pat_deny) + r")(?![A-Za-z])", re.I)
    prefix = "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(2))
    nums = rng.sample(range(1, 9999), n)
    rate = world["outcome_rates"]
    n_churn = round(n * rate["churned"]); n_down = round(n * rate["downsized"])
    outs = ["churned"] * n_churn + ["downsized"] * n_down + ["renewed"] * (n - n_churn - n_down); rng.shuffle(outs)
    comp = [c["name"] for c in ghp.CFG["competitors"]]
    used, accounts = set(), []
    tm = world["background"]["term_months"]
    for i in range(n):
        outcome = outs[i]; churn = outcome != "renewed"
        arch = draw_archetype(rng, world, churn)
        R = today - timedelta(days=rng.randint(10, 270))
        signs = draw_signs(rng, world, arch, R)
        industry = rng.choice(sorted(ghp.INDUSTRIES))
        while True:
            name = f"{rng.choice(ghp.WORD1)} {rng.choice(ghp.WORD2)} {rng.choice(ghp.INDUSTRIES[industry])}"
            if name not in used and not pat.search(name): break
        used.add(name)
        wg = rng.random() < world["background"]["white_glove_share"]
        licensed = rng.randrange(1000, 4200, 50) if wg else rng.randrange(250, 1500, 10)
        term = int(rng.choices(list(tm), [tm[k] for k in tm])[0])
        if "contract_exposure" in signs: term = 12
        auto = "false" if "contract_exposure" in signs else ("true" if term == 12 else rng.choice(["true", "false"]))
        a = {"i": i, "num": nums[i], "prefix": prefix, "id": f"001{prefix}{nums[i]:04d}0000DUMMY", "gsid": f"1P02GS{nums[i]:04d}", "name": name, "slug": ghp.slug(name),
             "industry": industry, "country": rng.choice(ghp.COUNTRIES), "segment": "white_glove" if wg else "scale", "licensed": licensed, "employees": licensed * rng.randrange(2, 5),
             "owner": rng.choice(ghp.OWNERS), "arr": licensed * (rng.randrange(55, 75) if wg else rng.randrange(40, 60)), "term": term, "auto_renew": auto,
             "renewal": R, "start": R - timedelta(days=round(term * 30.4)), "outcome": outcome, "churn": churn, "arch": arch, "signs": signs,
             "pre": rng.randint(world["history_days_before_renewal"]["min"], world["history_days_before_renewal"]["max"]), "products": {"Tallyroot Dispatch": licensed},
             "enr_base": rng.uniform(.84, .92), "ar_base": rng.uniform(.86, .94), "health": rng.randrange(72, 90), "cadence": rng.randrange(14, 29) if wg else rng.randrange(18, 40),
             "nps": "" if rng.random() < world["background"]["no_nps_share"] else rng.choice([6, 7, 8, 9, 10]),
             "mu_admin": rng.randint(10, 60), "os_base": rng.uniform(70, 92), "chk_base": rng.uniform(.90, .97), "lam": clip(rng.lognormvariate(0.2, .75), .15, 4.0),
             "span": rng.randint(45, 90), "comp_name": rng.choice(comp), "off_base": [f for f in ghp.ADOPT["core_features"] if rng.random() < .03], "mu_events": rng.randint(30, 700)}
        if rng.random() < .25: a["products"]["Tallyroot Access"] = int(licensed * .9)
        if rng.random() < .2: a["products"]["Tallyroot Assure"] = int(licensed * .9)
        a["contract_year"] = term // 12                                       # the renewal is the end of the final term year
        a["plan"] = "no_success_plan" not in signs
        a["trained"] = 0 if "no_trained_admin" in signs else rng.randrange(1, 3)
        # contacts: white glove four, scale three (some two: single-threaded by design)
        roles = [t for t in ghp.TITLES[:4]] if wg else ([ghp.TITLES[0], ghp.TITLES[1]] if rng.random() < world["background"]["contacts_scale_two_share"] else [ghp.TITLES[0], ghp.TITLES[1], ghp.TITLES[2]])
        a["contacts"] = []
        for j, (title, crole) in enumerate(roles):
            fn, ln = ghp.FIRST[rng.randrange(len(ghp.FIRST))], ghp.LAST[rng.randrange(len(ghp.LAST))]
            period = {"Champion": rng.randint(15, 35), "Economic Buyer": rng.randint(30, 80), "Admin": rng.randint(20, 60), "Executive Sponsor": rng.randint(45, 95)}[crole]
            a["contacts"].append({"Id": f"003{prefix}{nums[i]:04d}{j:02d}CONTACT", "AccountId": a["id"], "FirstName": fn, "LastName": ln, "Title": title, "Role__c": crole,
                "Email": f"{fn.lower().replace('-', '')}.{ln.lower().replace(chr(39), '')}{j}@{a['slug']}.example", "period": period, "off": rng.randrange(0, 90)})
        # loud package: trouble the status rules can see
        L = world["loud"]
        a["loud"] = None
        if arch in ("churner_loud", "renewer_loud_recovered"):
            a["loud"] = R - timedelta(days=rng.randint(L["onset_min_days"], L["onset_max_days"]))
            a["loud_exit"] = churn and rng.random() < L["exit_words_share_churner"]
            a["enr_drop"] = churn and rng.random() < .5
            a["enr_drop_pts"] = rng.uniform(.12, .25)
            if "competitor" not in signs and rng.random() < .6: signs["competitor"] = a["loud"]
        # invoices, tickets, notes: drawn once, here, so every snapshot sees the same history
        a["tix"], a["notes"], a["invoices"], a["ctas"] = [], [], [], []
        first = R - timedelta(days=a["pre"])
        t = first - timedelta(days=420)
        stop = signs.get("support_stopped")
        while True:
            t += timedelta(days=rng.expovariate(a["lam"] / 30) + .01)
            if t > R: break
            if stop and t >= stop: break
            dur = rng.randrange(1, 13)
            a["tix"].append({"opened": t, "dur": dur, "priority": rng.choices(["P1", "P2", "P3", "P4"], [1, 20, 50, 29])[0], "subject": rng.choice(ghp.SUBJECTS["Tallyroot Dispatch"]), "desc": "Reported by the operations team."})
        if a["loud"]:
            for k in range(L["p1_tickets"]["churner" if churn else "recovered"]):
                op = a["loud"] + timedelta(days=rng.randint(0, 21))
                dur = 400 if churn else L["recovered_p1_days"]
                a["tix"].append({"opened": op, "dur": dur, "priority": "P1", "subject": "Technicians not logging in after update", "desc": "Seat sign-ins failing for two weeks; the team is escalating internally."})
        dt = R - timedelta(days=rng.randint(2, 20))
        while dt >= first - timedelta(days=60):
            typ, subj, text = rng.choice(ghp.NOTE_POOL); a["notes"].append({"date": dt, "type": typ, "subject": subj, "text": text}); dt -= timedelta(days=max(10, a["cadence"] + rng.randrange(-4, 5)))
        if a["loud"]:
            who = a["contacts"][0]["FirstName"]
            text = (f"{who} said the team is evaluating {a['comp_name']} as a replacement and asked what the notice period is and how to get a data export." if a["loud_exit"]
                    else f"{who} mentioned a cost reduction exercise and a possible budget cut; they looked at {a['comp_name']} but expect to stay." if not churn
                    else f"{who} said the team is evaluating {a['comp_name']} as a replacement for Tallyroot Dispatch.")
            a["notes"].append({"date": a["loud"] + timedelta(days=rng.randint(3, 14)), "type": "Call", "subject": "Customer call follow-up", "text": text})
        a["notes"].sort(key=lambda x: x["date"])
        late = signs.get("late_invoices"); once = rng.random() < world["background"]["invoice_late_once_share"]; once_k = rng.randrange(0, 4)
        k = 0; due = a["start"]
        while due <= R:
            delay = rng.randrange(0, 12)
            if once and k == once_k: delay = rng.randint(20, 45)
            if late and due >= late - timedelta(days=20): delay = rng.randint(22, 75)
            a["invoices"].append({"id": f"INV-{nums[i]:04d}-{k + 1:02d}", "due": due, "paid": due + timedelta(days=delay), "amount": round(a["arr"] / 4)})
            k += 1; due = a["start"] + timedelta(days=round(91.3 * k))
        if "renewal_silence" in signs: a["opp_created"] = R - timedelta(days=rng.randint(30, 100)) if rng.random() < .5 else None
        else: a["opp_created"] = R - timedelta(days=rng.randint(150, 280))
        a["unused"] = rng.sample(ghp.ADOPT["core_features"], 2)
        a["left_kind"] = rng.choice(["status", "bounce"])
        accounts.append(a)
    for a in accounts: a["tix"].sort(key=lambda x: x["opened"])
    for n_, a in enumerate(accounts, start=1):
        for j, x in enumerate(a["tix"]): x["n"] = 7000000 + (a["i"] + 1) * 1000 + j
        for j, x in enumerate(a["notes"]): x["id"] = f"ACT-{a['num']:04d}{j:03d}"
    return accounts

# ---------------------------------------------------------------- one account on one date
def last_active(c, D, frozen):
    d = D if frozen is None else min(D, frozen)
    return d - timedelta(days=(d.toordinal() + c["off"]) % c["period"])

def contact_state(a, c, D):
    """(last_activity, status, bounced) of one contact on date D."""
    s = a["signs"]; role = c["Role__c"]; frozen = None
    if "two_way_silence" in s: frozen = s["two_way_silence"]
    if "single_contact" in s and role != "Champion": frozen = min(frozen, s["single_contact"]) if frozen else s["single_contact"]
    if role in ("Economic Buyer", "Executive Sponsor") and "silent_buyer" in s: frozen = min(frozen, s["silent_buyer"]) if frozen else s["silent_buyer"]
    status, bounced = "Active", "false"
    if role == "Economic Buyer" and "sponsor_left" in s:
        onset = s["sponsor_left"]
        frozen = min(frozen, onset) if frozen else onset
        if D >= onset:
            if a["left_kind"] == "status": status = LEFT_STATUS[a["i"] % 2]
            else: bounced = "true"
    return last_active(c, D, frozen), status, bounced

def state(a, D, seed):
    r = random.Random(f"{seed}|{a['id']}|{D.toordinal()}"); s = a["signs"]; L = a["licensed"]
    enr_pct = a["enr_base"] + r.uniform(-.004, .004)
    if a.get("enr_drop"): enr_pct = ramp(D, a["loud"], 60, enr_pct, enr_pct - a["enr_drop_pts"])
    activated = round(L * clip(enr_pct, .2, 1.0))
    ar = a["ar_base"] + r.uniform(-.004, .004)
    fall = a.setdefault("_fall", .12 + (a["num"] % 13) / 100)                  # 12 to 24 points
    if "active_share_falling" in s: ar = ramp(D, s["active_share_falling"], a["span"], ar, ar - fall)
    chk = a["chk_base"] * a["ar_base"] + r.uniform(-.004, .004)
    os_pct = a["os_base"] + 4 * ((D.toordinal() // 30) % 3 - 1) / 1.0 + r.uniform(-1.2, 1.2)
    if "seats_dark" in s:
        dk = .15 + (a["num"] % 16) / 100                                       # 15 to 30 points
        chk = ramp(D, s["seats_dark"], a["span"], chk, chk - dk)
        ar = ar - ramp(D, s["seats_dark"] + timedelta(days=30), a["span"], 0, .4 * dk) if "active_share_falling" not in s else ar
        os_pct = ramp(D, s["seats_dark"], a["span"], os_pct, os_pct - (20 + a["num"] % 16))
    active = round(activated * clip(ar, .1, 1)); checked = round(activated * clip(chk, .02, 1))
    health = a["health"] + r.randrange(-1, 2)
    if "health_slide" in s: health = ramp(D, s["health_slide"], a["span"] - 10, health, health - (12 + a["num"] % 11))
    adm = a["mu_admin"] * (1 + r.uniform(-.25, .25))
    if "admin_changes_drop" in s: adm = ramp(D, s["admin_changes_drop"], 30, adm, a["mu_admin"] * .12)
    desk = round(activated * .7); mobile = round(activated * .2)
    comp = a["comp_name"] if "competitor" in s and D >= s["competitor"] else ""
    return {"licensed": L, "activated": activated, "active": active, "desk": desk, "mobile": mobile, "tablet": activated - desk - mobile, "health": int(clip(round(health), 10, 99)), "checked": checked,
            "os": round(clip(os_pct, 5, 99), 1), "admin": max(0, round(adm)), "competitors": comp, "eng": 80 + r.randrange(-8, 9), "sup": 60 + r.randrange(0, 20), "sent": 55 + r.randrange(0, 25), "adoption": min(100, round(100 * active / max(1, L)))}

def features_on(a, D):
    off = set(a["off_base"])
    if "unused_features" in a["signs"] and D >= a["signs"]["unused_features"]: off |= set(a["unused"])
    return off

# ---------------------------------------------------------------- writing
def write_day(out, accounts, D, seed, optional, bounced_header):
    live = [a for a in accounts if a["renewal"] - timedelta(days=a["pre"]) <= D <= a["renewal"]]
    base = out / f"day-{iso(D)}"
    SF, DH = ghp.SF_H, ghp.DEFAULT_H
    st = {a["id"]: state(a, D, seed) for a in live}
    def touch(a): return max([x["date"] for x in a["notes"] if x["date"] <= D] or [D - timedelta(days=60)])
    ghp.write_csv(base / "salesforce/accounts.csv", SF["accounts.csv"], [{"Id": a["id"], "Name": a["name"], "Type": "Customer", "Industry": a["industry"], "BillingCountry": a["country"],
        "Website": f"https://www.{a['slug']}.example", "NumberOfEmployees": a["employees"], "OwnerName": a["owner"], "ParentId": "", "Segment__c": a["segment"], "ARR__c": a["arr"], "CurrencyIsoCode": "USD",
        "Contract_Start_Date__c": iso(a["start"]), "Contract_End_Date__c": iso(a["renewal"]), "Contract_Term_Months__c": a["term"], "Auto_Renew__c": a["auto_renew"],
        "Competitors__c": st[a["id"]]["competitors"], "Channel_Model__c": "direct", "Partner_Name__c": "", "Contract_Year__c": a["contract_year"]} for a in live])
    ch = SF["contacts.csv"] + ([bounced_header] if optional else [])
    crow = []
    for a in live:
        for c in a["contacts"]:
            d, status, bounced = contact_state(a, c, D)
            row = {k: c[k] for k in SF["contacts.csv"] if k in c}; row.update(Status__c=status, LastActivityDate=iso(d))
            if optional: row[bounced_header] = bounced
            crow.append(row)
    ghp.write_csv(base / "salesforce/contacts.csv", ch, crow)
    ghp.write_csv(base / "salesforce/subscriptions.csv", SF["subscriptions.csv"], [{"Id": f"SUB-{a['num']:04d}-{p.split()[-1].upper()}", "AccountId": a["id"], "Product": p, "Quantity": q, "Unit": "seat",
        "StartDate": iso(a["start"]), "EndDate": iso(a["renewal"]), "ARR": round(a["arr"] * (1.0 if p == "Tallyroot Dispatch" else .22))} for a in live for p, q in a["products"].items()])
    opps = [{"Id": f"006{a['prefix']}{a['num']:04d}000000NEW", "AccountId": a["id"], "Name": f"{a['name']} new business", "Type": "New Business", "StageName": "Closed Won", "Amount": a["arr"],
             "CloseDate": iso(a["start"]), "ForecastCategory": "Closed", "LastActivityDate": iso(a["start"])} for a in live]       # the original sale: every account has one, so the file is never empty
    for a in live:
        oc = a["opp_created"]
        if oc is None or D < oc: continue
        lead = (a["renewal"] - D).days
        opps.append({"Id": f"006{a['prefix']}{a['num']:04d}000000REN", "AccountId": a["id"], "Name": f"{a['name']} renewal", "Type": "Renewal", "StageName": "Qualification" if lead > 150 else "Proposal" if lead > 90 else "Negotiation",
                     "Amount": a["arr"], "CloseDate": iso(a["renewal"]), "ForecastCategory": "Pipeline", "LastActivityDate": iso(touch(a))})
    ghp.write_csv(base / "salesforce/opportunities.csv", SF["opportunities.csv"], opps)
    gs = []
    for a in live:
        s = st[a["id"]]; h = s["health"]; r = random.Random(f"gs|{a['id']}")
        gs.append({"Gsid": a["gsid"], "SFDC_Account_Id": a["id"], "Name": a["name"], "Lifecycle_Stage": "Renewing" if (a["renewal"] - D).days < 120 else "Mature", "Status": "Active", "CSM": ghp.CFG["csm"]["name"],
            "Overall_Health_Score": h, "Health_Label": "Green" if h >= 75 else "Yellow" if h >= 50 else "Red", "Adoption_Score": min(100, round(100 * s["active"] / max(1, s["activated"]))), "Engagement_Score": s["eng"],
            "Support_Score": s["sup"], "Sentiment_Score": s["sent"], "NPS": a["nps"], "Last_Touch_Date": iso(touch(a)), "Next_Renewal_Date": iso(a["renewal"]), "Seasonality_Note": "",
            "Hosting__gc": "Tallyroot Cloud", "Dispatch_Version__gc": "", "Offer__gc": "Tallyroot Dispatch", "Web_App_Seats__gc": s["desk"], "Mobile_App_Seats__gc": s["activated"] - s["desk"],
            "Accounting_Sync_Expiry__gc": iso(D + timedelta(days=r.randrange(45, 330))), "Payroll_Sync_Key_Expiry__gc": iso(D + timedelta(days=r.randrange(45, 330))),
            "Maps_API_Key_Expiry__gc": iso(D + timedelta(days=r.randrange(45, 330))), "Online_Booking_Enabled__gc": r.choice(["true", "false"]),
            "Onboarding_Completed_Date__gc": iso(a["start"] + timedelta(days=r.randrange(40, 95))), "Trained_Admins__gc": a["trained"], "Admin_Training_Level__gc": "Intro",
            "Support_Plan__gc": "Premium" if a["segment"] == "white_glove" else "Standard", "Community_Members__gc": r.randrange(0, 6), "Last_Event_Attended__gc": "", "Partner_Installer__gc": "",
            "AI_Risk_Band__gc": "", "AI_Risk_Score__gc": "", "AI_Last_Signal_Date__gc": "", "AI_Open_Signals__gc": ""})
    ghp.write_csv(base / "gainsight/company.csv", DH["gainsight/company.csv"], gs)
    ghp.write_csv(base / "gainsight/ctas.csv", DH["gainsight/ctas.csv"], [{"CTA_Id": f"CTA-{a['num']:04d}", "Company_Gsid": a["gsid"], "Name": "Schedule the next business review", "Type": "Lifecycle", "Reason": "Engagement",
        "Priority": "Low", "Status": "Open", "Owner": ghp.CFG["csm"]["name"], "Due_Date": iso(D + timedelta(days=30)), "Created_Date": iso(a["start"] + timedelta(days=100)), "Source": "Rule"} for a in live])
    ghp.write_csv(base / "gainsight/timeline.csv", DH["gainsight/timeline.csv"], [{"Activity_Id": x["id"], "Company_Gsid": a["gsid"], "Type": x["type"], "Subject": x["subject"], "Activity_Date": iso(x["date"]),
        "Author": "Sam Rivera", "Notes": x["text"]} for a in live for x in a["notes"] if D - timedelta(days=59) <= x["date"] <= D])
    ghp.write_csv(base / "gainsight/success_plans.csv", DH["gainsight/success_plans.csv"], [{"Plan_Id": f"SP-{a['num']:04d}", "Company_Gsid": a["gsid"], "Objective": "Self-serve onboarding for every new starter",
        "Metric": "Share of new field users activated in their first week", "Baseline": "20%", "Target": "90%", "Due_Date": iso(a["renewal"] + timedelta(days=90)), "Status": "On Track"} for a in live if a["plan"]])
    th = DH["telemetry/seat_counts.csv"] + (OPT_TEL if optional else [])
    trow = []
    for a in live:
        s = st[a["id"]]
        row = {"snapshot_date": iso(D), "account_id": a["id"], "licensed_seats": s["licensed"], "activated_seats": s["activated"], "active_30d_seats": s["active"], "web_app": s["desk"], "mobile_app": s["activated"] - s["desk"]}
        if optional: row.update(active_7d=s["checked"], current_version_pct=s["os"], admin_changes_30d=s["admin"])
        trow.append(row)
    ghp.write_csv(base / "telemetry/seat_counts.csv", th, trow)
    fe = []
    for a in live:
        r = random.Random(f"feat|{a['id']}|{iso(D)}"); off = features_on(a, D)
        for f in ghp.ADOPT["core_features"] + ["offline_mode"]:
            on = f not in off
            fe.append({"as_of": iso(D), "account_id": a["id"], "product": "Tallyroot Dispatch", "feature": f, "in_use": str(on).lower(), "events_30d": r.randrange(20, 900) if on else 0})
        if "Tallyroot Access" in a["products"]: fe.append({"as_of": iso(D), "account_id": a["id"], "product": "Tallyroot Access", "feature": "access_bookings", "in_use": "true", "events_30d": r.randrange(200, 4000)})
        if "Tallyroot Assure" in a["products"]: fe.append({"as_of": iso(D), "account_id": a["id"], "product": "Tallyroot Assure", "feature": "assure_checklists_completed", "in_use": "true", "events_30d": r.randrange(100, 2000)})
    ghp.write_csv(base / "telemetry/feature_usage.csv", DH["telemetry/feature_usage.csv"], fe)
    cs = []
    for a in live:
        for x in a["tix"]:
            if x["opened"] > D or x["opened"] < D - timedelta(days=430): continue
            closed = x["opened"] + timedelta(days=x["dur"])
            st_, cl = ("Open", "") if closed > D else ("Closed", iso(closed))
            cs.append({"CaseNumber": x["n"], "AccountId": a["id"], "CreatedDate": iso(x["opened"]), "ClosedDate": cl, "Priority": x["priority"], "Status": st_, "Product": "Tallyroot Dispatch", "Subject": x["subject"],
                       "Description": x["desc"], "ContactEmail": a["contacts"][0]["Email"]})
    if not cs and live:        # a header-only export is not readable: the first week of a small cohort may have no ticket at all, so it carries one old closed one
        a = live[0]; cs = [{"CaseNumber": 7999000 + a["i"], "AccountId": a["id"], "CreatedDate": iso(D - timedelta(days=200)), "ClosedDate": iso(D - timedelta(days=196)), "Priority": "P4", "Status": "Closed",
                            "Product": "Tallyroot Dispatch", "Subject": ghp.SUBJECTS["Tallyroot Dispatch"][0], "Description": "Reported by the operations team.", "ContactEmail": a["contacts"][0]["Email"]}]
    ghp.write_csv(base / "tickets/cases.csv", DH["tickets/cases.csv"], cs)
    if optional:
        inv = []
        for a in live:
            for x in a["invoices"]:
                if x["due"] > D + timedelta(days=30) or x["due"] < D - timedelta(days=450): continue
                paid = x["paid"] <= D
                inv.append({"account_id": a["id"], "invoice_id": x["id"], "due_date": iso(x["due"]), "paid_date": iso(x["paid"]) if paid else "", "amount": x["amount"],
                            "status": "Paid" if paid else "Overdue" if x["due"] < D else "Open"})
        ghp.write_csv(base / "finance/invoices.csv", INVOICE_H, inv)

def snapshot_dates(accounts, today):
    first = min(a["renewal"] - timedelta(days=a["pre"]) for a in accounts)
    d = today; out = []
    while d >= first: out.append(d); d -= timedelta(days=7)
    return sorted(out)

def main(argv=None):
    ap = argparse.ArgumentParser(description="Fictional cohort with exports and outcomes for replaying the green-churn watch; never writes into data/inbox.")
    ap.add_argument("dir"); ap.add_argument("--seed", required=True, type=int); ap.add_argument("--accounts", type=int, default=DEFAULT_ACCOUNTS)
    ap.add_argument("--today", default=ghp.CFG["today_override"]); ap.add_argument("--world"); ap.add_argument("--optional", choices=["yes", "no"], default="yes")
    ap.add_argument("--bounced-header", default="Email Bounced", help="header of the contact bounce column (the data contract's alias list decides what ingest reads)")
    args = ap.parse_args(argv)
    try: today = date.fromisoformat(args.today)
    except ValueError: sys.exit(f"refused: --today {args.today!r} is not a YYYY-MM-DD date")
    if args.accounts < 8: sys.exit("refused: --accounts must be at least 8")
    out = ghp.refuse_path(Path(args.dir))
    for p in out.iterdir():
        if p.name.startswith("day-") or p.name in ("outcomes.csv",): shutil.rmtree(p) if p.is_dir() else p.unlink()
    world = load_world(args.world); optional = args.optional == "yes"
    accounts = make_cohort(args.seed, args.accounts, today, world, optional)
    dates = snapshot_dates(accounts, today)
    for D in dates: write_day(out, accounts, D, args.seed, optional, args.bounced_header)
    with (out / "outcomes.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["account_id", "renewal_date", "outcome"])
        for a in sorted(accounts, key=lambda a: (a["renewal"], a["id"])): w.writerow([a["id"], iso(a["renewal"]), a["outcome"]])
    s2i = world["sign_to_indicator"]
    key = {"seed": args.seed, "today": iso(today), "world": "evals/green_churn/backtest_world.json (all numbers labelled assumed)", "optional_fields": optional, "export_dates": [iso(dates[0]), iso(dates[-1])], "exports": len(dates),
           "note": "What the world put in each account. The replay (scripts/backtest_watch.py) never reads this file.",
           "accounts": {a["id"]: {"name": a["name"], "kind": a["arch"], "outcome": a["outcome"], "renewal_date": iso(a["renewal"]), "segment": a["segment"], "exports_begin": iso(a["renewal"] - timedelta(days=a["pre"])),
                                  "loud_onset": iso(a["loud"]) if a["loud"] else None, "signs": {s: {"indicator": s2i.get(s), "onset": iso(o) if o else "from the first export"} for s, o in sorted(a["signs"].items())}} for a in accounts}}
    (out / "ANSWER_KEY.json").write_text(json.dumps(key, indent=1) + "\n", encoding="utf-8")
    (out / "README.md").write_text(f"This folder holds a fictional cohort for replaying the green-churn watch: every company, person and figure is invented, and every address ends in .example. It was generated by "
        f"scripts/generate_backtest_pack.py with seed {args.seed} for the date {iso(today)}. outcomes.csv says how each renewal ended; ANSWER_KEY.json says what the world put in each account. "
        f"The churn behind each sign is an assumption (evals/green_churn/backtest_world.json), so a replay here tests the machinery, not whether a sign predicts real churn. Do not copy it into data/inbox.\n", encoding="utf-8")
    n_ch = sum(a["churn"] for a in accounts)
    print(f"backtest pack, seed {args.seed}, {len(accounts)} accounts ({n_ch} churned or downsized), {len(dates)} weekly exports {iso(dates[0])} to {iso(dates[-1])} -> {out}")

if __name__ == "__main__":
    main()

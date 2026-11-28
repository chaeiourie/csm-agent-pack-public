#!/usr/bin/env python3
"""Fictional accounts built around one weekly brief (the "brief pack").

The base dummy portfolio (generate_dummy_data.py) has little that meets what the engine publishes.
This script adds 24 fictional accounts whose tools,
tickets and calls line up with the brief of the demo market for the week of 9 November 2026
(data/brief_pack/week-of-2026-11-09.week.json, built by apps/sentinel from config/market.json):
accounts that run the vendors the brief names (Wardloop, Wrenchly, Keypost ID), some with customer
words behind a risk, several with real expansion evidence, and control accounts where the brief
should change nothing. The brief is deterministic fixture data: nothing here calls a network or a model.

It never touches data/inbox (the stored example runs and the answer keys depend on it). It writes
a full copy of the inbox plus the pack to another folder, with the brief snapshot as its week:

    python3 scripts/generate_brief_pack.py [out_dir]        default data/inbox_brief_pack
    python3 scripts/ingest.py data/inbox_brief_pack          then run the pipeline as usual

The answer key (what each account was built to show) is data/dummy/BRIEF_PACK.json.
All names, people and figures are invented.
"""
import csv, json, shutil, sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "data/inbox"
SNAPSHOT = ROOT / "data/brief_pack/week-of-2026-11-09.week.json"
TODAY = date(2026, 11, 14)
def d(days_ago): return (TODAY - timedelta(days=days_ago)).isoformat()

PW = ["Customers calling to move a booking after the confirmation email", "Booking requests lost between email and the schedule",
      "Customers asking for a way to change an appointment themselves", "Office swamped with ETA calls on storm days", "Customers ringing twice to confirm the same booking",
      "Audit trail needed for customer booking changes", "Customers keep calling to check when the technician will arrive"]
SEC = ["Need audit evidence of a safety checklist for every job", "Compliance report on technician certifications requested by auditor",
       "How to prove which crews received a safety procedure update and when", "Missing inspection records flagged for audit", "Evidence of technician certifications for compliance review"]
# What the person who raised each ticket wrote beyond the subject (no risk, competitor or category keyword in any of them).
BODY = {
 "Customers calling to move a booking after the confirmation email": "Most moves come in the day after the confirmation goes out.",
 "Booking requests lost between email and the schedule": "A request sent on Friday was only found on Tuesday, after the customer chased it.",
 "Customers asking for a way to change an appointment themselves": "Customers want to move a visit without waiting on hold.",
 "Office swamped with ETA calls on storm days": "On storm days the phones ring from seven until the last van is back.",
 "Customers ringing twice to confirm the same booking": "Customers are not sure the first call went through, so they ring again.",
 "Audit trail needed for customer booking changes": "A client asked who moved its visit and when; we could not show it.",
 "Customers keep calling to check when the technician will arrive": "The office has no way to tell them except by calling the van.",
 "Need audit evidence of a safety checklist for every job": "The auditor asked for last quarter's jobs with the signed checklist attached.",
 "Compliance report on technician certifications requested by auditor": "The report must list every technician sent on site and their current tickets.",
 "How to prove which crews received a safety procedure update and when": "A new lock-out procedure went to every crew in October.",
 "Missing inspection records flagged for audit": "Twelve jobs from September have no inspection attached.",
 "Evidence of technician certifications for compliance review": "The client's review is next month; they want the list by region.",
 "How do I build a crew group for one depot": "We want dispatchers to see only their own depot's crews.",
 "How to scope an automation rule to one site": "The rule should only run for the hospital site.",
 "Crews not logging in after a server change": "Every crew in the region is stuck on the sign-in screen this morning.",
}
HOW = ["How do I build a crew group for one depot", "How to scope an automation rule to one site"]

# Each account: name, industry, country, segment, employees, licensed, activated % of licensed, products owned, tools run alongside,
# days to contract end, nps, tickets [(days_ago, pool, n_th, contact_index, priority, open)], call lines, health it was built to show, note.
def T(days, pool, i=0, who=0, pr="P3", open_=False): return (days, pool, i, who, pr, open_)
P = []
def acct(*a, **k): P.append((a, k))

# ---- built to show an expansion opportunity on a healthy account ----
acct("Larkspur Facilities", "Financial Services", "Singapore", "white_glove", 900, 800, 96, ["Tallyroot Dispatch"], "Keypost ID", 320, 9,
     [T(70, PW, 0, 0), T(58, PW, 1, 1), T(44, PW, 2, 0), T(31, PW, 3, 1), T(19, PW, 4, 0), T(8, PW, 5, 1)],
     call=(12, "Quarterly review", ["{J}: Thanks both. What is taking the team's time this quarter?",
       "{C}: Honestly, the phones. Customers ring the office to book, to move a booking and to ask when the technician will arrive.",
       "{C}: And the accounting sync lapsed again last month, so a week of invoices sat in the outbox.",
       "{J}: Who looks after that connection today?", "{C}: Nobody owns it, that is the problem. We are also opening a new office in Jakarta next quarter, about 150 people.",
       "{J}: Useful to know. Let us look at the booking tickets together before then."]),
     expect="green_expansion", brief=["Keypost ID online booking update (risk line; Access)"], should_fire=["E-02", "E-05"],
     note="Six booking tickets from two people over ten weeks, no Tallyroot Access, runs Keypost ID, says the accounting sync lapses and a new office is opening. The Keypost ID line names Access: an opener for the CSM, not evidence.")
acct("Banyan Tree Plumbing", "Technology", "Indonesia", "scale", 300, 260, 93, ["Tallyroot Dispatch"], "Keypost ID", 280, 8,
     [T(80, PW, 1, 0), T(61, PW, 2, 1), T(47, PW, 3, 0), T(30, PW, 4, 1), T(11, PW, 6, 0)],
     expect="green_expansion", brief=["Keypost ID online booking update (risk line; Access)"], should_fire=["E-02"],
     note="Five booking tickets across eleven weeks, no Tallyroot Access, runs Keypost ID. The Keypost ID item is a risk line about Access: an opener at most.")
acct("Mistral Bay Gas Services", "Life Sciences", "Australia", "white_glove", 1400, 1100, 94, ["Tallyroot Dispatch"], "Wardloop", 300, 8,
     [T(75, SEC, 0, 0), T(52, SEC, 2, 1), T(33, SEC, 1, 0), T(14, SEC, 3, 1)],
     call=(9, "Check-in", ["{J}: How did the audit preparation go?",
       "{C}: Our auditor asked us to prove which field crews completed the new safety checklist, and when. We could not do it quickly.",
       "{C}: The contractor we bought last year still runs Wardloop for about sixty field staff, and their team showed us a compliance reporting view in it. We are keeping them on it for now, it is not a plan to move.",
       "{J}: Understood. Would it help to walk through how you evidence an inspection in the field today?", "{C}: Yes. The compliance team wants one answer for every crew."]),
     expect="green_expansion", brief=["Wardloop compliance reporting update (replace, grow; Assure)"], should_fire=["E-03"],
     note="Four audit-evidence tickets, no Tallyroot Assure, a subsidiary runs Wardloop alongside (coexisting, by the customer's words). The Wardloop card names Tallyroot Assure.")
acct("Quokka Electrical", "Technology", "Australia", "white_glove", 2100, 1500, 108, ["Tallyroot Dispatch", "Tallyroot Access"], "Wrenchly", 340, 9, [T(40, HOW, 0, 0)],
     call=(6, "Check-in", ["{J}: You have grown since we last spoke.",
       "{C}: We are hiring about two hundred electricians this year and we have a new business unit in Seoul from January.",
       "{C}: The commercial division hired its own crews, and that group plans its routes with Wrenchly. The field crews stay with you, nobody is asking to change that.",
       "{J}: Good to hear. I can see activated seats are above the licensed count, so let us get that in order with your account executive."]),
     expect="green_expansion", brief=["Wrenchly route planning is now generally available (replace; Dispatch)"], should_fire=["E-01", "E-05"],
     note="Over licence at 108%, hiring, a new business unit. Wrenchly plans the warehouse routes alongside: coexisting in the customer's words.")
acct("Pepper Vine Fire Safety", "Media", "New Zealand", "scale", 260, 220, 92, ["Tallyroot Dispatch"], "Wardloop", 260, 8,
     [T(66, SEC, 0, 0), T(41, SEC, 4, 1), T(17, SEC, 1, 0)],
     expect="green_expansion", brief=["Wardloop compliance reporting update (replace, grow; Assure)"], should_fire=["E-03"],
     note="Three audit-evidence tickets over seven weeks, no Tallyroot Assure, runs Wardloop.")
acct("Ironbark Building Services", "Financial Services", "Singapore", "white_glove", 1800, 1300, 95, ["Tallyroot Dispatch", "Tallyroot Access"], "Wardloop", 310, 9,
     [T(72, SEC, 1, 0), T(49, SEC, 0, 1), T(26, SEC, 3, 0), T(10, SEC, 4, 1)],
     call=(15, "Safety review", ["{J}: What does the safety team want from the field team this year?",
       "{C}: One place for field compliance evidence. Wardloop gives us compliance dashboards, but the auditor asks about inspections and sign-offs, and that comes from spreadsheets today.",
       "{J}: So reporting is covered and the field evidence is the gap?", "{C}: Yes. We are not replacing Wardloop. We need the compliance side to be less manual."]),
     expect="green_expansion", brief=["Wardloop compliance reporting update (replace, grow; Assure)"], should_fire=["E-03"],
     note="Four audit-evidence tickets, no Tallyroot Assure, runs Wardloop and is keeping it. A judgement case: the opening is compliance evidence, not replacing Wardloop.")
acct("Saltbush Solar", "Energy", "Australia", "scale", 700, 600, 112, ["Tallyroot Dispatch", "Tallyroot Access", "Tallyroot Assure"], "Wardloop", 290, 8, [],
     expect="green_expansion", brief=["Wardloop compliance reporting update (replace, grow; Assure)"], should_fire=["E-01", "E-07"],
     note="Over licence at 112% and owns both add-ons separately. Runs Wardloop alongside Tallyroot Assure with no customer words: the brief item must not tip the band.")
acct("Kumquat Home Services", "Technology", "Japan", "scale", 240, 200, 91, ["Tallyroot Dispatch"], "Keypost ID", 270, 8,
     [T(77, PW, 0, 0), T(63, PW, 2, 1), T(50, PW, 5, 0), T(36, PW, 1, 1), T(22, PW, 3, 0), T(7, PW, 6, 1)],
     expect="green_expansion", brief=["Keypost ID online booking update (risk line; Access)"], should_fire=["E-02"],
     note="Six booking tickets, no Tallyroot Access, runs Keypost ID. Partner-led country: the partner is aligned first.")
acct("Firefly Security Installs", "Technology", "South Korea", "scale", 520, 400, 105, ["Tallyroot Dispatch", "Tallyroot Assure"], "Wrenchly", 330, 9, [],
     call=(20, "Check-in", ["{J}: How is the expansion going?",
       "{C}: We acquired a small installer in Busan in September and we are opening a second depot here. The alarm monitoring team got its own scheduling board, and that team plans its routes with Wrenchly.",
       "{J}: And the field crews?", "{C}: Staying where they are. We just have more of them than we planned for."]),
     expect="green_expansion", brief=["Wrenchly route planning is now generally available (replace; Dispatch)"], should_fire=["E-01", "E-05"],
     note="Over licence at 105%, an acquisition and new space. Distributor country.")
acct("Wattle Grove Grounds", "Education", "Australia", "scale", 450, 380, 103, ["Tallyroot Dispatch"], "Wrenchly", 250, 8, [T(35, HOW, 0, 0), T(21, HOW, 1, 1)],
     expect="green_expansion", brief=["Wrenchly route planning is now generally available (replace; Dispatch)"], should_fire=["E-01"],
     note="Over licence at 103%. Runs Wrenchly for route planning; two crew-group how-to tickets. The Wrenchly card touches the core product with no customer words.")

# ---- built to show a real risk the brief sharpens ----
acct("Granite Peak Mechanical", "Mining", "Australia", "white_glove", 5200, 3000, 95, ["Tallyroot Dispatch", "Tallyroot Assure"], "Wardloop", 82, 7, [T(30, HOW, 0, 0)],
     call=(5, "Renewal preparation", ["{J}: Before the renewal, is anything changing on the safety side?",
       "{C}: Our compliance team says Wardloop reporting is already included in what we pay Wardloop and it covers the field crews now. They want a single vendor for compliance.",
       "{C}: So we are evaluating dropping Tallyroot Assure at the renewal. Tallyroot Dispatch is not in question.",
       "{J}: Thank you for saying it plainly. Which system does the compliance team treat as authoritative for field inspection evidence today?", "{C}: Wardloop, since October."]),
     expect="red", brief=["Wardloop compliance reporting update (replace, grow; Assure)"], should_fire=["R-01", "R-02", "R-12"], renewal_opp=False,
     note="Owns Tallyroot Assure, runs Wardloop, customer says it is evaluating dropping Tallyroot Assure at a renewal 82 days away with no renewal motion on record.")
acct("Silver Wattle Utility Services", "Financial Services", "Singapore", "white_glove", 4100, 2600, 96, ["Tallyroot Dispatch", "Tallyroot Assure", "Tallyroot Access"], "Wardloop", 240, 8, [],
     call=(8, "Check-in", ["{J}: What is on the roadmap for next year?",
       "{C}: The risk office's governance roadmap assumes a single vendor for compliance tooling. Wardloop is the incumbent, so every other compliance tool in the field gets questioned.",
       "{J}: Has anyone asked about Tallyroot Assure specifically?", "{C}: Not yet. It will come up when the roadmap goes to the board in February."]),
     expect="yellow", brief=["Wardloop compliance reporting update (replace, grow; Assure)"], should_fire=["R-02", "R-12"],
     note="Owns Tallyroot Assure, runs Wardloop, customer describes a single-vendor roadmap: the brief's risk line in the customer's own words.")
acct("Monsoon Air Conditioning", "Logistics", "India", "scale", 800, 650, 92, ["Tallyroot Dispatch"], "Wrenchly", 100, 7, [],
     call=(4, "Check-in", ["{J}: Your renewal is in the new year. Anything I should know?",
       "{C}: Wrenchly sent our COO a checklist of questions to ask before renewing a field service tool. He liked the route planning demo, so we are evaluating Wrenchly alongside the renewal.",
       "{J}: What would the decision turn on?", "{C}: Route planning and how much we would have to rebuild."]),
     expect="orange", brief=["Wrenchly route planning is now generally available (replace; Dispatch)"], should_fire=["R-01", "R-09", "R-12"], renewal_opp=False,
     note="Customer is evaluating Wrenchly and describes the route planning release the brief reports; renewal 100 days away with no renewal motion.")
acct("Lotus Pond Appliance Repair", "Retail", "Thailand", "scale", 600, 480, 90, ["Tallyroot Dispatch"], "Wrenchly", 220, 7, [T(28, HOW, 0, 0), T(12, HOW, 1, 0)],
     call=(7, "Check-in", ["{J}: You raised two questions about scoping. Is that settled?",
       "{C}: Partly. One of our admins is trialling Wrenchly because its route planner looked easier than our crew groups.",
       "{J}: What is the trial meant to decide?", "{C}: Whether we move the repair crews over. Nothing decided."]),
     expect="yellow", brief=["Wrenchly route planning is now generally available (replace; Dispatch)"], should_fire=["R-01", "R-12"],
     note="Customer is trialling Wrenchly for the reason the card describes.")
acct("Cedar Row Property Services", "Legal", "New Zealand", "white_glove", 950, 700, 94, ["Tallyroot Dispatch", "Tallyroot Access"], "Wrenchly", 230, 8, [],
     call=(10, "Check-in", ["{J}: Anything from the leadership meeting?",
       "{C}: The directors asked whether Wrenchly can just do the field crews too, since we already pay for Corvane Max. I said I would look at it properly before the summer.",
       "{J}: What would looking at it properly involve?", "{C}: A comparison for the managing director. No date yet."]),
     expect="yellow", brief=["Wrenchly route planning is now generally available (replace; Dispatch)"], should_fire=["R-01", "R-02"],
     note="Customer names Wrenchly and Corvane Max. The brief item supports the risk signal as preparation; the customer's words, not the card, are the evidence.")
acct("Bluebell Elevator Services", "Aerospace", "Australia", "white_glove", 2300, 1700, 95, ["Tallyroot Dispatch", "Tallyroot Access"], "Keypost ID", 210, 8, [],
     call=(11, "Check-in", ["{J}: How is the customer portal work going?",
       "{C}: We are looking at whether Keypost ID's booking page could replace Tallyroot Access for our customers. The customer service team already runs Keypost ID.",
       "{J}: Is that an evaluation or an idea?", "{C}: An evaluation. They have a pilot with forty customers."]),
     expect="yellow", brief=["Keypost ID online booking update (risk line; Access)"], should_fire=["R-01"],
     note="The brief files the Keypost ID online booking update as a risk line. This customer is evaluating Keypost ID as a replacement for a product they own: the customer's words are the evidence, the brief line is preparation.")
acct("Heron Lake Water Services", "Education", "Australia", "white_glove", 3800, 2400, 94, ["Tallyroot Dispatch"], "Wardloop", 200, 8,
     [T(68, SEC, 0, 0), T(45, SEC, 1, 1), T(23, SEC, 2, 0)],
     call=(13, "Check-in", ["{J}: How are the divisions getting on?",
       "{C}: The metering division is evaluating Wardloop for its own field teams because of the compliance reporting. Head office would rather keep one platform.",
       "{J}: Who decides?", "{C}: The metering division's general manager, by March."]),
     expect="yellow", brief=["Wardloop compliance reporting update (replace, grow; Assure)"], should_fire=["R-01", "R-12", "E-03"],
     note="Both at once: a division is evaluating Wardloop, and three audit tickets with no Tallyroot Assure. Risk comes first; the expansion evidence is noted, not led with.")
acct("Thistle Down Cleaning", "Manufacturing", "India", "scale", 500, 420, 91, ["Tallyroot Dispatch"], "Wrenchly", 190, 7,
     [T(60, SEC, 0, 0), T(38, SEC, 1, 1), T(16, SEC, 2, 0), T(3, HOW, 0, 0, "P1", True)],
     expect="yellow", brief=["Wrenchly route planning is now generally available (replace; Dispatch)"], should_fire=[], gated=["E-03"],
     note="Three audit tickets and no Tallyroot Assure, but an open P1: the expansion gate must hold it back.")

# ---- controls: the brief should change nothing ----
acct("Harbour Mist Pest Control", "Insurance", "Singapore", "scale", 650, 520, 93, ["Tallyroot Dispatch", "Tallyroot Assure"], "Cindervale Safety", 260, 6, [],
     expect="green", brief=["Keypost ID online booking update (risk line; Access), on a vendor this account does not list: not matched"], should_fire=["R-08"],
     note="Owns Tallyroot Assure, runs Cindervale (no item in this week's brief), an NPS of 6 and no customer words. A weak signal and no matching news must not make a yellow account.")
acct("Juniper Ridge Fire Protection", "Life Sciences", "Australia", "white_glove", 2900, 1900, 96, ["Tallyroot Dispatch", "Tallyroot Assure"], "Wardloop", 270, 9, [],
     call=(14, "Check-in", ["{J}: Does the Wardloop compliance work touch the field crews?",
       "{C}: No. We use Wardloop on the office estate only. The field crews stay on Tallyroot Assure, that was settled last year.", "{J}: Good, thank you."]),
     expect="green", brief=["Wardloop compliance reporting update (replace, grow; Assure)"], should_fire=[],
     note="Runs Wardloop, but the customer says it is for the office estate only: coexisting.")
acct("Opal Coast Pool Services", "Hospitality", "Australia", "scale", 380, 300, 92, ["Tallyroot Dispatch", "Tallyroot Access"], "Keypost ID", 300, 9, [],
     expect="green", brief=["Keypost ID online booking update (risk line; Access)"], should_fire=[], note="Owns Tallyroot Access, runs Keypost ID, nothing else. The Keypost ID line is a light check-in at most.")
acct("Marlin Deep Marine Services", "Agriculture", "New Zealand", "scale", 210, 180, 90, ["Tallyroot Dispatch"], "Cindervale Safety", 280, 8, [],
     expect="green", brief=[], should_fire=[], note="Owns nothing Cindervale competes with, and this week's brief has no Cindervale item: the brief changes nothing here.")
acct("Sandalwood Garden Care", "Professional Services", "Singapore", "scale", 320, 250, 92, ["Tallyroot Dispatch"], "Wardloop", 290, 8, [],
     expect="green", brief=["Wardloop compliance reporting update (replace, grow; Assure)"], should_fire=[], note="Runs Wardloop, no Tallyroot Assure, no tickets, no customer words: no expansion signal from news alone.")
acct("Tamarind Heating", "Healthcare", "Malaysia", "white_glove", 1600, 1200, 95, ["Tallyroot Dispatch"], "Keypost ID", 310, 8,
     [T(20, PW, 0, 0), T(19, PW, 1, 0), T(19, PW, 2, 0), T(18, PW, 3, 0), T(18, PW, 4, 0), T(17, PW, 5, 0), T(60, PW, 6, 1)],
     expect="green", brief=["Keypost ID online booking update (risk line; Access)"], should_fire=["E-02"],
     note="Seven booking tickets, but six fall in one week from one person: one incident, not a pattern. Not enough for an expansion status.")

NOTES = ["Went through the dispatch board with the service manager; no open questions.", "Reviewed open tickets with the operations team; each has an owner.",
         "Talked through next quarter's crew intake and the timesheet export.", "Checked in after the last release; the job list loads faster for the crews.",
         "Agreed the date of the next quarterly review."]
FIRST = ["Aiko", "Ben", "Chloe", "Dev", "Elena", "Farid", "Grace", "Hemi", "Isla", "Jun", "Kavya", "Liam", "Mei", "Nikhil", "Olive", "Pita", "Qing", "Rosa", "Sione", "Tara", "Uma", "Viktor", "Wei", "Yara"]
LAST = ["Tan", "Walker", "Nguyen", "Sharma", "Costa", "Rahman", "Ong", "Tipene", "Murray", "Park", "Iyer", "Fraser", "Chen", "Menon", "Harris", "Ropata", "Zhou", "Silva", "Tuilagi", "Bose", "Reddy", "Novak", "Lau", "Haddad"]
PRICE = {"Tallyroot Dispatch": 60, "Tallyroot Access": 24, "Tallyroot Assure": 40}
CHANNEL = {"Japan": ("partner_led", "Aoba Systems Trading (fictional)"), "South Korea": ("distributor", "Hanbit Seat Partners (fictional)"), "Thailand": ("", "")}
PARTNER_COUNTRIES = {"India": ("partner_led", "Deccan Field Systems (fictional)"), "Indonesia": ("partner_led", "Nusantara Seat Partners (fictional)")}

def rows(path): return list(csv.DictReader(open(path, newline="", encoding="utf-8")))
def slug(name): return "".join(c for c in name.lower() if c.isalnum())

def main():
    sys.path.insert(0, str(ROOT / "scripts"))
    from common import require_demo
    require_demo("scripts/generate_brief_pack.py")      # it builds on data/inbox: in a real company's copy that is the CSM's own export
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data/inbox_brief_pack"
    out = out if out.is_absolute() else ROOT / out
    if out.resolve() == BASE.resolve(): sys.exit("refusing to write into data/inbox: the stored example runs depend on it")
    if out.exists(): shutil.rmtree(out)
    shutil.copytree(BASE, out)
    files = {k: rows(out / k) for k in ["salesforce/accounts.csv", "salesforce/contacts.csv", "salesforce/subscriptions.csv", "salesforce/opportunities.csv",
             "gainsight/company.csv", "gainsight/timeline.csv", "gainsight/success_plans.csv", "telemetry/seat_counts.csv", "telemetry/feature_usage.csv", "tickets/cases.csv", "transcripts/index.csv"]}
    tpl_gs = next(r for r in files["gainsight/company.csv"] if r["SFDC_Account_Id"] == "001TR00120000DUMMY")
    tpl_feat = [r for r in files["telemetry/feature_usage.csv"] if r["account_id"] == "001TR00120000DUMMY"]
    snaps = sorted({r["snapshot_date"] for r in files["telemetry/seat_counts.csv"]})
    case_n, call_n, key = 49000, 9500, []
    for n, (a, k) in enumerate(P, start=101):
        name, industry, country, segment, employees, licensed, pct, owned, tools, to_end, nps, tickets = a
        aid, gsid, dom = f"001TR{n:04d}0000DUMMY", f"1P02GS{n:04d}", f"{slug(name)}.example"
        channel, partner = {**CHANNEL, **PARTNER_COUNTRIES}.get(country, ("direct", ""))
        arr = sum(PRICE[p] * licensed for p in owned)
        end = TODAY + timedelta(days=to_end); start = end - timedelta(days=365)
        files["salesforce/accounts.csv"].append({"Id": aid, "Name": name, "Type": "Customer", "Industry": industry, "BillingCountry": country, "Website": f"https://www.{dom}",
            "NumberOfEmployees": employees, "OwnerName": "Dana Whitlock (AE)", "ParentId": "", "Segment__c": segment, "ARR__c": arr, "CurrencyIsoCode": "USD",
            "Contract_Start_Date__c": start.isoformat(), "Contract_End_Date__c": end.isoformat(), "Contract_Term_Months__c": 12, "Auto_Renew__c": "false",
            "Competitors__c": tools, "Channel_Model__c": channel, "Partner_Name__c": partner, "Contract_Year__c": 1})
        i = n - 101
        people = [(FIRST[i], LAST[i], "Service Manager", "Champion"), (FIRST[(i + 7) % 24], LAST[(i + 11) % 24], "Operations Director", "Economic Buyer"),
                  (FIRST[(i + 13) % 24], LAST[(i + 5) % 24], "Health and Safety Lead" if "Tallyroot Assure" not in owned or segment == "white_glove" else "Dispatch Administrator", "Admin")]
        emails = []
        for j, (fn, ln, title, role) in enumerate(people):
            emails.append(f"{fn.lower()}.{ln.lower()}@{dom}")
            files["salesforce/contacts.csv"].append({"Id": f"003TR{n:04d}{j}CONTACT", "AccountId": aid, "FirstName": fn, "LastName": ln, "Title": title, "Email": emails[-1],
                "Role__c": role, "Status__c": "Active", "LastActivityDate": d(6 + j * 9)})
        for p in owned:
            files["salesforce/subscriptions.csv"].append({"Id": f"SUB-{n}-{p.split()[-1].upper()[:3]}", "AccountId": aid, "Product": p, "Quantity": licensed, "Unit": "seat",
                "StartDate": start.isoformat(), "EndDate": end.isoformat(), "ARR": PRICE[p] * licensed})
        if k.get("renewal_opp", True) and to_end <= 180:
            files["salesforce/opportunities.csv"].append({"Id": f"006TR{n}REN", "AccountId": aid, "Name": f"{name} renewal", "Type": "Renewal", "StageName": "Proposal",
                "Amount": arr, "CloseDate": end.isoformat(), "ForecastCategory": "Pipeline", "LastActivityDate": d(5)})
        activated = round(licensed * pct / 100)
        g = dict(tpl_gs); touch = d(k["call"][0]) if k.get("call") else d(9)
        g.update({"Gsid": gsid, "SFDC_Account_Id": aid, "Name": name, "Lifecycle_Stage": "Adopting", "Overall_Health_Score": 84, "Health_Label": "Green", "Engagement_Score": 82,
                  "NPS": nps, "Last_Touch_Date": touch, "Next_Renewal_Date": end.isoformat(), "Offer__gc": "Tallyroot Dispatch", "Web_App_Seats__gc": round(activated * 0.7),
                  "Mobile_App_Seats__gc": activated - round(activated * 0.7), "Partner_Installer__gc": partner})
        files["gainsight/company.csv"].append(g)
        files["gainsight/timeline.csv"].append({"Activity_Id": f"ACT-P{n}", "Company_Gsid": gsid, "Type": "Call" if k.get("call") else "Email", "Subject": "Regular check-in",
            "Activity_Date": touch, "Author": "Sam Rivera", "Notes": NOTES[n % len(NOTES)]})
        if segment == "white_glove":
            files["gainsight/success_plans.csv"].append({"Plan_Id": f"SP-P{n}", "Company_Gsid": gsid, "Objective": "Self-serve onboarding for every new starter",
                "Metric": "Share of new field users activated in their first week", "Baseline": "40%", "Target": "90%", "Due_Date": d(-120), "Status": "On Track"})
        for s, snap in enumerate(snaps):                       # gentle growth to today's count, so no adoption trigger is seeded by accident
            e = activated - (len(snaps) - 1 - s) * max(1, activated // 400); act = round(e * 0.93); desk = round(e * 0.7); mobile = round(e * 0.2)
            files["telemetry/seat_counts.csv"].append({"snapshot_date": snap, "account_id": aid, "licensed_seats": licensed, "activated_seats": e,
                "active_30d_seats": act, "web_app": desk, "mobile_app": e - desk})
        for f in tpl_feat:
            r = dict(f); r["account_id"] = aid; r["in_use"], r["events_30d"] = ("true", max(40, int(f["events_30d"] or 0) or activated // 3)); files["telemetry/feature_usage.csv"].append(r)
        for (days, pool, idx, who, pr, open_) in tickets:
            case_n += 1; subj = pool[idx % len(pool)] if pr != "P1" else "Crews not logging in after a server change"
            files["tickets/cases.csv"].append({"CaseNumber": case_n, "AccountId": aid, "CreatedDate": d(days), "ClosedDate": "" if open_ else d(max(days - 3, 0)), "Priority": pr,
                "Status": "Open" if open_ else "Closed", "Product": "Tallyroot Dispatch", "Subject": subj,
                "Description": f"{BODY.get(subj, 'More detail to follow from the caller.')} Raised by the service desk at {name}.", "ContactEmail": emails[who]})
        if k.get("call"):
            call_n += 1; days, title, lines = k["call"]; who = f"{people[0][0]} {people[0][1]} (Customer)"
            (out / "transcripts" / f"call-{call_n}.txt").write_text("\n".join(l.replace("{C}", who).replace("{J}", "CSM (Tallyroot)") for l in lines) + "\n", encoding="utf-8")
            files["transcripts/index.csv"].append({"call_id": f"call-{call_n}", "account_id": aid, "date": d(days), "title": title, "attendees": f"{emails[0]}; csm@tallyroot.example", "language": "en"})
        key.append({"account_id": aid, "account": name, "segment": segment, "country": country, "channel": channel or "unknown", "products_owned": owned, "runs_alongside": tools,
                    "activated_pct_of_licensed": pct, "built_to_show": k["expect"], "brief_items_in_play": k["brief"], "should_fire": k["should_fire"],
                    "should_be_gated": k.get("gated", []), "why": k["note"]})
    for rel, rs in files.items():
        with open(out / rel, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rs[0].keys())); w.writeheader(); w.writerows(rs)
    (out / "brief").mkdir(exist_ok=True); shutil.copy(SNAPSHOT, out / "brief/week.json")
    (ROOT / "data/dummy/BRIEF_PACK.json").write_text(json.dumps({"generated_for": TODAY.isoformat(), "brief_week": "2026-11-09",
        "note": "All data is fictional. 'built_to_show' is the designer's intent for the four-state health status, not a measured result.", "accounts": key}, indent=1) + "\n", encoding="utf-8")
    by = {}
    for x in key: by[x["built_to_show"]] = by.get(x["built_to_show"], 0) + 1
    print(f"{len(key)} pack accounts added to a copy of the inbox at {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}: {by}")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Customer languages (beta): Traditional Chinese for Taiwan and Japanese drafts, and the English-only checks that must not pass them silently.

Built on the verifier's seeded clean draft (evals/verifier/build_cases.py c01) in a temp folder. The bodies below are test fixtures that
exercise the checks; they are not drafts the pack would send and not samples of the drafter's writing.
Run: python3 tests/test_languages.py   (needs data/accounts and data/metrics, as test_drafts.py does; writes only to a temp folder)
"""
import copy, json, re, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "evals")); sys.path.insert(0, str(ROOT / "evals/verifier"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import languages as L, draft_lib, build_cases, send_checks, setup_interview as si

# ---- the language module
check("normalise: names, codes and native names map to the supported codes",
      [L.normalise(x) for x in ("ja", "Japanese", "日本語", "zh-TW", "Traditional Chinese (Taiwan)", "繁體中文", "English", "")] == ["ja", "ja", "ja", "zh-TW", "zh-TW", "zh-TW", "en", ""])
check("normalise: Simplified Chinese and other languages are not supported (None), never converted",
      all(L.normalise(x) is None for x in ("Simplified Chinese", "zh-CN", "zh-Hans", "French", "Korean")))
check("char_count counts characters without spaces and folds full-width digits", L.char_count("あ い　う 12") == 5 and draft_lib.nums("２０２６年１１月") == {"2026", "11"})
check("month_numbers: an English fact date gives the month number a Japanese or Chinese date writes", L.month_numbers("expires on 23 November 2026") == {"11"})
check("phrase_hits matches wherever the phrase sits (no word boundaries in these languages)", L.phrase_hits("特別価格のご案内", ["価格"]) == ["価格"])

# ---- config: starter lists exist, are marked unreviewed, and carry caps
cfg0 = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
lg = cfg0["drafts"]["languages"]
check("config: zh-TW and ja have banned and pressure lists, caps and reviewed_by_csm false (nobody has reviewed the starter lists)",
      all(lg[c]["banned_phrases"] and lg[c]["pressure_phrases"] and lg[c]["max_chars"]["scale"] and lg[c]["max_chars"]["white_glove"] and lg[c]["reviewed_by_csm"] is False for c in ("zh-TW", "ja")))
check("config: the banned lists cover price, discount, roadmap and guarantee in each language",
      all(any(x in " ".join(lg["zh-TW"]["banned_phrases"]) for x in ws) for ws in (("折扣",), ("價格",), ("路線圖",), ("保證",)))
      and all(any(x in " ".join(lg["ja"]["banned_phrases"]) for x in ws) for ws in (("割引",), ("価格",), ("ロードマップ",), ("保証",))))
for code in ("zh-TW", "ja"):
    g = (ROOT / "docs/languages" / f"{code}.md").read_text(encoding="utf-8")
    check(f"the {code} guide exists, says it is beta and has a stock-phrase section", "BETA" in g and "## Stock phrases" in g and "Examples of register (do not copy)" in g)

# ---- fixture: the clean seeded draft and its fact sheet
work = Path(tempfile.mkdtemp()); files = build_cases.build(work / "v")
clean = next(p for p in files if "c01" in p.name); H, EN_BODY = draft_lib.parse_draft(clean); AID = H["account_id"]; DIR = clean.parent
REAL_COMPANY, REAL_LOAD = draft_lib.company, draft_lib.load_json
def cfg_with(customer=("en", "zh-TW", "ja"), view="with_english_check", reviewed=True, drop=None):
    c = copy.deepcopy(REAL_COMPANY()); c["languages"] = {"customer": list(customer), "draft_view": view}
    for k in ("zh-TW", "ja"): c["drafts"]["languages"][k]["reviewed_by_csm"] = reviewed
    if drop: c["drafts"]["languages"].pop(drop, None)
    return c
CONTACT_LANG = {"v": None}
def fake_load(path, *a, **k):
    d = REAL_LOAD(path, *a, **k)
    if isinstance(d, dict) and str(path).startswith("data/accounts/") and CONTACT_LANG["v"]:
        d = copy.deepcopy(d)
        for c in d.get("contacts") or []:
            if (c.get("email") or "").lower() == H["to"].lower(): c["language"] = CONTACT_LANG["v"]
    return d
def setup(cfg, contact_language="ja"):
    draft_lib.company = lambda: cfg; draft_lib.load_json = fake_load; CONTACT_LANG["v"] = contact_language
def teardown(): draft_lib.company = REAL_COMPANY; draft_lib.load_json = REAL_LOAD; CONTACT_LANG["v"] = None

PLAN_BASE = "## Playbook suggestion\nfollow the reconnect steps\n## My read of the account\nconnection expires soon; internal: not available; brief: not available; profile: not available\n## Sources weighed\nfact sheet\nDecision: adapted, shorter\n"
EN_CHECK = "## English check version\nThe accounting-sync connection expires on 23 November 2026. If it lapses, invoices stop reaching your accounting system until it is reconnected. Could you tell me once it is renewed, or if you would like help?\n"
URL = "https://learn.tallyroot.example/guides/reconnect-accounting-sync"
JA = (f"Aiko様\n\nいつもお世話になっております。Tallyrootの Sam Rivera です。\n\nDriftwood HeatingのTallyroot Dispatchにおける会計連携の接続は、2026年11月23日に期限を迎えます。"
      f"接続が切れると、Tallyroot Dispatchで発行された請求書が、再接続されるまで会計システムに届かなくなります。\n\n再接続は連携設定から数分で完了しますが、会計システムの管理者ログインが必要です。手順はこちらです：{URL}\n\n"
      "更新が完了しましたら、またはご支援が必要でしたら、お知らせください。\n\nSam Rivera\nCustomer Success, Tallyroot\n")
ZH = (f"Aiko 您好，\n\nDriftwood Heating 在 Tallyroot Dispatch 的會計同步連線將於 2026 年 11 月 23 日到期。若連線中斷，在 Tallyroot Dispatch 開立的發票將無法送到貴公司的會計系統，直到重新連線為止。\n\n"
      f"重新連線只需幾分鐘，在整合設定中操作，並需要會計系統的管理員登入。步驟說明在這裡：{URL}\n\n連線更新後，或需要協助時，煩請告訴我一聲。\n\nSam Rivera\nCustomer Success, Tallyroot\n")
n = [0]
def make(lang, body, plan=EN_CHECK, **hdr):
    n[0] += 1; h = dict(H); h.update({"language": lang, "subject": hdr.pop("subject", "會計同步連線將於 2026 年 11 月 23 日到期" if lang == "zh-TW" else "会計連携の接続期限は2026年11月23日です"),
                                       "message_class": hdr.pop("message_class", f"accounting-sync-renewal/v1/{lang}")}); h.update(hdr)
    p = DIR / f"{AID}-lang{n[0]}.md"; p.write_text("```json\n" + json.dumps(h, ensure_ascii=False, indent=2) + "\n```\n---\n" + body, encoding="utf-8")
    (DIR / f"{AID}.plan.md").write_text(PLAN_BASE + (plan or ""), encoding="utf-8"); return p
def res(p):
    r = draft_lib.check_draft(p); by = {}
    for c in r["checks"]: by.setdefault(c["check"].split()[0], []).append(c)
    return r, by
def fails_of(by): return sorted(k for k, v in by.items() if any(c["result"] == "fail" for c in v))
def warns_of(by): return sorted(k for k, v in by.items() if any(c["result"] == "warn" for c in v))
def detail(by, k): return " | ".join(c["detail"] for c in by.get(k, []))

try:
    # ---- English is unchanged by the language work
    setup(cfg_with(), None); r, by = res(clean)
    check("English: the seeded clean draft still has no fail and no warning with languages turned on", not fails_of(by) and not warns_of(by), (fails_of(by), warns_of(by)))
    check("English: none of the language checks (D28, D29, D30, D31) appears on an English draft", not [k for k in by if k in ("D28", "D29", "D29b", "D29c", "D29d", "D30", "D31", "D11L", "D27c")])

    # ---- a clean draft in each language
    for lang, body in (("ja", JA), ("zh-TW", ZH)):
        setup(cfg_with(), lang); r, by = res(make(lang, body))
        check(f"{lang}: a clean draft with reviewed lists has no fail", not fails_of(by), (fails_of(by), {k: detail(by, k) for k in fails_of(by)}))
        check(f"{lang}: D28 always warns that the English-only checks did not run (the verifier must read for them)", "D28" in warns_of(by) and "not assessed" in detail(by, "D28"))
        check(f"{lang}: D6 passes: the month number in a Chinese or Japanese date is the fact's month, not a new figure", all(c["result"] == "ok" for c in by["D6"]), detail(by, "D6"))
        check(f"{lang}: D16 is counted in characters", any("characters" in c["check"] for c in by["D16"]))
        setup(cfg_with(reviewed=False), lang); r, by = res(make(lang, body))
        check(f"{lang}: unreviewed starter lists warn (D11L) and say nothing in this language is sent on its own", "D11L" in warns_of(by) and "nobody has reviewed" in detail(by, "D11L") and not fails_of(by), (fails_of(by), warns_of(by)))

    # ---- banned and pressure wording is found in the language (the English lists cannot see it)
    setup(cfg_with(), "ja")
    for label, body, code in (("ja banned (割引)", JA.replace("お知らせください。", "割引のご案内もお知らせください。"), "D11"), ("ja banned (ロードマップ)", JA.replace("お知らせください。", "ロードマップもお知らせください。"), "D11"),
                              ("ja pressure (今すぐ)", JA.replace("更新が完了しましたら", "今すぐ更新が完了しましたら"), "D12")):
        r, by = res(make("ja", body)); check(f"{label} fails {code}", code in fails_of(by), fails_of(by))
    setup(cfg_with(), "zh-TW")
    for label, body, code in (("zh-TW banned (折扣)", ZH.replace("煩請告訴我一聲。", "也有折扣，煩請告訴我一聲。"), "D11"), ("zh-TW banned (路線圖)", ZH.replace("煩請告訴我一聲。", "也有路線圖，煩請告訴我一聲。"), "D11"),
                              ("zh-TW pressure (限時)", ZH.replace("重新連線只需", "限時重新連線只需"), "D12")):
        r, by = res(make("zh-TW", body, subject="會計同步連線將於 2026 年 11 月 23 日到期")); check(f"{label} fails {code}", code in fails_of(by), fails_of(by))
    setup(cfg_with(), "ja"); r, by = res(make("ja", JA.replace("お知らせください。", "SLAもお知らせください。")))
    check("the English lists still apply to English words inside a Japanese draft (SLA)", "D11" in fails_of(by), fails_of(by))
    setup(cfg_with(drop="ja"), "ja"); r, by = res(make("ja", JA))
    check("a language with no list is not passed: D11L and D16 fail with 'not assessed'", "D11L" in fails_of(by) and "D16" in fails_of(by) and "not assessed" in detail(by, "D11L") and "not assessed" in detail(by, "D16"), (fails_of(by)))

    # ---- length is characters: a long Japanese body that split() would count as a handful of words fails D16
    setup(cfg_with(), "ja"); long_body = JA.replace("お知らせください。", "お知らせください。" + "ご不明な点がございましたら、ご都合のよい時にお知らせください。" * 12)
    r, by = res(make("ja", long_body)); check("ja: a body far over the character cap fails D16 (the English word count would not have noticed)", "D16" in fails_of(by) and len(long_body.split()) < 40, (fails_of(by), len(long_body.split())))

    # ---- figures
    r, by = res(make("ja", JA.replace("2026年11月23日", "2026年12月5日"))); check("ja: a date that is not on the fact sheet fails D6", "D6" in fails_of(by), fails_of(by))
    r, by = res(make("ja", JA.replace("2026年11月23日", "２０２６年１１月２３日"))); check("ja: full-width digits are read as the same digits (D6 passes)", "D6" not in fails_of(by), detail(by, "D6"))

    # ---- D29: language is supported, on, matches the contact, and matches the class
    r, by = res(make("fr", JA)); check("D29: an unsupported language code fails", "D29" in fails_of(by) and "Simplified Chinese is not supported" in detail(by, "D29"), detail(by, "D29"))
    r, by = res(make("zh-CN", ZH)); check("D29: Simplified Chinese (zh-CN) fails", "D29" in fails_of(by))
    setup(cfg_with(customer=("en",)), "ja"); r, by = res(make("ja", JA)); check("D29b: a language not turned on at set-up fails", "D29b" in fails_of(by), fails_of(by))
    setup(cfg_with(), "zh-TW"); r, by = res(make("ja", JA)); check("D29c: a draft in a language the contact is not recorded as reading fails", "D29c" in fails_of(by) and "zh-TW" in detail(by, "D29c"), detail(by, "D29c"))
    setup(cfg_with(), None); r, by = res(make("ja", JA)); check("D29c: no language on record for the contact warns (the CSM confirms it), never passes silently", "D29c" in warns_of(by) and "not confirmed" in detail(by, "D29c"), detail(by, "D29c"))
    setup(cfg_with(), "French"); r, by = res(make("ja", JA)); check("D29c: a recorded language the pack does not support warns", "D29c" in warns_of(by), detail(by, "D29c"))
    setup(cfg_with(), "ja"); r, by = res(make("ja", JA, message_class="accounting-sync-renewal/v1/en")); check("D29d: a message_class that ends /en on a Japanese draft fails (classes are graduated per language)", "D29d" in fails_of(by), detail(by, "D29d"))

    # ---- decks, and the English check version
    r, by = res(make("ja", JA, deck="decks/none.deck.json")); check("D30: a deck on a draft in another language fails (decks are English only)", "D30" in fails_of(by), fails_of(by))
    r, by = res(make("ja", JA, plan="")); check("D31: with the English check version chosen, a plan without it fails", "D31" in fails_of(by), fails_of(by))
    r, by = res(make("ja", JA, plan="## English check version\nshort\n")); check("D31: a token English check version fails", "D31" in fails_of(by))
    setup(cfg_with(view="language_only"), "ja"); r, by = res(make("ja", JA, plan="")); check("D31: 'language only' needs no English version", "D31" not in fails_of(by) and not fails_of(by), fails_of(by))
    setup(cfg_with(view="bilingual"), "ja"); r, by = res(make("ja", JA, plan=""))
    check("D31: 'both languages' fails a Japanese-only email", "D31" in fails_of(by), fails_of(by))
    both = JA.rstrip().rsplit("Sam Rivera", 1)[0] + EN_CHECK.split("\n", 1)[1] + "\nSam Rivera\nCustomer Success, Tallyroot\n"
    r, by = res(make("ja", both, plan="")); check("D31: 'both languages' passes an email that carries Japanese then English, within the longer cap", "D31" not in fails_of(by) and "D16" not in fails_of(by), (fails_of(by), detail(by, "D16")))

    # ---- D27c: copying the guide's examples fails, stock phrases do not
    setup(cfg_with(), "zh-TW")
    r, by = res(make("zh-TW", ZH.replace("煩請告訴我一聲。", "想先確認一下目前的使用情況。")))
    check("D27c: twelve or more characters copied from the guide's examples fail", "D27c" in fails_of(by), fails_of(by))
    r, by = res(make("zh-TW", ZH.replace("煩請告訴我一聲。", "若有任何問題，歡迎隨時與我聯繫。")))
    check("D27c: a stock phrase from the guide's reusable section does not fail", "D27c" not in fails_of(by) and not fails_of(by), (fails_of(by), detail(by, "D27c")))

    # ---- fact sheet carries the recorded language
    setup(cfg_with(), "ja"); sheet = draft_lib.fact_sheet(AID)
    cf = [f for f in sheet["facts"] if f["kind"] == "contact" and (f.get("email") or "").lower() == H["to"].lower()][0]
    check("fact sheet: the recipient's contact fact says 'language on record' with the supported language", cf.get("language") == "ja" and "language on record: Japanese (ja)" in cf["text"], cf)

    # ---- send gate: a message in another language is always held (R9) and an English one is not
    setup(cfg_with(), "ja"); jp = make("ja", JA)
    req = Path(str(jp)[:-3] + ".send_request.json"); req.write_text(json.dumps(draft_lib.send_request(*draft_lib.parse_draft(jp)), indent=1), encoding="utf-8")
    sc = send_checks.check(req); r9 = next((c for c in sc["checks"] if c["id"] == "R9"), None)
    check("send_checks: R9 flags a message in another language, so it is held for the CSM", r9 and r9["result"] == "flag" and "beta" in r9["reason"], r9)
    ereq = Path(str(clean)[:-3] + ".send_request.json"); ereq.write_text(json.dumps(draft_lib.send_request(*draft_lib.parse_draft(clean)), indent=1), encoding="utf-8")
    er9 = next((c for c in send_checks.check(ereq)["checks"] if c["id"] == "R9"), None)
    check("send_checks: R9 is ok for an English message", er9 and er9["result"] == "ok", er9)
finally:
    teardown()

# ---- ingest and the data contract carry the contact's language
con = json.loads((ROOT / "config/data_contract.json").read_text(encoding="utf-8"))
lf = con["sources"]["contact"]["fields"].get("language")
check("data contract: the contacts export may carry a Language column (useful, sparse allowed)", lf and lf["need"] == "useful" and lf.get("sparse_ok") and "Preferred Language" in lf["aliases"], lf)
check("ingest: a contact's language is kept on the account record only when the export has one", '**({"language": c["language"]} if c.get("language") else {})' in (ROOT / "scripts/ingest.py").read_text(encoding="utf-8"))

# ---- set-up: the two questions and their answers
q = {x["id"]: x for x in si.QUESTIONS}; ids = [x["id"] for x in si.QUESTIONS]
check("set-up asks customer_languages and draft_view right after the customer countries; both optional", ids.index("customer_languages") == ids.index("customer_countries") + 1 and ids.index("draft_view") == ids.index("customer_languages") + 1 and q["customer_languages"]["optional"] and q["draft_view"]["optional"])
check("set-up: the question says beta and that language is set per contact and confirmed, not guessed from the country", "beta" in q["customer_languages"]["why"].lower() and "never guessed" in q["customer_languages"]["why"])
pl = q["customer_languages"]["parse"]
check("set-up: languages parse (names, codes, skip) and Simplified Chinese or French is refused with a plain reason",
      pl("Japanese, Traditional Chinese (Taiwan)", {}) == ["ja", "zh-TW"] and pl("skip", {}) == [] and pl("English", {}) == [])
for bad in ("Simplified Chinese", "French"):
    try: pl(bad, {}); ok = False
    except si.Bad as e: ok = "not a language the pack writes yet" in str(e)
    check(f"set-up: '{bad}' is refused", ok)
pv = q["draft_view"]["parse"]
check("set-up: draft view parses 'language only', 'with English' and 'both'", pv("just the language", {}) == "language_only" and pv("with English", {}) == "with_english_check" and pv("both", {}) == "bilingual" and pv("bilingual", {}) == "bilingual")
check("set-up: draft_view is not asked when no other language is named, and is asked when one is",
      any(sid == "draft_view" and skip({"customer_languages": []}) and not skip({"customer_languages": ["ja"]}) for sid, skip, _ in si.AUTO["customer_languages"]))
out = si.extra_company_answers({"customer_languages": ["ja", "zh-TW"], "draft_view": "bilingual"})
check("set-up: the answers reach config/company.json as languages.customer (English always on) and languages.draft_view", out.get("languages") == {"customer": ["en", "ja", "zh-TW"], "draft_view": "bilingual"}, out)
check("set-up: no other language leaves the config untouched", "languages" not in si.extra_company_answers({"customer_languages": []}))

print("\n" + ("all passed" if not fails else f"{len(fails)} failed"))
sys.exit(1 if fails else 0)

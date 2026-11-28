#!/usr/bin/env python3
"""Time-limited vendor exclusions: both forms of excluded_vendors, the monthly lift, and its effect on brief cards.
Fixture registries only (never the live branch); config is copied to a temp folder when a test writes it.
Run: python3 tests/test_exclusion_lift.py
"""
import contextlib, copy, io, json, re, shutil, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
import brief_match, sync_competitors
from common import company, normalise_brief
cfg = company()
EXCLUDED = {"name": "Ombrix", "since": "2026-11-17", "until": "next_monthly_sweep", "why": "test"}
def reg(last, **over):
    s = {"vendor": "Ombrix", "role": "competitor", "pillar": "field_ops", "url": "u", "kind": "rss", "tier": "watch", "active": True, "last_signal": last, **over}
    return {"sources": [s]}
def with_ex(entries): return {**copy.deepcopy(cfg), "excluded_vendors": entries}

check("config: Ombrix is the time-limited form, the owner's rule in 'why'", cfg["excluded_vendors"][0]["name"] == "Ombrix" and cfg["excluded_vendors"][0]["until"] == "next_monthly_sweep" and cfg["excluded_vendors"][0]["since"] == "2026-11-17")
for form, ex in (("dict", [EXCLUDED]), ("plain", ["Ombrix"]), ("mixed", ["Other", EXCLUDED])):
    c = with_ex(ex)
    check(f"brief_match: {form} form excludes Ombrix, in any case", brief_match.is_excluded("ombrix", c) and brief_match.is_excluded("Ombrix", c) and not brief_match.is_excluded("Keypost ID", c))
check("brief_match: label list works for both forms", brief_match.excluded_label(with_ex(["Other", EXCLUDED])) == ["Other", "Ombrix"])
check("sync_competitors compare: both forms hide Ombrix from group A", all("Ombrix" not in sync_competitors.compare(reg("2026-12-20"), with_ex(e))[1] for e in ([EXCLUDED], ["Ombrix"])))

o = sync_competitors.sweep_outcome
e, last, lifted = o(reg("2026-11-17"), with_ex([EXCLUDED]))[0]
check("sweep: last_signal equal to since stays excluded", not lifted and last == "2026-11-17" and sync_competitors.sweep_line(e, last, lifted) == "Ombrix still excluded: not found again since 2026-11-17.")
e, last, lifted = o(reg("2026-12-03"), with_ex([EXCLUDED]))[0]
check("sweep: a later last_signal lifts it, with the one-line message", lifted and sync_competitors.sweep_line(e, last, lifted) == "Ombrix found again by the monthly sweep (last signal 2026-12-03): exclusion lifted, added to competitors; its brief cards will now show.")
check("sweep: absent from the registry stays excluded", not o({"sources": []}, with_ex([EXCLUDED]))[0][2])
check("sweep: an inactive source, a publication, a platform, a vendor in no pillar or no last_signal does not lift it",
      not o(reg("2026-12-03", active=False), with_ex([EXCLUDED]))[0][2] and not o(reg("2026-12-03", role="publication"), with_ex([EXCLUDED]))[0][2]
      and not o(reg("2026-12-03", role="platform"), with_ex([EXCLUDED]))[0][2] and not o(reg("2026-12-03", pillar="community"), with_ex([EXCLUDED]))[0][2] and not o(reg(None), with_ex([EXCLUDED]))[0][2])
check("sweep: a plain-name entry is permanent, however recent the signal", o(reg("2027-01-01"), with_ex(["Ombrix"])) == [])

# the real write path, in a sandbox copy of config/company.json
def sandbox(ex_entries, registry):
    d = Path(tempfile.mkdtemp(prefix="lift-")); (d / "config").mkdir()
    text = (ROOT / "config/company.json").read_text(encoding="utf-8"); c = json.loads(text)
    m = re.search(r'"excluded_vendors"\s*:\s*', text); _, end = json.JSONDecoder().raw_decode(text, m.end())
    (d / "config/company.json").write_text(text[:m.end()] + json.dumps(ex_entries) + text[end:], encoding="utf-8"); (d / "r.json").write_text(json.dumps(registry), encoding="utf-8")
    return d
def run_main(d, *args):
    real = sync_competitors.ROOT; sync_competitors.ROOT = d
    import common; real_company = sync_competitors.company
    sync_competitors.company = lambda: json.loads((d / "config/company.json").read_text(encoding="utf-8"))
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out: rc = sync_competitors.main(["--registry", str(d / "r.json"), *args])
    finally: sync_competitors.ROOT = real; sync_competitors.company = real_company
    return rc, out.getvalue(), json.loads((d / "config/company.json").read_text(encoding="utf-8"))
for label, last, expect_lift in (("equal to since", "2026-11-17", False), ("later", "2026-12-03", True)):
    d = sandbox([EXCLUDED], reg(last)); before = (d / "config/company.json").read_text(encoding="utf-8")
    rc, out, c = run_main(d, "--check"); line = [l for l in out.splitlines() if "Ombrix" in l and "monthly" in l.lower() or "still excluded" in l]
    check(f"--check ({label}): read-only, and reports what the next monthly run would do", (d / "config/company.json").read_text(encoding="utf-8") == before and any(l.startswith("next monthly run: Ombrix ") for l in out.splitlines()) and (("exclusion lifted" in out) == expect_lift), out[-300:])
    rc, out, c = run_main(d, "--add-pillar-vendors", "--dry-run")
    check(f"--dry-run ({label}): prints the line and writes nothing", (d / "config/company.json").read_text(encoding="utf-8") == before and (("exclusion lifted" in out) == expect_lift) and (("still excluded" in out) != expect_lift), out[-300:])
    rc, out, c = run_main(d, "--add-pillar-vendors")
    names = [x["name"] for x in c["competitors"]]; exn = [x["name"] if isinstance(x, dict) else x for x in c["excluded_vendors"]]
    if expect_lift:
        ombrix = next((x for x in c["competitors"] if x["name"] == "Ombrix"), None)
        check("--add-pillar-vendors (later): Ombrix leaves excluded_vendors and joins competitors in the usual line format", ombrix == {"name": "Ombrix", "aliases": ["Ombrix"], "competes_with": [cfg["core_product"]]} and "Ombrix" not in exn and "Ombrix found again by the monthly sweep (last signal 2026-12-03)" in out, str(ombrix) + out[-300:])
        rc, out, c2 = run_main(d, "--add-pillar-vendors"); check("--add-pillar-vendors: a second run changes nothing", c2 == c and rc == 0)
    else:
        check("--add-pillar-vendors (equal): Ombrix stays excluded and is not a competitor; the file is unchanged", "Ombrix" not in names and "Ombrix" in exn and (d / "config/company.json").read_text(encoding="utf-8") == before and "Ombrix still excluded: not found again since 2026-11-17." in out, out[-300:])
    shutil.rmtree(d, ignore_errors=True)
d = sandbox(["Ombrix"], reg("2027-01-01")); before = (d / "config/company.json").read_text(encoding="utf-8"); rc, out, c = run_main(d, "--add-pillar-vendors")
check("--add-pillar-vendors: a plain-name entry stays excluded for good", "Ombrix" not in [x["name"] for x in c["competitors"]] and c["excluded_vendors"] == ["Ombrix"] and "exclusion lifted" not in out); shutil.rmtree(d, ignore_errors=True)
d = sandbox([EXCLUDED], reg("2026-12-03")); rc, out, c = run_main(d, "--check")
check("--check: the live repo config on this registry would still be read-only and exit with the usual code", rc in (0, 1)); shutil.rmtree(d, ignore_errors=True)

# the brief: once lifted, the vendor's cards reach the accounts that name it
wk = normalise_brief({"week": "2026-11-16", "cards": [{"id": "brief-ombrix-1", "vendor": "Ombrix", "title": "Ombrix card", "tests": ["replace"], "modules": ["Dispatch"]}, {"id": "brief-keypost-1", "vendor": "Keypost ID", "title": "o", "tests": ["reduce"], "modules": ["Access"]}], "risks": [], "wins": []})
acct = {"account_id": "A1", "name": "Acct", "products_owned": [{"product": cfg["core_product"]}], "competitors_present": ["Ombrix"]}
sandbox_dir = sandbox([EXCLUDED], reg("2026-12-03")); rc, out, lifted_cfg = run_main(sandbox_dir, "--add-pillar-vendors"); shutil.rmtree(sandbox_dir, ignore_errors=True)
held_cfg = with_ex([EXCLUDED])
check("brief matcher: while excluded, the Ombrix card is left out and no account gets it", [i["vendor"] for i in brief_match.items(wk, held_cfg)] == ["Keypost ID"] and brief_match.matches(acct, held_cfg, wk) == [] and "Ombrix" in brief_match.excluded_line(brief_match.excluded_items(wk, held_cfg)))
ms = brief_match.matches(acct, lifted_cfg, wk)
check("brief matcher: once lifted, the Ombrix card matches the account that names it (R-12) and is no longer left out", [m["card"]["id"] for m in ms] == ["brief-ombrix-1"] and ms[0]["trigger_id"] == "R-12" and not brief_match.excluded_items(wk, lifted_cfg) and [i["vendor"] for i in brief_match.items(wk, lifted_cfg)] == ["Ombrix", "Keypost ID"], str(ms))
check("brief matcher: about() and by_vendor() see the card too once lifted", [c["id"] for c in brief_match.about(acct, lifted_cfg, wk)] == ["brief-ombrix-1"] and "Ombrix" in [v["vendor"] for v in brief_match.by_vendor(lifted_cfg, wk, {"A1": {**acct, "segment": "scale"}})])
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)

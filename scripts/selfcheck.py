#!/usr/bin/env python3
"""A quick check of YOUR set-up, on YOUR exports. It reads and reports; it never changes a file.

Usage: python3 scripts/selfcheck.py [inbox_dir]      (default: the exports folder recorded at set-up, config/adapters.json inbox)

./run_tests.sh checks the pack itself (on the shipped demo). This checks the copy you set up: is the config coherent, can your exports be
read, what each mapped file holds (rows and dates), which checks run with your data and which do not and why, any column used for two
measures, usage data that is stale, the weekly brief's state, whether every playbook renders, and, at the end, what to fix next in plain
words. The exports are profiled in a throwaway copy, so not even the derived files in your folder are rebuilt. Exit 1 when something
blocks a run (no account list, a required column missing), else 0.
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, load_json, company, today, parse_date, reading_date, default_inbox, inbox_setting, telemetry_max_age, cadence_of, brief_for_other_company, read_csv
from common import plural as count_noun
from profile_data import plain_field

DATE_FIELDS = {"telemetry": "snapshot_date", "case": "created", "call": "date", "feature": "as_of", "gs_timeline": "date", "opportunity": "close_date", "invoice": "due_date"}

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    fix, lines = [], []
    say = lines.append
    cfg = company() or {}
    say(f"Self-check of this copy as of {today().isoformat()} (nothing is changed)")
    # ---- config
    say("\nConfig")
    if not cfg: fix.append("config/company.json is missing or not valid JSON: run the set-up (/setup) again"); cfg = {}
    prof = cfg.get("profile"); say(f"  company {cfg.get('company') or 'not set'}, profile {prof or 'not set'}" + (" (the demo: /setup makes it yours)" if prof == "dummy" else ""))
    u = cfg.get("unit") or {}
    say(f"  unit: {u.get('singular') or 'not set'}/{u.get('plural') or 'not set'}, live word {u.get('live_word') or 'not set'}"
        + (f"; usage volume: {(cfg.get('usage') or {}).get('volume_unit')}" if (cfg.get("usage") or {}).get("volume_unit") else ""))
    for k, label in (("company", "the company name"), ("core_product", "the core product")):
        if not cfg.get(k): fix.append(f"{label} is not set in config/company.json: answer it in /setup")
    if not ((cfg.get("csm") or {}).get("timezone")): fix.append("your time zone (csm.timezone) is not set: answer it in /setup")
    seg = cfg.get("segment") or {}
    say(f"  segment rule: {seg.get('rule') or 'top N by revenue (not chosen)'}" + (f" (column {seg.get('column')})" if seg.get("rule") == "column" else ""))
    if prof != "dummy" and "tallyroot.example" in ((cfg.get("csm") or {}).get("email") or ""): fix.append("config/company.json still names the demo address (csm.email): answer it with /setup csm_email")
    try: _ident = str((json.loads((ROOT / "config/csm_identity.json").read_text(encoding="utf-8")) or {}).get("email") or "").strip().lower()
    except (OSError, ValueError): _ident = ""
    _mine = str(((cfg.get("csm") or {}).get("email")) or "").strip().lower()
    if _mine and _mine != _ident: fix.append("the safety guard does not yet trust your address (config/csm_identity.json): run python3 scripts/confirm_csm_email.py yourself in a terminal, once")
    cad = ((cfg.get("adoption") or {}).get("telemetry_cadence")) or None
    qp = (cfg.get("adoption") or {}).get("quiet_periods") or []
    say(f"  usage export cadence: {cad or 'not set'}; quiet periods: {', '.join(q.get('name', '?') for q in qp) if qp else 'none declared'}")
    import pause
    for l_ in (pause.kill_line(), pause.line()):
        if l_: say("  " + l_); fix.append(l_ + (" A person removes state/KILL_SWITCH." if "kill switch" in l_ else " Say /resume to start scans again."))
    # ---- exports
    say("\nExports")
    inbox = (ROOT / args[0]).resolve() if args else default_inbox()
    rel = str(inbox.relative_to(ROOT)) if inbox.is_relative_to(ROOT) else str(inbox)
    say(f"  folder: {rel}" + ("" if args else f" (recorded at set-up: config/adapters.json inbox = {inbox_setting()})"))
    if not inbox.is_dir() or not any(p.is_file() for p in inbox.rglob("*")):
        other = sorted(str(q.parent.relative_to(ROOT)) for q in (ROOT / "data").glob("*/_stack") if q.parent.resolve() != inbox and q.parent.name != "inbox")
        fix.append(f"the exports folder {rel} is missing or empty" + (f"; a stack was built from {', '.join(other)}: if your exports are there, run "
                   f"python3 scripts/setup_stack.py {other[0]} --name <a name> --force once (after set-up it records that folder as yours)" if other else
                   ": put your exports there (/connect), or record the right folder by running /connect again"))
        return finish(lines, fix, blocked=True)
    stack = (inbox / "_stack").read_text(encoding="utf-8").strip() if (inbox / "_stack").is_file() else (load_json("config/adapters.json") or {}).get("stack")
    if not stack or not (ROOT / "config/stacks" / f"{stack}.json").is_file():
        fix.append(f"no stack file says how to read {rel}: run python3 scripts/setup_stack.py {rel} --name <a name> and confirm its guesses (/connect step 5)")
        return finish(lines, fix, blocked=True)
    say(f"  stack: config/stacks/{stack}.json")
    tmp = Path(tempfile.mkdtemp(prefix="selfcheck_"))
    try:
        copy = tmp / inbox.name; shutil.copytree(inbox, copy, ignore=shutil.ignore_patterns("_derived"))
        import profile_data
        try: p = profile_data.profile(copy, stack)
        except SystemExit as e: fix.append(f"the exports could not be read: {e}"); return finish(lines, fix, blocked=True)
        cadence = None
        for s, i in p["sources"].items():
            if not i["present"] or i["file"].endswith("/") or i["file"].endswith(".json"): continue
            rng = ""
            col = ((i["fields"].get(DATE_FIELDS.get(s, "")) or {}).get("column"))
            if col:
                try: _, rows, _ = read_csv(copy / i["file"])
                except OSError: rows = []
                ds = sorted({d for d in (reading_date(r.get(col), today())[0] for r in rows) if d})
                if ds: rng = f", dates {ds[0].isoformat()} to {ds[-1].isoformat()}"
                if s == "telemetry" and ds:
                    cadence = cadence_of([(b - a).days for a, b in zip(ds, ds[1:])])
                    age = (today() - ds[-1]).days; lim, basis = telemetry_max_age(cfg, cadence)
                    if age > lim: fix.append(f"the usage export {i['file']} is {age} days old (newest {ds[-1].isoformat()}), older than {lim} days ({basis}): export a newer one")
            say(f"  {s:<13} {i['file']}: {count_noun(i['rows'], 'row')}{rng}")
        for k, v in (p.get("derived") or {}).items(): say(f"  filled in: {k} {v}")
        for sh in p.get("shared_columns") or []:
            fix.append(f"column {sh['column']!r} in {p['sources'][sh['source']]['file']} could mean both {sh['kept']} and {sh['dropped']}: it is used for {sh['kept']} only; confirm under shared_columns_ok in the stack file if it means both")
        for k, why in (p.get("unreadable_dates") or {}).items():
            fix.append(f"{k}: {why}: save that column as plain numbers (96000)" if "not numbers" in why else f"{k}: {why}: save that column as a date (2026-11-23), a month (2026-11) or a timestamp")
        if (p.get("telemetry_cadence") or {}).get("confirm"): fix.append(f"confirm: {p['telemetry_cadence']['confirm']}")
        if not p["sources"]["account"]["present"]: fix.append("no account list was found: export your accounts or companies (an id or a name per row)")
        if p["blockers"]: fix.append(f"required columns missing: {', '.join(p['blockers'])}: map them in config/stacks/{stack}.json (/connect step 5)")
        st = load_json(f"config/stacks/{stack}.json") or {}
        COST = {"priority": "an urgent or P1 ticket counts for nothing (support pain and the open-P1 status rule are off)",
                "status": "every ticket's open or closed state is unknown, so open-ticket checks are off", "channel_model": "every account's channel is read as unknown (partner-led)"}
        for k, m in (st.get("value_maps_to_confirm") or {}).items():
            cost = next((v for f, v in COST.items() if f in str(k).lower()), "")
            fix.append(f"values waiting for you: {k} -> {m} is not used (that field is not assessed) until you confirm it (setup_stack.py --force --confirm-values, /connect step 5)"
                       + (f". Until then {cost}" if cost else ""))
        for src, g in (st.get("to_confirm") or {}).items():
            for h, f in g.items(): fix.append(f"column guess waiting for you: \"{h}\" may be {src}.{f} (confirm or reject it in config/stacks/{stack}.json, /connect step 5)")
        # ---- joins: every mapped source must reach the accounts; a source that joins only by a fallback or by a hand edit is said
        say("\nJoins")
        # one join (profile_data.account_keys): how a source joins is said only for a source that did join; one that did not is NOT JOINED only
        joins = p.get("joins") or {}
        unjoined = {s_ for s_, j in joins.items() if not j["matched"]}
        for s_, j in joins.items():
            if s_ in unjoined: fix.append(f"NOT JOINED: {j['plain']}"); say(f"  {s_}: NOT JOINED (see What to fix next)")
            else: say(f"  {j['plain']}")
        for s_, col in (st.get("join_keys") or {}).items():
            if s_ not in unjoined: say(f"  {s_}: joined through column {col!r} of the account file (the export holds that key, not the account id)")
        for s_, col in (st.get("joined_by_name") or {}).items():
            if s_ not in unjoined: say(f"  {s_}: joined on the account NAME (column {col!r}, no id column): renaming an account in one tool and not the other loses its rows")
        built = st.get("built") or {}
        for s_, v in (st.get("sources") or {}).items():
            if v.get("absent") or not v.get("file") or s_ not in built: continue
            for fld, al in (v.get("aliases") or {}).items():
                if al and built[s_].get(fld) != al[0]:
                    say(f"  edited by hand: {s_}.{fld} = {al[0]!r}" + (f" (worked out from the files: {built[s_][fld]!r})" if built[s_].get(fld) else " (not found in the files by setup_stack)")
                        + ": it works as long as the stack file keeps it; setup_stack --force keeps it")
        if not built and st: say("  the stack file was written by hand or before this check existed: which mappings were edited cannot be told")
        # ---- what runs
        say("\nWhat runs with this data")
        sm = p["summary"]; say(f"  {count_noun(sm['active'], 'check')} in full, {sm['degraded']} with limits, {sm['inactive']} not at all")
        off = [u_ for u_ in p["use_cases"] if u_["status"] == "inactive" and not u_.get("not_built")]
        for u_ in off: say(f"  not assessed: {u_['id']} {u_['name']}: {u_.get('why') or 'missing ' + ', '.join(plain_field(x) for x in u_['missing_required'])}")      # the full list (start.py shows a short summary)
        blocked = bool(p["blockers"]) or not p["sources"]["account"]["present"]
        accts = list((ROOT / "data/accounts").glob("*.json"))
        if not accts: fix.append("no account records yet: run /start (or python3 scripts/start.py) to read your exports")
        else: say(f"\n  {count_noun(len(accts), 'account record')} from the last run")
        # ---- brief
        say("\nWeekly brief")
        wk = load_json(f"{rel}/brief/week.json") if not Path(rel).is_absolute() else (json.loads((inbox / 'brief/week.json').read_text(encoding="utf-8")) if (inbox / 'brief/week.json').is_file() else None)
        if not wk: say("  not in the folder yet: brief matches are not assessed (python3 scripts/fetch_brief.py --check)")
        elif brief_for_other_company(wk): fix.append(f"the brief in {rel}/brief/week.json was built for {brief_for_other_company(wk)}, not you: fetch this week's (python3 scripts/fetch_brief.py)")
        else: say(f"  week {wk.get('week') or 'not available'}, {count_noun(len(wk.get('cards') or []), 'card')}")
        # ---- playbooks
        say("\nPlaybooks")
        r = subprocess.run([sys.executable, str(ROOT / "scripts/check_playbooks.py")], cwd=ROOT, capture_output=True, text=True)
        say("  every play named in config has a file and the same headings" if r.returncode == 0 else "  a playbook check failed")
        if r.returncode: fix.append("python3 scripts/check_playbooks.py fails: " + ((r.stdout + r.stderr).strip().splitlines() or ["no detail"])[-1])
        return finish(lines, fix, blocked)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def finish(lines, fix, blocked=False):
    print("\n".join(lines))
    print("\nWhat to fix next" + (":" if fix else ": nothing. Your set-up reads your exports."))
    for n, f in enumerate(fix, 1): print(f"  {n}. {f}")
    sys.exit(1 if blocked else 0)

if __name__ == "__main__":
    main()

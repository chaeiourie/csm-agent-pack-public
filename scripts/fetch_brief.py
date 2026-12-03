#!/usr/bin/env python3
"""Bring this week's competitive brief into the inbox, and check the connection to its publisher.

The brief is built by the market sentinel in apps/sentinel once a week, and written to its store/
folder as week-of-<monday>.week.json (schema sentinel.week/1) with an index in weeks.json. This
script only reads it. Nothing about any customer ever flows back.

The brief is built by this repository's own engine (apps/sentinel, configured by config/market.json). Order of sources:
(1) the sentinel-state branch, where the weekly run keeps its output (config/adapters.json, sources.brief.state_branch);
(2) the local output folder (apps/sentinel/state/store), used only when the branch has no week, so a stale local build
never hides the run. The report says which source was used. From the branch only the CSM week files are read
(week-of-<monday>.week.json, week-of-<monday>.md and weeks.json). Nothing under manager/ is ever read or copied.
When --write is given, the week's Markdown is copied to <inbox>/brief/week.md as well, for reading.

  python3 scripts/fetch_brief.py            check the connection; copy the newest week into <inbox>/brief/week.json
  python3 scripts/fetch_brief.py --check    check only, copy nothing

In the dummy profile the generated fictional brief is kept (the answer key depends on it), so
the default is check-only there; pass --write to copy the real brief anyway.
A week built for another company than config/company.json names, or whose publish check failed (the engine's
<store>/week-of-<monday>.check.json), is refused: it is reported and never copied.
Exit code 0 when a usable brief is in place, 1 when none can be found or the newest week is refused.
"""
import json, re, shutil, subprocess, sys, tempfile
from datetime import date
from pathlib import Path
from common import ROOT, company, today, load_json, read_json_or_stop
from common import plural as count_noun
import brief_age

NEED_CARD = ("vendor", "title", "tests", "modules")
LOCAL_DIRS = ["apps/sentinel/state/store"]
CSM_FILE = re.compile(r"week-of-\d{4}-\d{2}-\d{2}\.(week\.json|md|check\.json)")   # never manager pages, never anything else

def newest(store, pattern):
    files = sorted(store.glob(pattern))
    return files[-1] if files else None          # week-of-YYYY-MM-DD sorts by date

def git(*args, repo=None):
    """A read-only git call. A folder with no git (a plugin install, a copied folder) or no git program reads as "no branch": the local build is used."""
    try: return subprocess.run(["git", *args], cwd=repo or ROOT, capture_output=True, text=True, encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError, PermissionError) as ex:
        return subprocess.CompletedProcess(["git", *args], 127, "", f"git not available: {type(ex).__name__}")

def branch_text(spec, rel, repo=None):
    """One file from the sentinel-state branch as text (read-only `git show <ref>:<rel>`), or None when the branch or file is absent.
    Shared with scripts/sync_competitors.py, which reads the live vendor registry the same way. Never fetches, never writes."""
    r = git("show", f"{spec['state_branch']['ref']}:{rel}", repo=repo)
    return r.stdout if r.returncode == 0 else None

def branch_weeks(spec, fetch=True):
    """Copy the CSM week files from the sentinel-state branch into a temporary folder, or None when the branch has none.
    Reads only week-of-<date>.week.json, week-of-<date>.md and weeks.json from the store folder, so manager/ is never touched."""
    sb = spec["state_branch"]; ref, d = sb["ref"], sb["dir"]
    if fetch: git("fetch", "-q", "origin", sb["fetch"])     # a failed fetch leaves the last copy the session has
    ls = git("ls-tree", "--name-only", ref, d + "/")
    if ls.returncode != 0: return None
    names = [Path(p).name for p in ls.stdout.split() if CSM_FILE.fullmatch(Path(p).name) or Path(p).name == "weeks.json"]
    if not any(n.endswith(".week.json") for n in names): return None
    tmp = Path(tempfile.mkdtemp(prefix="sentinel-state-"))
    for n in names:
        r = git("show", f"{ref}:{d}/{n}")
        if r.returncode == 0: (tmp / n).write_text(r.stdout, encoding="utf-8")
    return tmp

def problems(week, schema):
    out = []
    if week.get("schema") != schema: out.append(f"schema is {week.get('schema')!r}, expected {schema!r}: the feed's shape may have changed; check scripts/common.py normalise_brief")
    if not isinstance(week.get("cards"), list): out.append("no cards list")
    for n, c in enumerate(week.get("cards") or [], 1):
        miss = [k for k in NEED_CARD if k not in c]
        if miss: out.append(f"card {n} lacks {', '.join(miss)}")
    try: date.fromisoformat(str(week.get("week")))
    except ValueError: out.append(f"week is {week.get('week')!r}, not a date")
    ids = [c.get("id") for c in week.get("cards") or [] if isinstance(c, dict) and c.get("id")]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup: out.append(f"duplicate card {'id' if len(dup) == 1 else 'ids'}: {', '.join(dup)} (a repeated id would put one card's talk track under another card's accounts)")
    return out

def norm(s): return " ".join(str(s or "").split()).casefold()

def refusal(store, src, week, cfg):
    """Why this week must not be used, or None. A week built for another company than config/company.json names (the demo's,
    after set-up) is refused, and so is a week whose publish check failed (<store>/week-of-<monday>.check.json)."""
    if week.get("company") and norm(week.get("company")) != norm(cfg.get("company")):
        return (f"week {week.get('week')} was built for {week.get('company')}, but config/company.json is {cfg.get('company')}. "
                "It is not this company's brief. Build this company's week: python3 apps/sentinel/run.py --check-only --offline (or --live)")
    chk = src.with_name(src.name.replace(".week.json", ".check.json"))
    try: rec = json.loads(chk.read_text(encoding="utf-8")) if chk.is_file() else None
    except ValueError: rec = {"passed": False, "blocking": [f"{chk.name} is not valid JSON"]}
    if rec is not None and not rec.get("passed"):
        return (f"week {week.get('week')} failed its publish check (" + "; ".join(rec.get("blocking") or ["no detail"])[:400] + "). "
                "A week that failed its check is never used: R-12, R-13 and E-06 are not assessed this week.")
    return None

STATUS = {}      # WI-03: what this run found, written to state/run_status/fetch_brief.json when it ends

def _age(built, now):
    try: return (now - date.fromisoformat(str(built)[:10])).days
    except ValueError: return None

def main():
    ad = load_json("config/adapters.json"); spec = ad["sources"]["brief"]; cfg = company(); now = today()
    STATUS.update(max_age_days=spec.get("max_age_days"), result="none", week=None, age_days=None)
    dest = ROOT / ad["inbox"] / "brief/week.json"
    kept = (load_json(str(dest.relative_to(ROOT))) or {}).get("week")      # the week already in the inbox, if any
    local_dirs = spec.get("local_dirs", LOCAL_DIRS)
    branch = branch_weeks(spec) if "state_branch" in spec else None      # the branch first: it holds the weekly run's output
    local = None if branch else next((d for d in ((ROOT / p).resolve() for p in local_dirs) if d.is_dir() and newest(d, spec["file_pattern"])), None)
    store = branch or local
    used = "the sentinel-state branch (" + spec["state_branch"]["ref"] + ")" if branch else "the local sentinel output"
    if store is None:
        have = load_json(str(dest.relative_to(ROOT)))
        STATUS.update(result="not_connected", week=(have or {}).get("week"), age_days=_age((have or {}).get("built_at") or "", now) if have else None)
        print(f"NOT CONNECTED: no local sentinel output at {', '.join(local_dirs)} and no week on the sentinel-state branch.")
        print("  Build this week's brief here: python3 apps/sentinel/run.py --check-only --live (reads your feeds; needs the network), or --offline (no network:"
              " the demo replays its stored sweep; your own company gets an honest empty week until a live sweep has run).")
        if (ROOT / ".git").exists():
            print("  If the scheduled weekly workflow runs in your repository, its weeks arrive with: git fetch origin sentinel-state.")
        else:
            print("  This folder was installed as a plugin, so it has no git history and cannot fetch the weekly brief. Ask the pack's maintainer for this week's "
                  "brief file and save it as data/inbox/brief/week.json, or build it here with the command above.")
        print("  Without git (a plugin install or a copied folder): schedule the local build an hour before your weekly plan: python3 scripts/schedule.py (the 'brief' line).")
        if have and have.get("company") and norm(have.get("company")) != norm(cfg.get("company")):
            print(f"  The brief in the inbox (week {have.get('week')}) was built for {have.get('company')}, not {cfg.get('company')}: not usable. R-12, R-13 and E-06 are not assessed.")
            STATUS.update(result="refused", message=f"the brief in the inbox was built for {have.get('company')}, not {cfg.get('company')}")
            brief_age.write_status("not_connected", reason="no source; the inbox brief belongs to another company", inbox_week=kept); return 1
        if have:
            a = brief_age.age(have.get("week")); print(f"  Using the brief already in the inbox: {a['label']}. R-12, R-13 and E-06 run on that file and may be stale.")
            if a["banner"]: print("  " + a["banner"])
        else: print("  No brief in the inbox either: R-12, R-13 and E-06 are not assessed.")
        brief_age.write_status("not_connected" if have else "no_week", week=(have or {}).get("week"), reason="no sentinel output and no week on the sentinel-state branch", inbox_week=kept)
        ok, why = brief_age.brief_active()
        if not ok: print("  " + why)
        return 0 if have else 1
    src = newest(store, spec["file_pattern"])
    if src is None:
        print(f"CONNECTED to {store}, but no file matches {spec['file_pattern']}. R-12, R-13 and E-06 are not assessed.")
        brief_age.write_status("no_week", reason=f"no file matches {spec['file_pattern']}", inbox_week=kept); return 1
    week = read_json_or_stop(src, "ask Claude to fetch this week's brief again once the sentinel output is complete"); bad = problems(week, spec["schema"])
    index = json.loads((store / "weeks.json").read_text(encoding="utf-8")) if (store / "weeks.json").is_file() else []
    latest_indexed = max((w.get("week", "") for w in index), default=None)
    built = (week.get("built_at") or "")[:10]; age = (now - date.fromisoformat(built)).days if built else None
    STATUS.update(result="stale" if age is not None and age > spec["max_age_days"] else "ok", week=week.get("week"), age_days=age)
    why = None if bad else refusal(store, src, week, cfg)
    # one verdict on the first line: a week found but refused never reads as CONNECTED (brief UAT F-22)
    print(f"{'CONNECTED' if not (bad or why) else 'FOUND, NOT USED'}: {src}")
    print(f"  source: {used}")
    ag = brief_age.age(week.get("week"), now)
    print(f"  {ag['label'] or 'week not available'}: {ag['state']}" + (f". {ag['banner']}" if ag["banner"] else ""))
    print(f"  week {week.get('week')} ({week.get('label')}), built {week.get('built_at')}, {len(week.get('cards') or [])} cards, {len(week.get('risks') or [])} risks, {len(week.get('wins') or [])} wins")
    if latest_indexed and latest_indexed != week.get("week"): print(f"  WARNING: weeks.json lists {latest_indexed} as the latest week but the newest week file is {week.get('week')}")
    if age is not None and age > spec["max_age_days"]: print(f"  STALE: built {age} days before the run date {now} (limit {spec['max_age_days']}). The Monday run may have failed; say so wherever a brief card is used.")
    elif age is not None and age < 0: print(f"  built {count_noun(-age, 'day')} after the run date {now} (the dummy profile pins its date; on real data this would mean a clock problem)")
    elif age is not None and ag["state"] == "current": print(f"  fresh: built {count_noun(age, 'day')} before the run date {now}")
    elif age is not None: print(f"  built {count_noun(age, 'day')} before the run date {now}, but its week is not this week (see above): a fresh build of an old or future week is not fresh")
    for b in bad: print(f"  PROBLEM: {b}")
    if bad:
        print("  Not copied: fix the problem first."); STATUS.update(result="refused", message="; ".join(bad))
        brief_age.write_status("problem", week=week.get("week"), reason="; ".join(bad)[:400], inbox_week=kept, source=used); return 1
    if why:
        print(f"  REFUSED: {why}"); print("  Not copied."); STATUS.update(result="refused", message=why)
        if kept: print(f"  The brief still in the inbox (week {kept}) is NOT used in its place: later steps say not assessed.")
        brief_age.write_status("refused", week=week.get("week"), reason=why[:400], inbox_week=kept, source=used); return 1
    if not src.with_name(src.name.replace(".week.json", ".check.json")).is_file():
        print("  note: no publish-check record for this week (week-of-<monday>.check.json): it was built before checks were recorded")
    tests = sorted({t for c in week["cards"] for t in c.get("tests") or []}); mods = sorted({m for c in week["cards"] for m in c.get("modules") or []})
    print(f"  tests used this week: {tests or 'none'}; modules named: {mods or 'none'}")
    import brief_match
    from common import normalise_brief
    nweek = normalise_brief(week)
    left_out = brief_match.excluded_items(nweek, cfg)
    if left_out: print("  " + brief_match.excluded_line(left_out))
    unknown = sorted({i["vendor"] for i in brief_match.items(nweek, cfg) if i.get("vendor") and brief_match.competitor(i["vendor"], cfg) is None
                      and brief_match.norm(i["vendor"]) not in brief_match.own_side(cfg)})
    if unknown: print(f"  vendors in this brief not matched to any account (they are not on the competitor list, so calls and tickets naming them are not picked up): {', '.join(unknown)}")
    for n in nweek.get("injected_items") or []:
        print(f"  possible injected instruction in the brief ({n['where']} {n.get('vendor') or ''}, matched: {', '.join(n['matched'])}): its text is not shown and it raises nothing. Not followed.")
    if nweek.get("incidents"): print(f"  internal context (never for customers): {len(nweek['incidents'])} vendor {'incident or regulatory matter' if len(nweek['incidents']) == 1 else 'incidents or regulatory matters'}")
    if week.get("decision"): print(f"  the brief's decision line: {week['decision'][:240]}")
    write = "--write" in sys.argv or ("--check" not in sys.argv and cfg.get("profile") != "dummy")
    if write:
        dest.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, dest); print(f"  copied to {dest.relative_to(ROOT)}")
        md = src.with_name(src.name.replace(".week.json", ".md"))
        if md.is_file(): shutil.copyfile(md, dest.parent / "week.md"); print(f"  copied the week's Markdown to {(dest.parent / 'week.md').relative_to(ROOT)}")
    else:
        print("  not copied (" + ("--check" if "--check" in sys.argv else "dummy profile keeps its fictional brief; use --write to replace it") + ")")
    brief_age.write_status("used" if write else "checked", week=week.get("week"), inbox_week=week.get("week") if write else kept, copied=write, source=used)
    ok, why_off = brief_age.brief_active()
    if not ok: print("  " + why_off)
    return 0

if __name__ == "__main__":
    rc = main()
    import run_status; run_status.write("fetch_brief", exit_code=rc, **STATUS)
    sys.exit(rc)

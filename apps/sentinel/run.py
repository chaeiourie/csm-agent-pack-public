#!/usr/bin/env python3
"""Build and check the weekly market brief. It never deploys.

    python3 apps/sentinel/run.py --check-only             build the pages from the run state, run the publish check (dry run)
    python3 apps/sentinel/run.py --check-only --offline   first replay the stored sweep: no network, no model key, a frozen clock
    python3 apps/sentinel/run.py --check-only --live      first run a live sweep (and the model step, if a key is present)
    python3 apps/sentinel/run.py --validate [--online]    check config/market.json; with --online, also that every feed answers

What each mode does
  --check-only           src/build_site.py then src/safe_publish.py --dry-run, on whatever the state folder holds (the
                         seed is copied in on first use). No sweep.
  --check-only --offline also runs engine/run_cycle.sh with SENTINEL_OFFLINE=1 first: the sweep and the positioning
                         refresh are skipped, the stored latest_ingest.json is analysed, the model step does not run
                         so the template text stays, and week.json is written. Nothing outward is possible: an outbound
                         socket call raises at once (replay/sitecustomize.py), the clock is frozen at the stored sweep's
                         time plus 30 minutes, and credentials are removed from the environment.
  --check-only --live    runs engine/run_cycle.sh with the network: the sweep of every feed in config/market.json, the
                         positioning pages, the analysis, the model step (only with a model key, within the monthly spend
                         cap) and week.json; then the same build and dry-run check. The model key is the only secret
                         passed to any stage.
  --force-refresh        with --live: read the positioning pages again from scratch (the sweep always reads every feed).

Folders: SENTINEL_HOME (default: this folder), SENTINEL_STATE (default: <home>/state, git-ignored) or --state, and
SENTINEL_MARKET (default: config/market.json at the repository root) or --market. week.json lands in
<state>/store/week-of-<monday>.week.json. Exit code 0 when the build and the publish check pass.
"""
import argparse, json, os, subprocess, sys
from datetime import datetime, timedelta
from pathlib import Path

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME / "engine"))

MODEL_KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
# Never passed to any stage: nothing here deploys. The model key reaches a live sweep only.
SECRETS = MODEL_KEYS + ("GH_TOKEN", "GITHUB_TOKEN", "SENTINEL_DEPLOY_TOKEN", "SENTINEL_MANAGER_PASSWORD")
PROXIES = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")


def clean_env(offline, live=False):
    env = {k: v for k, v in os.environ.items() if k not in SECRETS and not k.endswith(("_TOKEN", "_SECRET", "_PASSWORD", "_API_KEY"))}
    if live:   # a live sweep may use the model key and nothing else that is secret (an empty value is no key)
        for k in MODEL_KEYS:
            if os.environ.get(k): env[k] = os.environ[k]
    if offline:
        for k in PROXIES: env.pop(k, None)
    return env


def run(cmd, env, cwd, log=None):
    p = subprocess.run(cmd, env=env, cwd=cwd, capture_output=True, text=True)
    out = (p.stdout or "") + (p.stderr or "")
    if log: Path(log).write_text(out, encoding="utf-8")
    return p.returncode, out


def validate(online: bool) -> int:
    import market as mk
    import sentinel_paths as sp
    try:
        raw = mk.read_raw()
    except FileNotFoundError:
        print(f"no market file at {sp.MARKET}. Copy config/market.example.json to config/market.json and fill it in."); return 1
    except ValueError as e:
        print(f"{sp.MARKET} is not valid JSON: {e}"); return 1
    probs, warns = mk.problems(raw), mk.warnings(raw)
    print(f"market: {sp.MARKET}")
    if not probs:
        print(mk.summary(mk.load()))
    for p in probs: print(f"  PROBLEM: {p}")
    for w in warns: print(f"  note: {w}")
    if online and not probs:
        import feeds
        m = mk.load()
        dead = 0
        for s in mk.all_sources(m):
            try:
                raw_doc, _ = feeds.fetch(s["url"])
                items = feeds.parse(s["kind"], raw_doc, s["url"])
                dated = sum(1 for i in items if i.get("published"))
                print(f"  ok      {s['vendor']}: {s['url']} ({len(items)} items, {dated} dated)")
                if not dated:
                    dead += 1; print(f"  PROBLEM: {s['vendor']}: {s['url']} has no dated items, so nothing from it can be scored")
            except Exception as e:
                dead += 1; print(f"  PROBLEM: {s['vendor']}: could not read {s['url']} ({e})")
        for s in m["positioning_sources"]:
            try:
                feeds.fetch(s["url"]); print(f"  ok      positioning page: {s['url']}")
            except Exception as e:
                dead += 1; print(f"  PROBLEM: positioning page {s['url']} could not be read ({e})")
        probs = probs + ["unreachable"] * dead
    elif not online:
        print("  (feeds not checked: add --online to try every address)")
    print("market.json: " + ("usable" if not probs else f"{len(probs)} problem(s) to fix"))
    return 0 if not probs else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build and check the weekly market brief. It never deploys.")
    ap.add_argument("--check-only", action="store_true", help="build and check, deploy nothing")
    ap.add_argument("--offline", action="store_true", help="replay the stored sweep with no network, no key and a frozen clock")
    ap.add_argument("--live", action="store_true", help="run the sweep with the network (and the model step, if a key is present) before building")
    ap.add_argument("--force-refresh", action="store_true", help="with --live: read the positioning pages again")
    ap.add_argument("--validate", action="store_true", help="check config/market.json and stop")
    ap.add_argument("--online", action="store_true", help="with --validate: also try every feed and page")
    ap.add_argument("--state", help="state folder (default: SENTINEL_STATE or <home>/state)")
    ap.add_argument("--market", help="market file (default: SENTINEL_MARKET or config/market.json)")
    ap.add_argument("--week", help="Monday of the week to build (default: the week in the state's week.json)")
    a = ap.parse_args(argv)
    if a.market: os.environ["SENTINEL_MARKET"] = str(Path(a.market).resolve())
    if a.validate:
        return validate(a.online)
    if not a.check_only:
        print("Use --check-only (build and check) or --validate. There is no deploy step: publishing the built pages is a separate, deliberate step.")
        return 2
    if a.live and a.offline:
        print("--live and --offline exclude each other."); return 2
    if a.force_refresh and not a.live:
        print("--force-refresh only means something with --live (reading pages again needs the network)."); return 2
    if a.state: os.environ["SENTINEL_STATE"] = str(Path(a.state).resolve())
    os.environ.setdefault("SENTINEL_HOME", str(HOME))
    import sentinel_paths as sp
    if not sp.MARKET.is_file():
        print(f"no market file at {sp.MARKET}: run python3 apps/sentinel/run.py --validate"); return 1
    company = sp.market_company()
    moved = sp.archive_other_company()
    seeded = sp.ensure_state(); state = sp.STATE
    print(f"state: {state}" + (f" (seeded {len(seeded)} file(s) from seed/)" if seeded else ""))
    if moved:
        print(f"  the state folder held a sweep for {moved}, not {company}: moved aside to {state / '_other_company'} (never read or built for this market)")
    env = clean_env(a.offline, a.live)
    env.update(SENTINEL_HOME=str(HOME), SENTINEL_STATE=str(state), SENTINEL_MARKET=str(sp.MARKET))
    keep = ("[1/5]", "[2/5]", "[3/5]", "[4/5]", "[5/5]", "  !", "  skipped", "  findings", "  week.json", "  model step", "  sweep", "  positioning", "  market")

    if a.offline and not (state / "latest_ingest.json").is_file() and not sp.seed_applies():
        # Another company than the demo's, and no sweep of its own stored yet: an honest empty week, never the demo's sweep.
        import collect, market as mk
        m = mk.load()
        reason = ("no feed is confirmed yet for this company" if not mk.all_sources(m)
                  else f"offline build: no sweep for {company} is stored yet, and offline nothing is read")
        (state / "latest_ingest.json").write_text(json.dumps(collect.no_sweep(m, datetime.now().astimezone(), reason), indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"no stored sweep for {company}: building an honest empty week ({reason}). Its publish check fails until a live sweep reads a feed.")
        empty_week = True
    else:
        empty_week = False
    if a.offline:
        try: sweep_at = datetime.fromisoformat(json.loads((state / "latest_ingest.json").read_text(encoding="utf-8"))["run_at"])
        except Exception as e:
            print(f"cannot replay: no usable latest_ingest.json in the state folder ({e})"); return 1
        replay_at = sweep_at + timedelta(minutes=30)   # a build always follows its sweep
        attempts = state / "offline_attempts.log"; attempts.unlink(missing_ok=True)
        env.update(SENTINEL_OFFLINE="1", SENTINEL_OFFLINE_LOG=str(attempts), SENTINEL_REPLAY_NOW=replay_at.isoformat(),
                   PYTHONPATH=os.pathsep.join([str(HOME / "replay")] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])))
        print(f"offline build of the empty week recorded at {sweep_at.isoformat()} (no network, no key; no feed was read)" if empty_week else
              f"offline replay of the sweep stored as {sweep_at.isoformat()} (clock frozen at {replay_at.isoformat()}; no network, no key; "
              "feed counts below are those of the stored sweep: nothing is read now)")
        rc, out = run(["bash", str(HOME / "engine" / "run_cycle.sh")], env, str(state), log=state / "last_run.out")
        for l in out.splitlines():
            if l.startswith(keep): print(l)
        if rc != 0:
            print(f"replay failed (exit {rc}); see {state / 'last_run.out'}"); print("\n".join(out.splitlines()[-15:])); return 1

    if a.live:
        has_key = any(env.get(k) for k in MODEL_KEYS)
        if a.force_refresh:
            (state / "positioning_cache.json").unlink(missing_ok=True)
        print("live sweep: " + ("a model key is present (the model step runs within the monthly spend cap)" if has_key
                                else "no model key (template text where the model would write). The optional text step is OFF: to turn it on, add your own key as the repository secret MODEL_API_KEY in your own copy (docs/WEEKLY_BRIEF_KEY.md); the cost then goes to your own Claude account"))
        rc, out = run(["bash", str(HOME / "engine" / "run_cycle.sh")], env, str(state), log=state / "last_run.out")
        for l in out.splitlines():
            if l.startswith(keep): print(l)
        if rc != 0:
            print(f"live sweep failed (exit {rc}); see {state / 'last_run.out'}"); print("\n".join(out.splitlines()[-15:])); return 1

    wk_file = state / "week.json"
    week = a.week or (json.loads(wk_file.read_text(encoding="utf-8")).get("week") if wk_file.is_file() else None)
    if not week:
        print("nothing to build: the state folder has no week.json. Run with --offline to rebuild the week from the stored sweep."); return 1
    rc, out = run([sys.executable, str(HOME / "src" / "build_site.py"), "--site", str(state / "dist"), "--week", week,
                   "--reason", "check only (no deploy)"], env, str(HOME))
    if rc != 0:
        print(f"build failed (exit {rc})"); print(out[-1500:]); return 1
    print(f"built: {state / 'dist'} for the week of {week}")
    rc, out = run([sys.executable, str(HOME / "src" / "safe_publish.py"), "--dry-run", "--quiet", "--week", week], env, str(HOME))
    print(out.rstrip()[-2500:])
    published = state / "store" / f"week-of-{week}.week.json"
    if a.offline:
        tried = sorted(set((state / "offline_attempts.log").read_text(encoding="utf-8").split("\n")) - {""}) if (state / "offline_attempts.log").is_file() else []
        print(f"network attempts blocked during the replay: {len(tried)}" + (f" ({', '.join(tried[:6])}{' ...' if len(tried) > 6 else ''})" if tried else ""))
    print(f"week.json: {published if published.is_file() else wk_file}")
    print("publish check: " + ("PASSED" if rc == 0 else f"FAILED (exit {rc})") + " (dry run: nothing was deployed; this engine has no deploy step)")
    if rc != 0:
        try: st = json.loads((state / "latest_ingest.json").read_text(encoding="utf-8")).get("stats") or {}
        except (OSError, ValueError): st = {}
        if not st.get("feeds_ok"):
            print(f"  why: no source answered for {company} ({st.get('not_read') or 'no feed was read'}). The week was built so you can see it; "
                  "scripts/fetch_brief.py and scripts/mirror_brief.py refuse a week that failed this check, so no agent uses it.")
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

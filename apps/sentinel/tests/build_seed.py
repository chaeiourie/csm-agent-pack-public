#!/usr/bin/env python3
"""Rebuild seed/ from the stored raw feeds in tests/fixtures/raw, with the real pipeline and a pinned clock.

The demo market (config/market.json) is fictional, and so are the raw feeds. Two weekly sweeps are run through
engine/run_cycle.sh in a throw-away state folder, reading the stored documents instead of the network
(SENTINEL_FETCH_DIR) with the clock pinned (replay/sitecustomize.py): the week of PREVIOUS, then the week of LATEST.
seed/ then receives:

  latest_ingest.json       the LATEST sweep: what `run.py --check-only --offline` replays
  findings_store.json      the PREVIOUS week's findings only (so the replay can say what is new this week)
  feed_history.json        the PREVIOUS sweep's feed counts only (so the replay can tell a feed that went empty)
  positioning_cache.json   the company's own positioning pages, as read

Never edit seed/ by hand: change the raw feeds or the market and run this again.

    python3 apps/sentinel/tests/build_seed.py [--check]     --check: rebuild in a temporary folder and compare, write nothing
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
RAW = APP / "tests" / "fixtures" / "raw"
PREVIOUS = "2026-11-09T02:40:00+00:00"
LATEST = "2026-11-16T02:40:00+00:00"
FILES = ("latest_ingest.json", "findings_store.json", "feed_history.json", "positioning_cache.json")


def run_week(state: Path, when: str) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC")}
    env.update(SENTINEL_HOME=str(APP), SENTINEL_STATE=str(state), SENTINEL_FETCH_DIR=str(RAW), SENTINEL_REPLAY_NOW=when,
               PYTHONPATH=str(APP / "replay"), PYTHONDONTWRITEBYTECODE="1",
               SENTINEL_NO_SEED="1")   # start from nothing, never from the seed being replaced
    p = subprocess.run(["bash", str(APP / "engine" / "run_cycle.sh")], env=env, capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit(f"the sweep for {when} failed:\n{p.stdout[-2000:]}{p.stderr[-2000:]}")


def build(dest: Path) -> None:
    work = Path(tempfile.mkdtemp(prefix="seed-build-"))
    try:
        state = work / "state"; state.mkdir()
        run_week(state, PREVIOUS)
        prev_findings = json.loads((state / "findings_store.json").read_text(encoding="utf-8"))
        prev_history = json.loads((state / "feed_history.json").read_text(encoding="utf-8"))
        run_week(state, LATEST)
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy(state / "latest_ingest.json", dest / "latest_ingest.json")
        shutil.copy(state / "positioning_cache.json", dest / "positioning_cache.json")
        (dest / "findings_store.json").write_text(json.dumps(prev_findings, indent=1, ensure_ascii=False), encoding="utf-8")
        (dest / "feed_history.json").write_text(json.dumps(prev_history, indent=1), encoding="utf-8")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def normalise(p: Path) -> object:
    d = json.loads(p.read_text(encoding="utf-8"))
    if p.name == "positioning_cache.json":
        for page in d.get("pages", {}).values():
            page.pop("read_at", None)
    return d


if __name__ == "__main__":
    if "--check" in sys.argv:
        tmp = Path(tempfile.mkdtemp(prefix="seed-check-"))
        build(tmp)
        diff = [f for f in FILES if normalise(tmp / f) != normalise(APP / "seed" / f)]
        shutil.rmtree(tmp, ignore_errors=True)
        print("seed is current" if not diff else f"seed differs from a rebuild: {', '.join(diff)}")
        sys.exit(1 if diff else 0)
    if (APP / "seed").is_dir():
        for f in FILES:
            (APP / "seed" / f).unlink(missing_ok=True)
    build(APP / "seed")
    print(f"seed rebuilt: {', '.join(FILES)}")

"""Where the brief engine's code, seed data, run state and market configuration live.

  SENTINEL_HOME    the app folder (default: the folder above engine/). Holds engine/, src/, tests/, seed/.
  SENTINEL_STATE   every file a run reads or writes: the sweep (latest_ingest.json), the findings store, model
                   output, week.json, and under it store/ (week archive) and dist/ (built pages).
                   Default: <SENTINEL_HOME>/state, which is git-ignored.
  SENTINEL_MARKET  the market configuration (default: config/market.json at the repository root, two folders
                   above this app). It is the one file the engine reads from outside its own folder.

Seed files (seed/) are the shipped demo's stored sweep. They are copied into the state folder when they are missing,
never over a file that is already there, and ONLY when the market file is the demo's market (its company is the
company the seed was swept for). For any other company the state starts empty: no demo vendor, feed or finding can
reach that company's brief. Nothing here opens any other file of the surrounding repository.

    python3 engine/sentinel_paths.py          print the folders and seed the state folder
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("SENTINEL_HOME") or ENGINE.parent).resolve()
STATE = Path(os.environ.get("SENTINEL_STATE") or (HOME / "state")).resolve()
SEED = HOME / "seed"
SRC = HOME / "src"
STORE = STATE / "store"
DIST = STATE / "dist"
REPO_ROOT = HOME.parent.parent
MARKET = Path(os.environ.get("SENTINEL_MARKET") or (REPO_ROOT / "config" / "market.json")).resolve()


def _company_of(path: Path) -> str | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("company")
    except (OSError, ValueError, AttributeError):
        return None


def norm(s) -> str:
    return " ".join(str(s or "").split()).casefold()


def market_company() -> str | None:
    """The company config/market.json (or SENTINEL_MARKET) is for."""
    return _company_of(MARKET)


def seed_company() -> str | None:
    """The company the stored sweep in seed/ was made for (the shipped demo)."""
    return _company_of(SEED / "latest_ingest.json")


def state_company() -> str | None:
    """The company the state folder's stored sweep belongs to, or None when it holds no sweep."""
    return _company_of(STATE / "latest_ingest.json")


def seed_applies() -> bool:
    """True only when the market file is the demo's market: the seed's company is the market's company."""
    s, m = seed_company(), market_company()
    return bool(s) and bool(m) and norm(s) == norm(m)


def archive_other_company() -> str | None:
    """When the state folder holds another company's sweep (the demo's, after set-up for a real company), move every
    file of it to <state>/_other_company/<company>/ so nothing of it is read, built or published for this market.
    Returns the company moved aside, or None."""
    have, want = state_company(), market_company()
    if not have or not want or norm(have) == norm(want):
        return None
    import re
    from datetime import datetime, timezone
    dest = STATE / "_other_company" / (re.sub(r"[^a-z0-9]+", "-", norm(have)).strip("-") or "other") / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    dest.mkdir(parents=True, exist_ok=True)
    for p in sorted(STATE.iterdir()):
        if p.name != "_other_company":
            shutil.move(str(p), str(dest / p.name))
    return have


def ensure_state() -> list[str]:
    """Create the state folder and copy in any seed file it does not have yet (the demo's market only)."""
    STATE.mkdir(parents=True, exist_ok=True)
    added = []
    if SEED.is_dir() and os.environ.get("SENTINEL_NO_SEED") != "1" and seed_applies():   # tests/build_seed.py builds the seed from nothing
        for f in sorted(SEED.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                rel = f.relative_to(SEED)
                dest = STATE / rel
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dest)
                    added.append(str(rel))
    return added


if __name__ == "__main__":
    added = ensure_state()
    print(f"home  : {HOME}\nstate : {STATE}\nmarket: {MARKET}\nseeded {len(added)} file(s)" + (": " + ", ".join(added) if added else ""))
    sys.exit(0)

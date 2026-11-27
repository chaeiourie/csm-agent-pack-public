#!/usr/bin/env bash
# One weekly cycle of the market brief: collect -> score and analyse -> model step and battlecards -> week.json.
# The site build and the publish check run after it (src/build_site.py, src/safe_publish.py; run.py calls them).
#
# Code is in this folder; every file a run reads or writes is in SENTINEL_STATE (engine/sentinel_paths.py).
# The market (vendors, feeds, products, preferences) is config/market.json, or SENTINEL_MARKET.
# SENTINEL_OFFLINE=1 replays the stored sweep: the sweep and the positioning refresh are skipped (no network) and the
# model step finds no key, so the template text stays.
# A failing stage after the sweep never stops the run: the brief is always built, and the failure is reported.
set -uo pipefail
CODE="$(cd "$(dirname "$0")" && pwd)"
python3 "$CODE/sentinel_paths.py" > /dev/null || exit 1
STATE_DIR="$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import sentinel_paths; print(sentinel_paths.STATE)" "$CODE")"
cd "$STATE_DIR" || exit 1
python3 "$CODE/faultlog.py" --clear

echo "=== MARKET BRIEF WEEKLY RUN $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
python3 "$CODE/market.py" | head -1 | sed 's/^/  market: /'

echo "[1/5] sweep the configured feeds"
if [ "${SENTINEL_OFFLINE:-0}" = "1" ]; then
  echo "  skipped (offline replay: the stored latest_ingest.json is used)"
else
  python3 "$CODE/collect.py" || { echo "  ! sweep FAILED. Stopping: the brief must not be built on a previous sweep."; exit 1; }
fi

echo "[2/5] read the positioning pages (battlecards come only from them)"
python3 "$CODE/positioning.py" --refresh || echo "  ! positioning refresh failed (continuing with the cached pages)"

echo "[3/5] score, cards, risks, wins, battlecards, findings"
python3 "$CODE/analysis.py" || { echo "  ! analysis failed"; exit 1; }

echo "[4/5] model step (template text stays where the model does not run or a line fails its check)"
python3 "$CODE/llm.py" || echo "  ! model step failed (the brief keeps its template text)"

echo "[5/5] week.json and feed health"
python3 "$CODE/week_json.py" || { echo "  ! week.json failed"; exit 1; }
echo "=== RUN COMPLETE ==="

#!/usr/bin/env python3
"""Refresh showcase/samples/board-page.html from the board the pack builds now (WI-53, UI-088).

The sample must be a current board, never a copy that drifts. This builds the demo run in a throwaway copy of the pack
(scripts only, no model: start.py, rank_actions.py, health_status.py, build_board.py) and copies that copy's site/board.html over
the sample. Run it again whenever scripts/build_board.py changes (for example after the board rebuild merges);
tests/test_showcase_pages.py fails while the sample lacks a section the current board has.

Usage: python3 showcase/refresh_board_sample.py [--check]     --check prints the missing sections and exits 1, writes nothing
"""
import re, shutil, subprocess, sys, tempfile
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
SAMPLE = PACK / "showcase/samples/board-page.html"
SKIP = shutil.ignore_patterns(".git", "__pycache__", "state", "actions", "drafts", "decks", "outbox", "worktrees", "apps/sentinel/state")

def build_current_board():
    """(html of the board built now, the throwaway folder's parent). The caller removes that folder; it is also removed here when a step fails."""
    root = Path(tempfile.mkdtemp())
    try:
        tmp = root / "pack"
        shutil.copytree(PACK, tmp, ignore=SKIP)
        for step in (["scripts/start.py"], ["scripts/rank_actions.py"], ["scripts/health_status.py"], ["scripts/build_board.py"]):
            r = subprocess.run([sys.executable, *step], cwd=tmp, capture_output=True, text=True)
            if r.returncode != 0: raise SystemExit(f"{' '.join(step)} failed:\n{(r.stdout + r.stderr)[-600:]}")
        return (tmp / "site/board.html").read_text(encoding="utf-8"), root
    except BaseException:
        shutil.rmtree(root, ignore_errors=True); raise

def h2s(html):
    html = re.sub(r"<script\b.*?</script>", "", html, flags=re.S | re.I)      # a heading inside a JS template is not a section of the page
    return [re.sub(r"\d+", "N", re.sub(r"<[^>]+>", "", x).strip()) for x in re.findall(r"<h2[^>]*>(.*?)</h2>", html, re.S)]

if __name__ == "__main__":
    current, root = build_current_board()
    try:
        missing = [h for h in h2s(current) if h not in h2s(SAMPLE.read_text(encoding="utf-8"))]
        if "--check" in sys.argv:
            print("sample board lacks: " + "; ".join(missing) if missing else "sample board has every section of the current board"); sys.exit(1 if missing else 0)
        SAMPLE.write_text(current, encoding="utf-8"); print(f"refreshed {SAMPLE.relative_to(PACK)} ({len(h2s(current))} sections)")
    finally:
        shutil.rmtree(root, ignore_errors=True)

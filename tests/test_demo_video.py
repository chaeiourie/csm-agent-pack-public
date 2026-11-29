#!/usr/bin/env python3
"""The onboarding demo video on the showcase site: shown on the home page (after the two halves) and on Get started, with a poster,
player controls, no autoplay, a captions track and a transcript, served from the repository itself (no outside host), and small
enough to be a normal file. Run: python3 tests/test_demo_video.py   (reads showcase/; writes nothing)"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; SC = ROOT / "showcase"
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
V = SC / "assets" / "video"
mp4, poster, vtt = V / "stuey-onboarding.mp4", V / "stuey-onboarding-poster.jpg", V / "stuey-onboarding.en.vtt"
check("video, poster and captions files exist", all(p.is_file() for p in (mp4, poster, vtt)))
check("video is a normal repository file, under 8 MB (no Git LFS)", mp4.is_file() and mp4.stat().st_size < 8_000_000, mp4.stat().st_size if mp4.is_file() else 0)
check("captions file is WebVTT with cues", vtt.is_file() and vtt.read_text(encoding="utf-8").startswith("WEBVTT") and "-->" in vtt.read_text(encoding="utf-8"))
home = (SC / "index.html").read_text(encoding="utf-8"); start = (SC / "start.html").read_text(encoding="utf-8")
for name, text in (("home", home), ("get started", start)):
    m = re.search(r"<video[^>]*>", text)
    check(f"{name}: a video with player controls", bool(m) and " controls" in m.group(0))
    check(f"{name}: no autoplay, no loop, no muted-start", bool(m) and not re.search(r"\b(autoplay|loop|muted)\b", m.group(0)))
    check(f"{name}: poster and captions track present", "stuey-onboarding-poster.jpg" in text and 'kind="captions"' in text and "stuey-onboarding.en.vtt" in text)
    check(f"{name}: transcript offered beside the video", "demo-transcript" in text)
    check(f"{name}: labelled as a demo", "Demo video" in text)
    check(f"{name}: video comes from the site itself, no outside host", not re.search(r'<(video|source|iframe)[^>]*(https?:)?//', text))
check("home: demo sits after the two halves and before the calculator", home.index("The system in two halves") < home.index('id="demo"') < home.index('id="worth"'))
check("get started: demo sits before step 0", start.index('id="demo"') < start.index('class="onboard"'))
check("the video says the voice is computer-made", "computer-made" in home)
print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

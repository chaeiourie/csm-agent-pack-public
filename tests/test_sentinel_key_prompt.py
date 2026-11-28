#!/usr/bin/env python3
"""The weekly brief's optional text step is off without a key, and the pack says so in plain words.

Checked: the weekly workflow's summary says "OFF" with the steps to add one's own key when MODEL_API_KEY is absent, and "ON" when
present; the set-up output and the generated guide carry the same plain note; docs/WEEKLY_BRIEF_KEY.md says what it does, who pays,
how to turn it on and off, and never asks for a key in chat or a tracked file; none of those use the jargon "no model call".
The tests make no model call.
Run: python3 tests/test_sentinel_key_prompt.py
"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
import setup_interview as si

wf = (ROOT / ".github/workflows/sentinel-weekly.yml").read_text(encoding="utf-8")
doc = (ROOT / "docs/WEEKLY_BRIEF_KEY.md").read_text(encoding="utf-8")
guide = (ROOT / "docs/SETUP_GUIDE.md").read_text(encoding="utf-8")
note = "\n".join(si.WEEKLY_BRIEF_KEY_NOTE)
run_py = (ROOT / "apps/sentinel/run.py").read_text(encoding="utf-8")

check("the workflow summary branches on whether the key exists, without ever printing it",
      "HAS_MODEL_KEY: ${{ secrets.MODEL_API_KEY != '' }}" in wf and 'if [ "$HAS_MODEL_KEY" = "true" ]' in wf and "echo \"$ANTHROPIC" not in wf and "echo $ANTHROPIC" not in wf)
off = wf[wf.index("Optional text step: OFF"):] if "Optional text step: OFF" in wf else ""
check("with no key the summary says the step is off, that nothing is wrong, the exact secret name and path, and who pays",
      "nothing is wrong" in off.lower() and "MODEL_API_KEY" in off and "Settings, Secrets and variables, Actions" in off and "your own Claude account" in off)
check("with no key the workflow adds a visible notice and does not fail", "::notice title=Optional text step is off" in wf and "::error" not in wf)
check("with a key the summary says ON and how to turn it off", "Optional text step: ON" in wf and "delete the repository secret MODEL_API_KEY" in wf)
check("set-up output carries the plain note (what the brief does, off until a key, own account, how to add and remove)",
      all(w in note for w in ("OFF until you add your own key", "your own Claude account", "MODEL_API_KEY", "delete that secret", "docs/WEEKLY_BRIEF_KEY.md")))
import io, contextlib
check("brief_report (the set-up report) includes the note", "WEEKLY_BRIEF_KEY_NOTE" in (ROOT / "scripts/setup_interview.py").read_text(encoding="utf-8").split("def brief_report", 1)[1].split("def history_report", 1)[0])
check("the generated set-up guide carries the note", "Weekly market brief: the text step is OFF" in guide)
check("the live run's own line says the text step is off and how to turn it on", "optional text step is OFF" in run_py and "MODEL_API_KEY" in run_py)
for h in ("What the weekly brief does", "What is off until you switch it on", "Who pays", "Turn it on", "Turn it off"):
    check(f"docs/WEEKLY_BRIEF_KEY.md has the section '{h}'", f"## {h}" in doc)
check("the doc says never to paste a key into chat or a tracked file", re.search(r"Never paste a key into a chat[^.]*file in the repository", doc) is not None)
check("no user-facing text uses the jargon 'no model call'", not re.search(r"no model call", doc + note + off + guide, re.I))
check("no key-like value appears in the doc or note", not re.search(r"sk-[A-Za-z0-9_-]{10,}", doc + note))
sys.exit(1 if fails else 0)

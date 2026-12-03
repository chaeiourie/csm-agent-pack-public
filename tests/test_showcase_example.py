#!/usr/bin/env python3
"""WI-53: the showcase's example runs still complete, and the works-cards that read the run still appear.

Runs showcase/examples/run_example.py for both example companies into a temp folder (a throwaway copy of the pack, about 20 s each),
then checks the run reached the digest, and that showcase/build.py still finds the planted instruction (digest "(not followed)") and the
competitor named on a call (risk signals) in them. Also: build.py fails with a clear message, not an IndexError, when a run has no digest.
Run: python3 tests/test_showcase_example.py
"""
import subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "showcase"))
import build as sb
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

with tempfile.TemporaryDirectory() as tmp:
    exs = {}
    for kind in ("device", "usage"):
        dest = Path(tmp) / kind
        r = subprocess.run([sys.executable, str(ROOT / "showcase/examples/run_example.py"), kind, str(dest)], capture_output=True, text=True)
        out = r.stdout + r.stderr
        check(f"{kind}: the example run finishes (interview, scripts, digest)", r.returncode == 0 and "done:" in out, out[-400:])
        check(f"{kind}: the run wrote a digest", bool(list(dest.glob("outbox/slack/*/digest.md"))))
        if r.returncode == 0 and list(dest.glob("outbox/slack/*/digest.md")):
            exs[kind] = sb._read_example(kind, dest)
    titles = {k: [t for t, _ in sb.caught_notes(ex)] for k, ex in exs.items()}
    for k in exs:
        check(f"{k}: 'A planted instruction is reported, not followed' appears", "A planted instruction is reported, not followed" in titles[k], str(titles[k])[:200])
    check("device: 'A competitor named on a call is picked up' appears", "A competitor named on a call is picked up" in titles.get("device", []), str(titles.get("device"))[:200])
    check("the competitor check reads the risk signals, not the digest wording", "device" in exs and sb._competitor_hit(exs["device"]["run"], "Vanturo") and not sb._competitor_hit(exs["device"]["run"], "NoSuchRival"))
    empty = Path(tmp) / "empty"; (empty).mkdir()
    for n in ("EXAMPLE_CONFIG.json", "EXAMPLE_LOG.json"): (empty / n).write_text("{}" if n.endswith("CONFIG.json") else "[]", encoding="utf-8")
    try:
        sb._read_example("device", empty); msg = ""
    except SystemExit as e:
        msg = str(e.code)
    except IndexError:
        msg = "IndexError"
    check("a run with no digest stops with a clear message, not an IndexError", "no digest" in msg and "IndexError" not in msg, msg[:200])
print(f"\n{'FAILED: ' + str(fails) if fails else 'ALL PASSED'}"); sys.exit(1 if fails else 0)

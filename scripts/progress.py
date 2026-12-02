"""Progress lines for long steps, on stderr so nothing that reads a script's output (stdout) changes.

    for x in progress.track(items, "ingest accounts"): ...

Prints "ingest accounts: 500 of 3000 (16%), 9s" about every 10 percent and at most once every 2 seconds, once the step is at least
`MIN_ITEMS` long (default 200), so a small book prints nothing. CSM_PROGRESS=1 forces it on, CSM_PROGRESS=0 turns it off.
"""
import os, sys, time

MIN_ITEMS = 200

def track(items, label, total=None, out=None):
    items = items if hasattr(items, "__len__") else list(items)
    n = total if total is not None else len(items)
    flag = os.environ.get("CSM_PROGRESS")
    on = flag == "1" or (flag != "0" and n >= MIN_ITEMS)
    out = out or sys.stderr
    start = last = time.monotonic(); step = max(1, n // 10)
    for i, x in enumerate(items, 1):
        yield x
        now = time.monotonic()
        if on and i < n and i % step == 0 and (now - last >= 2 or flag == "1"):
            print(f"{label}: {i} of {n} ({i * 100 // n}%), {now - start:.0f}s", file=out, flush=True); last = now
    if on and n: print(f"{label}: {n} of {n} (100%), {time.monotonic() - start:.0f}s", file=out, flush=True)

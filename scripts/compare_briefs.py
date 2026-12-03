#!/usr/bin/env python3
"""Compare two weekly briefs (sentinel.week/1 files) for the same week. For example a rebuilt week against the stored one.

  python3 scripts/compare_briefs.py <a.week.json> <b.week.json>

What it checks, in this order of importance:
  structure   (decides the verdict)  same week, same vendors on the cards, same vendors on the risk
              and win lines, and the same tests on each card. Cards are paired by vendor and title, then by vendor alone.
  text        (informational)        how many of the written lines differ: the headline, summary and decision, each card's
              why-it-matters, talk track, customer question and next step, and each risk and win line. A line that is
              model-written on one side and template text on the other is counted separately, because a shadow run with no
              model key is expected to differ exactly there.
The card order is reported as a note, not a difference. Verdict EQUIVALENT when the structure matches, DIFFERENT when it does not. Exit code 0 for EQUIVALENT, 1 for DIFFERENT, 2 for
a file that cannot be read. This script only reads the two files; it never writes and uses no network.
"""
import json, sys
from pathlib import Path

CARD_TEXT = ("why_it_matters", "talk_track", "customer_question", "next_step")
TOP_TEXT = ("headline", "summary", "decision")


def load(path):
    try:
        w = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"cannot read {path}: {e}")
    if not isinstance(w, dict) or not isinstance(w.get("cards"), list):
        raise ValueError(f"cannot read {path}: it is not a sentinel.week/1 file (no cards list)")
    return w


def pair_cards(a, b):
    """Pair cards by (vendor, title), then leftover cards by vendor, in order. Returns pairs, only_a, only_b."""
    left, right, pairs = list(a), list(b), []
    for by in (lambda c: (c.get("vendor"), c.get("title")), lambda c: c.get("vendor")):
        for ca in list(left):
            cb = next((c for c in right if by(c) == by(ca)), None)
            if cb is not None: pairs.append((ca, cb)); left.remove(ca); right.remove(cb)
    return pairs, left, right


def compare(a, b):
    """The comparison as data: {'same_week', 'structure': [differences], 'text': {...}, 'verdict'}."""
    diff, notes = [], []
    same_week = a.get("week") == b.get("week")
    if not same_week: diff.append(f"week differs: {a.get('week')!r} vs {b.get('week')!r}")
    for side, w in (("A", a), ("B", b)):      # a repeated card id attaches one card's text to another card's accounts: never "equivalent"
        ids = [c.get("id") for c in w["cards"] if isinstance(c, dict) and c.get("id")]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup: diff.append(f"duplicate card {'id' if len(dup) == 1 else 'ids'} in {side}: {', '.join(dup)}")
    va, vb = [c.get("vendor") for c in a["cards"]], [c.get("vendor") for c in b["cards"]]
    if sorted(map(str, va)) != sorted(map(str, vb)):
        diff.append(f"card vendors differ: only in A {sorted(set(map(str, va)) - set(map(str, vb)))}, only in B {sorted(set(map(str, vb)) - set(map(str, va)))}"
                    + ("" if len(va) == len(vb) else f"; card counts {len(va)} vs {len(vb)}"))
    elif va != vb: notes.append(f"the cards are the same vendors in a different order (a score tie, or a clock, can do that): {va} vs {vb}")
    pairs, only_a, only_b = pair_cards(a["cards"], b["cards"])
    tests_same = 0
    for ca, cb in pairs:
        ta, tb = sorted(ca.get("tests") or []), sorted(cb.get("tests") or [])
        if ta == tb: tests_same += 1
        else: diff.append(f"tests differ on the {ca.get('vendor')} card: {ta} vs {tb}")
    for kind in ("risks", "wins"):
        ka, kb = [r.get("vendor") for r in a.get(kind) or []], [r.get("vendor") for r in b.get(kind) or []]
        if ka != kb: diff.append(f"{kind} vendors differ: {ka} vs {kb}")
    # text lines
    total = differ = model_vs_template = 0; examples = []
    def line(label, x, y, src_x=None, src_y=None):
        nonlocal total, differ, model_vs_template
        if x is None and y is None: return
        total += 1
        if (x or "") != (y or ""):
            differ += 1
            if src_x and src_y and src_x != src_y and "model" in (src_x, src_y): model_vs_template += 1
            elif len(examples) < 3: examples.append(label)
    for k in TOP_TEXT: line(k, a.get(k), b.get(k), (a.get("model") or {}).get("status") == "ok" and "model" or "template",
                            (b.get("model") or {}).get("status") == "ok" and "model" or "template")
    for ca, cb in pairs:
        for k in CARD_TEXT: line(f"{ca.get('vendor')} card {k}", ca.get(k), cb.get(k), ca.get("text_source"), cb.get("text_source"))
    for kind in ("risks", "wins"):
        for n, (ra, rb) in enumerate(zip(a.get(kind) or [], b.get(kind) or []), 1):
            line(f"{kind[:-1]} line {n} ({ra.get('vendor')})", ra.get("line"), rb.get("line"), ra.get("line_source"), rb.get("line_source"))
    return {"same_week": same_week, "cards": (len(a["cards"]), len(b["cards"])), "cards_paired": len(pairs), "tests_same": tests_same,
            "structure": diff, "notes": notes, "text_total": total, "text_differ": differ, "text_model_vs_template": model_vs_template,
            "text_other": differ - model_vs_template, "text_examples": examples, "verdict": "EQUIVALENT" if not diff else "DIFFERENT"}


def main(argv):
    if len(argv) != 2 or argv[0].startswith("-"):
        print(__doc__); return 2
    try: a, b = load(argv[0]), load(argv[1])
    except ValueError as e:
        print(e); return 2
    r = compare(a, b)
    print(f"A: {argv[0]}  week {a.get('week')}, built {a.get('built_at')}, {len(a['cards'])} cards, {len(a.get('risks') or [])} risks, {len(a.get('wins') or [])} wins")
    print(f"B: {argv[1]}  week {b.get('week')}, built {b.get('built_at')}, {len(b['cards'])} cards, {len(b.get('risks') or [])} risks, {len(b.get('wins') or [])} wins")
    print(f"structure: same week {'yes' if r['same_week'] else 'NO'}; {r['cards_paired']} of {max(r['cards'])} cards paired; same tests on {r['tests_same']} of {r['cards_paired']} paired cards")
    for d in r["structure"]: print(f"  DIFFERENCE: {d}")
    for d in r["notes"]: print(f"  note: {d}")
    print(f"text: {r['text_differ']} of {r['text_total']} written lines differ ({r['text_model_vs_template']} where one side is model-written and the other template text; {r['text_other']} other)")
    if r["text_examples"]: print(f"  other differences, e.g.: {'; '.join(r['text_examples'])}")
    print(f"verdict: {r['verdict']} (decided by the structure; the text counts are for information)")
    return 0 if r["verdict"] == "EQUIVALENT" else 1


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]): print((__doc__ or "").strip()); sys.exit(0)      # usage, before anything is read or written
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""Turn a rendered customer deck (.pptx) into a PDF and one small PNG per slide, for the README and the showcase.

Usage: python3 scripts/deck_previews.py <deck.pptx> <out_dir> [--dpi 70]
Writes <out_dir>/<name>.pdf and <out_dir>/<name>-1.png, -2.png ... (LibreOffice headless, then pdftoppm).
This is layout only: it adds no words and reads nothing but the .pptx. A .csm.pptx (the CSM's copy, with notes and
evidence) is refused: only the customer copy is ever published. If LibreOffice or pdftoppm is missing it says so and
writes nothing; it never fakes a preview.
"""
import shutil, subprocess, sys, tempfile
from pathlib import Path

def count_noun(n, word):
    """'1 file', '2 files' (this script stands alone, so it does not import common.plural)."""
    return f"{n} {word}" + ("" if n == 1 else ("es" if word.endswith(("s", "x", "ch", "sh")) else "s"))

def main(argv):
    dpi = "70"
    if "--dpi" in argv:
        i = argv.index("--dpi"); dpi = argv[i + 1]; del argv[i:i + 2]
    if len(argv) != 2: sys.exit(__doc__)
    deck, out = Path(argv[0]), Path(argv[1])
    if deck.name.endswith(".csm.pptx"): sys.exit("refused: a .csm.pptx is the CSM's copy and is never published")
    if not deck.is_file() or deck.suffix != ".pptx": sys.exit(f"not a .pptx file: {deck}")
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice or not shutil.which("pdftoppm"):
        sys.exit("missing: " + ", ".join(n for n, ok in (("LibreOffice (soffice)", soffice), ("pdftoppm", shutil.which("pdftoppm"))) if not ok) + "; no preview written")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", t, str(deck)], check=True, capture_output=True, timeout=180)
        pdf = Path(t) / (deck.stem + ".pdf")
        shutil.copy(pdf, out / pdf.name)
    subprocess.run(["pdftoppm", "-png", "-r", dpi, str(out / (deck.stem + ".pdf")), str(out / deck.stem)], check=True)
    for p in sorted(out.glob(deck.stem + "-*.png")):   # pdftoppm pads the number for long decks (-01); keep -1 style
        n = p.stem.rsplit("-", 1)[1]
        if n.startswith("0") and n.lstrip("0"): p.rename(p.with_name(f"{deck.stem}-{n.lstrip('0')}.png"))
    print(f"wrote {out / (deck.stem + '.pdf')} and {count_noun(len(list(out.glob(deck.stem + '-*.png'))), 'PNG')}")

if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]): print((__doc__ or "").strip()); sys.exit(0)      # usage, before anything is read or written
    main(sys.argv[1:])

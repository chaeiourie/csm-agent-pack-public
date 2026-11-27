#!/usr/bin/env python3
"""Print a playbook with the company's own words filled in. No model.

Playbooks in playbooks/ name the company, the core product, the add-on a play is about, the unit the company counts and what "live"
is called with placeholders ({{company}}, {{core_product}}, {{unit}}, {{units}}, {{live_word}}, {{live_noun}}, {{addon}}, {{addon:<ticket_category>}},
{{pattern}}; capitalised forms such as {{Units}} start a sentence). This script resolves them from config/company.json. The drafter reads
a play through this script, never the raw file, so no placeholder of this kind reaches a draft. Per-account merge fields ({{first_name}},
{{count}}...) are left for the drafter to fill from the fact sheet.

Usage: python3 scripts/render_playbook.py <play> [--template] [--measure units|volume]      (--template prints only the draft template)
       (--measure: for a company that counts units AND a usage volume, the words of the measure that fired; --signal <signal id> picks it from the id:
        an id ending -usage is the volume signal. A play read with neither prints the words for both.)
       python3 scripts/render_playbook.py --list                    (the plays, with their message type)
"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_playbooks
from common import VOCAB_TOKEN, signal_measure, company

def main(argv):
    if "--list" in argv:
        for f in sorted((check_playbooks.ROOT / "playbooks").glob("*.md")):
            p = check_playbooks.parse(f); print(f"{p['name']}\t{p['message_type']}")
        return 0
    measure = argv[argv.index("--measure") + 1] if "--measure" in argv and argv.index("--measure") + 1 < len(argv) else None
    sig = argv[argv.index("--signal") + 1] if "--signal" in argv and argv.index("--signal") + 1 < len(argv) else None
    if sig and not measure: measure = signal_measure({"signal_id": sig})
    names = [a for a in argv if not a.startswith("--") and a != measure and a != sig]
    if len(names) != 1: print(__doc__); return 2
    p = check_playbooks.load(names[0], measure=measure)
    if p is None: print(f"STOP: no playbook named {names[0]} in playbooks/"); return 1
    out = p["template"] if "--template" in argv and p["template"] else p["text"]
    left = VOCAB_TOKEN.findall(out)
    if left: print(f"STOP: unresolved placeholder(s) {sorted(set(left))}"); return 1
    if measure is None and ((company() or {}).get("usage") or {}).get("value_basis") == "both" and "licence or allowance" in out.splitlines()[0]:
        print("NOTE: this company counts units and a usage volume; the title below names both. Read the play again with --measure units or --measure volume (or --signal <signal id>) for the measure that fired.", file=sys.stderr)
    print(out); return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

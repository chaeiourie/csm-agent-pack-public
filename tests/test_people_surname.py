#!/usr/bin/env python3
"""D21 (people named in a draft) must not read a person's SURNAME as a first name just because another customer's
contact has that first name. Found in the 28 Nov rehearsal: "Rory Rudd", "Keane" and "Nell" forced drafters to drop surnames.
Run: python3 tests/test_people_surname.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import draft_lib
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

draft_lib.accounts = lambda: {
    "A1": {"contacts": [{"first_name": "Rory", "last_name": "Rudd"}], "ae_owner": "Dana Whitlock"},
    "A2": {"contacts": [{"first_name": "Rudd", "last_name": "Other"}]},        # another customer's contact whose FIRST name is Rudd
}
draft_lib.company = lambda: {"csm": {"name": "Sam Rivera"}}
sheet = {"facts": [{"id": "F3", "kind": "contact", "first_name": "Rory", "last_name": "Rudd", "email": "rory@a1.example"}]}
un, unk = draft_lib.people_check("Rory Rudd asked about the renewal.", sheet, {"F3"})
check("a surname that is another customer's first name is not 'named on no fact'", not unk and not un, f"{un} {unk}")
un, unk = draft_lib.people_check("Please ask Rudd about the renewal.", sheet, {"F3"})
check("the same word on its own, with no first name before it, is still checked", unk == ["Rudd"], f"{un} {unk}")
un, unk = draft_lib.people_check("Rory Rudd and then Rudd Other joined.", sheet, {"F3"})
check("a real second person with that first name is still caught", "Rudd Other" in unk, f"{un} {unk}")
sys.exit(1 if fails else 0)

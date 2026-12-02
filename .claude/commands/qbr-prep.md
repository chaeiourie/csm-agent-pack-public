---
description: Review deck for one white-glove account, written by the engagement-drafter, checked and held for the CSM. On demand; the daily scan also drafts one when a qbr action is open.
argument-hint: <account id or name>
---
Account: $ARGUMENTS

A review deck is the CSM's slides for a business review. The engagement-drafter writes every word; scripts only compute the facts, check the deck and lay it out. Nothing is sent and nothing goes to the customer: the deck is held for the CSM.

<today> below is the date `python3 scripts/run_date.py --date` prints (the run date, never the system clock); any "in N days" comes from the fact sheet or `python3 scripts/run_date.py --days-to <date>`, never your own count.

1. If state/KILL_SWITCH exists, stop and say so. Find the account id as in /account-prep. If the account is a scale account, say a review deck is for white-glove accounts and stop (the account's open actions still get their usual drafts).
2. `python3 scripts/fact_sheet.py --account <id>` and `python3 scripts/render_playbook.py qbr`, so the sheet and the play are current. Read state/capabilities.md; anything not assessed goes in the summary.
2b. Before the drafter chain starts, tell the CSM in one line: "this starts about 4 agent call(s) (a drafter, a verifier and usually one fix round), about 6 to 10 minutes" (the drafter and then the verifier and, if a check fails, the drafter again), and carry on unless they say stop. These are the pack's rough figures, not a forecast.
3. Call the **engagement-drafter** agent for this one account in **review mode** (tell it so: "review mode, account <id>, today <today>"). It reads the skills qbr-builder and deck-builder and writes drafts/<today>/<id>.plan.md, decks/<today>/<id>-review.deck.json (the deck, with `"kind": "review"`) and drafts/<today>/<id>-internal-self.md (the note to the CSM that names the deck). It then renders `<id>-review.pptx` (customer copy), `<id>-review.csm.pptx` (the CSM's copy with notes and an appendix) and the PDF. If it decides the facts are too thin for a deck, it writes the plan and the note only; report that as the result.
4. Check: `python3 scripts/draft_checks.py drafts/<today>/<id>-internal-self.md`. Any FAIL goes back to the drafter once with the output.
5. Call the **evidence-verifier** agent with drafts/<today>/<id>-internal-self.md (it reads the deck beside it). On a fail, send its must_fix list back to the drafter once and verify again. After two fails, leave the files, say the deck is not verified and list what failed.
6. Tell the CSM: the paths of the customer .pptx and PDF and the CSM copy, how many slides, what the plan left out and why, and every item the note asks them to confirm. Say the deck is a draft held for the CSM and was not sent. Internal output: no customer draft is created, nobody is contacted.

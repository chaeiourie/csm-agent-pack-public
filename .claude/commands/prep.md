---
description: Prepare for one account - a prep sheet (the default), a business review outline (qbr), its renewal position (renewal), a first look at a new account (onboard), a customer-meeting deck (meeting), or a deck in Canva (deck).
argument-hint: <account id or name> [qbr|renewal|onboard|deck|meeting <purpose>]
---
Input: $ARGUMENTS

Look first at the second-to-last word: if it is `meeting`, the last word is the purpose (so `renewal` there is a purpose, not the renewal procedure). Otherwise the last word picks the procedure. The rest is the account. Follow that command file exactly, with the account as its argument. The old command names still work.
- no keyword: follow .claude/commands/account-prep.md (/account-prep).
- `qbr` or `review`: follow .claude/commands/qbr-prep.md (/qbr-prep).
- `onboard` or `new`: follow .claude/commands/onboard-account.md (/onboard-account).
- `renewal`: follow .claude/commands/renewal-review.md (/renewal-review) for this one account only: steps 1 to 5, list just this account, and print the result instead of writing the monthly file.
- `meeting <purpose>` (purpose: `kickoff`, `success-plan`, `renewal`, `exec-reconnect` or `onboarding`): follow .claude/commands/meeting-deck.md (/meeting-deck). The purpose is required; without one, list the five and stop.
- `deck`: the attended Canva flow below. Only with the CSM at the screen; never from a scheduled run.
If the name matches more than one account, list them and stop. If state/KILL_SWITCH exists, stop and say so. Internal output for the CSM only: no customer draft is created and nobody is contacted.

## deck mode (attended; the CSM is watching)
The local .pptx is always the deliverable. This mode brings one deck into the CSM's own Canva as a private design. Never in a scheduled run (the guard pauses these tools for a person: mode approve).
1. Pick the deck: decks/<today>/<account_id>-*.deck.json whose draft has a `.verdict.json` with verdict pass and an unchanged hash (python3 scripts/validate_outputs.py). No verified deck: say so and stop. The deck JSON is the only source of text; add nothing.
2. Run `python3 scripts/brand_setup.py --check`. No `canva_brand_template_id` recorded: say "the .pptx is the deliverable" and how to bring it in by hand (Canva > Create > Upload or Import the .pptx from decks/<today>/), then stop. Tools not mapped: show the lines it printed and stop.
3. Template recorded: `mcp__Canva__get-brand-template-dataset` (fields), then `mcp__Canva__create-design-from-brand-template`. Open the editing transaction with `mcp__Canva__read-design` (open_transaction true, thumbnails).
4. Fill it with `mcp__Canva__edit-design`, finalize keep_open: `replace_text` / `find_and_replace_text` for each heading and bullet, `replace_speaker_notes` for the notes (the deck JSON's text, nothing else). If the template has fewer pages than the deck, say which slides were not placed.
5. Show the CSM the preview and ask "Save this design?". Commit (`finalize: commit`) only after the CSM says yes; if the CSM declines or is unsure, `finalize: cancel`. Give the CSM the design link. Never share, publish as a brand template, comment, move or delete anything.

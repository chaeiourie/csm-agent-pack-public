---
description: A customer-meeting deck (5 to 8 slides) for one account and one purpose - kickoff, success-plan, renewal, exec-reconnect or onboarding. On demand, held for the CSM, never sent.
argument-hint: <account id or name> <purpose>
---
Input: $ARGUMENTS

Reached through `/prep <account> meeting <purpose>`. Internal output for the CSM: nothing is sent, nobody is contacted, no calendar event is made.

<today> below is the date `python3 scripts/run_date.py --date` prints (the run date, never the system clock); any "in N days" comes from the fact sheet or `python3 scripts/run_date.py --days-to <date>`, never your own count.

1. If state/KILL_SWITCH exists, stop and say so. Find the account id as in /account-prep; more than one match: list them and stop.
2. Map the purpose to the deck's `purpose` value: `kickoff` -> kickoff; `success-plan` -> success_plan_review; `renewal` -> renewal_prep (a conversation with no commercial terms); `exec-reconnect` -> exec_reconnect; `onboarding` -> onboarding_check. Any other word: list the five and stop.
3. `python3 scripts/fact_sheet.py --account <id>`, then call the **engagement-drafter** agent for this one account with: the purpose, "meeting deck requested by the CSM", and the section "Meeting deck" of its instructions. It reads the skills meeting-deck and deck-builder, writes `decks/<today>/<id>-meeting-<purpose>.deck.json` (kind meeting, 5 to 8 slides, every word its own), a short held cover draft whose header points at the deck, and the plan. If it judges the facts cannot support the purpose it writes the plan only and says why; relay that reason and stop.
4. `python3 scripts/render_deck.py decks/<today>/<id>-meeting-<purpose>.deck.json --pdf`. Refusals name the rule and slide: send them back to the drafter once.
5. Call the **evidence-verifier** agent on the cover draft (it checks the deck too). On a fail, return the must_fix list to the drafter once and verify again; after two fails say the deck is not ready and why.
6. Tell the CSM the paths of the customer copy (`<name>.pptx`, `<name>.pdf`) and the plan, and the verdict. The `.csm.pptx` (speaker notes and evidence) is the CSM's own and never goes to the customer. Say plainly which facts were "not available" on the slides. The CSM presents or sends it; to bring it into Canva use `/prep <account> deck`.
If the plan says the deck was declined, that is the result: show the reason.

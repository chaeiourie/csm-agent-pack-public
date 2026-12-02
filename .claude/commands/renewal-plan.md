---
description: Internal renewal plan for one account - renewal position, stakeholder map, risks with proposed mitigations, asks for the AE. /prep <account> renewal plan. Internal only.
argument-hint: <account id or name>
---
Input: $ARGUMENTS

1. If state/KILL_SWITCH exists, stop and say so. Find the account.
2. `python3 scripts/renewal_plan.py "<account>"`. It gathers the facts (state/renewal_plan/<run date>/<id>.facts.json). You write nothing before reading them.
3. Call the engagement-drafter to write state/renewal_plan/<run date>/<id>.renewal-plan.md, for the CSM and the AE only, with these sections and no others: Renewal position; Stakeholder map (roles, last activity, gaps); Risks (each with its evidence from the facts, and a mitigation marked "proposed"); Asks for the AE (from asks_for_ae, each with the reason); Not available.
   - Every number, date and name is copied from the facts file. Do no arithmetic and no date maths. Mark estimated, derived and assumed values as the facts do.
   - Never promise or imply a price, discount, contract term, roadmap date or legal position. Never name another customer. No customer email is created.
   - This is separate from the renewal meeting deck: the deck carries no renewal content.
4. `python3 scripts/renewal_plan.py check "<account>"`. If it says FAIL, fix the plan so every figure is in the facts file and run it again.
5. Show the plan. Say what was not available.

# Live runs: the account review's lead choice

Recorded 27 Nov 2026 in a throwaway copy of the repository (demo data, run date 2026-11-14). The account-reviewer and engagement-drafter were run as subagents on a model, not written by hand.

- Five accounts were reviewed with the data as shipped: 001TR00030000DUMMY, 001TR00040000DUMMY, 001TR00010000DUMMY, 001TR00020000DUMMY, 001TR00060000DUMMY. Two named a lead (001TR00030000DUMMY, 001TR00010000DUMMY), none changed a play and none folded anything. The reviewers gave a reason each time (different causes, or different message types).
- Three accounts were then reviewed again after a CSM note was added to the copy's `data/accounts/<id>.json` (the CSM's own words; the note is not in the repository's data):
  - 001TR00040000DUMMY: "Tom Walker told me the supervisors were confused by crew groups, never finished setting them up and then stopped logging in. He thinks that is why fewer seats are active."
  - 001TR00020000DUMMY: "Kestrel's ops lead told me by phone that she held back the timesheet rollout because she was unhappy with how a support case was handled. The low score and the timesheet gap are the same issue."
  - 001TR00030000DUMMY: "The champion told me the COO's push is about the price of the bundle, not Wrenchly: no competitor is in the running for field crews. The worry is the bundle price at renewal."
  With the notes, all three folded one action into the lead, and the third changed the lead's play (competitive-defence to bundling-defence).
- `queue_after_apply.json`: the ranking's result for those three accounts. `001TR000N0000DUMMY.json`: the stored reviews. The drafter's plans and drafts are in `../drafter_judgement/edge_folded_group`, `edge_folded_note` and `edge_reviewer_play`.

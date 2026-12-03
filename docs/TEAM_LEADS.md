# Team leads: what this does and does not do

This pack supports **one Customer Success Manager and that CSM's own book**. It is not a team tool. A team lead can use two things from it and should know the limits of both.

## What a lead can use

- `python3 scripts/forecast.py` (or "forecast" in chat): renewals by month with ARR, ARR by status and by risk band, ARR at risk (accounts whose status is Red or Yellow), and the change since an earlier snapshot of the same file. The first run has no earlier snapshot, so the change says "not available" until a week of runs exists.
- `python3 scripts/forecast.py --summary`: five lines to paste into a VP update. Every figure in them comes from the forecast, nothing is written from memory.
- `python3 scripts/forecast.py --renewals`: the one renewal list. The weekly plan and the monthly renewal review both copy it, with renewals inside 30 days (and any date already past) first.

## What it does not do

- It does not roll up several CSMs. Each copy of the pack holds one CSM's exports; adding the numbers of several copies is the lead's own step, and the pack has no way to check it.
- It does not forecast GRR or NRR. Those need last year's book, which no export holds. The forecast says "not available".
- It never adds ARR across currencies: each currency has its own total.
- It does not estimate which renewals will be lost. "At risk" is the pack's own Red or Yellow status, a count and a sum, not a probability.
- Cover and handover between CSMs: see `/prep <account> handover [to: <name>]` and `/cover <csm>`; they prepare a pack for the person taking over, they do not change who owns the account in Salesforce or Gainsight.

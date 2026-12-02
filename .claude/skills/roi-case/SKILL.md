---
name: roi-case
user-invocable: false
description: How the ROI figure in an expansion signal is produced, how to read it, how assumptions must be labelled, and when it may not appear in customer copy. Used by expansion-scout and engagement-drafter.
---
# ROI case

The cost of a recurring problem is computed by `scripts/roi.py`, never by a model:

```
annual_cost = tickets_per_year x minutes_per_ticket / 60 x loaded_hourly_cost
```

1. `scripts/expansion_triggers.py` already attaches the result to every ticket-pattern candidate (E-02, E-03 and E-12 to E-15: one per add-on or product that answers a ticket category) as `roi`. A company with no such product has none of these candidates: then there is no ROI case, and you write "not assessed: no ticket-pattern triggers configured", never an invented one. A company that prices by usage reads the same block: the figure is the cost of the recurring problem, not a price. To see it alone: `python3 scripts/roi.py --account <id> --play <the play named in config expansion.E-xx.play>`.
2. Read the block. Example (invented account and figures):
   ```json
   {"play": "<the play named in config>", "category": "<a ticket category id>", "tickets_90d": 8, "tickets_per_year": 32.4, "annual_hours": 13.5,
    "annual_cost": 608, "currency": "USD", "inputs": {"minutes_per_ticket": 25, "loaded_hourly_cost": 45},
    "assumptions": [{"input": "minutes_per_ticket", "value": 25, "label": "assumption, please confirm"},
                    {"input": "loaded_hourly_cost", "value": 45, "label": "assumption, please confirm"}],
    "use_in_customer_copy": false, "note": "Below the minimum of 40 hours a year: for the CSM only. ..."}
   ```
3. `tickets_90d` is the customer's own count. `tickets_per_year` is that count annualised by the script. Everything listed under `assumptions` is ours, not theirs.
4. `use_in_customer_copy: false` means the figure is too small to help: it goes to the CSM only. A draft then leads with the pattern ("your team raised eight tickets about <the category, in words> in three months"), never with hours or money.
5. `use_in_customer_copy: true`: a draft may show the figure, with every assumption printed beside it as "assumption, please confirm", and a question inviting the customer to correct the inputs.
6. Never restate an assumed input as the customer's own ("you spend 25 minutes per ticket"). Never add a price for the product. Never recompute, round or annualise differently.

The three most likely mistakes:
1. Dropping the assumptions list when copying the figure.
2. Using a figure whose `use_in_customer_copy` is false in a customer draft.
3. Doing the arithmetic again by hand and getting a different number.

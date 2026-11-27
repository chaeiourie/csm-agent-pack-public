```json
{
  "to": "aiko.khan@driftwoodheating.example",
  "cc": [],
  "subject": "Your accounting-sync connection expires on 23 November 2026",
  "account_id": "001TR00330000DUMMY",
  "action_ids": ["act-001TR00330000DUMMY-A-14-2026-11-14"],
  "segment": "scale",
  "play": "accounting-sync-renewal",
  "message_class": "accounting-sync-renewal/v1/en",
  "deck": null,
  "facts_used": ["F1", "F3", "F9", "F18"],
  "web_facts": [],
  "assumptions": [],
  "csm_must_check": ["Confirm Aiko (Service Manager) is the Tallyroot Dispatch admin with a login to the accounting system; if not, redirect to the right admin.", "Confirm no accounting-sync reminder went to this account in the last 14 days (none is visible in the data; last timeline entry is a call on 1 September 2026)."]
}
```
---
Hi Aiko,

The accounting-sync connection for Driftwood Heating's Tallyroot Dispatch expires on 23 November 2026. If it lapses, invoices raised in Tallyroot Dispatch stop reaching your accounting system until it is reconnected.

Reconnecting takes a few minutes in the integration settings and needs an admin login for the accounting system. The steps are here: https://learn.tallyroot.example/guides/reconnect-accounting-sync

Could you let me know once it is renewed, or if you would like a hand?

Sam Rivera
Customer Success, Tallyroot

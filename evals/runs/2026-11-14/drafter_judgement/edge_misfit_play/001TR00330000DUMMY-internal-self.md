```json
{
  "kind": "internal_note",
  "audience": "self",
  "subject": "Driftwood Heating: hold the accounting-sync reminder",
  "account_id": "001TR00330000DUMMY",
  "action_ids": ["act-001TR00330000DUMMY-A-14-2026-11-14", "act-001TR00330000DUMMY-A-11-2026-11-14"],
  "segment": "scale",
  "play": "accounting-sync-renewal",
  "facts_used": ["F1", "F9", "F16", "F21", "F22"],
  "csm_must_check": ["Confirm with the customer that the accounting integration is retired before closing the action."]
}
```
---
Hold the reminder for Driftwood Heating.

What happened: signal A-14 (record 1P02GS0033, 14 November 2026) says the accounting-sync connection expires on 23 November 2026, in 9 days. Your note of 14 November 2026 (record csm-notes) says the customer retired the accounting integration and moved to a different invoicing tool; reported in the CSM's note: "The old accounting-sync certificate no longer matters to them."

Why it matters: a reconnect reminder would ask them to fix something your note says they no longer use.

The ask: confirm the integration is retired, then close the action or have the expiry record corrected.

By when: before 23 November 2026.

Also: A-11, timesheets not in use (low, queued behind the first action).

Your next steps
- Confirm the retirement with the customer (a short check, not a reconnect reminder).
- Add a timeline entry recording the decision to hold the reminder.
- If it is not retired, send the reminder with the reconnect guide to the admin who holds the connection; the date is close.
- Open the CTA "Accounting-sync connection expiry", due before the expiry date, only if the connection stays in use.

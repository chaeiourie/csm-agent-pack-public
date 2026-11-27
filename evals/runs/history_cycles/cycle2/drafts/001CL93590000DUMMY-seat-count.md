```json
{
  "to": "ben.lee@slatecoveacademy.example",
  "cc": [],
  "subject": "A change in your managed seat count",
  "account_id": "001CL93590000DUMMY",
  "action_ids": ["act-001CL93590000DUMMY-A-04-2026-11-14"],
  "segment": "white_glove",
  "play": "usage-drop-check",
  "message_class": "usage-drop-check/v1/en",
  "deck": "decks/2026-11-14/001CL93590000DUMMY-activation-check.deck.json",
  "facts_used": ["F1", "F2", "F5", "F7", "F18", "F24", "F33"],
  "web_facts": [],
  "assumptions": ["Ben Lee, Dispatch Administrator (Admin), is the person who can say what changed in the seat count; the playbook says to ask the admin."],
  "csm_must_check": [
    "White glove: this is a draft for you to edit and send yourself; nothing is sent.",
    "Confirm Ben is the right recipient and whether to copy Priya Parata (Champion, most recent contact activity on file).",
    "Support-escalation CTA is also open (F20): confirm with support that the three closed P1s need nothing further before this goes out, since the playbook says no other outreach while a P1 is open (none is shown as open on the sheet).",
    "Decide whether to attach the deck or keep it for a call; it states only their activation figures and questions.",
    "Do not state a cause: the January seasonality note on the account is a stale CSM note, not a confirmed explanation."
  ]
}
```
---
Hi Ben,

The number of seats activated in Tallyroot Dispatch for Slate Cove Academy has changed over the last few weeks. 1006 of 1200 licensed seats were activated on 17 October 2026 (83.8%), against 824 of 1200 on 14 November 2026 (68.7%). Activation was 88.9% on 15 August 2026.

If that matches seats you retired or returned, no action is needed. If it does not, I would like to help find the cause with you.

Could you tell me what changed in the fleet over that period? A short reply is enough, or I can set up a working session. If it helps to check the activation path, this guide covers the identity provider, provisioning rule and scope: https://learn.tallyroot.example/guides/activation-checklist

Sam Rivera
Customer Success, Tallyroot

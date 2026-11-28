```json
{
  "to": "vikram.nguyen@hilltopwindowcleaning.example",
  "cc": [],
  "subject": "A question your team has asked 5 times",
  "account_id": "001TR00320000DUMMY",
  "action_ids": ["act-001TR00320000DUMMY-A-10-2026-11-14"],
  "segment": "scale",
  "play": "education-pack",
  "message_class": "education-pack/v1/en",
  "deck": "decks/2026-11-14/001TR00320000DUMMY-crew-groups.deck.json",
  "facts_used": ["F1", "F3", "F5", "F19"],
  "web_facts": [],
  "assumptions": ["Only the count (5 times in 90 days) is stated; the topic is left for the customer to name."],
  "csm_must_check": [
    "F19 names crew groups for inactive crew members, but the five ticket subjects on the record read 'How do I set up a recurring maintenance job'. The email deliberately names no topic and links no resource; once the customer names the question, send the matching resource from config/resources.json.",
    "Vikram raised two of the five tickets and Chitra Kim the other three; confirm Vikram is the right person to receive this.",
    "Confirm the deck footer reads: \"Prepared by Sam Rivera for Hilltop Window Cleaning\" (the name and wording are yours to change before the deck goes anywhere)."
  ]
}
```
---
Hi Vikram,

The same how-to question has been raised with support 5 times in 90 days for Tallyroot Dispatch. I would like to make sure the answer is easy to find for everyone on your team.

Which question is it that keeps coming up? Reply with a line and I will send the best material we have on it. If you would rather go through it together, I can run a short working session on your own set-up.

Sam Rivera
Customer Success, Tallyroot

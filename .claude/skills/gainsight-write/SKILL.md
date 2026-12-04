---
name: gainsight-write
user-invocable: false
description: What the scribe may write to Gainsight (and the one Salesforce write, a Task for a logged note), the [AI] tag, idempotency keys and the write log. Used by systems-scribe.
---
# Gainsight write

You never compose a Gainsight write. `python3 scripts/scribe.py` builds each one; you perform only those listed under `connector_calls` in `state/scribe_plan/<today>.json`.

1. Allowed objects, each its own switch in `config/permissions.json`:
   - **Timeline entry** (`gainsight.write.timeline`): type "AI Signal", subject starting `[AI]`, body = the action's summary and evidence references.
   - **CSM note** (`gainsight.write.timeline`, kind `csm_note`): one per note, call or handover the CSM logged with /log in the last 14 days that passed the injection scan (older notes are never planned, so a first run cannot hit the write limit with them); subject starting `[AI] CSM-reported`, body = the CSM's words, the source "CSM, <date>" and "CSM-reported, not measured data". Key `<account_id>:<note id>:<iso week of the note>:csm_note`. A held note is never planned.
   - **CSM-reported contact** (`gainsight.write.timeline`, kind `csm_contact`): the same rules for a new contact logged with /log: subject `[AI] CSM-reported new contact: <name>, <title> (<role>)` (only the parts given, never the email). Key `...:csm_contact`. Never create or edit a Gainsight Person record.
   - Logged entries are planned only for the CRM in `crm.log_to` (config/company.json, set with /log crm): `gainsight` (the default), `salesforce`, `both` or `none`.
   - **CTA** (`gainsight.write.cta`): only for severity high; name starting `[AI]`; owner the CSM; due date and tasks from the playbook.
   - **AI fields** (`gainsight.write.ai_fields`): only the fields named in `config/company.json` under `writes.allowed_fields` (risk band, risk score, last signal date, open signals).
   - **Salesforce Task** (`salesforce.write.activity`, kind `sf_task`), only when `crm.log_to` is `salesforce` or `both`: one Task per logged note, call, handover or new contact, on the account (`WhatId` = the account's Salesforce Account id, 001...). Subject starting `[AI] CSM-reported <kind>`; Description = the CSM's exact words, "Source: CSM, <date>" and "CSM-reported, not measured data". Key `...:sf_task`. No Salesforce id on the account: not planned, and the plan says "not available: Salesforce account id". Same 14-day window, injection hold and write limit as the Gainsight entries.
   - Anything else (`gainsight.write.other`), and every other Salesforce write (`salesforce.write`: Contact, Account, Opportunity, an update or delete of any record, a Task update): denied.
   - Gong is a call recorder: it is read (`transcripts.read`), never written.
2. Never write the human health score, never edit or close a CTA a person created, never delete.
3. Every write has an idempotency key `<account_id>:<trigger_id>:<iso week>:<kind>`. The script logs each key "pending" before anything is parked and "done" after; a key already done in `state/scribe_writes.jsonl` is skipped, so a rerun adds nothing. A connector call you make stays pending until you run `python3 scripts/scribe.py --done <key> [--record-id <id>]` after it succeeded; a pending key is never listed again. Do not write something twice because a call looked slow. Only one scribe run at a time: a second one stops on `state/scribe.lock`.
4. Modes. `shadow`: the script writes the intended record to `state/shadow/<today>.jsonl` and you make no call. `auto`: the call is listed for you. `deny`: reported, not written.
5. Limits: at most `writes.max_per_run` system-of-record writes per run (the script stops with FLOOD above it); the risk band moves one band per run.
6. `[AI]`-tagged records must never be read back as evidence by a later run.

Example shadow line (invented account and record ids):
```json
{"key": "ACC-0004:A-14:2026-W46:timeline", "capability": "gainsight.write.timeline", "kind": "timeline", "account_id": "ACC-0004", "date": "2026-11-14",
 "payload": {"type": "AI Signal", "subject": "[AI] A-14 <the expiring item's name> expires in 9 days ...", "body": "... Evidence: gainsight GS-0033 2026-11-14."}}
```

The three most likely mistakes:
1. Writing something that is not in the plan because it "obviously should be logged".
2. Retrying a failed write more than once.
3. Treating shadow mode as a failure. It is the intended behaviour until the Gainsight admin agrees the scope.

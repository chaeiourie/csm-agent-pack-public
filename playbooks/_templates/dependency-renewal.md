# [[play]]: [[Dependency]] expiring or expired

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

## Trigger
[[trigger]]

## Goal
Get the [[dependency]] renewed before it lapses.

## Check first
- Exact expiry date from the record.
- Who is the {{core_product}} admin (not an executive)?
- Has a reminder already gone in the last 14 days?
- Is there a renewal guide in config/resources.json? If not, offer to go through the steps with the admin instead of linking one.

## Steps for the CSM
1. Send the reminder to the admin, with the renewal guide when one is listed.
2. If it is close to expiry and there is no reply, call.

## Internal tasks
- Timeline entry.
- Task 'Renew the [[dependency]]', due before the expiry date.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: Your [[dependency]] expires on {{date}}

Hi {{first_name}},

The [[dependency]] for {{account_name}}'s {{core_product}} expires on {{date}}. If it lapses, the part of {{core_product}} that relies on it can stop working until it is renewed.

The steps to renew it are here: {{resource_link}}

Could you let me know once it is renewed, or if you would like a hand?

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not send to an executive.
- Do not send twice in 14 days.

## Exit condition
The expiry date on record moves out.

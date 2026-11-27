# education-pack: Repeated how-to questions, or a platform capability question

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-10, or a dismissed platform_capability_question

## Goal
Answer the question behind the tickets with the best two or three resources.

## Check first
- Which topic exactly?
- Resources for that topic in config/resources.json.

## Steps for the CSM
1. Pick at most three resources.
2. Offer a working session.
3. For a platform capability question, a short Decide explainer: what the platform's own feature does, what {{core_product}} adds, fairly.

## Internal tasks
- Timeline entry.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: Resources on {{topic}}

Hi {{first_name}},

Your team has asked about {{topic}} a few times recently, so I pulled together the most useful material: {{resource_link}}

If it would be quicker to go through it live, I am happy to set up a short session.

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Education contains no pitch.
- Links only from config/resources.json.

## Exit condition
The questions stop, or the session is held.

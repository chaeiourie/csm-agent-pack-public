# The weekly brief's optional text step

## What the weekly brief does

Once a week a scheduled job in your own copy of this repository (the GitHub Actions workflow `sentinel-weekly.yml`) checks your competitors' public news and pages and builds a short brief. Your agents match its cards to your accounts. This part always runs and needs no key.

The scheduled job is a GitHub Actions workflow, so it exists only if you cloned the pack and pushed your own copy to GitHub. If you installed Stuey as a plugin there is no such job: `/weekly-plan` builds the brief on your own machine (`python3 apps/sentinel/run.py --check-only --live`), and the optional text step stays off, with the standard wording, which loses nothing else.

## What is off until you switch it on

An optional extra step lets Claude write the card and headline wording. Until you add a key, the brief uses plain standard wording instead. Nothing is broken and nothing fails when it is off; each weekly run says so in its summary, with these steps.

## Who pays

Only the owner of the key you add. The cost goes to your own Claude account, and it stops at the monthly amount set in `config/market.json` (`brief.monthly_spend_cap_usd`, 5 USD unless you change it). No key, token or billing belongs to the people who wrote this pack, and this pack's own checks and site never call a model.

## Turn it on

1. Create an API key in your own Claude account.
2. In your own copy of the repository on GitHub, open Settings, Secrets and variables, Actions, New repository secret.
3. Name it `MODEL_API_KEY` and paste the key there.
4. Run the workflow once from the Actions tab to see the summary say "Optional text step: ON".

Never paste a key into a chat with an agent, into a file in the repository, or into an issue. GitHub keeps a secret hidden once saved.

## Turn it off

Delete the repository secret `MODEL_API_KEY`. The next run goes back to standard wording.

## Running the brief on your own computer

The same step runs only when a key is set in the environment of that run (`ANTHROPIC_API_KEY`). Without one, the live run prints that the step is off.

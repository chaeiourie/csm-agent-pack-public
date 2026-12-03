# Rolling Stuey out to a team

For an admin (or a team lead) who wants several CSMs on one company set-up. The company interview is done once. Each CSM then adds only their own name, address and time zone, which takes about two minutes.

## What is shared and what is personal

| Shared by the team (tracked in the repository) | Personal to each CSM (never committed) |
|---|---|
| `config/company.json`: products, competitors, ticket categories, thresholds | `config/personal.local.json`: name, address, time zone, exports folder |
| `config/market.json`, `voice.md`, playbooks, brand | `config/run_profile.local.json`: their run profile and own spending cap |
| `config/team_cap.json`: the team's spending cap | `state/` and `data/`: their runs, customers and answers |
| `.claude/` commands, agents, skills | `config/csm_identity.local.json`: the address the safety guard trusts as theirs (step 3) |

Outputs read the CSM's name, address and time zone from the personal file first, so a shared `company.json` that still names the admin does not sign anyone else's drafts, decks or digest.

## Steps for the admin

1. Clone the pack and run the company interview once (`/setup`, about 30 minutes). Say yes to the approval question only if your company has approved processing customer data with an AI model.
2. Choose how the team gets the result.
   - **Share the interview.** Copy `state/setup/answers.json` to a shared place. Another CSM puts it in their own copy at the same path and runs `/setup personal` (below). Nothing needs to be committed.
   - **Commit the result.** Commit the files set-up wrote (`config/company.local.json`, which git ignores, so add it with `git add -f`; `config/market.json`, `config/voice.md`, `config/resources.json`, `config/data_contract.json`, `config/adapters.json`, the playbooks) on a team branch. Each CSM clones that branch. Use this when you want everyone on the same thresholds and wording.
   - **Script it.** `python3 scripts/setup_company.py state/setup/answers.json --check` shows what would be written, and without `--check` writes `config/company.json` from the interview's own answers file and sets the real profile (it accepts the interview's format as well as the small example format).
3. Set a team spending cap (optional, recommended before anyone's first run). Edit `config/team_cap.json`, for example `{"cap": {"max_tokens": 1500000, "max_agent_calls": 120}}`, and commit it. It applies to every CSM from their first scan. The admin owns this file; a CSM who edits their copy of it shows up in `python3 scripts/doctor.py`. A CSM's own cap (`/profile`) can only be lower than the team's, never higher; if they try, they are told the team's cap wins. `python3 scripts/scan_plan.py --all` shows what a scan is likely to cost.
4. Tell each CSM to follow the install block in the README, then say `/setup personal`.

## Steps for each CSM

1. Install (README, "Start here").
2. In Claude Code say `/setup personal`. It asks your name, work email and time zone, saves them in `config/personal.local.json`, and stops. (If you were given the team's `answers.json` instead of a committed set-up, put it at `state/setup/answers.json` first. Then `/setup csm_name`, `/setup csm_email` and `/setup timezone` ask just your three questions again, and the summary and `apply` write the team's set-up with your details. That took about 2 minutes in testing.)
3. Confirm your address for the safety guard once, yourself, in a terminal: `python3 scripts/confirm_csm_email.py`. No agent can do this for you.
4. `python3 scripts/doctor.py` says "set up for <company>" and notes it if personal settings are still missing.
5. Say `/start` with your own customer list, or `/scan`.

## Keeping everyone current

After set-up, use `/update` (see [INSTALL.md](INSTALL.md), "Update after set-up"). If the team's shared files are committed on a branch, pull that branch with a plain pull; `/update` is for copies where set-up was applied locally.

## The address the safety guard trusts

Each CSM confirms their own address at a terminal (step 3). It is saved in `config/csm_identity.local.json`, which git ignores, so it is never committed, never shared with the team and never overwritten by a pull. The tracked `config/csm_identity.json` holds only the demo's made-up address and counts only in a copy where nobody has confirmed one yet. A copy set up before this change keeps working; confirming again moves the address into the personal file.

## Left to do (not built yet)

- **The weekly-brief schedule** (`.github/workflows/sentinel-weekly.yml`) is written from one CSM's time zone; a team shares one schedule.
- **`setup_interview.py status` and `doctor.py`** can disagree about whether set-up is done in a copy cloned from a committed set-up; trust `doctor.py`.

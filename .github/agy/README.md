# Antigravity issue workflow

Comment on an issue to hand it to the Antigravity coding agent. The agent works
on a branch, this repo's checks run against its changes, and the result comes
back as a pull request for a person to review and merge.

## How to queue a job

1. Open an issue that describes the work.
2. Comment a line that starts with `/agy`, plus any extra instruction:

   ```
   /agy Add a test for the G7 drag table lookup at Mach 0.9
   ```

3. The workflow reacts with 👀, comments with the run link, and later comments
   again with the PR link, whether the checks passed, tokens used and an
   estimated cost.

Comment `/agy <follow-up>` on the same issue to have the agent continue on the
same branch. New commits go to the open PR.

Only logins in `allowed_users` (in `agy.toml`) can start a run. The issue body is
only shown to the agent when the issue's author is also on that list; otherwise
the agent works from the `/agy` comment alone. Comments on pull requests and
edited comments are ignored.

## What the agent can and can't do

- Read, create and edit files in the repo. Nothing under `.github/` or `.git/`.
- No shell, web access, subagents or image tools. The workflow runs the checks
  in `agy.toml` after each agent turn and feeds failures back, up to
  `max_attempts` turns.
- The agent step only gets `GEMINI_API_KEY`. It never sees a GitHub token.
  The key is removed from the environment before the agent starts.
- Checks run as a separate Unix user (`agyverify`) in a copy of the tree
  without `.git`, with an empty environment, so code the agent writes can't
  read the workflow's secrets.
- The publish step refuses to push if any protected path changed, pushes only
  to `agy/issue-<N>` (never with force), and runs git with hooks disabled.
- Per-run ceilings: `budget.max_model_calls` and `budget.max_total_tokens`,
  enforced by the SDK, plus a 60-minute job timeout.

## One-time setup

1. **Create a GitHub App** for the bot identity (org settings > Developer
   settings > GitHub Apps > New GitHub App):
   - Webhook: turn off "Active".
   - Repository permissions: Contents read and write, Issues read and write,
     Pull requests read and write. Metadata read is added automatically.
   - Where it can be installed: only this account.
   - After creating it, note the **Client ID** and generate a **private key**.
   - Install the app on the org, for selected repositories only.
2. **Get a Gemini API key**, ideally in a dedicated Google Cloud project with a
   budget alert, since the key is billed per token.
3. **Add to this repo** (Settings > Secrets and variables > Actions):
   - Secret `GEMINI_API_KEY`
   - Secret `AGY_APP_PRIVATE_KEY` (the whole .pem file)
   - Variable `AGY_APP_CLIENT_ID`
4. **Protect `main`** (require a pull request before merging), so the app token
   can never update `main` directly.

## Files

- `agy.toml`: trigger, allowlist, model, checks, budgets, prices.
- `agy_dispatch/`: the steps the workflow calls (`gate`, `ack`, `branch`,
  `agent`, `publish`, `fail`).
- `tests/`: `python -m pytest -q` from this folder. `test_policies_sdk.py`
  runs against the real SDK's policy enforcer when it is installed.
- `../workflows/agy.yml`: the workflow. `../workflows/agy-selftest.yml` runs
  the tests on changes here.

## Reusing it in another repo

Copy `.github/agy/` and `.github/workflows/agy*.yml`, then change `verify` in
`agy.toml` to that repo's checks, and add the same secrets and variable.

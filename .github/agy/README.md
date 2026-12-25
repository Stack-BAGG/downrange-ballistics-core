# Antigravity laptop poller

Comment `/agy <instruction>` on an issue, and Antigravity on the laptop picks
it up, works on a branch, runs this repo's checks, and opens a pull request for
you to review. It uses the laptop's own Antigravity and GitHub CLI sign-ins, so
jobs count against your Google AI plan, not a paid API key, and need no new
tokens or secrets.

## How it works

Every 5 minutes launchd runs `python -m agy_poller run`. Each pass:

1. Lists new issue comments on the watched repos with your `gh` sign-in.
2. Skips anything that isn't a line starting with `/agy` from an allowed login,
   comments on pull requests, bot comments and the poller's own comments.
3. Reacts 👀 and comments that it started.
4. Makes a fresh git worktree on `agy/issue-<N>` (continuing it if it exists).
5. Runs `agy -p` there, headless, with JSON output, a time cap and per-run
   permission rules. Then runs the checks in `agy.toml` and sends failures back
   to the same conversation, up to `max_attempts` turns.
6. Refuses to publish if any protected path changed. Otherwise commits, pushes
   the branch (never with force, git hooks off), opens or updates the PR, and
   comments back with the link and token count.

A lock file stops overlapping passes, and a state file stops a comment from
running twice. The first pass on a new repo only records the time, so old
comments never run.

## Guardrails for the agent

Passed with `--settings` for each run only, never written to your
`~/.gemini/antigravity-cli/settings.json`:

- Edits are allowed in the worktree (`--mode accept-edits`), but not under
  `.github/` or `.git/`. Writes outside the worktree are denied in headless mode.
- Commands are denied unless they start with an entry in
  `agent_allow_commands`. `git push`, `gh`, `sudo`, `curl`, `wget`, `ssh`,
  `scp` and `security` are always denied, and so is all web access.
- `--sandbox` runs commands in Antigravity's terminal sandbox where available.
- `GH_TOKEN`, `GITHUB_TOKEN` and `GEMINI_API_KEY` are removed from the agent's
  environment. Checks run with a near-empty environment.
- The issue body reaches the agent only if the issue's author is allowed.
  Otherwise it works from the `/agy` comment alone.

## Install on the Mac

You need Python 3.11+ (`brew install python`), the Antigravity CLI signed in
(`agy login --status` exits 0) and the GitHub CLI signed in (`gh auth status`).

1. In a checkout of this repo, run `.github/agy/launchd/install.sh`.
   The first run writes `~/.config/agy-poller/config.toml` and stops.
2. Edit that file: `repos` and `allowed_users`. Leave the rest as is to start.
3. Optional: try a pass by hand first. Nothing is posted or pushed:
   `cd ~/agy-poller/app && python3 -m agy_poller run --config ~/.config/agy-poller/config.toml --dry-run`
4. Run `install.sh` again. It copies the poller to `~/agy-poller/app`, runs
   `check`, and loads the launchd agent.

Log: `~/agy-poller/logs/poller.log`. To update after changes here, run
`install.sh` again. To stop it, run `.github/agy/launchd/uninstall.sh`.

Jobs only run while the Mac is awake, logged in and signed in to Antigravity.

## Queue a job

```
/agy Add a test for the G7 drag table lookup at Mach 0.9
```

Comment `/agy <follow-up>` on the same issue to continue on the same branch.

## Files

- `agy.toml`: this repo's checks, allowed agent commands, protected paths.
- `poller.example.toml`: the laptop config template.
- `agy_poller/`: the poller. `tests/`: run `python -m pytest -q` here.
- `launchd/`: plist template and install and uninstall scripts.

## Another repo

Add a `.github/agy/agy.toml` with that repo's checks to its default branch, and
add the repo to `repos` in the laptop config.

# Flag Guardian

**One agent that takes a feature flag from launch to cleanup, and knows when to stop and ask.**

Built for Toggle Wars (Track 02: AI Agents and Feature Flags) on top of the Flagsmith CLI.

**Demo video:** _add link here_

```
guardian ship new-checkout
  1. Pre-flight  → is what we're shipping to prod what we tested in staging?
  2. Rollout     → 5% → 25% → 50% → 100%, watching error rate between steps
  3. Cleanup     → decision memo, then a PR that deletes the flag and the old code path
```

## When the agent acts and when it asks

| Action | Who decides |
|---|---|
| Read flag state, compare environments, read metrics | Agent, alone |
| **Roll back** to 0% when the new variant is unhealthy | Agent, alone (it's the safe direction), then explains |
| Hold the rollout when there isn't enough data | Agent, alone |
| Fix staging so the variant is actually tested | **Human approves** |
| **Raise exposure** at every ramp step | **Human approves** |
| Remove the flag from code | **Human approves** the decision, **then reviews the diff** before any push |

The health rules (`MAX_ERROR_RATE`, `ERROR_MARGIN`, `MIN_SAMPLES`) and every approval gate are plain Python.
The LLM only explains, writes the memo, and edits code for the cleanup PR. It can't skip a gate, and if it
fails, the agent still works safely.

## How it uses Flagsmith

| Need | Flagsmith CLI call |
|---|---|
| Flag state per environment | `flagsmith flag get new-checkout -e <env> --json` |
| Ramp a step / roll back | `flagsmith flag update new-checkout -e <env> --weight new=<pct>` |
| Enable in production | `flagsmith flag enable new-checkout -e <env>` |
| Bucketing simulated users | Python SDK with local evaluation |
| After merge (in PR body) | `flagsmith feature update new-checkout --archive` |

## Track 02 fit

| Judges look for | Flag Guardian |
|---|---|
| Uses the Flagsmith CLI, API or MCP | Every read and write is a `flagsmith … --json` CLI call; the simulator buckets users with the Python SDK |
| Saves real time | Nobody watches dashboards during the ramp, and stale-flag cleanup becomes a reviewed PR instead of a ticket nobody picks up. The report counts agent actions against human decisions |
| A human approves changes | Every increase in exposure, every staging fix and every code deletion waits for a yes. Only rollback (the safe direction) happens without asking |
| Clear output | A live decision timeline, LLM explanations, an incident note on rollback, and `guardian-report.md` |

## Setup

Needs Python 3.9+, the [Flagsmith CLI](https://docs.flagsmith.com/integrating-with-flagsmith/CLI)
(logged in), [Claude Code](https://claude.com/claude-code) for `LLM=claude`, and the GitHub CLI `gh`
(`brew install gh && gh auth login`) for the cleanup PR.

```bash
pip install -r requirements.txt
cp .env.example .env
```

1. **Environments.** Make sure your project has a staging and a production environment, and put their
   client-side keys in `.env`:
   ```bash
   flagsmith environment list            # find the keys
   flagsmith environment create Staging  # if you don't have one
   ```
2. **The flag.** A multivariate flag with control value `old` and one variant keyed `new`:
   ```bash
   flagsmith feature create new-checkout --value old --enabled
   flagsmith feature variant add new-checkout --value new --key new --weight 0
   flagsmith flag update new-checkout -e <STAGING_ENV_KEY> --weight new=100   # "tested in staging"
   flagsmith flag get new-checkout -e <PRODUCTION_ENV_KEY> --json             # should show new at 0
   ```
3. **Server key for the simulator.**
   `flagsmith environment key create <PRODUCTION_ENV_KEY>`, then put the `ser.…` key in `FLAGSMITH_SERVER_KEY`.
4. **Brain.** `LLM=claude` uses your logged-in Claude Code (`claude -p`). No API key needed.
5. **Cleanup PR.** Push this project to a GitHub repo and run `gh auth login`.

## Run it

Terminal 1, simulated traffic:
```bash
python demo_app/simulator.py            # healthy new checkout
BAD_NEW=1 python demo_app/simulator.py  # broken new checkout (12% errors)
```

Terminal 2, the agent:
```bash
python -m guardian preflight   # read-only check
python -m guardian ship        # all three stages
python -m guardian cleanup --dry-run   # commit locally, don't push
python -m guardian reset       # production back to 0% and clear metrics.db (between demo runs)
```

Tip for quick demos: `USERS_PER_SECOND=200 STEP_WAIT_SECONDS=20` collects enough samples per step in 20 s.
`LLM=none` shows the agent still works safely without any model; only the code edit in cleanup needs Claude.

Cleanup only ever commits `CLEANUP_PATH`. If Claude edits anything else, those edits are reverted, and your
own uncommitted work in other files is left alone. Running it again uses a fresh, timestamped branch name.

Each run prints a decision timeline (who did what, and why) and saves `guardian-report.md`.

**Try it with no Flagsmith account:** `MOCK=1` in front of both commands uses a local fake backend
(`.mock_flagsmith.json`). Start the two commands in either order.

## Demo script (for the video)

1. The problem: rollouts mean someone watching dashboards for an hour and remembering to clean up afterwards.
2. `guardian preflight` with `new` at 0% in staging → agent blocks and offers to fix it.
3. `guardian ship` with a healthy simulator → approve each ramp → 100% → memo → diff → PR opens.
4. `guardian reset`, restart the simulator with `BAD_NEW=1` → `guardian rollout` → agent rolls back
   **on its own** at 5% and writes an incident note.
5. Show `guardian-report.md`: count of human decisions vs. agent actions = the time saved.

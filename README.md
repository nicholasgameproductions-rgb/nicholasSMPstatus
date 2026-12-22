# NicholasSMP status

A small Python job that keeps the NicholasSMP Discord status embed up to date. GitHub Actions runs the checks even when your computer is off.

[Server page](https://nicholasgp.lol/server/) · [NGP Hub](https://nicholasgp.lol/) · [Workflow](.github/workflows/status.yml)

**Join NicholasSMP** at `nicholasgp.eagler.host`. The embed shows the same address as the browser launcher.

## How to read the status

The job tries a direct WebSocket check against `play.nicholasgp.lol`, then checks the public listing. If the first listing is stale, invalid or missing, it can try the join address. A rate limit stops further API attempts.

**Unavailable** means the checks could not confirm a current result. **Offline** means a valid response reported the server offline.

## Setup

1. Create a webhook in the Discord channel where the status should appear.
2. In GitHub Settings → Secrets and variables → Actions, set `DISCORD_WEBHOOK_URL` to that webhook URL.
3. Open Actions → NicholasSMP Discord Status → Run workflow.
4. Find the message ID in the run log and save it as the `DISCORD_MESSAGE_ID` repository secret. Scheduled runs require that ID and stop if it is missing.

The workflow uses Python 3.12 and runs on an approximately five-minute schedule. GitHub may delay or skip scheduled runs; this is not continuous uptime monitoring.

## When something breaks

- Duplicate embeds: check the message ID secret.
- Webhook errors: confirm that the webhook and original message still exist.
- Unavailable status: check the upstream status sources before assuming the server is offline.
- Host CPU and RAM are not available through public status queries.

Never put webhook credentials in source code, screenshots or logs. Rotate exposed webhooks.

## Local checks

Run `python -m unittest` from the repository root. The tests use mocked responses for stale samples, fallback behavior and duplicate-post prevention.

## Files

- [status.py](status.py) — queries status and updates the Discord embed.
- [status.yml](.github/workflows/status.yml) — schedule and environment configuration.

Nicholas Game Productions

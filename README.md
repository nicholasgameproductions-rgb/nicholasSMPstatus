# NicholasSMP status

A small Python job that keeps the NicholasSMP Discord status embed up to date. Runs on GitHub Actions; no always-on computer needed.

[Server page](https://nicholasgp.lol/server/) · [NGP Hub](https://nicholasgp.lol/) · [Workflow](../../actions/workflows/status.yml)

Server address configured in `status.py`: `play.nicholasgp.lol`.

## Setup

1. Create a webhook in the Discord channel where the status should appear.
2. In GitHub Settings → Secrets and variables → Actions, set `DISCORD_WEBHOOK_URL` to that webhook URL.
3. Open Actions → NicholasSMP Discord Status → Run workflow.
4. Find the message ID in the run log and save it as the `DISCORD_MESSAGE_ID` repository secret. Future runs can edit that message instead of creating another.

The workflow uses Python 3.12 and runs on an approximately five-minute schedule. GitHub may delay or skip scheduled runs; this is not continuous uptime monitoring.

## When something breaks

- Duplicate embeds: check the message ID secret.
- Webhook errors: confirm that the webhook and original message still exist.
- Unavailable status: check the upstream status sources before assuming the server is offline.
- Host CPU and RAM are not available through public status queries.

Never put webhook credentials in source code, screenshots or logs. Rotate exposed webhooks.

## Files

- [status.py](status.py) — queries status and updates the Discord embed.
- [status.yml](.github/workflows/status.yml) — schedule and environment configuration.

Nicholas Game Productions

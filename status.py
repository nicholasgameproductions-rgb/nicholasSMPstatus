import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

# ───────── CONFIGURATION ─────────

SERVER = "nicholasgp.englishisfun.site"
SERVER_ID = "nicholasgp"

API = f"https://topeaglerservers.com/api/status/{SERVER_ID}"

WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL", "").strip().rstrip("/")
MESSAGE_ID = os.getenv("DISCORD_MESSAGE_ID", "").strip()

TIMEOUT = 20
MAX_RETRIES = 3

# ───────── HTTP REQUESTS ─────────

def request_json(url, method="GET", payload=None):
    body = (
        json.dumps(payload).encode("utf-8")
        if payload is not None
        else None
    )

    request = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "User-Agent": "NicholasSMP-Status/7.0",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )

    with urllib.request.urlopen(
        request, timeout=TIMEOUT
    ) as response:
        raw = response.read()
        return json.loads(raw) if raw else {}


def get_status():
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            data = request_json(API)

            if not isinstance(data, dict):
                raise ValueError("Invalid API response")

            if data.get("success") is False:
                raise ValueError("API returned success=false")

            server = data.get("server")

            if not isinstance(server, dict):
                raise ValueError("Missing server data")

            if not isinstance(server.get("online"), bool):
                raise ValueError("Missing online status")

            return server

        except Exception as error:
            print(
                f"API attempt {attempt}/{MAX_RETRIES} failed: "
                f"{type(error).__name__}",
                flush=True,
            )

            if attempt < MAX_RETRIES:
                time.sleep(attempt * 2)

    return None


# ───────── FORMATTING ─────────

def clean(value):
    if value is None:
        return "Unknown"

    if isinstance(value, list):
        value = "\n".join(str(item) for item in value)

    value = str(value)

    # Remove Minecraft formatting codes
    value = re.sub(
        r"(?i)§[0-9a-fk-orx]",
        "",
        value,
    )

    # Prevent unwanted mentions
    value = value.replace("@", "@\u200b")

    return value.strip()[:1000] or "Unknown"


def format_ping(value):
    if isinstance(value, dict):
        latency = value.get("time")
        quality = value.get("quality")
    else:
        latency = value
        quality = None

    if latency is None or isinstance(latency, bool):
        return "Unknown"

    try:
        latency = float(latency)

        if latency < 0 or not latency < float("inf"):
            return "Unknown"

        result = f"{latency:g} ms"

    except (TypeError, ValueError):
        return "Unknown"

    if quality:
        result += f" ({clean(quality).title()[:50]})"

    return result


def player_bar(count, maximum):
    try:
        count = int(count)
        maximum = int(maximum)

        if maximum <= 0:
            return "──────────"

        ratio = max(0, min(1, count / maximum))
        filled = round(ratio * 10)

        return "━" * filled + "─" * (10 - filled)

    except (TypeError, ValueError):
        return "──────────"


# ───────── DISCORD EMBED ─────────

def make_embed():
    server = get_status()

    status = "🟡 STATUS UNAVAILABLE"
    description = "The status service is temporarily unavailable."
    color = 0xFEE75C

    players = "Unknown"
    version = "Unknown"
    ping = "Unknown"
    motd = "Unavailable"
    bar = "──────────"

    if server is not None:
        online = server.get("online")

        if online is True:
            status = "🟢 ONLINE"
            color = 0x57F287
            description = "The server is online and ready to play."

        elif online is False:
            status = "🔴 OFFLINE"
            color = 0xED4245
            description = "The status service reports the server offline."

        player_data = server.get("players") or {}

        if online is True and isinstance(player_data, dict):
            count = player_data.get("online")
            maximum = player_data.get("max")

            if count is not None:
                players = (
                    f"{clean(count)[:30]} / "
                    f"{clean(maximum)[:30] if maximum is not None else '?'}"
                )
                bar = player_bar(count, maximum)

        version = clean(server.get("version"))
        motd = clean(server.get("motd"))

        if online is True:
            ping = format_ping(server.get("ping"))
        else:
            ping = "Unavailable"
            players = "Unavailable"

    print(
        f"Status: {status} | "
        f"Players: {players} | "
        f"Ping: {ping}",
        flush=True,
    )

    return {
        "title": "✦ NICHOLASSMP OFFICIAL",
        "description": (
            f"## {status}\n"
            f"{description}\n\n"
            "**SEASON 2**\n"
            "Survival · OneBlock · Pillars · KitPvP · Dungeons"
        ),
        "color": color,
        "fields": [
            {
                "name": "👥 Players",
                "value": f"**{players}**\n`{bar}`",
                "inline": True,
            },
            {
                "name": "📡 Latency",
                "value": f"**{ping}**",
                "inline": True,
            },
            {
                "name": "🎮 Version",
                "value": f"**{version}**",
                "inline": True,
            },
            {
                "name": "🌐 Server Address",
                "value": f"```{SERVER}```",
                "inline": False,
            },
            {
                "name": "📜 Server MOTD",
                "value": motd,
                "inline": False,
            },
            {
                "name": "🔗 Official Website",
                "value": "[englishisfun.site](https://englishisfun.site)",
                "inline": False,
            },
        ],
        "footer": {
            "text": "NicholasSMP • Automatic Status Monitor"
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ───────── DISCORD WEBHOOK ─────────

def update_discord(payload):
    if MESSAGE_ID:
        url = f"{WEBHOOK}/messages/{MESSAGE_ID}"

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                request_json(url, "PATCH", payload)

                print(
                    "SUCCESS: Existing status message updated.",
                    flush=True,
                )
                return True

            except urllib.error.HTTPError as error:
                print(
                    f"Discord HTTP error: {error.code}",
                    flush=True,
                )

                if error.code == 404:
                    print(
                        "Status message not found. Check "
                        "DISCORD_MESSAGE_ID and DISCORD_WEBHOOK_URL.",
                        flush=True,
                    )
                    return False

                if error.code == 429:
                    try:
                        data = json.loads(error.read())
                        delay = float(data.get("retry_after", 5))
                    except Exception:
                        delay = 5

                    time.sleep(max(1, delay))
                    continue

                if error.code >= 500:
                    time.sleep(attempt * 2)
                    continue

                return False

            except Exception as error:
                print(
                    f"Discord request failed: "
                    f"{type(error).__name__}",
                    flush=True,
                )
                time.sleep(attempt * 2)

        return False

    # First-time setup only
    payload["username"] = "NicholasSMP Status"

    try:
        result = request_json(
            f"{WEBHOOK}?wait=true",
            "POST",
            payload,
        )

        new_id = result.get("id")

        if not new_id:
            print("Discord did not return a message ID.")
            return False

        print("SUCCESS: Created status message.", flush=True)
        print(f"DISCORD_MESSAGE_ID={new_id}", flush=True)
        print(
            "Save this ID in your GitHub Actions secrets.",
            flush=True,
        )
        return True

    except urllib.error.HTTPError as error:
        print(f"Discord HTTP error: {error.code}", flush=True)
        return False

    except Exception as error:
        print(
            f"Webhook failed: {type(error).__name__}",
            flush=True,
        )
        return False


# ───────── MAIN ─────────

def main():
    print("NicholasSMP Status Monitor v7.0", flush=True)

    if not WEBHOOK:
        print("ERROR: DISCORD_WEBHOOK_URL is missing.")
        sys.exit(1)

    if not re.fullmatch(
        r"https://(?:discord\.com|discordapp\.com)"
        r"/api(?:/v\d+)?/webhooks/\d+/[\w-]+",
        WEBHOOK,
    ):
        print("ERROR: Invalid Discord webhook URL.")
        sys.exit(1)

    if MESSAGE_ID and not MESSAGE_ID.isdigit():
        print("ERROR: Invalid DISCORD_MESSAGE_ID.")
        sys.exit(1)

    payload = {
        "embeds": [make_embed()],
        "allowed_mentions": {
            "parse": []
        },
    }

    if not update_discord(payload):
        sys.exit(1)

    print("Status update complete.", flush=True)


if __name__ == "__main__":
    main()

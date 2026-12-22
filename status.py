import json
import os
import re
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

# The listing uses the public alias. Show players the same address as quick join.

SERVER = "play.nicholasgp.lol"
JOIN_ADDRESS = "nicholasgp.eagler.host"

WEBSITE = "https://nicholasgp.lol"
ORIGIN = "https://nicholasgp.lol"

VERSION = "1.12.2"

WEBHOOK = os.getenv(
    "DISCORD_WEBHOOK_URL", ""
).strip().rstrip("/")

MESSAGE_ID = os.getenv(
    "DISCORD_MESSAGE_ID", ""
).strip()

TIMEOUT = 10


# Never print request URLs here. A Discord webhook URL is basically a damn password.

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
            "User-Agent": "Mozilla/5.0 NicholasSMP-Status/10.0",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )

    with urllib.request.urlopen(
        request, timeout=TIMEOUT
    ) as response:
        raw = response.read()
        return json.loads(raw) if raw else {}


def log_error(source, error):
    if isinstance(error, urllib.error.HTTPError):
        print(
            f"{source}: HTTP {error.code}",
            flush=True,
        )
    else:
        print(
            f"{source}: {type(error).__name__}",
            flush=True,
        )


# Discord formatting; server MOTDs are not trusted input.

def clean(value):
    if value is None:
        return "Unknown"

    if isinstance(value, list):
        value = "\n".join(str(item) for item in value)

    value = re.sub(
        r"(?i)§[0-9a-fk-orx]",
        "",
        str(value),
    )

    value = value.replace("@", "@\u200b")

    return value.strip()[:1000] or "Unknown"


def number(value):
    try:
        if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
            return None

        result = int(value)
        return result if result >= 0 else None

    except (ValueError, TypeError, OverflowError):
        return None


def quality(ping):
    if ping is None:
        return "Unknown"

    if ping <= 80:
        return "Excellent"

    if ping <= 150:
        return "Good"

    if ping <= 250:
        return "Fair"

    return "High"


def player_bar(count, maximum):
    if count is None or not maximum:
        return "░" * 12

    filled = round(
        max(0, min(1, count / maximum)) * 12
    )

    if count > 0:
        filled = max(1, filled)

    return "█" * filled + "░" * (12 - filled)


# A socket opening isn't proof the Minecraft server is responding.

def query_websocket(address):
    import websocket

    print(
        f"Checking WSS: {address}",
        flush=True,
    )

    connection = None

    try:
        start = time.monotonic()

        connection = websocket.create_connection(
            f"wss://{address}",
            timeout=TIMEOUT,
            origin=ORIGIN,
        )

        connection.send("Accept: MOTD")

        deadline = time.monotonic() + TIMEOUT

        while time.monotonic() < deadline:
            connection.settimeout(
                max(0.1, deadline - time.monotonic())
            )

            raw = connection.recv()

            if not raw:
                break

            if isinstance(raw, bytes):
                continue

            try:
                packet = json.loads(raw)

            except (ValueError, TypeError):
                continue

            if not isinstance(packet, dict):
                continue

            data = packet.get("data", packet)

            if not isinstance(data, dict):
                continue

            count = number(data.get("online"))
            maximum = number(data.get("max"))

            if count is None or not maximum:
                continue

            ping = round(
                (time.monotonic() - start) * 1000
            )

            print(
                f"WSS SUCCESS: {address} | "
                f"{count}/{maximum} players | "
                f"{ping}ms",
                flush=True,
            )

            return {
                "online": True,
                "players": count,
                "max": maximum,
                "ping": ping,
                "version": VERSION,
                "motd": clean(data.get("motd")),
                "source": "Direct connection",
                "address": address,
            }

        raise ValueError("No valid MOTD response")

    finally:
        if connection is not None:
            try:
                connection.close(timeout=1)
            except Exception:
                pass


# If WSS has a bad day, ask the status API.

def query_api(address):
    url = (
        "https://topeaglerservers.com/api/status/"
        + address
    )

    print(
        f"Checking API: {address}",
        flush=True,
    )

    response = request_json(url)

    if not isinstance(response, dict):
        raise ValueError("Invalid API response")

    if response.get("success") is False:
        raise ValueError("API request unsuccessful")

    server = response.get("server")

    if not isinstance(server, dict):
        raise ValueError("Missing server object")

    checked = server.get("lastChecked", response.get("timestamp"))
    if isinstance(checked, str):
        stamp = datetime.fromisoformat(checked.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("Missing time zone")
        checked = stamp.timestamp()
    elif isinstance(checked, (int, float)) and not isinstance(checked, bool):
        if checked > 10**11:
            checked /= 1000
    else:
        raise ValueError("Missing timestamp")
    if not -60 <= time.time() - checked <= 180:
        raise ValueError("Outdated status")

    online = server.get("online")

    if not isinstance(online, bool):
        raise ValueError("Invalid online status")

    players = server.get("players") or {}

    if not isinstance(players, dict):
        players = {}

    ping = server.get("ping")

    if isinstance(ping, dict):
        ping = ping.get("time")

    return {
        "online": online,
        "players": number(players.get("online")),
        "max": number(players.get("max")),
        "ping": number(ping),
        "version": clean(
            server.get("version") or VERSION
        ),
        "motd": clean(server.get("motd")),
        "source": "Status API",
        "address": address,
    }


# A failed request doesn't mean the server is dead. Don't cry wolf.

def get_status():
    try:
        return query_websocket(SERVER)
    except Exception as error:
        log_error("WSS", error)

    for address in (SERVER, JOIN_ADDRESS):
        try:
            return query_api(address)
        except Exception as error:
            log_error(f"API {address}", error)
            # A stale listing can have a fresh counterpart. Never retry a rate limit.
            if isinstance(error, ValueError):
                continue
            if not isinstance(error, urllib.error.HTTPError) or error.code != 404:
                break

    return {
        "online": None,
        "players": None,
        "max": None,
        "ping": None,
        "version": VERSION,
        "motd": "No status response received.",
        "source": "Connection unavailable",
        "address": None,
    }


# Keep the status, player count and ping tied to the same response.

def make_embed():
    result = get_status()
    online = result["online"]

    if online is True:
        status = "🟢 ONLINE"
        color = 0x57F287

        if result["address"] == SERVER:
            description = (
                "The server is online and ready to play."
            )
        else:
            description = (
                "The server is responding through "
                "an alternate status source."
            )

    elif online is False:
        status = "🔴 OFFLINE"
        color = 0xED4245

        description = (
            "The status service reports the server offline."
        )

    else:
        status = "🟡 STATUS UNAVAILABLE"
        color = 0xFEE75C

        description = (
            "Unable to verify the current server status."
        )

    count = result["players"]
    maximum = result["max"]
    ping = result["ping"]

    if online is True and count is not None:
        players = (
            f"{count} / "
            f"{maximum if maximum is not None else '?'}"
        )

        players = (
            f"**{players}**\n"
            f"`{player_bar(count, maximum)}`"
        )

    else:
        players = "Unavailable"

    if online is True and ping is not None:
        latency = (
            f"**{ping} ms**\n"
            f"{quality(ping)}"
        )

    else:
        latency = "Unavailable"

    print(
        f"FINAL STATUS: {status} | "
        f"Source: {result['source']}",
        flush=True,
    )

    return {
        "title": "✦ NICHOLASSMP",
        "description": (
            f"## {status}\n"
            f"{description}\n\n"
            "Survival · OneBlock · Pillars · "
            "KitPvP · Dungeons"
        ),
        "color": color,

        "fields": [
            {
                "name": "👥 Players",
                "value": players,
                "inline": True,
            },
            {
                "name": "📡 Ping",
                "value": latency,
                "inline": True,
            },
            {
                "name": "🎮 Version",
                "value": f"**{result['version']}**",
                "inline": True,
            },
            {
                "name": "🌐 Server Address",
                "value": f"```{JOIN_ADDRESS}```",
                "inline": False,
            },
            {
                "name": "📜 MOTD",
                "value": result["motd"],
                "inline": False,
            },
            {
                "name": "🔗 My Site",
                "value": f"[NGP Hub]({WEBSITE})",
                "inline": False,
            },
        ],

        "footer": {
            "text": (
                f"NicholasSMP • {result['source']}"
            )
        },

        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
    }


# Edit the existing message rather than spamming the damn channel.

def update_discord(payload):
    if MESSAGE_ID:
        url = f"{WEBHOOK}/messages/{MESSAGE_ID}"

        for attempt in range(3):
            try:
                request_json(
                    url,
                    "PATCH",
                    payload,
                )

                print(
                    "SUCCESS: Status message updated.",
                    flush=True,
                )

                return

            except urllib.error.HTTPError as error:
                log_error("Discord", error)

                if error.code == 429:
                    try:
                        delay = json.loads(
                            error.read()
                        ).get("retry_after", 5)

                        time.sleep(
                            max(1, float(delay))
                        )

                    except Exception:
                        time.sleep(5)

                    continue

                if error.code >= 500:
                    time.sleep(2 ** attempt)
                    continue

                if error.code == 404:
                    raise SystemExit(
                        "Status message missing. "
                        "Check DISCORD_MESSAGE_ID."
                    )

                raise SystemExit(
                    "Discord request failed."
                )

            except Exception as error:
                log_error("Discord", error)
                time.sleep(2 ** attempt)

        raise SystemExit(
            "Discord update failed after retries."
        )

    # Only create a message during setup; the ID is needed for future edits.

    payload["username"] = "NicholasSMP Status"

    try:
        response = request_json(
            f"{WEBHOOK}?wait=true",
            "POST",
            payload,
        )

    except Exception as error:
        log_error("Discord", error)

        raise SystemExit(
            "Failed to create status message."
        )

    if not response.get("id"):
        raise SystemExit(
            "Discord returned no message ID."
        )

    print(
        f"DISCORD_MESSAGE_ID={response['id']}",
        flush=True,
    )


def main():
    print(
        "NicholasSMP Status Engine v10.0",
        flush=True,
    )

    if not WEBHOOK:
        raise SystemExit(
            "Missing DISCORD_WEBHOOK_URL"
        )

    if not MESSAGE_ID and os.getenv("GITHUB_EVENT_NAME") == "schedule":
        raise SystemExit("Set DISCORD_MESSAGE_ID before scheduled updates")

    if MESSAGE_ID and not MESSAGE_ID.isdigit():
        raise SystemExit(
            "Invalid DISCORD_MESSAGE_ID"
        )

    payload = {
        "embeds": [make_embed()],
        "allowed_mentions": {
            "parse": []
        },
    }

    update_discord(payload)


if __name__ == "__main__":
    main()

import json
import os
import re
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

# ━━━━━━━━━ CONFIGURATION ━━━━━━━━━

SERVER = "nicholasgp.englishisfun.site"
BACKUP = "nicholasgp.eagler.host"
VERSION = "1.12.2"

WEBHOOK = os.getenv(
    "DISCORD_WEBHOOK_URL", ""
).strip().rstrip("/")

MESSAGE_ID = os.getenv(
    "DISCORD_MESSAGE_ID", ""
).strip()

TIMEOUT = 10

# ━━━━━━━━━ HTTP ━━━━━━━━━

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
            "User-Agent": "Mozilla/5.0 NicholasSMP-Status/8.0",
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
        print(f"{source}: HTTP {error.code}", flush=True)
    else:
        print(
            f"{source}: {type(error).__name__}",
            flush=True,
        )


# ━━━━━━━━━ FORMATTING ━━━━━━━━━

def clean(value):
    if value is None:
        return "Unknown"

    if isinstance(value, list):
        value = "\n".join(str(x) for x in value)

    value = re.sub(
        r"(?i)§[0-9a-fk-orx]", "", str(value)
    )

    value = value.replace("@", "@\u200b")
    return value.strip()[:1000] or "Unknown"


def number(value):
    try:
        if isinstance(value, bool):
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


# ━━━━━━━━━ DIRECT EAGLERCRAFT QUERY ━━━━━━━━━

def query_websocket(address):
    import websocket

    print(f"Querying WSS: {address}", flush=True)

    connection = None

    try:
        start = time.monotonic()

        connection = websocket.create_connection(
            f"wss://{address}",
            timeout=TIMEOUT,
            origin="https://englishisfun.site",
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

            if count is None or maximum is None:
                continue

            ping = round(
                (time.monotonic() - start) * 1000
            )

            print(
                f"WSS SUCCESS: {address} | "
                f"{count}/{maximum} | {ping}ms",
                flush=True,
            )

            return {
                "online": True,
                "players": count,
                "max": maximum,
                "ping": ping,
                "version": VERSION,
                "motd": clean(data.get("motd")),
                "source": f"Direct WSS • {address}",
                "address": address,
            }

        raise ValueError("No valid MOTD response")

    finally:
        if connection is not None:
            try:
                connection.close(timeout=1)
            except Exception:
                pass


# ━━━━━━━━━ BACKUP API ━━━━━━━━━

def query_api(address):
    url = (
        "https://topeaglerservers.com/api/status/"
        + address
    )

    print(f"Querying API: {address}", flush=True)

    response = request_json(url)

    if not isinstance(response, dict):
        raise ValueError("Invalid API response")

    if response.get("success") is False:
        raise ValueError("API returned success=false")

    server = response.get("server")

    if not isinstance(server, dict):
        raise ValueError("Missing server object")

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
        "version": clean(server.get("version") or VERSION),
        "motd": clean(server.get("motd")),
        "source": f"Status API • {address}",
        "address": address,
    }


# ━━━━━━━━━ STATUS ENGINE ━━━━━━━━━

def get_status():
    # Query the actual server first.
    for address in (SERVER, BACKUP):
        try:
            return query_websocket(address)
        except Exception as error:
            log_error(f"WSS {address}", error)

    # Fall back to the external API.
    offline_results = []

    for address in (SERVER, BACKUP):
        try:
            result = query_api(address)

            if result["online"]:
                return result

            offline_results.append(result)

        except Exception as error:
            log_error(f"API {address}", error)

    # Only report offline if the origin's API
    # explicitly reports it as offline.
    for result in offline_results:
        if result["address"] == BACKUP:
            return result

    # Failed queries do not prove an outage.
    return {
        "online": None,
        "players": None,
        "max": None,
        "ping": None,
        "version": VERSION,
        "motd": "No status response received.",
        "source": "All status queries failed",
        "address": None,
    }


# ━━━━━━━━━ DISCORD EMBED ━━━━━━━━━

def make_embed():
    result = get_status()
    online = result["online"]

    if online is True:
        status = "🟢 ONLINE"
        color = 0x57F287

        if result["address"] == SERVER:
            description = "The server is online and ready to play."
        else:
            description = (
                "The server is responding through its backup address.\n"
                "The primary address could not be verified."
            )

    elif online is False:
        status = "🔴 OFFLINE"
        color = 0xED4245
        description = "The status API reports the server offline."

    else:
        status = "🟡 STATUS UNAVAILABLE"
        color = 0xFEE75C
        description = "Unable to verify the server's current status."

    count = result["players"]
    maximum = result["max"]
    ping = result["ping"]

    if online is True and count is not None:
        players = f"{count} / {maximum if maximum is not None else '?'}"
        bar = player_bar(count, maximum)
        players = f"**{players}**\n`{bar}`"
    else:
        players = "Unavailable"

    if online is True and ping is not None:
        latency = f"**{ping} ms**\n{quality(ping)}"
    else:
        latency = "Unavailable"

    motd = result["motd"]

    print(
        f"FINAL STATUS: {status} | "
        f"Source: {result['source']}",
        flush=True,
    )

    return {
        "title": "✦ NICHOLASSMP OFFICIAL",
        "url": "https://englishisfun.site",
        "description": (
            f"## {status}\n"
            f"{description}\n\n"
            "**SEASON 2**\n"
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
                "name": "📡 Latency",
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
                "value": f"```{SERVER}```",
                "inline": False,
            },
            {
                "name": "🔌 Backup Address",
                "value": f"`{BACKUP}`",
                "inline": False,
            },
            {
                "name": "📜 Server MOTD",
                "value": motd,
                "inline": False,
            },
            {
                "name": "🔗 Official Website",
                "value": (
                    "[englishisfun.site]"
                    "(https://englishisfun.site)"
                ),
                "inline": False,
            },
        ],
        "footer": {
            "text": (
                "NicholasSMP • "
                + result["source"]
            )
        },
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
    }


# ━━━━━━━━━ DISCORD UPDATE ━━━━━━━━━

def update_discord(payload):
    if MESSAGE_ID:
        url = f"{WEBHOOK}/messages/{MESSAGE_ID}"

        for attempt in range(3):
            try:
                request_json(url, "PATCH", payload)

                print(
                    "SUCCESS: Discord status updated.",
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
                        time.sleep(max(1, float(delay)))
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

                raise SystemExit("Discord request failed.")

            except Exception as error:
                log_error("Discord", error)
                time.sleep(2 ** attempt)

        raise SystemExit("Discord update failed after retries.")

    # First-time setup only.
    payload["username"] = "NicholasSMP Status"

    try:
        response = request_json(
            f"{WEBHOOK}?wait=true",
            "POST",
            payload,
        )
    except Exception as error:
        log_error("Discord", error)
        raise SystemExit("Failed to create status message.")

    if not response.get("id"):
        raise SystemExit("Discord returned no message ID.")

    print(
        f"DISCORD_MESSAGE_ID={response['id']}",
        flush=True,
    )


# ━━━━━━━━━ MAIN ━━━━━━━━━

def main():
    print("NicholasSMP Status Engine v8.0", flush=True)

    if not WEBHOOK:
        raise SystemExit("Missing DISCORD_WEBHOOK_URL")

    if MESSAGE_ID and not MESSAGE_ID.isdigit():
        raise SystemExit("Invalid DISCORD_MESSAGE_ID")

    payload = {
        "embeds": [make_embed()],
        "allowed_mentions": {"parse": []},
    }

    update_discord(payload)


if __name__ == "__main__":
    main()

import os
import json
import time
import logging
import urllib.request
import urllib.error
from urllib.parse import urljoin, urlparse

# ==================================================
# NEWISP IPTV GENERATOR
# BOT NAME: Wifi_Tv_bot
# AUTHOR: KALLYAN BISWAS
# ==================================================

BASE_URL = "https://tv.amaderftp.com/"

API_URL = os.environ.get("NEWISP_API_URL", "")

OUTPUT_FILE = "playlists/NEWISP.m3u8"

TIMEOUT = 12

USER_AGENT = "NEWISP-Wifi-Tv-Bot/1.0"

AUTHOR = "KALLYAN BISWAS"

FACEBOOK = "https://www.facebook.com/kallyan.biswas.29"

TELEGRAM = "https://t.me/iptvlinksm3u8"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | NEWISP | %(message)s"
)


# ==================================================
# HTTP REQUEST
# ==================================================

def http_request(url, headers=None):

    request_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*"
    }

    if headers:
        request_headers.update(headers)

    request = urllib.request.Request(
        url,
        headers=request_headers
    )

    return urllib.request.urlopen(
        request,
        timeout=TIMEOUT
    )


# ==================================================
# FETCH API
# ==================================================

def fetch_api():

    if not API_URL:
        raise RuntimeError("NEWISP_API_URL is missing!")

    logging.info("Fetching IPTV API...")

    with http_request(
        API_URL,
        {"Accept": "application/json"}
    ) as response:

        if response.status != 200:
            raise RuntimeError(
                f"API HTTP Error: {response.status}"
            )

        data = json.loads(
            response.read().decode("utf-8")
        )

    return data


# ==================================================
# EXTRACT CHANNELS
# ==================================================

def extract_channels(data):

    if isinstance(data, list):
        return data

    if isinstance(data, dict):

        possible_keys = [
            "channels",
            "data",
            "results",
            "items",
            "live",
            "iptv"
        ]

        for key in possible_keys:

            value = data.get(key)

            if isinstance(value, list):
                return value

            if isinstance(value, dict):

                nested = extract_channels(value)

                if nested:
                    return nested

    return []


# ==================================================
# NORMALIZE URL
# ==================================================

def normalize_url(url):

    if not isinstance(url, str):
        return ""

    url = url.strip()

    if not url:
        return ""

    return urljoin(BASE_URL, url)


# ==================================================
# CHANNEL VALIDATION
# ==================================================

def normalize_channel(channel):

    if not isinstance(channel, dict):
        return None

    name = str(
        channel.get("name", "")
    ).strip()

    logo = channel.get("logo", "")

    stream = channel.get("url", "")

    if not name or not stream:
        return None

    logo = normalize_url(logo)

    stream = normalize_url(stream)

    parsed = urlparse(stream)

    if parsed.scheme not in ("http", "https"):
        return None

    return {
        "name": name,
        "logo": logo,
        "url": stream,
        "category": str(
            channel.get(
                "category",
                channel.get("group", "NEWISP")
            )
        ).strip() or "NEWISP"
    }


# ==================================================
# CHECK HLS STREAM
# ==================================================

def check_stream(url):

    try:

        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Range": "bytes=0-2047",
                "Accept": "*/*"
            }
        )

        with urllib.request.urlopen(
            request,
            timeout=TIMEOUT
        ) as response:

            if response.status not in (200, 206):
                return False

            content = response.read(2048)

            if not content:
                return False

            # Check HLS manifest signature.
            if content.lstrip().startswith(b"#EXTM3U"):
                return True

            content_type = response.headers.get(
                "Content-Type", ""
            ).lower()

            if (
                "mpegurl" in content_type
                or "x-mpegurl" in content_type
            ):
                return True

            return False

    except Exception as error:

        logging.debug(
            "Stream unavailable: %s | %s",
            url,
            error
        )

        return False


# ==================================================
# REMOVE DUPLICATES
# ==================================================

def remove_duplicates(channels):

    unique = {}

    for channel in channels:

        key = channel["name"].lower().strip()

        if key not in unique:
            unique[key] = channel

    return list(unique.values())


# ==================================================
# WORKING CHANNEL FILTER
# ==================================================

def find_working_channels(channels):

    working = []

    total = len(channels)

    logging.info(
        "Checking %s channels...",
        total
    )

    for index, channel in enumerate(channels, 1):

        logging.info(
            "[%s/%s] Checking %s",
            index,
            total,
            channel["name"]
        )

        if check_stream(channel["url"]):

            working.append(channel)

            logging.info(
                "ONLINE: %s",
                channel["name"]
            )

        else:

            logging.info(
                "OFFLINE: %s",
                channel["name"]
            )

    return working


# ==================================================
# M3U HEADER
# ==================================================

def create_header(count):

    return [
        "#EXTM3U",
        "#==================================================",
        "# PROJECT: NEWISP LIVE TV",
        "# BOT: Wifi_Tv_bot",
        f"# TOTAL_WORKING_CHANNELS: {count}",
        "# CHANNEL_ID_START: 01",
        f"# AUTHOR: {AUTHOR}",
        f"# FACEBOOK: {FACEBOOK}",
        f"# TELEGRAM: {TELEGRAM}",
        "# AUTO GENERATED PLAYLIST",
        "#==================================================",
        ""
    ]


# ==================================================
# GENERATE PLAYLIST
# ==================================================

def generate_playlist(channels):

    os.makedirs(
        os.path.dirname(OUTPUT_FILE),
        exist_ok=True
    )

    lines = create_header(len(channels))

    for index, channel in enumerate(channels, 1):

        channel_id = f"{index:02d}"

        name = channel["name"]

        logo = channel["logo"]

        url = channel["url"]

        category = channel["category"]

        # Prevent invalid M3U attributes.
        safe_name = name.replace('"', "'")

        safe_category = category.replace('"', "'")

        safe_name = safe_name.replace(",", " ")

        lines.append(
            f'#EXTINF:-1 '
            f'tvg-id="NEWISP{channel_id}" '
            f'tvg-name="{safe_name}" '
            f'tvg-logo="{logo}" '
            f'group-title="{safe_category}" '
            f'tvg-chno="{channel_id}",'
            f'{channel_id} | {safe_name}'
        )

        lines.append(url)

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(
            "\n".join(lines) + "\n"
        )

    logging.info(
        "Playlist generated: %s",
        OUTPUT_FILE
    )


# ==================================================
# MAIN
# ==================================================

def main():

    logging.info(
        "Starting Wifi_Tv_bot..."
    )

    data = fetch_api()

    channels = extract_channels(data)

    if not channels:
        raise RuntimeError(
            "No channels found in API response. "
            "Check API JSON structure."
        )

    normalized = []

    for item in channels:

        channel = normalize_channel(item)

        if channel:
            normalized.append(channel)

    normalized = remove_duplicates(normalized)

    if not normalized:
        raise RuntimeError(
            "No valid channels found."
        )

    working = find_working_channels(
        normalized
    )

    if not working:

        raise RuntimeError(
            "No working channels found. "
            "Existing playlist will not be replaced."
        )

    generate_playlist(working)

    logging.info(
        "=================================="
    )

    logging.info(
        "NEWISP GENERATION COMPLETED"
    )

    logging.info(
        "TOTAL: %s",
        len(working)
    )

    logging.info(
        "BOT: Wifi_Tv_bot"
    )

    logging.info(
        "=================================="
    )


if __name__ == "__main__":
    main()

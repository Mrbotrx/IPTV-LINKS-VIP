import os
import re
import time
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

# ==========================================
# IPTV LINKS VIP - PLAYLIST ENGINE
# Author: KALLYAN BISWAS
# ==========================================

API_URL = os.getenv("IPTV_SOURCE_URL")

OUTPUT = "playlists/iptvlinks_kb.m3u"

TIMEOUT = 8
INDIA_MAX_LATENCY = 2.5
WORKERS = 40

SUFFIX = " ✪VIP✘KB"

HEADERS = {
    "User-Agent": "IPTV-LINKS-VIP/1.0",
    "Accept": "*/*"
}

# Religious channels exclusion
RELIGIOUS = [
    "religion",
    "religious",
    "worship",
    "prayer",
    "church",
    "islam",
    "islamic",
    "quran",
    "koran",
    "christian",
    "christianity",
    "hindu",
    "hinduism",
    "buddhist",
    "buddhism",
    "mosque",
    "temple",
    "gospel",
    "faith",
    "spiritual"
]


def download_playlist():

    if not API_URL:
        raise RuntimeError("IPTV_SOURCE_URL secret is missing")

    print("[VIP] Downloading playlist...")

    response = requests.get(
        API_URL,
        headers=HEADERS,
        timeout=30
    )

    response.raise_for_status()

    return response.text


def parse_playlist(content):

    channels = []

    lines = content.splitlines()

    current = None

    for line in lines:

        line = line.strip()

        if line.startswith("#EXTINF:"):

            current = {
                "info": line,
                "url": None
            }

        elif line and not line.startswith("#"):

            if current:

                current["url"] = line

                channels.append(current)

                current = None

    return channels


def get_attribute(info, key):

    match = re.search(
        rf'{re.escape(key)}="([^"]*)"',
        info
    )

    return match.group(1) if match else ""


def is_religious(channel):

    name = channel["info"].lower()

    category = get_attribute(
        channel["info"],
        "group-title"
    ).lower()

    text = name + " " + category

    return any(
        word in text
        for word in RELIGIOUS
    )


def get_country(channel):

    country = get_attribute(
        channel["info"],
        "tvg-country"
    )

    return [
        x.strip().upper()
        for x in country.split(";")
    ]


def test_stream(channel):

    url = channel["url"]

    try:

        start = time.monotonic()

        response = requests.get(
            url,
            headers={
                **HEADERS,
                "Range": "bytes=0-2047"
            },
            stream=True,
            timeout=(3, TIMEOUT),
            allow_redirects=True
        )

        latency = time.monotonic() - start

        valid = response.status_code in (200, 206)

        if valid:
            next(response.iter_content(2048), b"")

        response.close()

        return channel, valid, latency

    except requests.RequestException:

        return channel, False, 999


def rename_channel(channel, prefix):

    info = channel["info"]

    name = info.split(",", 1)[-1].strip()

    if not name:
        name = get_attribute(info, "tvg-name")

    # Avoid duplicate suffix
    name = re.sub(
        r'\s*✪VIP✘KB$',
        '',
        name
    )

    # Preserve channel attributes
    new_info = info.rsplit(",", 1)[0]

    new_info += f",{prefix} {name}{SUFFIX}"

    return new_info


def process_channels(channels):

    selected = []

    for channel in channels:

        if not channel["url"]:
            continue

        if is_religious(channel):
            continue

        countries = get_country(channel)

        if "BD" in countries:

            selected.append((channel, "BD"))

        elif "IN" in countries:

            selected.append((channel, "IND"))

    print(f"[VIP] Candidates: {len(selected)}")

    results = []

    with ThreadPoolExecutor(
        max_workers=WORKERS
    ) as executor:

        futures = {
            executor.submit(test_stream, item[0]): item[1]
            for item in selected
        }

        for future in as_completed(futures):

            channel, working, latency = future.result()

            if not working:
                continue

            prefix = futures[future]

            # India: Super Fast only
            if prefix == "IND":

                if latency > INDIA_MAX_LATENCY:
                    continue

            # Bangladesh: reachable streams
            info = rename_channel(
                channel,
                prefix
            )

            results.append({
                "prefix": prefix,
                "info": info,
                "url": channel["url"],
                "latency": latency
            })

    return results


def remove_duplicates(channels):

    unique = {}

    for channel in channels:

        key = channel["url"].strip().lower()

        if key not in unique:

            unique[key] = channel

        elif channel["latency"] < unique[key]["latency"]:

            unique[key] = channel

    return list(unique.values())


def save_playlist(channels):

    os.makedirs(
        os.path.dirname(OUTPUT),
        exist_ok=True
    )

    # Bangladesh first, India second
    channels.sort(
        key=lambda x: (
            0 if x["prefix"] == "BD" else 1,
            x["info"].lower()
        )
    )

    with open(
        OUTPUT,
        "w",
        encoding="utf-8",
        newline="\n"
    ) as file:

        # Previous IPTV LINKS header information
        file.write(
            "#EXTM3U\n"
            "# IPTV LINKS VIP\n"
            "# MADE BY : KALLYAN BISWAS\n"
            "# FACEBOOK : www.Facebook.com/kallyan.biswas.29\n"
            "# TELEGRAM : https://t.me/iptvlinksm3u8\n"
            "# GROUP : https://t.me/+3jQXyzee8EBiMjE1\n"
            "# NOTICE : সব সময় কাজ চলছে, আরো ভালো কিছু পাবেন।\n"
            "# ========================================\n"
        )

        for channel in channels:

            file.write(
                channel["info"] + "\n"
            )

            file.write(
                channel["url"] + "\n"
            )

    print("[VIP] Playlist saved:", OUTPUT)


def main():

    print("================================")
    print("      IPTV LINKS VIP")
    print("      PLAYLIST GENERATOR")
    print("================================")

    content = download_playlist()

    channels = parse_playlist(content)

    working = process_channels(channels)

    final = remove_duplicates(working)

    save_playlist(final)

    bd = sum(
        1 for x in final
        if x["prefix"] == "BD"
    )

    india = sum(
        1 for x in final
        if x["prefix"] == "IND"
    )

    print("--------------------------------")
    print("Bangladesh:", bd)
    print("India:", india)
    print("Total:", len(final))
    print("--------------------------------")


if __name__ == "__main__":
    main()

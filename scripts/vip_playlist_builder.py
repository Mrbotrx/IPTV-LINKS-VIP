import os
import re
import time
import requests

from concurrent.futures import ThreadPoolExecutor, as_completed

# ==========================================
# IPTV LINKS VIP
# PROFESSIONAL PLAYLIST GENERATOR
# MADE BY: KALLYAN BISWAS
# ==========================================

API_URL = os.getenv("IPTV_SOURCE_URL")

OUTPUT = "playlists/iptvlinks_kb.m3u"

TIMEOUT = 8
INDIA_MAX_LATENCY = 2.5
WORKERS = 40

SUFFIX = " ✪VIP✘KB"

HEADERS = {
    "User-Agent": "Mozilla/5.0 IPTV-LINKS-VIP",
    "Accept": "*/*"
}

RELIGIOUS = [
    "religion", "religious", "worship",
    "prayer", "church", "islam",
    "islamic", "quran", "koran",
    "christian", "hindu", "hinduism",
    "buddhist", "buddhism", "mosque",
    "temple", "gospel", "faith",
    "spiritual"
]


# ==========================================
# DOWNLOAD SOURCE
# ==========================================

def download_playlist():

    if not API_URL:
        raise RuntimeError("IPTV_SOURCE_URL secret missing")

    response = requests.get(
        API_URL,
        headers=HEADERS,
        timeout=60
    )

    response.raise_for_status()

    return response.text


# ==========================================
# PARSE M3U
# ==========================================

def parse_playlist(content):

    channels = []
    current = None

    for line in content.splitlines():

        line = line.strip()

        if line.startswith("#EXTINF:"):

            current = {
                "info": line,
                "url": None
            }

        elif line.startswith("#EXTVLCOPT:") or line.startswith("#EXTGRP:"):

            if current:
                current.setdefault("extra", []).append(line)

        elif line and not line.startswith("#"):

            if current:

                current["url"] = line

                channels.append(current)

                current = None

    return channels


# ==========================================
# ATTRIBUTE EXTRACTOR
# ==========================================

def get_attribute(info, key):

    match = re.search(
        rf'{re.escape(key)}="([^"]*)"',
        info
    )

    return match.group(1).strip() if match else ""


# ==========================================
# COUNTRY DETECTION
# ==========================================

def get_country(channel):

    info = channel["info"]

    country = get_attribute(
        info,
        "tvg-country"
    )

    return [
        x.strip().upper()
        for x in country.split(";")
        if x.strip()
    ]


# ==========================================
# RELIGIOUS FILTER
# ==========================================

def is_religious(channel):

    info = channel["info"].lower()

    category = get_attribute(
        channel["info"],
        "group-title"
    ).lower()

    name = info.split(",", 1)[-1]

    combined = category + " " + name

    return any(
        word in combined
        for word in RELIGIOUS
    )


# ==========================================
# STREAM CHECK
# ==========================================

def test_stream(channel):

    try:

        start = time.monotonic()

        response = requests.get(
            channel["url"],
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

            first_chunk = next(
                response.iter_content(2048),
                b""
            )

            valid = bool(first_chunk)

        response.close()

        return channel, valid, latency

    except requests.RequestException:

        return channel, False, 999


# ==========================================
# CHANNEL RENAME
# ==========================================

def rename_channel(channel, prefix):

    info = channel["info"]

    metadata, separator, name = info.partition(",")

    if not separator:
        name = get_attribute(info, "tvg-name")

    name = name.strip()

    if not name:
        name = get_attribute(info, "tvg-name")

    name = re.sub(
        r'\s*✪VIP✘KB$',
        '',
        name
    )

    # Preserve original attributes
    metadata = re.sub(
        r'group-title="[^"]*"',
        f'group-title="{prefix}"',
        metadata
    )

    if not re.search(r'group-title=', metadata):

        metadata += f' group-title="{prefix}"'

    # Do not invent missing logo URLs
    # Existing tvg-logo remains unchanged

    return f"{metadata},{prefix} {name}{SUFFIX}"


# ==========================================
# PROCESS CHANNELS
# ==========================================

def process_channels(channels):

    candidates = []

    for channel in channels:

        if not channel["url"]:
            continue

        if is_religious(channel):
            continue

        countries = get_country(channel)

        if "BD" in countries:

            candidates.append((channel, "BD"))

        elif "IN" in countries:

            candidates.append((channel, "IND"))

    print("Candidates:", len(candidates))

    results = []

    with ThreadPoolExecutor(
        max_workers=WORKERS
    ) as executor:

        futures = {
            executor.submit(test_stream, channel): prefix
            for channel, prefix in candidates
        }

        for future in as_completed(futures):

            channel, working, latency = future.result()

            if not working:
                continue

            prefix = futures[future]

            # India Super Fast Filter
            if prefix == "IND" and latency > INDIA_MAX_LATENCY:
                continue

            results.append({

                "prefix": prefix,

                "info": rename_channel(
                    channel,
                    prefix
                ),

                "url": channel["url"],

                "extra": channel.get("extra", []),

                "latency": latency

            })

    return results


# ==========================================
# DUPLICATE REMOVAL
# ==========================================

def remove_duplicates(channels):

    unique = {}

    for channel in channels:

        url = channel["url"].strip().lower()

        if url not in unique:

            unique[url] = channel

        elif channel["latency"] < unique[url]["latency"]:

            unique[url] = channel

    return list(unique.values())


# ==========================================
# SAVE FINAL PLAYLIST
# ==========================================

def save_playlist(channels):

    os.makedirs(
        os.path.dirname(OUTPUT),
        exist_ok=True
    )

    channels.sort(
        key=lambda x: (
            0 if x["prefix"] == "BD" else 1,
            x["info"].lower()
        )
    )

    bd_count = sum(
        x["prefix"] == "BD"
        for x in channels
    )

    india_count = sum(
        x["prefix"] == "IND"
        for x in channels
    )

    total_count = len(channels)

    with open(
        OUTPUT,
        "w",
        encoding="utf-8",
        newline="\n"
    ) as file:

        file.write("#EXTM3U\n")
        file.write("# IPTV LINKS VIP\n")
        file.write("# MADE BY : KALLYAN BISWAS\n")
        file.write("# FACEBOOK : www.Facebook.com/kallyan.biswas.29\n")
        file.write("# TELEGRAM : https://t.me/iptvlinksm3u8\n")
        file.write("# GROUP : https://t.me/+3jQXyzee8EBiMjE1\n")
        file.write("# NOTICE : সব সময় কাজ চলছে, আরো ভালো কিছু পাবেন।\n")

        file.write(f"# TOTAL CHANNELS : {total_count}\n")
        file.write(f"# BANGLADESH CHANNELS : {bd_count}\n")
        file.write(f"# INDIA CHANNELS : {india_count}\n")

        file.write("# ========================\n\n")

        for channel in channels:

            # Channel information and logo metadata
            file.write(channel["info"] + "\n")

            # Additional M3U metadata
            for extra in channel["extra"]:
                file.write(extra + "\n")

            # Actual channel URL
            file.write(channel["url"] + "\n")

    print("\n========== IPTV LINKS VIP ==========")
    print("TOTAL CHANNELS:", total_count)
    print("BANGLADESH:", bd_count)
    print("INDIA:", india_count)
    print("OUTPUT:", OUTPUT)
    print("====================================")


# ==========================================
# MAIN
# ==========================================

def main():

    print("IPTV LINKS VIP STARTED")

    content = download_playlist()

    channels = parse_playlist(content)

    print("SOURCE CHANNELS:", len(channels))

    working = process_channels(channels)

    final = remove_duplicates(working)

    save_playlist(final)


if __name__ == "__main__":

    main()

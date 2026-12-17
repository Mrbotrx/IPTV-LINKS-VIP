import os
import re
import time
import requests

from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

# ==========================================
# IPTV LINKS VIP CONFIGURATION
# ==========================================

SOURCE_URL = os.getenv("IPTV_SOURCE_URL", "").strip()

OUTPUT_FILE = "playlists/iptvlinks_kb.m3u"

MAX_WORKERS = 40

BD_TIMEOUT = 10
INDIA_TIMEOUT = 6

INDIA_MAX_RESPONSE_TIME = 2.5

USER_AGENT = "IPTV-LINKS-VIP/1.0"

FACEBOOK = "www.Facebook.com/kallyan.biswas.29"
TELEGRAM = "https://t.me/iptvlinksm3u8"
GROUP = "https://t.me/+3jQXyzee8EBiMjE1"

NOTICE = "সব সময় কাজ চলছে, আরো ভালো কিছু পাবেন।"


# ==========================================
# PERMANENT FIRST CHANNEL
# ==========================================

PERMANENT_CHANNEL = [
    '#EXTINF:-1 tvg-id="" tvg-name="IPTV LINKS" tvg-logo="https://raw.githubusercontent.com/Mrbotrx/Mrbotrx/refs/heads/main/IPTV_LINKS_LOGO.jpg" group-title="IPTV",IPTV LINKS',
    'https://github.com/Mrbotrx/Mrbotrx/raw/refs/heads/main/IPTV_LINKS_VIDEO.mp4'
]


# ==========================================
# SESSION
# ==========================================

session = requests.Session()

session.headers.update({
    "User-Agent": USER_AGENT,
    "Accept": "*/*",
    "Connection": "keep-alive"
})


# ==========================================
# DOWNLOAD SOURCE
# ==========================================

def download_playlist():

    if not SOURCE_URL:
        raise RuntimeError(
            "IPTV_SOURCE_URL GitHub Secret পাওয়া যায়নি!"
        )

    print("[INFO] Downloading source playlist...")

    response = session.get(
        SOURCE_URL,
        timeout=30
    )

    response.raise_for_status()

    return response.text


# ==========================================
# PARSE M3U
# ==========================================

def parse_playlist(content):

    entries = []
    current_entry = None

    for raw_line in content.splitlines():

        line = raw_line.strip()

        if not line:
            continue

        if line.startswith("#EXTINF:"):

            if current_entry and current_entry.get("url"):
                entries.append(current_entry)

            current_entry = {
                "extinf": line,
                "extra": [],
                "url": ""
            }

        elif current_entry:

            if line.startswith("#"):

                current_entry["extra"].append(line)

            else:

                current_entry["url"] = line

                entries.append(current_entry)

                current_entry = None

    if current_entry and current_entry.get("url"):
        entries.append(current_entry)

    return entries


# ==========================================
# EXTRACT ATTRIBUTES
# ==========================================

def get_attribute(extinf, attribute):

    pattern = (
        r'(?:^|\s)'
        + re.escape(attribute)
        + r'="([^"]*)"'
    )

    match = re.search(
        pattern,
        extinf,
        re.IGNORECASE
    )

    return match.group(1).strip() if match else ""


def get_channel_name(extinf):

    if "," not in extinf:
        return ""

    return extinf.rsplit(",", 1)[-1].strip()


# ==========================================
# COUNTRY DETECTION
# ==========================================

def get_country(entry):

    extinf = entry["extinf"]

    country = get_attribute(
        extinf,
        "tvg-country"
    )

    countries = [
        item.strip().upper()
        for item in country.split(";")
        if item.strip()
    ]

    group = get_attribute(
        extinf,
        "group-title"
    ).lower()

    name = get_channel_name(
        extinf
    ).lower()

    language = get_attribute(
        extinf,
        "tvg-language"
    ).lower()

    combined = f"{group} {name} {language}"

    if (
        "BD" in countries
        or "bangladesh" in combined
        or "bangla" in combined
        or "bengali" in combined
    ):
        return "BD"

    if (
        "IN" in countries
        or "india" in combined
    ):
        return "IN"

    return "UNKNOWN"


# ==========================================
# RELIGIOUS CHANNEL FILTER
# ==========================================

RELIGIOUS_KEYWORDS = [
    "religious",
    "religion",
    "worship",
    "church",
    "mosque",
    "temple",
    "islamic",
    "islam",
    "quran",
    "koran",
    "hajj",
    "mecca",
    "madina",
    "christian",
    "christ",
    "jesus",
    "gospel",
    "bible",
    "devotional",
    "spiritual",
    "bhakti",
    "satsang",
    "waaz",
    "waz",
    "tafsir",
    "mahfil"
]


def is_religious(entry):

    extinf = entry["extinf"]

    name = get_channel_name(
        extinf
    ).lower()

    group = get_attribute(
        extinf,
        "group-title"
    ).lower()

    combined = f"{name} {group}"

    return any(
        keyword in combined
        for keyword in RELIGIOUS_KEYWORDS
    )


# ==========================================
# URL VALIDATION
# ==========================================

def valid_url(url):

    try:

        parsed = urlparse(url)

        return (
            parsed.scheme in ("http", "https")
            and bool(parsed.netloc)
        )

    except Exception:

        return False


# ==========================================
# STREAM CHECK
# ==========================================

def test_stream(entry, country):

    url = entry["url"]

    if not valid_url(url):
        return None

    timeout = (
        INDIA_TIMEOUT
        if country == "IN"
        else BD_TIMEOUT
    )

    try:

        start = time.monotonic()

        response = session.get(
            url,
            headers={
                "Range": "bytes=0-1023"
            },
            stream=True,
            timeout=timeout,
            allow_redirects=True
        )

        elapsed = time.monotonic() - start

        status = response.status_code

        content_type = response.headers.get(
            "Content-Type",
            ""
        ).lower()

        response.close()

        if status not in (200, 206):
            return None

        # India super-fast filter
        if country == "IN":

            if elapsed > INDIA_MAX_RESPONSE_TIME:
                return None

        entry["response_time"] = round(
            elapsed,
            3
        )

        entry["content_type"] = content_type

        return entry

    except requests.RequestException:

        return None


# ==========================================
# REMOVE DUPLICATES
# ==========================================

def remove_duplicates(entries):

    unique = []

    seen_urls = set()
    seen_names = set()

    for entry in entries:

        url = entry["url"].strip()

        name = get_channel_name(
            entry["extinf"]
        ).lower()

        if url in seen_urls:
            continue

        if name and name in seen_names:
            continue

        seen_urls.add(url)

        if name:
            seen_names.add(name)

        unique.append(entry)

    return unique


# ==========================================
# RENAME CHANNEL
# ==========================================

def rename_channel(entry, number, country):

    extinf = entry["extinf"]

    original_name = get_channel_name(
        extinf
    )

    prefix = "BD" if country == "BD" else "IND"

    new_name = (
        f"{prefix} {original_name} ✪VIP✘KB"
    )

    # Preserve original EPG tvg-id
    extinf = re.sub(
        r'\s+kb-id="[^"]*"',
        '',
        extinf,
        flags=re.IGNORECASE
    )

    # Add separate numbering attribute
    extinf = re.sub(
        r',.*$',
        f' kb-id="{number:02d}",{new_name}',
        extinf
    )

    entry["extinf"] = extinf

    return entry


# ==========================================
# MAIN PLAYLIST BUILDER
# ==========================================

def build_output():

    source = download_playlist()

    entries = parse_playlist(source)

    print("[INFO] Source channels:", len(entries))

    bd_entries = []
    india_entries = []

    # Country filtering
    for entry in entries:

        country = get_country(entry)

        if country == "UNKNOWN":
            continue

        if is_religious(entry):
            continue

        if country == "BD":

            bd_entries.append(entry)

        elif country == "IN":

            india_entries.append(entry)

    print("[INFO] BD candidates:", len(bd_entries))
    print("[INFO] India candidates:", len(india_entries))

    # ======================================
    # BANGLADESH CHANNEL CHECK
    # ======================================

    working_bd = []

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = [
            executor.submit(
                test_stream,
                entry,
                "BD"
            )
            for entry in bd_entries
        ]

        for future in as_completed(futures):

            result = future.result()

            if result:
                working_bd.append(result)

    print("[INFO] Working BD:", len(working_bd))

    # ======================================
    # INDIA CHANNEL CHECK
    # ======================================

    working_india = []

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = [
            executor.submit(
                test_stream,
                entry,
                "IN"
            )
            for entry in india_entries
        ]

        for future in as_completed(futures):

            result = future.result()

            if result:
                working_india.append(result)

    print("[INFO] Super-fast India:", len(working_india))

    # ======================================
    # SORT BY RESPONSE TIME
    # ======================================

    working_bd.sort(
        key=lambda x: x.get("response_time", 999)
    )

    working_india.sort(
        key=lambda x: x.get("response_time", 999)
    )

    # ======================================
    # DUPLICATE REMOVAL
    # ======================================

    working_bd = remove_duplicates(
        working_bd
    )

    working_india = remove_duplicates(
        working_india
    )

    # ======================================
    # CHANNEL NUMBERING
    # ======================================

    final_entries = []

    number = 1

    for entry in working_bd:

        final_entries.append(
            rename_channel(
                entry,
                number,
                "BD"
            )
        )

        number += 1

    for entry in working_india:

        final_entries.append(
            rename_channel(
                entry,
                number,
                "IN"
            )
        )

        number += 1

    # ======================================
    # HEADER
    # ======================================

    bd_count = len(working_bd)

    india_count = len(working_india)

    total_count = len(final_entries)

    output = [
        "#EXTM3U",
        "# IPTV LINKS VIP",
        "# MADE BY : KALLYAN BISWAS",
        f"# FACEBOOK : {FACEBOOK}",
        f"# TELEGRAM : {TELEGRAM}",
        f"# GROUP : {GROUP}",
        f"# NOTICE : {NOTICE}",
        f"# TOTAL CHANNELS : {total_count}",
        f"# BANGLADESH CHANNELS : {bd_count}",
        f"# INDIA CHANNELS : {india_count}",
        "# ========================"
    ]

    # ======================================
    # PERMANENT FIRST CHANNEL
    # ======================================

    output.extend(PERMANENT_CHANNEL)

    # ======================================
    # ADD ALL OTHER CHANNELS
    # ======================================

    for entry in final_entries:

        output.append(
            entry["extinf"]
        )

        output.extend(
            entry["extra"]
        )

        output.append(
            entry["url"]
        )

    # ======================================
    # SAVE PLAYLIST
    # ======================================

    os.makedirs(
        os.path.dirname(OUTPUT_FILE),
        exist_ok=True
    )

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(
            "\n".join(output) + "\n"
        )

    # ======================================
    # FINAL REPORT
    # ======================================

    print("\n================================")

    print("       IPTV LINKS VIP")

    print("================================")

    print("Permanent channels: 1")

    print("Bangladesh:", bd_count)

    print("India:", india_count)

    print("Total playlist channels:", total_count + 1)

    print("Output:", OUTPUT_FILE)

    print("================================")


# ==========================================
# RUN
# ==========================================

if __name__ == "__main__":

    build_output()

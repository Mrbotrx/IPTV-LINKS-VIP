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
# SESSION
# ==========================================

session = requests.Session()

session.headers.update({
    "User-Agent": USER_AGENT,
    "Accept": "*/*",
    "Connection": "keep-alive"
})


# ==========================================
# DOWNLOAD SOURCE PLAYLIST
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

    print("[INFO] Source downloaded successfully.")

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
# EXTRACT EXTINF ATTRIBUTES
# ==========================================

def get_attribute(extinf, attribute):

    pattern = (
        r'(?:^|\s)'
        + re.escape(attribute)
        + r'="([^"]*)"'
    )

    match = re.search(pattern, extinf, re.IGNORECASE)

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

    country = get_attribute(extinf, "tvg-country")

    countries = [
        item.strip().upper()
        for item in country.split(";")
        if item.strip()
    ]

    group = get_attribute(extinf, "group-title").lower()

    name = get_channel_name(extinf).lower()

    language = get_attribute(
        extinf,
        "tvg-language"
    ).lower()

    combined = f"{group} {name} {language}"

    # Bangladesh
    if (
        "BD" in countries
        or "bangladesh" in combined
        or "bangla" in combined
        or "bengali" in combined
    ):
        return "BD"

    # India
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
    "haj",
    "mecca",
    "madina",
    "madinah",
    "christian",
    "christ",
    "jesus",
    "gospel",
    "bible",
    "hindu devotional",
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

    name = get_channel_name(extinf).lower()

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
# BASIC URL VALIDATION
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
# STREAM AVAILABILITY TEST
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

        # India: only fast-response channels
        if country == "IN":

            if elapsed > INDIA_MAX_RESPONSE_TIME:
                return None

        # Basic availability check.
        # HTTP response does not guarantee continuous playback.

        entry["response_time"] = round(elapsed, 3)

        entry["content_type"] = content_type

        return entry

    except requests.RequestException:

        return None


# ==========================================
# DUPLICATE REMOVAL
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

    original_name = get_channel_name(extinf)

    if country == "BD":

        prefix = "BD"

    else:

        prefix = "IND"

    new_name = f"{prefix} {original_name} ✪VIP✘KB"

    # Preserve original tvg-id for EPG.
    # Add separate sequential kb-id attribute.

    extinf = re.sub(
        r'\s+kb-id="[^"]*"',
        '',
        extinf,
        flags=re.IGNORECASE
    )

    extinf = re.sub(
        r',.*$',
        f' kb-id="{number:02d}",{new_name}',
        extinf
    )

    entry["extinf"] = extinf

    return entry


# ==========================================
# BUILD OUTPUT
# ==========================================

def build_output():

    source = download_playlist()

    entries = parse_playlist(source)

    print("[INFO] Total source channels:", len(entries))

    bd_entries = []

    india_entries = []

    # Country classification
    for entry in entries:

        country = get_country(entry)

        if country == "UNKNOWN":
            continue

        if is_religious(entry):
            continue

        entry["country"] = country

        if country == "BD":

            bd_entries.append(entry)

        elif country == "IN":

            india_entries.append(entry)

    print("[INFO] Bangladesh candidates:", len(bd_entries))

    print("[INFO] India candidates:", len(india_entries))

    # ======================================
    # TEST BANGLADESH CHANNELS
    # ======================================

    working_bd = []

    print("[INFO] Checking Bangladesh channels...")

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(
                test_stream,
                entry,
                "BD"
            ): entry

            for entry in bd_entries
        }

        for future in as_completed(futures):

            result = future.result()

            if result:

                working_bd.append(result)

    print("[INFO] Working BD:", len(working_bd))

    # ======================================
    # TEST INDIA CHANNELS
    # ======================================

    working_india = []

    print("[INFO] Checking India super-fast channels...")

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(
                test_stream,
                entry,
                "IN"
            ): entry

            for entry in india_entries
        }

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

    working_bd = remove_duplicates(working_bd)

    working_india = remove_duplicates(working_india)

    # ======================================
    # NUMBERING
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
    # PLAYLIST HEADER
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
    # WRITE M3U FILE
    # ======================================

    for entry in final_entries:

        output.append(entry["extinf"])

        # Preserve extra directives such as EXTVLCOPT
        output.extend(entry["extra"])

        output.append(entry["url"])

    os.makedirs(
        os.path.dirname(OUTPUT_FILE),
        exist_ok=True
    )

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        file.write("\n".join(output))

        file.write("\n")

    print("\n========== IPTV LINKS VIP ==========")

    print("Total:", total_count)

    print("Bangladesh:", bd_count)

    print("India:", india_count)

    print("Output:", OUTPUT_FILE)

    print("====================================")


# ==========================================
# MAIN
# ==========================================

if __name__ == "__main__":

    build_output()

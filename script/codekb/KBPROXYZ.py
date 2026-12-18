import os
import re
import time
import hashlib
import requests
import concurrent.futures

from datetime import datetime, timezone
from urllib.parse import urlparse

# ==================================================
# KBPROXYZ IPTV PLAYLIST ENGINE
# ==================================================

APP_NAME = "KBPROXYZ"
AUTHOR = "KALLYAN BISWAS"

OUTPUT = "playlists/Iptvlinks/kb/vipmodx.m3u"

# API URLs are loaded from GitHub Secrets.
API_BN = os.getenv("API_BN", "")
API_HI = os.getenv("API_HI", "")

LOGO_DEFAULT = (
    "https://raw.githubusercontent.com/"
    "Mrbotrx/Mrbotrx/refs/heads/main/IPTV_LINKS_LOGO.jpg"
)

PERMANENT_URL = (
    "https://github.com/Mrbotrx/Mrbotrx/raw/"
    "refs/heads/main/IPTV_LINKS_VIDEO.mp4"
)

WORKERS = 25
TIMEOUT = 10
FAST_LIMIT = 2.0

# ==================================================
# CATEGORY FILTER
# API 2 ONLY
# ==================================================

BLOCKED_CATEGORIES = {
    "news",
    "religious",
    "religion",
    "travel",
    "business",
    "cooking",
    "science",
    "xxx",
    "adult",
    "porn",
    "weather",
    "faith",
    "sermon",
    "islamic",
    "quran"
}

# ==================================================
# SESSION
# ==================================================

SESSION = requests.Session()

SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 KBPROXYZ/1.0",
    "Accept": "*/*"
})


# ==================================================
# HEADER SYSTEM
# ==================================================

def create_header():

    now = datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )

    return f"""#EXTM3U

# ==================================================
# KBPROXYZ PREMIUM IPTV PLAYLIST
# ==================================================
# PROJECT: IPTV-LINKS-VIP
# AUTHOR: {AUTHOR}
# ENGINE: KBPROXYZ
# PLAYLIST: VIPMODX
# UPDATED: {now}
# AUTO UPDATE: ENABLED
# WORKING STREAM CHECK: ENABLED
# FAST STREAM FILTER: ENABLED
# DUPLICATE FILTER: ENABLED
# AUTOMATIC CHANNEL ID: ENABLED
# LOGO COLLECTION: ENABLED
# CATEGORY FILTER: ENABLED
# API SOURCE: PRIVATE
# ==================================================
# INFORMATION:
# Automatically generated IPTV playlist.
# Channel availability may change.
# Unauthorized redistribution is discouraged.
# ==================================================
# FACEBOOK: www.Facebook.com/kallyan.biswas.29
# TELEGRAM: https://t.me/iptvlinksm3u8
# TELEGRAM GROUP: https://t.me/+3jQXyzee8EBiMjE1
# ==================================================
"""


# ==================================================
# DOWNLOAD API
# ==================================================

def download_api(url):

    if not url:
        print("[ERROR] API SECRET MISSING")
        return ""

    try:

        response = SESSION.get(
            url,
            timeout=30
        )

        response.raise_for_status()

        return response.text

    except requests.RequestException as error:

        print("[API ERROR]", type(error).__name__)

        return ""


# ==================================================
# M3U PARSER
# ==================================================

def parse_m3u(content):

    channels = []
    current_info = None

    for line in content.splitlines():

        line = line.strip()

        if line.startswith("#EXTINF:"):

            current_info = line

        elif line.startswith("http") and current_info:

            channels.append({
                "info": current_info,
                "url": line
            })

            current_info = None

    return channels


# ==================================================
# ATTRIBUTE EXTRACTION
# ==================================================

def get_attribute(info, attribute):

    match = re.search(
        rf'{re.escape(attribute)}="([^"]*)"',
        info,
        re.IGNORECASE
    )

    return match.group(1).strip() if match else ""


def get_channel_name(info):

    if "," in info:
        return info.rsplit(",", 1)[-1].strip()

    return "Unknown Channel"


# ==================================================
# CATEGORY FILTER
# ==================================================

def category_allowed(channel):

    info = channel["info"].lower()

    name = get_channel_name(info).lower()

    group = get_attribute(
        info,
        "group-title"
    ).lower()

    category_text = f"{info} {name} {group}"

    for category in BLOCKED_CATEGORIES:

        if category in category_text:
            return False

    return True


# ==================================================
# STREAM VALIDATION
# ==================================================

def check_stream(channel):

    url = channel["url"]

    try:

        start = time.monotonic()

        with SESSION.get(
            url,
            headers={"Range": "bytes=0-1023"},
            timeout=TIMEOUT,
            stream=True,
            allow_redirects=True
        ) as response:

            elapsed = time.monotonic() - start

            if response.status_code not in (200, 206):
                return None

            # Require an initial response body.
            first_chunk = next(
                response.iter_content(chunk_size=1024),
                None
            )

            if not first_chunk:
                return None

            channel["response_time"] = elapsed

            return channel

    except requests.RequestException:

        return None


# ==================================================
# WORKING CHANNEL FILTER
# ==================================================

def filter_channels(channels, fast_only=False):

    candidates = []
    seen = set()

    for channel in channels:

        url = channel["url"].strip()

        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            continue

        if not parsed.netloc:
            continue

        url_hash = hashlib.sha256(
            url.encode()
        ).hexdigest()

        if url_hash in seen:
            continue

        seen.add(url_hash)

        if fast_only and not category_allowed(channel):
            continue

        candidates.append(channel)

    working = []

    print(
        f"[CHECK] {len(candidates)} channels | "
        f"Fast only: {fast_only}"
    )

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=WORKERS
    ) as executor:

        futures = [
            executor.submit(check_stream, channel)
            for channel in candidates
        ]

        for future in concurrent.futures.as_completed(futures):

            result = future.result()

            if not result:
                continue

            if fast_only:

                if result["response_time"] > FAST_LIMIT:
                    continue

            working.append(result)

    return working


# ==================================================
# PERMANENT CHANNEL
# ID 001
# ==================================================

def permanent_channel():

    return (
        '#EXTINF:-1 tvg-id="001" '
        'tvg-name="IPTV LINKS" '
        f'tvg-logo="{LOGO_DEFAULT}" '
        'group-title="IPTV",IPTV LINKS\n'
        f'{PERMANENT_URL}\n'
    )


# ==================================================
# CHANNEL FORMATTER
# ==================================================

def format_channel(channel, channel_id):

    info = channel["info"]

    name = get_channel_name(info)

    # Remove an existing suffix.
    name = re.sub(
        r'\s*➤KB◑$',
        '',
        name
    ).strip()

    name = name.replace('"', "")

    logo = get_attribute(
        info,
        "tvg-logo"
    )

    tvg_name = name

    group = get_attribute(
        info,
        "group-title"
    ) or "General"

    # Keep original logo, fallback if missing.
    if not logo:
        logo = LOGO_DEFAULT

    return (
        f'#EXTINF:-1 '
        f'tvg-id="{channel_id:03d}" '
        f'tvg-name="{tvg_name} ➤KB◑" '
        f'tvg-logo="{logo}" '
        f'group-title="{group}",'
        f'{tvg_name} ➤KB◑\n'
        f'{channel["url"]}\n'
    )


# ==================================================
# MAIN GENERATOR
# ==================================================

def main():

    print("=" * 50)
    print("       KBPROXYZ IPTV GENERATOR")
    print("=" * 50)

    # ----------------------------------------------
    # API 1 - BENGALI
    # ----------------------------------------------

    print("\n[1] BENGALI API")

    bn_data = download_api(API_BN)

    if not bn_data:
        raise RuntimeError("Bengali API download failed")

    bn_channels = parse_m3u(bn_data)

    print("[BN] Found:", len(bn_channels))

    # All working channels.
    bn_working = filter_channels(
        bn_channels,
        fast_only=False
    )

    # ----------------------------------------------
    # API 2 - HINDI
    # ----------------------------------------------

    print("\n[2] HINDI API")

    hi_data = download_api(API_HI)

    if not hi_data:
        raise RuntimeError("Hindi API download failed")

    hi_channels = parse_m3u(hi_data)

    print("[HI] Found:", len(hi_channels))

    # Only allowed categories and fast streams.
    hi_working = filter_channels(
        hi_channels,
        fast_only=True
    )

    # ----------------------------------------------
    # MERGE
    # ----------------------------------------------

    print("\n[3] MERGING CHANNELS")

    final_channels = []
    seen = set()

    for channel in bn_working + hi_working:

        url = channel["url"]

        if url in seen:
            continue

        seen.add(url)

        final_channels.append(channel)

    # ----------------------------------------------
    # OUTPUT
    # ----------------------------------------------

    os.makedirs(
        os.path.dirname(OUTPUT),
        exist_ok=True
    )

    with open(
        OUTPUT,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(create_header())

        # Permanent channel.
        file.write(permanent_channel())

        # Other channels.
        for index, channel in enumerate(
            final_channels,
            start=2
        ):

            file.write(
                format_channel(
                    channel,
                    index
                )
            )

    # ----------------------------------------------
    # REPORT
    # ----------------------------------------------

    print("\n" + "=" * 50)

    print("KBPROXYZ COMPLETED")

    print("Bengali Working:", len(bn_working))

    print("Hindi Fast:", len(hi_working))

    print("Total Channels:", len(final_channels) + 1)

    print("Output:", OUTPUT)

    print("=" * 50)


if __name__ == "__main__":

    main()

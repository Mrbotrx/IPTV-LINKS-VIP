import os
import re
import time
import requests
import concurrent.futures

from datetime import datetime, timezone
from urllib.parse import urlparse

# =====================================================
# KBPROXYZ IPTV GENERATOR
# =====================================================

APP_NAME = "KBPROXYZ"
AUTHOR = "KALLYAN BISWAS"

OUTPUT = "playlists/Iptvlinks/kb/vipmodx.m3u"

# API URLs from GitHub Secrets
API_BN = os.getenv("API_BN", "")
API_HI = os.getenv("API_HI", "")

# Permanent channel
LOGO_DEFAULT = (
    "https://raw.githubusercontent.com/Mrbotrx/Mrbotrx/"
    "refs/heads/main/IPTV_LINKS_LOGO.jpg"
)

PERMANENT_URL = (
    "https://github.com/Mrbotrx/Mrbotrx/raw/"
    "refs/heads/main/IPTV_LINKS_VIDEO.mp4"
)

WORKERS = 25
TIMEOUT = 10
FAST_LIMIT = 2.0

# =====================================================
# EXCLUDED CATEGORIES (API 2 ONLY)
# =====================================================

BLOCKED_CATEGORIES = [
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
    "church",
    "bible",
    "islamic",
    "quran"
]

# =====================================================
# HTTP SESSION
# =====================================================

def create_session():

    session = requests.Session()

    session.headers.update({
        "User-Agent": "Mozilla/5.0 KBPROXYZ/1.0",
        "Accept": "*/*"
    })

    return session


# =====================================================
# DOWNLOAD API
# =====================================================

def download_api(url, api_name):

    if not url:
        raise RuntimeError(f"{api_name} SECRET MISSING")

    try:

        session = create_session()

        response = session.get(
            url,
            timeout=30
        )

        response.raise_for_status()

        content = response.text

        if not content.lstrip().startswith("#EXTM3U"):
            raise RuntimeError(
                f"{api_name} returned invalid M3U data"
            )

        print(f"[{api_name}] Download successful")

        return content

    except requests.RequestException as error:

        raise RuntimeError(
            f"{api_name} download failed: {type(error).__name__}"
        ) from error


# =====================================================
# M3U PARSER
# =====================================================

def parse_m3u(content):

    channels = []
    current_info = None

    for line in content.splitlines():

        line = line.strip()

        if line.startswith("#EXTINF:"):

            current_info = line

        elif line.startswith("http://") or line.startswith("https://"):

            if current_info:

                channels.append({
                    "info": current_info,
                    "url": line
                })

                current_info = None

    return channels


# =====================================================
# ATTRIBUTE EXTRACTOR
# =====================================================

def get_attribute(info, attribute):

    match = re.search(
        rf'{re.escape(attribute)}="([^"]*)"',
        info,
        re.IGNORECASE
    )

    return match.group(1).strip() if match else ""


# =====================================================
# CHANNEL NAME
# =====================================================

def get_channel_name(info):

    if "," in info:
        return info.rsplit(",", 1)[-1].strip()

    return "Unknown Channel"


# =====================================================
# CATEGORY FILTER
# API 2 ONLY
# =====================================================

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


# =====================================================
# STREAM CHECK
# =====================================================

def check_stream(channel):

    try:

        session = create_session()

        start = time.monotonic()

        with session.get(
            channel["url"],
            headers={
                "Range": "bytes=0-1023"
            },
            timeout=TIMEOUT,
            stream=True,
            allow_redirects=True
        ) as response:

            elapsed = time.monotonic() - start

            if response.status_code not in (200, 206):
                return None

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


# =====================================================
# WORKING CHANNEL FILTER
# =====================================================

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

        if url in seen:
            continue

        seen.add(url)

        # API 2 category filtering
        if fast_only:

            if not category_allowed(channel):
                continue

        candidates.append(channel)

    working = []

    print(
        f"[CHECK] {len(candidates)} candidates | "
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

            # API 2 fast filter
            if fast_only:

                if result["response_time"] > FAST_LIMIT:
                    continue

            working.append(result)

    # Sort fastest first
    working.sort(
        key=lambda item: item["response_time"]
    )

    return working


# =====================================================
# PERMANENT CHANNEL
# CHANNEL ID 001
# =====================================================

def permanent_channel():

    return (
        '#EXTINF:-1 tvg-id="001" '
        'tvg-name="IPTV LINKS" '
        f'tvg-logo="{LOGO_DEFAULT}" '
        'group-title="IPTV",IPTV LINKS\n'
        f'{PERMANENT_URL}\n'
    )


# =====================================================
# FORMAT CHANNEL
# =====================================================

def format_channel(channel, channel_id):

    info = channel["info"]

    name = get_channel_name(info)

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

    group = get_attribute(
        info,
        "group-title"
    ) or "General"

    # Logo fallback
    if not logo:
        logo = LOGO_DEFAULT

    # Safe group name
    group = group.replace('"', "")

    serial = f"{channel_id:03d}"

    return (
        f'#EXTINF:-1 '
        f'tvg-id="{serial}" '
        f'tvg-name="{name} ➤KB◑" '
        f'tvg-logo="{logo}" '
        f'group-title="{group}",'
        f'{name} ➤KB◑\n'
        f'{channel["url"]}\n'
    )


# =====================================================
# AUTOMATIC HEADER WITH CHANNEL COUNT
# =====================================================

def create_header(total_channels):

    now = datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S UTC")

    return f"""#EXTM3U
# ==================================================
# KBPROXYZ PREMIUM IPTV PLAYLIST
# ==================================================
# TOTAL CHANNELS: {total_channels}
# AUTHOR: {AUTHOR}
# PROJECT: IPTV-LINKS-VIP
# ENGINE: KBPROXYZ
# PLAYLIST: VIPMODX
# UPDATED: {now}
# AUTO UPDATE: ENABLED
# WORKING STREAM CHECK: ENABLED
# FAST STREAM FILTER: ENABLED
# DUPLICATE FILTER: ENABLED
# AUTOMATIC CHANNEL ID: ENABLED
# LOGO SYSTEM: ENABLED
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


# =====================================================
# MAIN GENERATOR
# =====================================================

def main():

    print("=" * 55)
    print("          KBPROXYZ IPTV GENERATOR")
    print("=" * 55)

    # -----------------------------------------------
    # API 1: BENGALI
    # -----------------------------------------------

    print("\n[1] Downloading Bengali Playlist")

    bn_data = download_api(
        API_BN,
        "KBPROXYZ_1"
    )

    bn_channels = parse_m3u(bn_data)

    print("[BN] Total:", len(bn_channels))

    # All working Bengali channels
    bn_working = filter_channels(
        bn_channels,
        fast_only=False
    )

    print("[BN] Working:", len(bn_working))

    # -----------------------------------------------
    # API 2: HINDI
    # -----------------------------------------------

    print("\n[2] Downloading Hindi Playlist")

    hi_data = download_api(
        API_HI,
        "KBPROXYZ_2"
    )

    hi_channels = parse_m3u(hi_data)

    print("[HI] Total:", len(hi_channels))

    # Allowed categories + fast working only
    hi_working = filter_channels(
        hi_channels,
        fast_only=True
    )

    print("[HI] Fast Working:", len(hi_working))

    # -----------------------------------------------
    # MERGE AND REMOVE DUPLICATES
    # -----------------------------------------------

    print("\n[3] Merging Channels")

    final_channels = []
    seen = set()

    for channel in bn_working + hi_working:

        url = channel["url"]

        if url in seen:
            continue

        seen.add(url)

        final_channels.append(channel)

    # -----------------------------------------------
    # TOTAL CHANNEL COUNT
    # Includes permanent IPTV LINKS channel
    # -----------------------------------------------

    total_channels = len(final_channels) + 1

    print("\n[4] Total Channels:", total_channels)

    # -----------------------------------------------
    # CREATE OUTPUT DIRECTORY
    # -----------------------------------------------

    os.makedirs(
        os.path.dirname(OUTPUT),
        exist_ok=True
    )

    # -----------------------------------------------
    # WRITE PLAYLIST
    # -----------------------------------------------

    temp_output = OUTPUT + ".tmp"

    with open(
        temp_output,
        "w",
        encoding="utf-8"
    ) as file:

        # Header with accurate channel count
        file.write(
            create_header(total_channels)
        )

        # Permanent channel first
        file.write(
            permanent_channel()
        )

        # Other channels start at 002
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

    # Replace output after successful writing
    os.replace(
        temp_output,
        OUTPUT
    )

    # -----------------------------------------------
    # FINAL REPORT
    # -----------------------------------------------

    print("\n" + "=" * 55)

    print("       KBPROXYZ GENERATION SUCCESSFUL")

    print("=" * 55)

    print("Bengali Working:", len(bn_working))

    print("Hindi Fast Working:", len(hi_working))

    print("Permanent Channels: 1")

    print("TOTAL CHANNELS:", total_channels)

    print("OUTPUT:", OUTPUT)

    print("=" * 55)


# =====================================================
# RUN
# =====================================================

if __name__ == "__main__":

    main()

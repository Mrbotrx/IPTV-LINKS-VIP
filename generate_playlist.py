import os
import re
import base64
import asyncio
import aiohttp
import requests
from datetime import datetime

# ==========================================
# CONFIGURATION (API Hidden via Base64)
# ==========================================
# Decoded value: https://iptv-org.github.io/iptv/index.m3u
_HIDDEN_API_URL_B64 = "aHR0cHM6Ly9pcHR2LW9yZy5naXRodWIuaW8vaXB0di9pbmRleC5tM3U="

def get_api_url() -> str:
    return base64.b64decode(_HIDDEN_API_URL_B64).decode('utf-8')

async def is_channel_working(session: aiohttp.ClientSession, url: str) -> bool:
    """
    Checks if a channel URL is working with a strict 2.5s timeout.
    This acts as a 'super fast' filter, dropping slow/buffering streams.
    """
    try:
        # Fast HEAD request first
        async with session.head(url, timeout=aiohttp.ClientTimeout(total=2.5)) as response:
            if response.status < 400:
                return True
    except Exception:
        pass
    
    try:
        # Fallback to partial GET request for servers that block HEAD
        headers = {'Range': 'bytes=0-1024'}
        async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=2.5)) as response:
            return response.status < 400
    except Exception:
        return False

def parse_m3u(content: str) -> list:
    channels = []
    lines = content.split('\n')
    current_channel = {}
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
            
        if line.startswith('#EXTINF:'):
            current_channel['extinf'] = line
            
            # Extract metadata
            tvg_name = re.search(r'tvg-name="([^"]*)"', line)
            country = re.search(r'tvg-country="([^"]*)"', line)
            group = re.search(r'group-title="([^"]*)"', line)
            
            current_channel['tvg-name'] = tvg_name.group(1) if tvg_name else ''
            current_channel['country'] = country.group(1).upper() if country else ''
            current_channel['group'] = group.group(1).lower() if group else ''
            
            # Extract display name (everything after the last comma)
            parts = line.rsplit(',', 1)
            current_channel['display_name'] = parts[1].strip() if len(parts) > 1 else current_channel['tvg-name']
            
        elif line.startswith('http'):
            current_channel['url'] = line
            channels.append(current_channel)
            current_channel = {}
            
    return channels

async def main():
    print(f"[{datetime.now()}] Starting IPTV Playlist Generator...")
    
    api_url = get_api_url()
    print("Fetching data from secured API endpoint...")
    
    try:
        response = requests.get(api_url, timeout=30)
        response.raise_for_status()
        content = response.text
    except Exception as e:
        print(f"Failed to fetch API: {e}")
        return

    channels = parse_m3u(content)
    print(f"Total channels parsed: {len(channels)}")
    
    # Filter criteria: BD/IN only, NO religious channels
    religious_keywords = ['religious', 'religion', 'islamic', 'hindu', 'christian', 'spiritual', 'ধর্মীয়', 'islam', 'hindu']
    
    filtered_channels = []
    for ch in channels:
        country = ch['country']
        group = ch['group']
        
        if country in ['BD', 'IN']:
            if any(keyword in group for keyword in religious_keywords):
                continue
            filtered_channels.append(ch)
            
    print(f"Channels after BD/IN and Religious filter: {len(filtered_channels)}")
    
    # Check working status (Super fast filter via 2.5s timeout)
    print("Verifying channel availability and speed (timeout: 2.5s)...")
    working_channels = []
    
    connector = aiohttp.TCPConnector(limit=100)
    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = [is_channel_working(session, ch['url']) for ch in filtered_channels]
        results = await asyncio.gather(*tasks)
        
        for ch, is_working in zip(filtered_channels, results):
            if is_working:
                working_channels.append(ch)
                
    print(f"Working, super-fast channels found: {len(working_channels)}")
    
    # Generate final playlist with old standard M3U header
    output_lines = ["#EXTM3U"]
    
    for ch in working_channels:
        country = ch['country']
        prefix = "BD" if country == "BD" else "IND"
        original_name = ch['display_name']
        
        # Format: PREFIX OriginalName ✪VIP✘KB.
        new_name = f"{prefix} {original_name} ✪VIP✘KB."
        
        # Reconstruct EXTINF line
        extinf = ch['extinf']
        parts = extinf.rsplit(',', 1)
        if len(parts) == 2:
            new_extinf = f"{parts[0]},{new_name}"
        else:
            new_extinf = f"{extinf} {new_name}"
            
        # Update tvg-name attribute to match new name
        new_extinf = re.sub(r'tvg-name="[^"]*"', f'tvg-name="{new_name}"', new_extinf)
        
        output_lines.append(new_extinf)
        output_lines.append(ch['url'])
        
    # Ensure output directory exists
    os.makedirs('playlists', exist_ok=True)
    output_path = 'playlists/iptvlinks_kb.m3u'
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(output_lines))
        
    print(f"[{datetime.now()}] Successfully generated: {output_path}")

if __name__ == "__main__":
    asyncio.run(main())

#!/usr/bin/env python3
"""Rebuilds tv.m3u and boston.m3u from channels.txt.

For each channel: keep the current address if it still plays, otherwise try the
fixed addresses, then whatever iptv-org lists now. Uses only the standard library.
"""
import concurrent.futures
import datetime
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/%s.m3u"
FILES = ("us_vizio us_samsung us_xumo us_tubi us_roku us_plex us_firetv us_stirr "
         "us_distro us_abcnews us_cbsn us_pbs us_amagi us_frequency us_uplynk").split()
# iptv-org also lists re-streamed cable channels on anonymous servers. Only accept
# addresses on the delivery networks used by the free, ad-supported services.
HOSTS = re.compile(
    r"https?://([^/:]+\.)?(amagi\.tv|wurl\.tv|wurl\.com|frequency\.stream|cloudfront\.net|"
    r"akamaized\.net|transmit\.live|nbcuni\.com|uplynk\.com|getpublica\.com|cbsnews\.com|"
    r"dai\.google\.com|redbull\.com|tubi\.io|pbs\.org|ottera\.tv)[:/]", re.I)
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36"}
DROP_AFTER_DAYS = 14   # a dead channel is hidden after this long; Boston never is


def get(url, limit):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
        return r.geturl(), r.read(limit)


def plays(url):
    """True if the address leads to a live, unencrypted-by-DRM video segment."""
    for attempt in range(2):
        try:
            base, body = get(url, 1_000_000)
            text = body.decode("utf-8", "replace")
            if "#EXTM3U" not in text:
                return False
            if "#EXT-X-STREAM-INF" in text:
                lines = [l.strip() for l in text.splitlines()]
                i = next(k for k, l in enumerate(lines) if l.startswith("#EXT-X-STREAM-INF"))
                variant = next(l for l in lines[i + 1:] if l and not l.startswith("#"))
                base, body = get(urllib.parse.urljoin(base, variant), 1_000_000)
                text = body.decode("utf-8", "replace")
            if "#EXT-X-ENDLIST" in text or re.search(r"SAMPLE-AES|widevine|skd://", text, re.I):
                return False
            segments = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith("#")]
            return bool(segments) and len(get(urllib.parse.urljoin(base, segments[-1]), 20_000)[1]) > 1000
        except Exception:
            time.sleep(2 * (1 - attempt))
    return False


def read_channels():
    out = []
    for line in open(os.path.join(HERE, "channels.txt"), encoding="utf-8"):
        if not line.strip() or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")] + ["", ""]
        out.append({"group": parts[0], "name": parts[1],
                    "lookup": [n.strip().lower() for n in parts[2].split(";") if n.strip()],
                    "fixed": parts[3].split()})
    return out


def read_source():
    found = {}
    for f in FILES:
        try:
            text = get(SOURCE % f, 5_000_000)[1].decode("utf-8", "replace")
        except Exception as e:
            print("could not read", f, e)
            continue
        name = None
        for line in text.splitlines():
            if line.startswith("#EXTINF"):
                name = line.split(",", 1)[1]
                name = re.sub(r"\s*[\[(](\d+[pi]|Geo-blocked|Not 24/7)[\])]", "", name).strip().lower()
            elif line.startswith("http") and name:
                if HOSTS.match(line):
                    found.setdefault(name, []).append(line.strip())
                name = None
    return found


def main():
    channels, source = read_channels(), read_source()
    state_path = os.path.join(HERE, "state.json")
    state = json.load(open(state_path, encoding="utf-8")) if os.path.exists(state_path) else {}
    today = datetime.date.today()

    def pick(ch):
        old = state.get(ch["name"], {})
        options = [old["url"]] if old.get("url") else []
        options += ch["fixed"]
        for n in ch["lookup"]:
            options += source.get(n, [])
        for url in list(dict.fromkeys(options))[:8]:
            if plays(url):
                return {"url": url, "ok": today.isoformat()}
        return dict(old) if old else {"url": ch["fixed"][0], "ok": ""} if ch["fixed"] else {}

    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        results = list(pool.map(pick, channels))

    good = sum(r.get("ok") == today.isoformat() for r in results)
    print(f"{good} of {len(channels)} channels playing")
    if good < len(channels) * 0.5:
        sys.exit("Fewer than half respond; that is probably a network problem, so nothing was changed.")

    new_state, shown, down = {}, [], []
    for ch, r in zip(channels, results):
        if r.get("url"):
            new_state[ch["name"]] = r
        if r.get("ok") != today.isoformat():
            down.append(ch["name"])
        recent = r.get("ok") and (today - datetime.date.fromisoformat(r["ok"])).days <= DROP_AFTER_DAYS
        if r.get("url") and (recent or ch["group"] == "Boston"):
            shown.append((ch["group"], ch["name"], r["url"]))

    def write(name, rows):
        with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="\n") as f:
            f.write("#EXTM3U\n")
            for i, (group, title, url) in enumerate(rows, 1):
                f.write(f'#EXTINF:-1 tvg-chno="{i}" tvg-name="{title}" group-title="{group}",{title}\n{url}\n')

    write("tv.m3u", shown)
    write("boston.m3u", [r for r in shown if r[0] == "Boston"])
    with open(state_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(new_state, f, indent=1, ensure_ascii=False)
        f.write("\n")
    with open(os.path.join(HERE, "status.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"Last checked {today.isoformat()}: {good} of {len(channels)} channels playing, {len(shown)} listed.\n\n")
        f.write("Not responding: " + (", ".join(down) or "none") + "\n")
    print("Not responding:", ", ".join(down) or "none")


if __name__ == "__main__":
    main()

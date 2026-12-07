# Temporary: looks for Croma's stock signal on an in-stock vs a likely sold-out phone.
import json
import re
import time

import requests
from bs4 import BeautifulSoup

from price_tracker import COMMON_HEADERS, USER_AGENTS

H = dict(COMMON_HEADERS, **{"User-Agent": USER_AGENTS[0]})
for u in [
    "https://www.croma.com/apple-iphone-17-256gb-black-/p/317396",
    "https://www.croma.com/apple-iphone-15-pro-128gb-natural-titanium-/p/300749",
    "https://www.croma.com/apple-iphone-16-pro-128gb-black-titanium-/p/309725",
]:
    t = requests.get(u, headers=H, timeout=25).text
    time.sleep(2)
    print("=" * 60, u)
    m = re.search(r'"pdpPriceData":\{"sellingPrice":\{"value":"([\d.]+)"\}', t)
    print("price", m.group(1) if m else None)
    keys = sorted(set(k for k in re.findall(r'"([A-Za-z]*(?:[Ss]tock|[Aa]vailab|[Pp]urchas|[Nn]otify|[Ss]ellable|[Bb]uyable)[A-Za-z]*)"\s*:', t)))
    print("stock-ish keys", keys[:30])
    for k in keys[:12]:
        mm = re.search(r'"' + re.escape(k) + r'"\s*:\s*("[^"]{0,40}"|[\w.]{1,12}|\{[^{}]{0,120}\})', t)
        if mm:
            print("  ", k, "=", mm.group(1))
    soup = BeautifulSoup(t, "html.parser")
    for tag in soup.find_all("script", type="application/ld+json"):
        s = tag.string or tag.get_text() or ""
        if '"Product"' in s:
            try:
                d = json.loads(s)
                print("jsonld ok, offers:", json.dumps(d.get("offers"))[:200])
            except Exception as e:
                print("jsonld parse error:", e)

# Temporary: finds where Croma and Vijay Sales put the price.
import json
import re
import time

import requests
from bs4 import BeautifulSoup

from price_tracker import COMMON_HEADERS, USER_AGENTS, price_from_jsonld

H = dict(COMMON_HEADERS, **{"User-Agent": USER_AGENTS[0]})


def get(u):
    r = requests.get(u, headers=H, timeout=25)
    time.sleep(2)
    return r


# 1. Croma: look for price fields in the raw HTML
r = get("https://www.croma.com/apple-iphone-17-256gb-black-/p/317396")
t = r.text
print("CROMA status", r.status_code)
for kw in ("sellingPrice", "offerPrice", "mrp", "\"price\"", "priceValue", "discountedPrice", "stockStatus", "inStock", "outOfStock"):
    for m in list(re.finditer(re.escape(kw), t))[:3]:
        print(f"  [{kw}]", re.sub(r"\s+", " ", t[max(0, m.start() - 80): m.start() + 120]))
print("  scripts with ids:", [s.get("id") for s in BeautifulSoup(t, "html.parser").find_all("script") if s.get("id")][:10])
print("  api hosts:", sorted(set(re.findall(r"https://api[.\w-]*croma[.\w-]*/[\w/-]{0,40}", t)))[:15])

# 2. Vijay Sales: show the Product JSON-LD offers for iPhone 16
r = get("https://www.vijaysales.com/p/P232288/232285/apple-iphone-16-128gb-storage-black")
soup = BeautifulSoup(r.text, "html.parser")
for tag in soup.find_all("script", type="application/ld+json"):
    s = tag.string or tag.get_text() or ""
    if '"Product"' in s:
        try:
            d = json.loads(s)
            print("VS16 name", d.get("name"), "| url", d.get("url"), "| offers", json.dumps(d.get("offers"))[:500])
        except Exception as e:
            print("VS16 json err", e, s[:300])

# 3. Vijay Sales: alternative URLs
for u in [
    "https://www.vijaysales.com/p/P261217/261217/apple-iphone-15-128-gb-storage-black",
    "https://www.vijaysales.com/p/220946/apple-iphone-15-128-gb-storage-black",
    "https://www.vijaysales.com/p/232285/apple-iphone-16-128-gb-storage-black",
    "https://www.vijaysales.com/p/P232285/232285/apple-iphone-16-128-gb-storage-black",
    "https://www.vijaysales.com/p/245196/apple-iphone-17-pro-256gb-deep-blue",
    "https://www.vijaysales.com/p/245194/apple-iphone-17-pro-256gb-silver",
]:
    r = get(u)
    soup = BeautifulSoup(r.text, "html.parser")
    name = ""
    for tag in soup.find_all("script", type="application/ld+json"):
        s = tag.string or tag.get_text() or ""
        if '"Product"' in s:
            m = re.search(r'"name"\s*:\s*"([^"]+)"', s)
            name = m.group(1) if m else ""
            break
    print(r.status_code, price_from_jsonld(soup), "|", name, "|", u)

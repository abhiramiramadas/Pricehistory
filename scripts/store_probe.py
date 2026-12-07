# Temporary: checks candidate Croma / Vijay Sales pages from GitHub Actions,
# using the same parsing the bot uses.
import time

import requests
from bs4 import BeautifulSoup

from price_tracker import (COMMON_HEADERS, USER_AGENTS, price_from_jsonld,
                           stock_from_jsonld)

H = dict(COMMON_HEADERS, **{"User-Agent": USER_AGENTS[0]})
URLS = [
    "https://www.croma.com/apple-iphone-15-128gb-black-/p/300652",
    "https://www.croma.com/apple-iphone-15-pro-128gb-natural-titanium-/p/300749",
    "https://www.croma.com/apple-iphone-16-128gb-black-/p/309727",
    "https://www.croma.com/apple-iphone-16-pro-128gb-black-titanium-/p/309725",
    "https://www.croma.com/apple-iphone-17-256gb-black-/p/317396",
    "https://www.croma.com/apple-iphone-17-pro-256gb-deep-blue-/p/317418",
    "https://www.vijaysales.com/p/P220946/220946/apple-iphone-15-128gb-storage-black",
    "https://www.vijaysales.com/p/P232288/232285/apple-iphone-16-128gb-storage-black",
    "https://www.vijaysales.com/p/P245179/245179/apple-iphone-17-256gb-storage-black",
    "https://www.vijaysales.com/p/P261226/261226/apple-iphone-17-256gb-storage-black",
    "https://www.vijaysales.com/p/P245195/245196/apple-iphone-17-pro-256gb-deep-blue",
]
for u in URLS:
    try:
        r = requests.get(u, headers=H, timeout=25)
        soup = BeautifulSoup(r.text, "html.parser")
        names = []
        for tag in soup.find_all("script", type="application/ld+json"):
            s = tag.string or tag.get_text() or ""
            if '"Product"' in s and '"name"' in s:
                i = s.find('"name"')
                names.append(s[i:i + 90].split(",")[0])
        print(f"{r.status_code} | price={price_from_jsonld(soup)} | stock={stock_from_jsonld(soup)} "
              f"| {names[:1]} | {u}")
    except Exception as e:
        print("ERROR", e, u)
    time.sleep(2)

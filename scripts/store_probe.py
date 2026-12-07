# Temporary: checks whether Indian stores answer the price bot from GitHub Actions.
import re

import requests
from bs4 import BeautifulSoup

from price_tracker import COMMON_HEADERS, USER_AGENTS

H = dict(COMMON_HEADERS, **{"User-Agent": USER_AGENTS[0]})
URLS = [
    "https://www.croma.com/apple-iphone-15-pro-128gb-natural-titanium-/p/300749",
    "https://www.vijaysales.com/p/P245179/245179/apple-iphone-17-256gb-storage-black",
    "https://www.reliancedigital.in/product/apple-iphone-17-256-gb-black-mff8ru-9391619",
]
for u in URLS:
    print("=" * 80, "\n", u)
    try:
        r = requests.get(u, headers=H, timeout=25)
    except Exception as e:
        print("ERROR", e)
        continue
    t = r.text
    soup = BeautifulSoup(t, "html.parser")
    title = (soup.title.string or "").strip()[:90] if soup.title else None
    print("status", r.status_code, "bytes", len(t), "title", title)
    low = t.lower()
    print("blocked-words", [w for w in ("captcha", "access denied", "are you a robot",
                                         "cf-challenge", "request blocked") if w in low])
    for tag in soup.find_all("script", type="application/ld+json"):
        s = tag.string or tag.get_text() or ""
        if '"price"' in s or "availability" in s.lower():
            print("JSON-LD:", re.sub(r"\s+", " ", s)[:400])
    for m in ("product:price:amount", "og:price:amount"):
        el = soup.find("meta", attrs={"property": m})
        if el:
            print("META", m, el.get("content"))
    print("rupee samples", re.findall(r"₹\s?[\d,]{5,9}", soup.get_text(" "))[:6])
    print("stock words", [w for w in ("out of stock", "sold out", "notify me", "add to cart",
                                      "buy now", "currently unavailable") if w in low])

# ---------- Price Tracker ----------
# Reads products.json, scrapes current prices, stores history in SQLite,
# exports prices.csv + graphs, and pings Telegram on real price drops.

import csv
import html
import json
import os
import random
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.ticker
import matplotlib.pyplot as plt
import requests
from bs4 import BeautifulSoup

# ---------- Config ----------
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

# Amazon blocks plain page requests with a CAPTCHA, so Amazon prices come from
# Amazon's official Creators API instead. Needs an Amazon Associates (India)
# account with API access; set these four as GitHub Actions secrets.
AMAZON_CREDENTIAL_ID = os.getenv("AMAZON_CREDENTIAL_ID")
AMAZON_CREDENTIAL_SECRET = os.getenv("AMAZON_CREDENTIAL_SECRET")
AMAZON_CREDENTIAL_VERSION = os.getenv("AMAZON_CREDENTIAL_VERSION")
AMAZON_PARTNER_TAG = os.getenv("AMAZON_PARTNER_TAG")
AMAZON_API_ON = all([AMAZON_CREDENTIAL_ID, AMAZON_CREDENTIAL_SECRET,
                     AMAZON_CREDENTIAL_VERSION, AMAZON_PARTNER_TAG])

DB_PATH = "prices.db"
PRODUCTS_FILE = "products.json"
CSV_PATH = "prices.csv"
STOCK_PATH = "stock.json"
GRAPHS_DIR = "graphs"

# Anything outside this range is not an iPhone price (EMI, accessories, etc.)
MIN_REAL_PRICE = 30000
MAX_REAL_PRICE = 250000

# A jump bigger than this vs the last saved price must be seen twice in a row
# before it's accepted. Stops one bad scrape from firing a fake alert.
SPIKE_THRESHOLD = 0.15
CONFIRM_TOLERANCE = 0.02

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

COMMON_HEADERS = {
    "Accept-Language": "en-IN,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Connection": "keep-alive",
}

session = requests.Session()


def now_utc():
    # naive ISO string in UTC, same format as the existing history
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------- DB ----------
def db():
    return sqlite3.connect(DB_PATH)


def init_db():
    with db() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT,
            site TEXT,
            product_name TEXT,
            price INTEGER,
            checked_at TEXT
        )""")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS stock_status (
            url TEXT PRIMARY KEY,
            in_stock INTEGER,
            checked_at TEXT,
            changed_at TEXT
        )""")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS pending_price (
            url TEXT PRIMARY KEY,
            price INTEGER,
            seen_at TEXT
        )""")


def save_price(url, site, name, price):
    with db() as conn:
        conn.execute(
            "INSERT INTO price_history (url, site, product_name, price, checked_at) VALUES (?,?,?,?,?)",
            (url, site, name, price, now_utc().isoformat()),
        )


def last_price(url):
    with db() as conn:
        row = conn.execute(
            "SELECT price FROM price_history WHERE url = ? ORDER BY id DESC LIMIT 1", (url,)
        ).fetchone()
    return row[0] if row else None


def get_pending(url):
    with db() as conn:
        row = conn.execute("SELECT price FROM pending_price WHERE url = ?", (url,)).fetchone()
    return row[0] if row else None


def set_pending(url, price):
    with db() as conn:
        if price is None:
            conn.execute("DELETE FROM pending_price WHERE url = ?", (url,))
        else:
            conn.execute(
                "INSERT OR REPLACE INTO pending_price (url, price, seen_at) VALUES (?,?,?)",
                (url, price, now_utc().isoformat()),
            )


def get_stock(url):
    with db() as conn:
        row = conn.execute("SELECT in_stock FROM stock_status WHERE url = ?", (url,)).fetchone()
    return None if row is None else bool(row[0])


def set_stock(url, in_stock):
    """Saves the latest stock state. Returns the previous state (None if new)."""
    prev = get_stock(url)
    now = now_utc().isoformat()
    with db() as conn:
        if prev is None or prev != in_stock:
            conn.execute(
                "INSERT OR REPLACE INTO stock_status (url, in_stock, checked_at, changed_at) VALUES (?,?,?,?)",
                (url, int(in_stock), now, now),
            )
        else:
            conn.execute("UPDATE stock_status SET checked_at = ? WHERE url = ?", (now, url))
    return prev


def last_30d_low(url):
    cutoff = (now_utc() - timedelta(days=30)).isoformat()
    with db() as conn:
        row = conn.execute(
            "SELECT MIN(price) FROM price_history WHERE url = ? AND checked_at >= ?", (url, cutoff)
        ).fetchone()
    return row[0] if row else None


# ---------- Telegram ----------
def send_telegram_message(text):
    if not BOT_TOKEN or not CHAT_ID:
        print("Telegram not configured")
        return
    api = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML",
               "disable_web_page_preview": True}
    try:
        r = requests.post(api, json=payload, timeout=10)
        if r.status_code != 200:
            print("Telegram failed:", r.status_code, r.text)
    except Exception as e:
        print("Telegram exception:", e)


# ---------- HTTP ----------
def get_page(url, max_retries=2):
    for attempt in range(max_retries + 1):
        headers = COMMON_HEADERS.copy()
        headers["User-Agent"] = random.choice(USER_AGENTS)
        try:
            r = session.get(url, headers=headers, timeout=25)
            r.raise_for_status()
            return r.text
        except Exception as e:
            print(f"Fetch attempt {attempt + 1} failed for {url}: {e}")
            time.sleep(3 + attempt * 2)
    return None


# ---------- Parsing ----------
def to_int(s):
    if s is None:
        return None
    s = str(s).split(".")[0]  # drop paise: "59900.00" -> "59900"
    num = re.sub(r"[^\d]", "", s)
    return int(num) if num else None


def valid(n):
    return n is not None and MIN_REAL_PRICE <= n <= MAX_REAL_PRICE


def site_of(url):
    u = url.lower()
    if "flipkart." in u:
        return "flipkart"
    if "amazon." in u:
        return "amazon"
    if "myg." in u:
        return "myg"
    if "croma.com" in u:
        return "croma"
    return "other"


def price_from_jsonld(soup):
    """Product schema in <script type=application/ld+json> — the page's own
    declared selling price. Flipkart and many shops ship this."""
    def walk(node):
        if isinstance(node, list):
            for n in node:
                yield from walk(n)
        elif isinstance(node, dict):
            if "@graph" in node:
                yield from walk(node["@graph"])
            t = node.get("@type")
            types = t if isinstance(t, list) else [t]
            if "Product" in types and "offers" in node:
                offers = node["offers"]
                offers = offers if isinstance(offers, list) else [offers]
                for o in offers:
                    if isinstance(o, dict):
                        yield o.get("price") or o.get("lowPrice")

    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            # strict=False: some shops leave raw newlines inside JSON strings
            data = json.loads(tag.string or tag.get_text() or "", strict=False)
        except Exception:
            continue
        for p in walk(data):
            n = to_int(p)
            if valid(n):
                return n
    return None


# ---------- Stock ----------
NO_STOCK_INFO = {"croma"}

OUT_PHRASES = (
    "currently unavailable",
    "currently out of stock",
    "temporarily out of stock",
    "this item is currently out of stock",
    "we don't know when or if this item will be back in stock",
)


def stock_from_jsonld(soup):
    """True / False from schema.org availability, or None if the page doesn't say."""
    for tag in soup.find_all("script", type="application/ld+json"):
        txt = (tag.string or tag.get_text() or "").lower()
        if "availability" not in txt:
            continue
        if "outofstock" in txt or "soldout" in txt or "discontinued" in txt:
            return False
        if "instock" in txt or "limitedavailability" in txt or "preorder" in txt:
            return True
    return None


def detect_stock(soup, site):
    """True = can be bought, False = out of stock, None = can't tell."""
    s = stock_from_jsonld(soup)
    if s is not None:
        return s
    if site == "amazon":
        if soup.select_one("#outOfStock"):
            return False
        avail = soup.select_one("#availability")
        if avail:
            t = avail.get_text(" ", strip=True).lower()
            if any(p in t for p in OUT_PHRASES) or "out of stock" in t:
                return False
            if "in stock" in t or "left in stock" in t:
                return True
        if soup.select_one("#add-to-cart-button") or soup.select_one("#buy-now-button"):
            return True
        return None
    if site == "flipkart":
        # Only the main buy box: other storage variants on the same page can say
        # "Out of stock" without the selected one being sold out.
        text = soup.get_text(" ", strip=True).lower()
        if "this item is currently out of stock" in text or "currently unavailable" in text:
            return False
        if re.search(r"\bsold out\b", text) and "notify me" in text:
            return False
        return None
    return None


# Order matters: most specific (the main buy box) first.
AMAZON_SELECTORS = [
    "#corePriceDisplay_desktop_feature_div .priceToPay .a-offscreen",
    "#corePriceDisplay_desktop_feature_div .a-price .a-offscreen",
    "#corePrice_feature_div .a-price .a-offscreen",
    "#corePrice_desktop .a-price .a-offscreen",
    "#apex_desktop .priceToPay .a-offscreen",
    "#apex_desktop .a-price .a-offscreen",
    ".priceToPay .a-offscreen",
    "#priceblock_dealprice",
    "#priceblock_ourprice",
]
AMAZON_WHOLE_SELECTORS = [
    "#corePriceDisplay_desktop_feature_div .priceToPay .a-price-whole",
    "#corePriceDisplay_desktop_feature_div .a-price-whole",
    "#apex_desktop .a-price-whole",
]

FLIPKART_SELECTORS = [
    "div.Nx9bqj.CxhGGd",
    "div._30jeq3._16Jk6d",
]


def price_from_selectors(soup, selectors):
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            n = to_int(el.get_text())
            if valid(n):
                return n
    return None


def extract_price(html_text, url):
    soup = BeautifulSoup(html_text, "html.parser")
    site = site_of(url)

    if site == "amazon":
        low = html_text.lower()
        if "captcha" in low and "validatecaptcha" in low:
            print("Amazon served a captcha page, skipping")
            return None
        return (price_from_selectors(soup, AMAZON_SELECTORS)
                or price_from_selectors(soup, AMAZON_WHOLE_SELECTORS)
                or price_from_jsonld(soup))

    if site == "flipkart":
        return price_from_jsonld(soup) or price_from_selectors(soup, FLIPKART_SELECTORS)

    if site == "croma":
        # Croma ships its own price state in the page; its JSON-LD is often malformed.
        m = re.search(r'"pdpPriceData":\{"sellingPrice":\{"value":"([\d.]+)"', html_text)
        n = to_int(m.group(1)) if m else None
        return n if valid(n) else price_from_jsonld(soup)

    # generic shop: structured data, then meta tags
    n = price_from_jsonld(soup)
    if n:
        return n
    for attr in ("product:price:amount", "og:price:amount"):
        m = soup.find("meta", attrs={"property": attr})
        if m and valid(to_int(m.get("content"))):
            return to_int(m.get("content"))
    # NOTE: deliberately no "first ₹ number on the page" fallback — that's what
    # used to pick up prices from 'similar products' cards and EMI banners.
    return None


# ---------- Amazon (official API) ----------
AMAZON = {}          # asin -> (price or None, in_stock True/False/None)
AMAZON_STATUS = "off"  # off | ok | error


def asin_of(url):
    m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", url)
    return m.group(1) if m else None


def fetch_amazon(products):
    """One batched Creators API call for every Amazon product."""
    global AMAZON_STATUS
    if not AMAZON_API_ON:
        print("Amazon API keys not set: skipping Amazon (it blocks page requests)")
        return
    asins = [a for a in (asin_of(p["url"]) for p in products if site_of(p["url"]) == "amazon") if a]
    if not asins:
        return
    try:
        from amazon_creatorsapi import AmazonCreatorsApi, Country
        from creatorsapi_python_sdk.models.get_items_resource import GetItemsResource as R
        api = AmazonCreatorsApi(
            credential_id=AMAZON_CREDENTIAL_ID,
            credential_secret=AMAZON_CREDENTIAL_SECRET,
            version=AMAZON_CREDENTIAL_VERSION,
            tag=AMAZON_PARTNER_TAG,
            country=Country.IN,
        )
        items = api.get_items(
            asins,
            resources=[R.OFFERS_V2_DOT_LISTINGS_DOT_PRICE,
                       R.OFFERS_V2_DOT_LISTINGS_DOT_AVAILABILITY,
                       R.OFFERS_V2_DOT_LISTINGS_DOT_IS_BUY_BOX_WINNER],
            include_unavailable=True,
        )
    except Exception as e:
        AMAZON_STATUS = "error"
        print("Amazon API error:", e)
        return
    AMAZON_STATUS = "ok"
    for it in items:
        listings = (getattr(getattr(it, "offers_v2", None), "listings", None) or [])
        if not listings:
            AMAZON[it.asin] = (None, False)  # no buyable offer
            continue
        best = next((l for l in listings if getattr(l, "is_buy_box_winner", False)), listings[0])
        money = getattr(getattr(best, "price", None), "money", None)
        price = to_int(getattr(money, "amount", None))
        av = getattr(best, "availability", None)
        av_txt = f"{getattr(av, 'type', '') or ''} {getattr(av, 'message', '') or ''}".lower()
        if any(w in av_txt for w in ("out", "unavailable")):
            in_stock = False
        elif price is not None:
            in_stock = True
        else:
            in_stock = None
        AMAZON[it.asin] = (price if valid(price) else None, in_stock)


# ---------- Main check ----------
def check_item(item):
    url = item.get("url")
    name = item.get("name") or url
    site = site_of(url)

    if site == "amazon":
        got = AMAZON.get(asin_of(url))
        if got is None:
            return  # API off or item not returned: leave Amazon alone
        price, in_stock = got
    else:
        page = get_page(url)
        if not page:
            print("Failed to fetch", url)
            return
        soup = BeautifulSoup(page, "html.parser")
        in_stock = detect_stock(soup, site)
        price = extract_price(page, url)
    # Croma checks stock per pincode, so its pages never say. Leave it unknown.
    if in_stock is None and price is not None and site not in NO_STOCK_INFO:
        in_stock = True

    if in_stock is False:
        prev = set_stock(url, False)
        print(f"[INFO] {name} is out of stock")
        if prev is True:
            send_telegram_message(f"😶 <b>Out of stock</b>\n{html.escape(name)}\n{html.escape(url)}")
        return
    if in_stock is True:
        prev = set_stock(url, True)
        if prev is False:
            msg = f"✅ <b>Back in stock</b>\n{html.escape(name)}"
            if price:
                msg += f"\nPrice: ₹{price:,}"
            send_telegram_message(msg + f"\n{html.escape(url)}")

    if price is None:
        print("No valid price found for", name)
        return

    old = last_price(url)

    # Spike guard: big jump must repeat on the next run before we trust it.
    if old and abs(price - old) / old > SPIKE_THRESHOLD:
        pend = get_pending(url)
        if pend is None or abs(price - pend) / pend > CONFIRM_TOLERANCE:
            set_pending(url, price)
            print(f"[WARN] {name}: ₹{old} -> ₹{price} looks off, waiting for confirmation")
            return
        print(f"[INFO] {name}: big change confirmed (₹{old} -> ₹{price})")
    set_pending(url, None)

    if old is None:
        send_telegram_message(
            f"📊 <b>Started tracking</b>\n{html.escape(name)}\nCurrent price: ₹{price:,}\n{html.escape(url)}"
        )
    elif price < old:
        pct = (old - price) / old * 100
        low = min(last_30d_low(url) or price, price)
        send_telegram_message(
            f"📉 <b>Price dropped!</b>\n{html.escape(name)}\n"
            f"Old: ₹{old:,}\nNew: ₹{price:,}\nDrop: {pct:.1f}%\n30-day low: ₹{low:,}\n{html.escape(url)}"
        )

    save_price(url, site, name, price)
    print(f"[INFO] Saved {name} → ₹{price}")


# ---------- CSV & graphs ----------
def export_csv():
    with db() as conn:
        rows = conn.execute(
            "SELECT url, site, product_name, price, checked_at FROM price_history ORDER BY checked_at ASC"
        ).fetchall()
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["url", "site", "product_name", "price", "checked_at"])
        w.writerows(rows)


def export_stock(products):
    """stock.json: one entry per tracked product, so the site can list phones
    that are sold out and have never had a price."""
    with db() as conn:
        rows = conn.execute("SELECT url, in_stock, checked_at, changed_at FROM stock_status").fetchall()
    status = {u: (s, c, ch) for u, s, c, ch in rows}
    data = {}
    for item in products:
        u = item["url"]
        s, c, ch = status.get(u, (None, None, None))
        data[u] = {
            "name": item.get("name") or u,
            "site": site_of(u),
            "storage": item.get("storage", ""),
            "in_stock": None if s is None else bool(s),
            "checked_at": c,
            "since": ch,
        }
        if data[u]["site"] == "amazon" and AMAZON_PARTNER_TAG:
            data[u]["tag"] = AMAZON_PARTNER_TAG
        if data[u]["site"] == "amazon" and AMAZON_STATUS != "ok":
            data[u]["paused"] = "api_off" if AMAZON_STATUS == "off" else "api_error"
    with open(STOCK_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)


def graph_filename(url):
    # dashboard/index.html builds the same name — keep them in sync
    return re.sub(r"[^a-zA-Z0-9]+", "_", url) + ".png"


def generate_graph(url, name):
    with db() as conn:
        rows = conn.execute(
            "SELECT price, checked_at FROM price_history WHERE url = ? ORDER BY checked_at ASC", (url,)
        ).fetchall()
    if not rows:
        return
    prices = [r[0] for r in rows]
    times = [datetime.fromisoformat(r[1]) for r in rows]
    os.makedirs(GRAPHS_DIR, exist_ok=True)

    fig, ax = plt.subplots(figsize=(8, 3.2))
    ax.step(times, prices, where="post", linewidth=1.8, color="#2b6cb0")
    ax.set_title(name, fontsize=11)
    ax.set_ylabel("₹")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{int(v):,}"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b %y"))
    ax.grid(alpha=0.3)
    lo = min(prices)
    ax.axhline(lo, color="#38a169", linestyle="--", linewidth=1)
    ax.annotate(f"low ₹{lo:,}", xy=(times[0], lo), xytext=(0, 4),
                textcoords="offset points", fontsize=8, color="#38a169")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(os.path.join(GRAPHS_DIR, graph_filename(url)), dpi=110)
    plt.close(fig)


# ---------- Main ----------
def main():
    init_db()
    try:
        with open(PRODUCTS_FILE, "r", encoding="utf-8") as f:
            products = json.load(f)
    except Exception as e:
        print("Cannot read products.json:", e)
        return

    fetch_amazon(products)
    for item in products:
        try:
            check_item(item)
        except Exception as e:
            print("Error on", item.get("url"), "->", e)
        time.sleep(3)

    export_csv()
    export_stock(products)
    for item in products:
        try:
            generate_graph(item["url"], item.get("name") or item["url"])
        except Exception as e:
            print("Graph error:", e)


if __name__ == "__main__":
    main()

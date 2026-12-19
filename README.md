

# 📉📈 Pricehistory

**aka:** *“Why pay full price when you can emotionally damage websites until they leak discounts?”*

### → [See the live prices](https://abhiramiramadas.github.io/Pricehistory/)

Is it a good time to buy an iPhone? The site answers that from the data below, with charts, a verdict for each model and every price change.

---

## 💡 What is this?

This is my highly-engineered, extremely-professional, absolutely-not-held-together-by-scotch-tape Python bot that:

* 🕵️ stalks iPhone prices
* 🧠 remembers them better than I remember my math formulas
* 📉 screams at me on Telegram when the price drops
* 🧮 stores everything in a database because Google Sheets was “too mainstream”
* 📊 generates graphs so I can pretend I'm doing data science

**In short:**
**Retail therapy, but automated.**

---

## ⚙️ How it works (in human words)

1. Bot wakes up
2. Checks **Flipkart** and **Croma** (Amazon is paused, see below) for the iPhone 15, 16, 17 and their Pro models, every 2 hours
3. Sees if the iPhone price is acting cheap today
4. If yes → sends me a message like

   > “abby THE PRICE FELL RUN RUN RUN”
5. Logs everything in CSV/DB
6. Draws graphs like Picasso (thanks matplotlib)
7. Goes back to sleep
8. Repeats because **GitHub Actions = unpaid intern**

---

## 🧪 Tech Stack (for vibes)

| Thing          | Why I used it                         |
| -------------- | ------------------------------------- |
| Python         | personality trait                     |
| BeautifulSoup  | HTML spelunking                       |
| Requests       | browser cosplaying                    |
| SQLite         | because hosting a DB is expensive bro |
| GitHub Actions | free cron job 😎                      |
| Telegram Bot   | push notifications but unhinged       |

---

## 🐍 Installation

If you want to run this on your machine (idk why):

```bash
git clone https://github.com/abhiramiramadas/Pricehistory
cd Pricehistory
pip install -r requirements.txt
python price_tracker.py
```

If it breaks → **it’s a feature.**

---

## 🤖 Automation Gang

This repo uses **GitHub Actions** because I don’t like:

* alarms
* reminders
* responsibility

So GitHub does the checking while I do… other things.
Like breathing.
Or not breathing.
Depends on semester.

---

## 📬 Telegram Alerts

You’ll receive beautiful messages like:

> **📉 PRICE DROP DETECTED:**
> Get your wallet.
> Or don’t. I’m not your mom.

They appear instantly because my bot is clingy.

---

## 📊 Dashboard

A whole **HTML dashboard** exists because data is prettier with colors.
Graphs included.
Looks like a *“stocks chart”*
but is actually just me monitoring iPhone prices like a Wall Street NPC.

---

## 🤝 Contributing

You want to contribute??
Be serious.

Touch it if you want.
Break it.
Fix it.
Teach it to trade crypto.
Idc.

---
## 👩‍💻 Author

**Abhirami Ramadas**

B.Tech Information Technology

LBS Institute of Technology for Women
---

## 🧱 Limitations and trade-offs

* **Amazon is paused.** Amazon shows bots a CAPTCHA, and I don't bypass those. The official Creators API needs an Associates account with recent sales, so the code for it is ready but switched off.
* **Croma doesn't show stock.** Its pages give a price but no availability, so Croma prices are labelled "stock not shown".
* **Scraping is fragile.** If a store changes its page layout, its price stops updating until the parser is fixed. The site shows when each price was last checked, so a stale one is visible.
* **"Best time to buy" is a pattern, not a forecast.** It compares today's price with the past year and with how prices moved in past sale windows (Republic Day, Prime Day, the festive sales, iPhone launches). It needs 14 days of data before it says anything, and a sale that breaks the pattern will surprise it.
* **Every 2 hours, not real time.** GitHub Actions is free but can delay scheduled runs, so a flash deal that lasts an hour can be missed.
* **Listed price only.** Bank offers, exchange bonuses and coupons aren't included, and they're often where the real discount is.

---

## ⚠️ Disclaimer

* No warranty.
* No promise it won’t panic and say your phone costs **5 million rupees**.
* Flipkart blocks me sometimes because I’m “too powerful”.
  I respect that.

---

## ⭐

I’m not saying your crush will text you after you star the repo…
…but I’m also **not not** saying it.

---

## What I learned

**Scraping works until the site changes its mind.** The bot reads shop pages built for people, not an API. That's scraping, and it's fragile: when Amazon started blocking it, that source had to be paused while Flipkart and Croma kept working. Lesson: always plan for a source to break, and show which sources are working instead of silently reporting old prices.

More on [View Source](https://abhiramiramadas.github.io/view-source/projects/pricehistory.html), where I explain the tech behind my projects in plain words.

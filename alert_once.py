import gzip
import base64
import json
import os
import re
import urllib.parse
import urllib.request
from playwright.sync_api import sync_playwright

# ---------- SETTINGS ----------
SEARCH_TERM = "hot wheels"
WANTED_MODELS = [
    "Hot Wheels nissan skyline gt-r",
    "Hot Wheels Nissan skyline HT 2000GT-X",
    "Hot Wheels Toyota supra",
    "Hot Wheels Fast and Furious Edition Toyota Supra Die Cast Car",
    "Bone chaker",
]
MAX_PRICE = 1500
ALERTED_FILE = "alerted.json"
# ------------------------------

TOKEN = os.environ.get("TELEGRAM_TOKEN", "9228889561:AAEraiGP1hcbVS_6lBOM35SQxMGkPZ58Y6U")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "6967300895")
#LAT = float(os.environ.get("LATITUDE", "0"))
#LON = float(os.environ.get("LONGITUDE", "0"))
STATE_B64 = os.environ.get("BLINKIT_STATE", "")


def send_telegram(msg):
    if not TOKEN or not CHAT_ID:
        print("Telegram not configured")
        return
    try:
        url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
        data = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": msg}).encode()
        urllib.request.urlopen(url, data, timeout=10)
    except Exception as e:
        print("Telegram failed:", type(e).__name__)


def load_alerted():
    try:
        with open(ALERTED_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    except Exception:
        return set()


def save_alerted(items):
    with open(ALERTED_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(items), f, indent=2)


def find_matches(page):
    search_url = f"https://blinkit.com/s/?q={SEARCH_TERM.replace(' ', '%20')}"
    page.goto(search_url)
    page.wait_for_timeout(4000)

    for _ in range(3):
        page.mouse.wheel(0, 2000)
        page.wait_for_timeout(800)

    page.screenshot(path="debug.png", full_page=True)

    matches = []
    buttons = page.get_by_text("ADD", exact=True)
    print("ADD buttons seen:", buttons.count())

    for i in range(buttons.count()):
        node = buttons.nth(i)
        card_text = ""
        for _ in range(6):
            node = node.locator("xpath=..")
            text = node.inner_text()
            lines = [l.strip() for l in text.split("\n")]
            if lines.count("ADD") > 1:
                break
            card_text = text

        low = card_text.lower()
        price_match = re.search(r"₹\s*(\d+)", card_text)
        price = int(price_match.group(1)) if price_match else 10**9

        for model in WANTED_MODELS:
            if all(word in low for word in model.lower().split()):
                if price > MAX_PRICE:
                    continue
                name = next(
                    (l.strip() for l in card_text.split("\n")
                     if all(w in l.lower() for w in model.lower().split())),
                    model,
                )
                matches.append({"name": name, "price": price})
                break
    return matches


def resolve_link(page, name):
    search_url = f"https://blinkit.com/s/?q={urllib.parse.quote(name)}"
    try:
        page.goto(search_url)
        page.wait_for_timeout(3000)
        page.get_by_text(name, exact=True).first.click(timeout=5000)
        page.wait_for_timeout(2500)
        if page.url != search_url:
            return page.url
    except Exception as e:
        print("Could not get product link:", type(e).__name__)
    return search_url

def main():
    alerted = load_alerted()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        state = None
        if STATE_B64:
            with open("state.json", "wb") as f:
                f.write(gzip.decompress(base64.b64decode(STATE_B64)))
            state = "state.json"

        ctx = browser.new_context(
            storage_state=state,
            locale="en-IN",
            timezone_id="Asia/Kolkata",
        )
        page = ctx.new_page()

        matches = find_matches(page)
        print("Wanted items in stock:", len(matches))

        for m in matches:
            if m["name"] in alerted:
                continue
            link = resolve_link(page, m["name"])
            msg = (f"IN STOCK: {m['name']} for Rs {m['price']}\n"
                   f"Open Blinkit, add it and pay with Blinkit Money.\nLink: {link}")
            print(msg)
            send_telegram(msg)
            alerted.add(m["name"])
            save_alerted(alerted)

        browser.close()


main()



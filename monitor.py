"""Watch Schneider used trucks for new white Freightliner 72" sleepers under 420,000 miles
and text an alert through EZ Texting."""
import base64, json, os, re, sys, urllib.request

SITE = "https://schneider.com"
SEARCH = SITE + "/used-equipment/semi-trucks-for-sale?keyword=Freightliner&sort=newest&page=10"  # newest 100
DETAIL = SITE + "/used-equipment/semi-trucks-for-sale/{}"
MAX_MILES = 420_000
SEEN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seen.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def next_data(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise RuntimeError("page layout changed: no __NEXT_DATA__")
    return json.loads(m.group(1))


def color_of(stock):
    m = re.search(r'"Color":"([^"]*)"', get(DETAIL.format(stock)))
    return m.group(1).strip() if m else ""


def send_sms(text):
    user, pw = os.environ.get("EZTEXTING_USERNAME"), os.environ.get("EZTEXTING_PASSWORD")
    to = [n.strip() for n in os.environ.get("ALERT_PHONE", "").split(",") if n.strip()]
    if not (user and pw and to):
        print("SMS not configured; would send:\n" + text)
        return
    body = json.dumps({"toNumbers": to, "message": text}).encode()
    req = urllib.request.Request("https://a.eztexting.com/v1/messages", data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()})
    with urllib.request.urlopen(req, timeout=30) as r:
        print("SMS sent", r.status, r.read().decode()[:200])


def main():
    if os.environ.get("TEST_ALERT") == "true":
        # Send one sample text for the newest truck already on the site that matches, to prove alerts work.
        for t in next_data(get(SEARCH))["props"]["pageProps"]["resultsResponse"]["results"]:
            if t.get("SleeperSize") == 72 and (t.get("Mileage") or 10**9) < MAX_MILES:
                color = color_of(t["StockNumber"])
                if "white" in color.lower():
                    send_sms(f"TEST - NEW TRUCK LISTED - MILEAGE: {t['Mileage']:,}\n{t['Year']} Freightliner {t['ModelName']} 72in, {color}\n{DETAIL.format(t['StockNumber'])}")
                    return
        print("no matching truck to use for the test")
        return
    first_run = not os.path.exists(SEEN_FILE)
    seen = {} if first_run else json.load(open(SEEN_FILE))
    results = next_data(get(SEARCH))["props"]["pageProps"]["resultsResponse"]["results"]
    if not results:
        raise RuntimeError("no results returned")
    alerts = 0
    for t in results:
        stock = str(t.get("StockNumber"))
        if stock in seen:
            continue
        ok = ("freightliner" in (t.get("ManufacturerName") or "").lower()
              and t.get("SleeperSize") == 72
              and (t.get("Mileage") or 10**9) < MAX_MILES)
        color = color_of(stock) if ok else ""
        seen[stock] = {"year": t.get("Year"), "model": t.get("ModelName"), "miles": t.get("Mileage"),
                       "sleeper": t.get("SleeperSize"), "color": color, "match": ok and "white" in color.lower(),
                       "created": t.get("CreatedDate")}
        if not ok or first_run:
            continue
        if "white" in color.lower():
            head = f"NEW TRUCK LISTED - MILEAGE: {t['Mileage']:,}"
        elif not color:
            head = f"NEW TRUCK LISTED (COLOR NOT LISTED, CHECK PHOTO) - MILEAGE: {t['Mileage']:,}"
        else:
            continue
        price = f"${t['Price']:,.0f}" if t.get("Price") else "price n/a"
        send_sms(f"{head}\n{t.get('Year')} Freightliner {t.get('ModelName')} 72in, {color or '?'}, {price}, "
                 f"{t.get('City')}, {t.get('StateAbbreviation')}\n{DETAIL.format(stock)}")
        alerts += 1
    json.dump(seen, open(SEEN_FILE, "w"), indent=1, sort_keys=True)
    print(f"checked {len(results)} listings, {len(seen)} known, {alerts} alerts" + (" (first run: baseline only)" if first_run else ""))


if __name__ == "__main__":
    sys.exit(main())

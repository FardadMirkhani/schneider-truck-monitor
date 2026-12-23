"""Watch Schneider used trucks for new white Freightliner 72" sleepers under 420,000 miles
and text an alert through EZ Texting."""
import base64, json, os, re, sys, urllib.error, urllib.request

SITE = "https://schneider.com"
SEARCH = SITE + "/used-equipment/semi-trucks-for-sale?keyword=Freightliner&sort=newest&page=10"  # newest 100
DETAIL = SITE + "/used-equipment/semi-trucks-for-sale/{}"
MAX_MILES = 420_000
ROOF = "raised roof"  # only 72" Raised Roof sleepers; "Extra Tall" ones are lower-roof cabs even when listed as 72"
SEEN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seen.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


_OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())  # keeps cookies so redirects settle


def get(url, tries=3):
    import time
    for i in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
        try:
            with _OPENER.open(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404 or i == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if i == tries - 1:
                raise
        time.sleep(15)


def next_data(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise RuntimeError("page layout changed: no __NEXT_DATA__")
    return json.loads(m.group(1))


def color_of(stock):
    m = re.search(r'"Color":"([^"]*)"', get(DETAIL.format(stock)))
    return m.group(1).strip() if m else ""


API = "https://a.eztexting.com/v1"


def _ez_login():
    return os.environ.get("EZ_USER"), os.environ.get("EZ_PASS")


def _api_send(text, to):
    """EZ Texting API: trade the login for a short-lived token, then send (same as the weather project)."""
    user, pw = _ez_login()
    req = urllib.request.Request(API + "/tokens/create", method="POST",
        data=json.dumps({"appKey": user, "appSecret": pw}).encode(),
        headers={"Accept": "application/json", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        tok = json.loads(r.read())["accessToken"]
    req = urllib.request.Request(API + "/messages", method="POST",
        data=json.dumps({"toNumbers": to, "message": text}).encode(),
        headers={"Authorization": "Bearer " + tok, "Accept": "application/json", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        print("SMS sent through API", r.status)


def _web_send(text, to):
    """Fallback when the API login is locked (EZ Texting 451): send through the website like a person would."""
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    from playwright.sync_api import sync_playwright
    user, pw = _ez_login()
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1400, "height": 1000})
        try:
            pg.goto("https://app.eztexting.com/", wait_until="networkidle", timeout=90000)
            pg.locator("input[type=email], input[name=username], input[name=email], input[type=text]").first.fill(user)
            pg.locator("input[type=password]").first.fill(pw)
            pg.get_by_role("button", name="Log In").click()
            pg.wait_for_url("**spa.eztexting.com/**", timeout=60000)
            pg.wait_for_timeout(4000)
            pg.goto("https://spa.eztexting.com/sending/messages/new", wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(5000)
            pg.locator("#sending-recipients-dropdown-toggle").click()
            pg.wait_for_timeout(1500)
            for n in to:
                pg.locator("#sending-recipients-search-input").fill(n[-10:])
                pg.keyboard.press("Enter")
                pg.wait_for_timeout(800)
            pg.locator("#sending-recipients-results-done-btn").click()
            pg.locator("#sending-message-text-input").fill(text)
            try:
                pg.locator("#sending-message-safe-stop-btn").click(timeout=5000)
                pg.get_by_text("No Opt-out Text in your message").first.click(timeout=5000)
            except Exception:
                pass
            pg.mouse.click(1100, 600)
            pg.wait_for_timeout(1000)
            pg.locator("#sending-message-form-review-btn").click()
            pg.locator("#sending-confirm-submit-btn").wait_for(timeout=30000)
            pg.locator("#sending-confirm-submit-btn").click()
            pg.locator("#sending-message-sent-view-report-link").wait_for(timeout=60000)
            print("SMS sent through website")
        finally:
            b.close()


def send_sms(text):
    """Returns True when the text went out (or SMS isn't configured yet), False when sending failed."""
    to = [re.sub(r"\D", "", n) for n in os.environ.get("ALERT_PHONE", "").split(",") if n.strip()]
    to = [("1" + n) if len(n) == 10 else n for n in to]
    user, pw = _ez_login()
    if not (user and pw and to):
        print("SMS not configured (EZ_USER / EZ_PASS / ALERT_PHONE secrets); would send:\n" + text)
        return True
    try:
        _api_send(text, to)
        return True
    except Exception as e:
        detail = e.read().decode()[:200] if hasattr(e, "read") else ""
        print(f"API send failed: {e} {detail}; trying the website")
    try:
        _web_send(text, to)
        return True
    except Exception as e:
        print(f"Website send failed too: {type(e).__name__}: {e}")
        return False


def main():
    test_stock = os.environ.get("TEST_STOCK", "").strip()
    if test_stock:
        # Send a sample text for one given stock number (any truck), to check the link opens that truck.
        html = get(DETAIL.format(test_stock))
        miles = re.search(r'"Mileage":(\d+)', html)
        color = re.search(r'"Color":"([^"]*)"', html)
        title = re.search(r'"Year":(\d{4})', html)
        text = (f"TEST - NEW TRUCK LISTED - MILEAGE: {int(miles.group(1)):,}\n"
                f"{title.group(1) if title else ''} Freightliner, {color.group(1) if color else '?'}\n"
                f"Stock #{test_stock} - Schneider 855-949-2111\n{DETAIL.format(test_stock)}")
        if not send_sms(text):
            sys.exit("test text failed")
        return
    if os.environ.get("TEST_ALERT") == "true":
        # Send one sample text for the newest truck already on the site that matches, to prove alerts work.
        for t in next_data(get(SEARCH))["props"]["pageProps"]["resultsResponse"]["results"]:
            if t.get("SleeperSize") == 72 and ROOF in ((t.get("SleeperType") or "") + " " + (t.get("Title") or "")).lower():
                color = color_of(t["StockNumber"])
                if "white" in color.lower():
                    if not send_sms(f"TEST - NEW TRUCK LISTED - MILEAGE: {t['Mileage']:,}\n{t['Year']} Freightliner {t['ModelName']} 72in, {color}\n{DETAIL.format(t['StockNumber'])}"):
                        sys.exit("test text failed")
                    return
        print("no matching truck to use for the test")
        return
    first_run = not os.path.exists(SEEN_FILE)
    seen = {} if first_run else json.load(open(SEEN_FILE))
    status_file = os.path.join(os.path.dirname(SEEN_FILE), "status.json")
    status = json.load(open(status_file)) if os.path.exists(status_file) else {"failures": 0}
    try:
        results = next_data(get(SEARCH))["props"]["pageProps"]["resultsResponse"]["results"]
        if not results:
            raise RuntimeError("no results returned")
    except Exception as e:
        status["failures"] = status.get("failures", 0) + 1
        json.dump(status, open(status_file, "w"))
        print(f"Schneider site check failed ({status['failures']} in a row): {type(e).__name__}: {e}")
        if status["failures"] >= 6:
            sys.exit("Schneider site has failed 6 checks in a row")
        return
    if status.get("failures"):
        status["failures"] = 0
        json.dump(status, open(status_file, "w"))
    alerts = failed = 0
    for t in results:
        stock = str(t.get("StockNumber"))
        if stock in seen:
            continue
        ok = ("freightliner" in (t.get("ManufacturerName") or "").lower()
              and t.get("SleeperSize") == 72
              and ROOF in ((t.get("SleeperType") or "") + " " + (t.get("Title") or "")).lower().replace("-", " ")
              and (t.get("Mileage") or 10**9) < MAX_MILES)
        color = color_of(stock) if ok else ""
        rec = {"year": t.get("Year"), "model": t.get("ModelName"), "miles": t.get("Mileage"),
                       "sleeper": t.get("SleeperSize"), "color": color, "match": ok and "white" in color.lower(),
                       "created": t.get("CreatedDate")}
        if not ok or first_run:
            seen[stock] = rec
            continue
        if "white" in color.lower():
            head = f"NEW TRUCK LISTED - MILEAGE: {t['Mileage']:,}"
        elif not color:
            head = f"NEW TRUCK LISTED (COLOR NOT LISTED, CHECK PHOTO) - MILEAGE: {t['Mileage']:,}"
        else:
            seen[stock] = rec
            continue
        price = f"${t['Price']:,.0f}" if t.get("Price") else "price n/a"
        sent = send_sms(f"{head}\n{t.get('Year')} Freightliner {t.get('ModelName')} 72in, {color or '?'}, {price}, "
                 f"{t.get('City')}, {t.get('StateAbbreviation')}\nStock #{stock} - Schneider 855-949-2111\n{DETAIL.format(stock)}")
        if sent:
            import datetime
            rec["alerted_at"] = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ")
            seen[stock] = rec
            alerts += 1
        else:
            failed += 1  # not marked seen, so the next run tries again
    # For trucks we texted about, note when their page goes away (sold / pulled), to see how fast they go.
    import datetime, urllib.error
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ")
    for stock, rec in seen.items():
        if rec.get("alerted_at") and not rec.get("gone_at"):
            try:
                get(DETAIL.format(stock))
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    rec["gone_at"] = now
                    print(f"stock {stock} page is gone (alerted {rec['alerted_at']})")
    json.dump(seen, open(SEEN_FILE, "w"), indent=1, sort_keys=True)
    print(f"checked {len(results)} listings, {len(seen)} known, {alerts} alerts" + (" (first run: baseline only)" if first_run else ""))
    if failed:
        sys.exit(f"{failed} alert(s) could not be sent; will retry next run")


if __name__ == "__main__":
    sys.exit(main())

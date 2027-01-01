"""Open the live site in a real browser, as a visitor would. Streamlit puts an app to sleep after 12 hours without one.

If it is already asleep, press its wake-up button. Fails, so that GitHub reports it, if the first page never appears.
"""
import os
import sys
import time

from playwright.sync_api import sync_playwright

URL = os.environ.get("SITE_URL", "https://signalsense-byteforce.streamlit.app/")
WAIT_S = 420      # a sleeping app installs everything again, which takes minutes


def first_seen(page, selector):
    """The app is drawn inside a frame on the live site, so look in every frame."""
    for frame in page.frames:
        found = frame.locator(selector)
        if found.count() and found.first.is_visible():
            return found.first


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page()
    page.goto(URL, wait_until="domcontentloaded", timeout=90_000)
    start, woken = time.monotonic(), False
    while time.monotonic() - start < WAIT_S:
        if first_seen(page, '[data-testid="stMain"] h1'):
            print(f"{'Woken up' if woken else 'Already awake'}: first page shown after {time.monotonic() - start:.0f} s")
            page.wait_for_timeout(15_000)      # stay a little, so the visit counts
            browser.close()
            sys.exit(0)
        button = first_seen(page, 'button:has-text("get this app back up")')
        if button and not woken:
            button.click()
            woken = True
            print("The site was asleep. Pressed the wake-up button.")
        page.wait_for_timeout(2_000)
    sys.exit(f"The first page did not appear within {WAIT_S} s")

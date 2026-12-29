"""Open the live app like a student would, wake it if it's asleep, and check that a page shows.

Streamlit Community Cloud puts an app to sleep after 12 hours without a visitor. Asking for the address alone doesn't
count, because the app only starts when a browser opens it. .github/workflows/visit.yml runs this every 6 hours.

    pip install playwright==1.66.1
    python scripts/visit.py
"""
import argparse
import re
import sys
import time

APP = "https://aggie-course-planner.streamlit.app/"
WAKE = re.compile("get this app back up", re.I)
TITLE = '[data-testid="stMain"] h1'  # Every page of the app has one. Streamlit's own sleep and error pages don't.


def title(page):
    """The app's page title once it shows. The app sits in a frame of Streamlit's page."""
    for frame in page.frames:
        found = frame.locator(TITLE)
        if found.count():
            return found.first.inner_text().strip()
    return None


def visit(page, address, wait=300, again=60, stay=15):
    """(title, woke): the title is None when the app didn't open in `wait` seconds."""
    woke, began = False, time.monotonic()
    page.goto(address, wait_until="domcontentloaded")
    opened = time.monotonic()
    while time.monotonic() - began < wait:
        button = page.get_by_role("button", name=WAKE)
        if button.count():
            button.first.click()
            woke = True
        elif shown := title(page):
            page.wait_for_timeout(stay * 1000)  # A visit, not just a glance.
            return shown, woke
        elif time.monotonic() - opened > again:
            page.goto(address, wait_until="domcontentloaded")
            opened = time.monotonic()
        page.wait_for_timeout(2000)
    return None, woke


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("address", nargs="?", default=APP)
    parser.add_argument("--wait", type=int, default=300, help="seconds before giving up")
    parser.add_argument("--chrome", help="where Chrome is, if it isn't in the usual place")
    args = parser.parse_args()
    with sync_playwright() as tools:
        browser = tools.chromium.launch(**({"executable_path": args.chrome} if args.chrome else {"channel": "chrome"}))
        shown, woke = visit(browser.new_page(), args.address, args.wait)
        browser.close()
    if woke:
        print("It was asleep, so we pressed the button to wake it.")
    print(f'It opened and shows "{shown}".' if shown else f"It didn't open in {args.wait} seconds.")
    return 0 if shown else 1


if __name__ == "__main__":
    sys.exit(main())

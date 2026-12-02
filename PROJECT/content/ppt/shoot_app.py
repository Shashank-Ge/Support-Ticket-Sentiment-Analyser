"""Static screenshots of the live app for the PPT (separate from the video's
screen recordings -- these are single frames, deliberately composed)."""
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE / "stills"
OUT.mkdir(exist_ok=True, parents=True)

BASE_URL = "https://support-ticket-sentiment.vercel.app"
API_HEALTH = "https://sentiment-classifier-api-ubgz.onrender.com/api/v1/health"
SAMPLE_CSV = HERE.parent / "video" / "assets" / "sample_tickets.csv"

HOME_TEXT = (
    "I've been charged twice for my subscription this month and nobody from "
    "support has replied to my three emails. This is incredibly frustrating."
)


def prewarm():
    deadline = time.time() + 90
    while time.time() < deadline:
        try:
            r = httpx.get(API_HEALTH, timeout=15)
            if r.status_code == 200 and r.json().get("bert_model_loaded"):
                return
        except Exception:
            pass
        time.sleep(3)


def main():
    prewarm()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1600, "height": 1000})

        # Home + explainability panel
        page.goto(BASE_URL, wait_until="networkidle")
        page.type("#ticket-text", HOME_TEXT, delay=4)
        page.click("button:has-text('Analyze')")
        page.wait_for_selector("text=/Positive|Negative/", timeout=60000)
        page.wait_for_timeout(800)
        page.click("text=Why this result?")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / "home_explain.png"))
        print("wrote home_explain.png")

        # Bulk
        page.goto(f"{BASE_URL}/bulk", wait_until="networkidle")
        page.set_input_files('input[type="file"]', str(SAMPLE_CSV))
        page.wait_for_selector("text=Total tickets", timeout=60000)
        page.wait_for_timeout(1000)
        page.screenshot(path=str(OUT / "bulk.png"))
        print("wrote bulk.png")

        # Dashboard
        page.goto(f"{BASE_URL}/dashboard", wait_until="networkidle")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / "dashboard.png"))
        print("wrote dashboard.png")

        # Report
        page.goto(f"{BASE_URL}/report", wait_until="networkidle")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / "report.png"))
        print("wrote report.png")

        browser.close()


if __name__ == "__main__":
    main()

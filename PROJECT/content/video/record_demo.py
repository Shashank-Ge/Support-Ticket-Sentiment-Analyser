"""Record real screen-capture footage of the live deployed app for the demo video.

Produces two .webm clips under videos/:
  - 05_home_bulk.webm   (Home single-prediction -> Bulk CSV upload)
  - 06_dashboard_report.webm (Dashboard -> Report)

Pre-warms the Render backend first (free tier cold-starts in 20-60s) so the
recorded interaction shows a real, fast response rather than a long spinner.
"""
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE / "videos"
OUT.mkdir(exist_ok=True)

BASE_URL = "https://support-ticket-sentiment.vercel.app"
API_HEALTH = "https://sentiment-classifier-api-ubgz.onrender.com/api/v1/health"
SAMPLE_CSV = HERE / "assets" / "sample_tickets.csv"

HOME_TEXT = (
    "I've been charged twice for my subscription this month and nobody from "
    "support has replied to my three emails. This is incredibly frustrating."
)


def prewarm():
    print("Pre-warming Render backend (free tier can cold-start up to ~60s)...")
    deadline = time.time() + 90
    while time.time() < deadline:
        try:
            r = httpx.get(API_HEALTH, timeout=15)
            if r.status_code == 200 and r.json().get("bert_model_loaded"):
                print("Backend warm and BERT loaded.")
                return
        except Exception as e:
            print("  ...", e)
        time.sleep(3)
    print("WARNING: backend did not report warm in time, proceeding anyway.")


def record_home_bulk(p):
    context = p.chromium.launch(headless=True).new_context(
        viewport={"width": 1920, "height": 1080},
        record_video_dir=str(OUT),
        record_video_size={"width": 1920, "height": 1080},
    )
    page = context.new_page()

    page.goto(BASE_URL, wait_until="networkidle")
    page.wait_for_timeout(1200)

    page.click("#ticket-text")
    page.type("#ticket-text", HOME_TEXT, delay=14)
    page.wait_for_timeout(400)
    page.click("button:has-text('Analyze')")
    page.wait_for_selector("text=/Positive|Negative/", timeout=60000)
    page.wait_for_timeout(4500)  # hold on the single-result card so the viewer can read it

    page.goto(f"{BASE_URL}/bulk", wait_until="networkidle")
    page.wait_for_timeout(1000)
    page.set_input_files('input[type="file"]', str(SAMPLE_CSV))
    page.wait_for_selector("text=Total tickets", timeout=60000)
    page.wait_for_timeout(3000)

    video_path = page.video.path()
    context.close()
    final = OUT / "05_home_bulk.webm"
    Path(video_path).replace(final)
    print("wrote", final.name)


def record_dashboard_report(p):
    context = p.chromium.launch(headless=True).new_context(
        viewport={"width": 1920, "height": 1080},
        record_video_dir=str(OUT),
        record_video_size={"width": 1920, "height": 1080},
    )
    page = context.new_page()

    page.goto(f"{BASE_URL}/dashboard", wait_until="networkidle")
    page.wait_for_timeout(2500)

    page.goto(f"{BASE_URL}/report", wait_until="networkidle")
    page.wait_for_timeout(3000)

    video_path = page.video.path()
    context.close()
    final = OUT / "06_dashboard_report.webm"
    Path(video_path).replace(final)
    print("wrote", final.name)


def main():
    prewarm()
    with sync_playwright() as p:
        record_home_bulk(p)
        record_dashboard_report(p)


if __name__ == "__main__":
    main()

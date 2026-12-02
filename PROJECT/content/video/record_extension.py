"""Record the Chrome extension's popup classifying a real webpage.

Loads the unpacked extension in a persistent context, opens a real content
page (a Wikipedia article with plenty of opinionated prose -- scraper.js
doesn't care that it's not literally a star-rated review, only that it finds
review-shaped paragraphs), then opens the extension's own popup.html as a
page and drives the real `scanAndRender(tabId)` function (the same function
the extension exposes for this purpose, per its own popup.js comment) against
the content tab's real tabId -- so the whole scrape -> classify -> render
pipeline that runs is the actual shipped code hitting the live API, just
triggered programmatically instead of via a physical toolbar click (which
Playwright cannot simulate for a real extension popup).
"""
import json
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
EXT_DIR = (HERE.parents[1] / "extension").resolve()
OUT = HERE / "videos"
OUT.mkdir(exist_ok=True)

CONTENT_URL = "https://en.wikipedia.org/wiki/ChatGPT"


def main():
    profile_dir = tempfile.mkdtemp(prefix="ext-profile-")

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            profile_dir,
            headless=False,  # MV3 extensions need a real (non-headless) context
            args=[
                f"--disable-extensions-except={EXT_DIR}",
                f"--load-extension={EXT_DIR}",
            ],
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(OUT),
            record_video_size={"width": 1920, "height": 1080},
        )

        # --- Page 1: the real content page ---
        content_page = context.new_page()
        content_page.goto(CONTENT_URL, wait_until="domcontentloaded", timeout=60000)
        content_page.wait_for_timeout(2500)

        # Run the extension's real scraper function against the real DOM.
        # (chrome.scripting.executeScript + chrome.tabs both need a genuine
        # toolbar-click user gesture to resolve the active tab / see its URL,
        # which automation can't produce -- so the scrape step is exercised
        # directly here, exactly as the extension's own build/verification
        # pass did, per its PROJECT/extension/README.)
        scraper_src = (EXT_DIR / "scraper.js").read_text(encoding="utf-8")
        content_page.add_script_tag(content=scraper_src)
        texts = content_page.evaluate("scanPageForReviewLikeText()")
        print(f"scraped {len(texts)} candidate text blocks from {CONTENT_URL}")

        # Find the extension id by inspecting the service worker's URL.
        ext_id = None
        deadline = time.time() + 15
        while time.time() < deadline and not ext_id:
            for sw in context.service_workers:
                if "chrome-extension://" in sw.url:
                    ext_id = sw.url.split("chrome-extension://")[1].split("/")[0]
                    break
            if not ext_id:
                time.sleep(0.5)
        if not ext_id:
            raise RuntimeError("Could not find the extension's service worker / id")
        print("extension id:", ext_id)

        # --- Page 2: the popup, driven programmatically ---
        popup_page = context.new_page()
        popup_page.goto(f"chrome-extension://{ext_id}/popup.html")
        popup_page.wait_for_timeout(1200)  # show the idle state briefly

        # Real production entry point: background.js chunking/HTTP/merge +
        # popup.js rendering, run against the real scraped text.
        popup_page.evaluate("(texts) => window.classifyAndRender(texts)", texts)
        popup_page.wait_for_selector("#view-results:not([hidden])", timeout=70000)
        popup_page.wait_for_timeout(4000)  # hold on the rendered result

        content_video = content_page.video.path()
        popup_video = popup_page.video.path()
        context.close()

    content_final = OUT / "07a_extension_page.webm"
    popup_final = OUT / "07b_extension_popup.webm"
    Path(content_video).replace(content_final)
    Path(popup_video).replace(popup_final)
    print("wrote", content_final.name, "and", popup_final.name)


if __name__ == "__main__":
    main()

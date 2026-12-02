"""Rasterize slides.html sections + the architecture SVG to PNG stills for the video."""
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE / "stills"
OUT.mkdir(exist_ok=True)

SLIDE_IDS = ["s1", "s2", "s3", "s4", "s5"]

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.goto(f"file:///{(HERE / 'slides.html').as_posix()}")
    page.wait_for_timeout(600)  # let webfonts settle

    for sid in SLIDE_IDS:
        page.evaluate(
            """(sid) => {
                document.querySelectorAll('.slide').forEach(el => el.classList.remove('show'));
                document.getElementById(sid).classList.add('show');
            }""",
            sid,
        )
        page.wait_for_timeout(150)
        out_path = OUT / f"{sid}.png"
        page.screenshot(path=str(out_path))
        print("wrote", out_path.name)

    # Architecture diagram (dark-bg SVG) -> its own still
    arch_svg = HERE.parents[1] / "docs" / "architecture_diagram.svg"
    page.goto(f"file:///{arch_svg.as_posix()}")
    page.wait_for_timeout(200)
    # the SVG has no html/body background by default when opened directly; inject one
    page.evaluate(
        "document.documentElement.style.background = '#0A0A0C'; document.body && (document.body.style.background = '#0A0A0C');"
    )
    page.set_viewport_size({"width": 1920, "height": 1080})
    page.screenshot(path=str(OUT / "architecture.png"))
    print("wrote architecture.png")

    browser.close()

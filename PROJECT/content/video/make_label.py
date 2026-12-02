"""One-off: render a new label_0N.png badge matching the existing ones'
style (dark rounded pill, green dot, bold "LIVE DEMO", page name) -- used
here to add the "Actionable Insights" badge for the new video segment.
Run from content/video/.
"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent

HTML = """
<!doctype html><html><head><style>
  html, body {{ margin:0; padding:0; background: transparent; }}
  .badge {{
    box-sizing: border-box;
    display: flex;
    align-items: center;
    gap: 10px;
    width: 760px;
    height: 64px;
    padding: 0 20px;
    border-radius: 16px;
    background: #1c1c20;
    border: 2px solid #6366f1;
    font-family: 'JetBrains Mono', 'Consolas', monospace;
    font-size: 20px;
    color: #f5f5f7;
    white-space: nowrap;
  }}
  .dot {{ width: 10px; height: 10px; border-radius: 50%; background: #10b981; flex: none; }}
  .live {{ font-weight: 700; }}
  .sep {{ color: #9d9da6; }}
  .page {{ font-weight: 500; }}
</style></head>
<body>
  <span class="badge">
    <span class="dot"></span>
    <span class="live">LIVE DEMO</span>
    <span class="sep">&middot;</span>
    <span class="page">{page_text}</span>
  </span>
</body></html>
"""


def main():
    out_name = sys.argv[1] if len(sys.argv) > 1 else "label_06.png"
    page_text = sys.argv[2] if len(sys.argv) > 2 else "Actionable Insights"

    html_path = HERE / "_label_tmp.html"
    html_path.write_text(HTML.format(page_text=page_text), encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 800, "height": 100}, device_scale_factor=1)
        page.goto(f"file:///{html_path.as_posix()}")
        page.wait_for_timeout(200)
        el = page.query_selector(".badge")
        box = el.bounding_box()
        out_path = HERE / out_name
        page.screenshot(
            path=str(out_path),
            clip={"x": box["x"], "y": box["y"], "width": box["width"], "height": box["height"]},
            omit_background=True,
        )
        browser.close()

    html_path.unlink()
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()

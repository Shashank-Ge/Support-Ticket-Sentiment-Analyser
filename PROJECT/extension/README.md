# Review Sentiment Scanner (Chrome Extension)

A Manifest V3 Chrome extension that scans the current webpage for
review-like text (product reviews, forum posts, article prose — any
paragraph or line of plausible length) and classifies each snippet's
sentiment using the project's already-deployed BERT sentiment API at
`https://sentiment-classifier-api-ubgz.onrender.com/api/v1/batch`. It is a
read-only client of that API: it does not modify the backend or the main
frontend in any way.

## Loading it in Chrome

1. Open `chrome://extensions` in Chrome.
2. Turn on **Developer mode** (top-right toggle).
3. Click **Load unpacked** and select this folder (`PROJECT/extension/`).
4. Pin the "Review Sentiment Scanner" icon to the toolbar if you want quick
   access, then open any page with some text on it and click the icon.
5. In the popup, click **Scan this page**. The first request after a period
   of inactivity may take up to a minute — the backend runs on Render's free
   tier, which sleeps when idle and needs to cold-start. Subsequent scans are
   fast (typically under a couple of seconds).

## Architecture

The popup (`popup.html`/`popup.js`/`popup.css`) holds all UI state (idle,
loading, empty, error, results) and, on "Scan this page", injects
`scraper.js`'s `scanPageForReviewLikeText` function into the active tab via
`chrome.scripting.executeScript` — this runs only on demand, not as a
persistent content script, and returns up to 60 deduped candidate strings
(30–1000 trimmed characters, pulled from `p`/`div`/`span`/`li` elements
outside `nav`/`header`/`footer`/`script`/`style`/`noscript`). The popup then
sends those strings to `background.js`, the MV3 service worker, which is the
only part of the extension that talks to the network: it chunks the list
into groups of 100 (the API's per-request cap), POSTs each chunk to
`/api/v1/batch` with `model: "bert"`, and merges the results and summary
counts before handing them back. Cross-origin access works because the
manifest declares `host_permissions` for the API's exact origin — Chrome
grants that permission the ability to read the response regardless of the
backend's own CORS allowlist, so nothing on the server needed to change.
The popup then renders a CSS-only donut chart (positive vs. negative share),
raw counts, and the 5 highest-confidence examples, all styled with the same
"Obsidian" dark palette (`#0A0A0C` canvas, `#6366F1` brand indigo, `#10B981`
/ `#FB7185` sentiment colors) used by the project's main React frontend.

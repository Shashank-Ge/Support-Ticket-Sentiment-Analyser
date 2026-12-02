/**
 * Popup UI logic.
 *
 * `scanPageForReviewLikeText` comes from scraper.js (loaded as a classic
 * <script> before this file in popup.html), so it exists as a plain global
 * function here and can be handed to chrome.scripting.executeScript's `func`
 * option, which stringifies it and re-runs it inside the target page.
 *
 * All the actual classification work (chunking, HTTP, merging) happens in
 * background.js; this file only scrapes the active tab, asks the background
 * worker to classify the results, and renders whichever view matches the
 * outcome.
 */

const views = {
  idle: document.getElementById("view-idle"),
  loading: document.getElementById("view-loading"),
  empty: document.getElementById("view-empty"),
  error: document.getElementById("view-error"),
  results: document.getElementById("view-results"),
};

function showView(name) {
  for (const [key, el] of Object.entries(views)) {
    el.hidden = key !== name;
  }
}

function showError(message) {
  document.getElementById("error-message").textContent =
    message || "Couldn't reach the classifier API.";
  showView("error");
}

function showLoadingProgress(chunkIndex, chunkTotal) {
  const el = document.getElementById("loading-progress");
  if (chunkTotal > 1) {
    el.textContent = `Chunk ${chunkIndex} of ${chunkTotal}`;
    el.hidden = false;
  } else {
    el.hidden = true;
  }
}

const DONUT_CIRCUMFERENCE = 2 * Math.PI * 50; // r=50 in popup.html's <svg>

function renderResults(data) {
  const { results, summary } = data;

  const positivePct = summary.total ? summary.positive_percentage : 0;
  document.getElementById("donut-pct").textContent = `${Math.round(positivePct)}%`;

  const positiveArc = (positivePct / 100) * DONUT_CIRCUMFERENCE;
  const donutPositive = document.getElementById("donut-positive");
  donutPositive.style.strokeDasharray = `${positiveArc} ${DONUT_CIRCUMFERENCE - positiveArc}`;

  document.getElementById("count-positive").textContent = summary.positive_count;
  document.getElementById("count-negative").textContent = summary.negative_count;
  document.getElementById("count-total").textContent = summary.total;

  const top5 = [...results]
    .sort((a, b) => b.confidence - a.confidence)
    .slice(0, 5);

  const list = document.getElementById("examples-list");
  list.innerHTML = "";

  for (const item of top5) {
    const li = document.createElement("li");
    li.className = "example";

    const snippet =
      item.text.length > 140 ? `${item.text.slice(0, 140).trim()}…` : item.text;

    const badgeClass = item.label === "Positive" ? "badge--positive" : "badge--negative";
    const confidencePct = Math.round(item.confidence * 100);

    li.innerHTML = `
      <p class="example__text"></p>
      <div class="example__meta">
        <span class="badge ${badgeClass}"></span>
        <span class="example__confidence">${confidencePct}% confidence</span>
      </div>
    `;
    // Set text content via DOM APIs (not template interpolation) so scraped
    // page text can never be interpreted as HTML.
    li.querySelector(".example__text").textContent = snippet;
    li.querySelector(".badge").textContent = item.label;

    list.appendChild(li);
  }

  showView("results");
}

/**
 * Core scan-and-classify flow for one tab. Exposed on `window` so it can
 * also be driven directly (e.g. from an automated test against the popup
 * page) without needing to simulate a real toolbar click.
 *
 * @param {number} tabId
 */
async function scanAndRender(tabId) {
  showView("loading");

  let injectionResults;
  try {
    injectionResults = await chrome.scripting.executeScript({
      target: { tabId },
      func: scanPageForReviewLikeText,
    });
  } catch (err) {
    showError(
      `Couldn't read this page (${err.message || err}). Some pages (chrome://, the Web Store) block extensions.`
    );
    return;
  }

  const texts = (injectionResults && injectionResults[0] && injectionResults[0].result) || [];
  await classifyAndRender(texts, tabId);
}
window.scanAndRender = scanAndRender;

/**
 * Sends already-scraped text to the background worker for classification and
 * renders the outcome. Split out from scanAndRender() so the
 * scrape-the-page step (which needs a real user-gesture-granted tab) and the
 * classify-and-render step (plain message passing + the live API call) can
 * be exercised independently -- e.g. by an automated test that scrapes a
 * page directly via its own page.evaluate and then drives just this half of
 * the pipeline against the popup.
 *
 * @param {string[]} texts
 * @param {number} [tabId] Active tab id, used to key the persisted scan
 *   state in chrome.storage.local (see background.js) so a later-reopened
 *   popup can find this scan's progress/result/error. Classification still
 *   works without it (state just won't survive the popup closing).
 */
async function classifyAndRender(texts, tabId) {
  if (!texts || texts.length === 0) {
    showView("empty");
    return;
  }

  showView("loading");
  showLoadingProgress(0, 0);

  return new Promise((resolve) => {
    chrome.runtime.sendMessage({ type: "CLASSIFY_TEXTS", texts, tabId }, (response) => {
      if (chrome.runtime.lastError) {
        // Most commonly: the popup is still open but the background worker
        // had already replied once asynchronously and this is a stale
        // callback, OR a genuine messaging failure. Either way, chrome
        // .storage.local (written by background.js regardless of whether
        // this reply ever lands) remains the source of truth, so a reopen
        // will still show the right thing even if this particular callback
        // errors out.
        showError(chrome.runtime.lastError.message);
        resolve();
        return;
      }
      if (!response || !response.ok) {
        showError((response && response.error) || "Classification failed.");
        resolve();
        return;
      }
      renderResults(response.data);
      resolve();
    });
  });
}
window.classifyAndRender = classifyAndRender;

/**
 * Subscribes to chrome.storage.local changes for one tab's scan key so a
 * popup that reopened mid-scan (i.e. didn't itself send the CLASSIFY_TEXTS
 * message this time around) still gets live progress and the eventual
 * result/error, instead of being stuck on the loading view forever.
 */
function watchScanState(key) {
  function listener(changes, area) {
    if (area !== "local" || !changes[key]) return;
    const value = changes[key].newValue;
    if (!value) return;

    if (value.status === "running") {
      showLoadingProgress(value.chunkIndex || 0, value.chunkTotal || 0);
    } else if (value.status === "done") {
      chrome.storage.onChanged.removeListener(listener);
      renderResults(value.data);
    } else if (value.status === "error") {
      chrome.storage.onChanged.removeListener(listener);
      showError(value.error);
    }
  }
  chrome.storage.onChanged.addListener(listener);
}

/**
 * Runs once when the popup document loads. Checks whether the active tab
 * already has a scan recorded in chrome.storage.local -- in progress,
 * finished, or failed -- and renders that immediately instead of always
 * defaulting to the idle view. This is what makes closing the popup
 * mid-scan (which Chrome can do on its own, e.g. on any focus loss) a
 * non-event: reopening picks the scan back up rather than silently losing
 * it with no trace.
 */
async function restoreScanStateOnOpen() {
  let tab;
  try {
    [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  } catch {
    return;
  }
  if (!tab || !tab.id) return;

  const key = `scan_${tab.id}`;
  let stored;
  try {
    stored = (await chrome.storage.local.get(key))[key];
  } catch {
    return;
  }
  if (!stored) return; // nothing recorded for this tab -- stay on idle view

  if (stored.status === "running") {
    showView("loading");
    showLoadingProgress(stored.chunkIndex || 0, stored.chunkTotal || 0);
    watchScanState(key);
  } else if (stored.status === "done") {
    renderResults(stored.data);
    chrome.action.setBadgeText({ text: "", tabId: tab.id }); // acknowledged
  } else if (stored.status === "error") {
    showError(stored.error);
    chrome.action.setBadgeText({ text: "", tabId: tab.id }); // acknowledged
  }
}

async function scanActiveTab() {
  let tab;
  try {
    [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  } catch (err) {
    showError(`Couldn't access the active tab: ${err.message || err}`);
    return;
  }

  if (!tab || !tab.id) {
    showError("No active tab found.");
    return;
  }

  await scanAndRender(tab.id);
}

document.getElementById("scan-btn").addEventListener("click", scanActiveTab);
document.getElementById("rescan-btn").addEventListener("click", scanActiveTab);
document.getElementById("empty-rescan-btn").addEventListener("click", scanActiveTab);
document.getElementById("retry-btn").addEventListener("click", scanActiveTab);

// Check for an in-progress/finished/failed scan on this tab every time the
// popup document loads, instead of always defaulting to the idle view.
restoreScanStateOnOpen();

/**
 * Background service worker (Manifest V3).
 *
 * Owns the one cross-origin responsibility of this extension: calling the
 * live Sentiment Classifier API. It is kept separate from popup.js so that
 * the popup (a tiny, disposable document that closes the instant the user
 * clicks away) never has to hold an in-flight fetch -- instead the popup
 * sends one message and awaits the response, and the service worker does
 * the actual network work and chunking.
 *
 * CORS note: the backend's ALLOWED_ORIGINS allowlist only contains the
 * project's Vercel frontend origin. That's fine here -- this file's fetches
 * run with this extension's host_permissions (declared in manifest.json for
 * this exact API origin), which lets Chrome hand the response back to us
 * regardless of what the server's Access-Control-Allow-Origin header says.
 * We are not modifying or working around the backend; this is the normal,
 * documented way MV3 extensions reach APIs that don't know about them.
 *
 * Persistence note: Chrome extension popups close on ANY loss of focus --
 * clicking the page, alt-tabbing, a devtools window stealing focus -- not
 * just when the user explicitly dismisses them. Render's free tier can take
 * 20-60s to cold-start, so it's entirely plausible for the popup to close
 * while a classification is still in flight. Because this file is what
 * actually performs the fetch (not the popup), the request itself survives
 * that -- but without the storage writes and badge updates below, the
 * *result* would still be silently lost: sendResponse() targets a message
 * port that no longer exists, there'd be nothing in chrome.storage for a
 * freshly (re)opened popup to read, and the toolbar icon would give no sign
 * anything had even run. So every classification's state (running / done /
 * error, plus progress and the final payload) is persisted to
 * chrome.storage.local keyed by tab, and the toolbar badge mirrors it, so a
 * popup opened at any point -- during, after, or long after the request --
 * can show the right thing instead of always starting from a blank slate.
 */

const API_BASE = "https://sentiment-classifier-api-ubgz.onrender.com/api/v1";
const BATCH_ENDPOINT = `${API_BASE}/batch`;
const INSIGHTS_ENDPOINT = `${API_BASE}/insights`;
// The backend's own hard cap is 100 (MAX_BATCH_SIZE in backend/config.py),
// but we chunk well below that: BERT inference time scales with how many
// texts are in one request, and a single request holding too many
// paragraph-length texts risks tripping Render's own reverse-proxy timeout
// (observed in testing: a 60-text chunk of ~500-char paragraphs occasionally
// came back as a bare 502 after only ~13s -- almost certainly Render's free
// single-worker instance queuing or timing out the request, not our code).
// Smaller chunks finish well inside that window and keep the popup's
// progress feeling responsive when more than one chunk is needed.
const CHUNK_SIZE = 20;
const COLD_START_TIMEOUT_MS = 70_000; // Render free tier can take 20-60s to wake
const TRANSIENT_STATUSES = new Set([502, 503, 504]);
const MAX_ATTEMPTS = 3;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

const STORAGE_KEY_PREFIX = "scan_";

function scanKey(tabId) {
  return `${STORAGE_KEY_PREFIX}${tabId}`;
}

/**
 * Merges `patch` into the persisted state for one tab's scan, keeping
 * whatever fields aren't being updated (e.g. chunkTotal stays put across
 * per-chunk progress updates).
 */
async function setScanState(tabId, patch) {
  if (tabId == null) return;
  const key = scanKey(tabId);
  const existing = (await chrome.storage.local.get(key))[key] || {};
  await chrome.storage.local.set({ [key]: { ...existing, ...patch, updatedAt: Date.now() } });
}

function setBadge(tabId, text, color) {
  if (tabId == null) return;
  chrome.action.setBadgeText({ text, tabId });
  if (color) chrome.action.setBadgeBackgroundColor({ color, tabId });
}

/**
 * sendResponse() throws/no-ops once the popup that sent the original
 * message has closed -- that's expected and fine, since the real state of
 * record is chrome.storage.local (set just before/after this is called),
 * not this one-shot reply.
 */
function safeRespond(sendResponse, payload) {
  try {
    sendResponse(payload);
  } catch {
    /* popup already closed; state is persisted separately */
  }
}

/**
 * POSTs `body` to `url` and returns the parsed JSON. Throws a descriptive
 * Error on timeout, network failure, or a non-2xx response so the caller
 * can show the right message in the popup.
 *
 * Retries transient gateway errors (502/503/504) a couple of times with a
 * short backoff -- these show up on Render's free tier under cold start or
 * momentary load, and a blind retry resolves most of them without the user
 * ever seeing a failure. Shared by both /batch (classifyChunk) and
 * /insights (fetchInsights) -- same server, same free-tier cold-start
 * failure modes.
 */
async function postJson(url, body, attempt = 1) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), COLD_START_TIMEOUT_MS);

  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
  } catch (err) {
    clearTimeout(timer);
    if (err.name === "AbortError") {
      throw new Error(
        "The model took too long to wake up (Render free-tier cold start). Please try again."
      );
    }
    throw new Error(`Network error reaching the API: ${err.message}`);
  }
  clearTimeout(timer);

  if (!response.ok) {
    if (TRANSIENT_STATUSES.has(response.status) && attempt < MAX_ATTEMPTS) {
      await sleep(1500 * attempt);
      return postJson(url, body, attempt + 1);
    }

    let detail = "";
    try {
      const data = await response.json();
      detail = data && data.detail ? ` -- ${data.detail}` : "";
    } catch {
      /* response wasn't JSON; ignore */
    }
    throw new Error(`API returned ${response.status}${detail}`);
  }

  return response.json();
}

function classifyChunk(texts, attempt = 1) {
  return postJson(BATCH_ENDPOINT, { texts, model: "bert" }, attempt);
}

/**
 * Summarizes already-classified `results` into root-cause themes and
 * priority actions (backend/insights.py). Deliberately not allowed to fail
 * the whole scan: callers should catch and continue with `insights: null`,
 * since the donut/examples the user came for are already in hand by the
 * time this runs.
 */
function fetchInsights(results) {
  return postJson(INSIGHTS_ENDPOINT, { results });
}

/**
 * Splits `texts` into chunks of at most CHUNK_SIZE, calls the API for each,
 * and merges the results back into one combined response shaped like a
 * single /batch call would have returned. `onChunkDone(chunkIndex,
 * chunkTotal)`, if given, fires after each chunk resolves so callers can
 * surface progress (e.g. to chrome.storage/the badge) even once the popup
 * that kicked this off is long gone.
 */
async function classifyAll(texts, onChunkDone) {
  const chunks = [];
  for (let i = 0; i < texts.length; i += CHUNK_SIZE) {
    chunks.push(texts.slice(i, i + CHUNK_SIZE));
  }

  const results = [];
  let totalProcessingTimeMs = 0;
  let modelUsed = "bert";

  for (let i = 0; i < chunks.length; i++) {
    const data = await classifyChunk(chunks[i]);
    results.push(...data.results);
    totalProcessingTimeMs += data.total_processing_time_ms || 0;
    modelUsed = data.model_used || modelUsed;
    if (onChunkDone) onChunkDone(i + 1, chunks.length);
  }

  const positiveCount = results.filter((r) => r.label === "Positive").length;
  const negativeCount = results.length - positiveCount;
  const total = results.length;

  const summary = {
    total,
    positive_count: positiveCount,
    negative_count: negativeCount,
    positive_percentage: total ? (positiveCount / total) * 100 : 0,
    negative_percentage: total ? (negativeCount / total) * 100 : 0,
  };

  return {
    results,
    summary,
    model_used: modelUsed,
    total_processing_time_ms: totalProcessingTimeMs,
  };
}

/**
 * Runs one full classification, persisting progress/result/error to
 * chrome.storage.local and mirroring status on the tab's toolbar badge the
 * whole way through, independent of whether `sendResponse` ever lands
 * (i.e. independent of whether the popup that asked for this is still
 * open by the time it finishes).
 */
async function runClassification(texts, tabId, sendResponse) {
  const chunkTotal = Math.ceil(texts.length / CHUNK_SIZE);
  await setScanState(tabId, {
    status: "running",
    startedAt: Date.now(),
    chunkIndex: 0,
    chunkTotal,
  });
  setBadge(tabId, chunkTotal > 1 ? `0/${chunkTotal}` : "⋯", "#6366f1");

  try {
    const data = await classifyAll(texts, (chunkIndex, total) => {
      setScanState(tabId, { chunkIndex });
      setBadge(tabId, `${chunkIndex}/${total}`, "#6366f1");
    });

    // Secondary, best-effort call: never lets an insights failure turn an
    // otherwise-successful scan into an error state. The donut/examples the
    // user came for are already in `data` regardless of how this goes.
    try {
      data.insights = await fetchInsights(data.results);
    } catch (err) {
      console.warn("Insights summary failed (scan itself still succeeded):", err);
      data.insights = null;
    }

    await setScanState(tabId, { status: "done", data, completedAt: Date.now() });
    setBadge(tabId, "✓", "#059669"); // checkmark
    safeRespond(sendResponse, { ok: true, data });
  } catch (err) {
    const error = (err && err.message) || String(err);
    await setScanState(tabId, { status: "error", error, completedAt: Date.now() });
    setBadge(tabId, "!", "#f43f5e");
    safeRespond(sendResponse, { ok: false, error });
  }
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || message.type !== "CLASSIFY_TEXTS") {
    return false; // not for us
  }

  const texts = Array.isArray(message.texts) ? message.texts : [];
  const tabId = typeof message.tabId === "number" ? message.tabId : null;

  if (texts.length === 0) {
    sendResponse({ ok: false, error: "No texts were provided to classify." });
    return false;
  }

  runClassification(texts, tabId, sendResponse);

  return true; // keep the message channel open for the async sendResponse
});

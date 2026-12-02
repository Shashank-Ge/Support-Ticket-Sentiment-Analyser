/**
 * Centralised API service layer (PRD 9.1: "HTTP Client: Axios").
 *
 * Every network call in the app goes through this module — no component ever
 * imports axios directly. That keeps the base URL, auth header, timeouts and
 * error-message translation in exactly one place, so pointing the app at a
 * deployed backend is a one-line .env change.
 *
 * Contract source: PRD section 8.2.
 */
import axios from 'axios';

export const API_BASE_URL =
  import.meta.env?.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1';

const TOKEN_KEY = 'sentinel.auth.token';

export const client = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  // BERT inference runs on CPU in this project, so a single prediction can take
  // a second or two and a batch considerably longer. Generous but finite.
  timeout: 30_000,
});

/* ------------------------------------------------------------------ *
 * Auth token plumbing
 * ------------------------------------------------------------------ */

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null; // private mode / storage disabled
  }
}

export function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* non-fatal: the app works unauthenticated */
  }
}

export function clearToken() {
  setToken(null);
}

// Attach the bearer token when we have one. The core endpoints are public in
// this project, so a missing token is never an error.
client.interceptors.request.use((config) => {
  const token = getToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

/* ------------------------------------------------------------------ *
 * Error translation — PRD 9.4 requires user-friendly error messages,
 * never a raw axios/stack dump in the UI.
 * ------------------------------------------------------------------ */

const STATUS_MESSAGES = {
  400: 'That input was rejected — please enter some non-empty ticket text.',
  401: 'Your session has expired. Please sign in again.',
  403: 'You do not have permission to perform that action.',
  404: 'That endpoint is not available on the backend yet.',
  422: 'The request format was invalid. Please check your input and retry.',
  429: 'Rate limit reached (100 requests/minute). Please wait a moment and retry.',
  500: 'The model failed to run inference. Please try again.',
  503: 'The models are still loading on the server. Please retry in a few seconds.',
};

export class ApiError extends Error {
  constructor(message, { status = null, isNetworkError = false, cause } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.isNetworkError = isNetworkError;
    this.cause = cause;
  }
}

export function toApiError(error) {
  // No response at all: backend down, wrong port, or CORS blocked.
  if (error?.code === 'ECONNABORTED' || error?.code === 'ETIMEDOUT') {
    return new ApiError(
      'The request timed out. The model may still be warming up — please retry.',
      { isNetworkError: true, cause: error },
    );
  }

  if (!error?.response) {
    return new ApiError(
      `Cannot reach the API at ${API_BASE_URL}. Make sure the backend is running on port 8000.`,
      { isNetworkError: true, cause: error },
    );
  }

  const { status, data } = error.response;

  // Prefer a human-readable detail from FastAPI when it is a plain string.
  let detail = null;
  if (typeof data?.detail === 'string') detail = data.detail;
  else if (typeof data?.message === 'string') detail = data.message;

  return new ApiError(detail || STATUS_MESSAGES[status] || `Request failed (HTTP ${status}).`, {
    status,
    cause: error,
  });
}

/** Wrap a request so callers only ever see an ApiError. */
async function request(fn) {
  try {
    const res = await fn();
    return res.data;
  } catch (error) {
    throw toApiError(error);
  }
}

/* ------------------------------------------------------------------ *
 * Normalisation helpers
 *
 * The UI keys off an uppercase-first label ('Positive' | 'Negative').
 * We normalise whatever casing the backend sends so a change there can
 * never silently break colour coding.
 * ------------------------------------------------------------------ */

export function normalizeLabel(label, labelId) {
  const raw = String(label ?? '').trim().toLowerCase();
  if (raw.startsWith('pos')) return 'Positive';
  if (raw.startsWith('neg')) return 'Negative';
  // Fall back to label_id (PRD: 0 = Negative, 1 = Positive).
  if (labelId === 1) return 'Positive';
  if (labelId === 0) return 'Negative';
  return 'Unknown';
}

export function normalizePrediction(raw, fallbackText = '') {
  const label = normalizeLabel(raw?.label, raw?.label_id);
  return {
    text: raw?.text ?? fallbackText,
    label,
    labelId: raw?.label_id ?? (label === 'Positive' ? 1 : 0),
    // Accept a 0–1 probability or an already-percentage value.
    confidence: clampConfidence(raw?.confidence),
    modelUsed: raw?.model_used ?? null,
    processingTimeMs: raw?.processing_time_ms ?? null,
  };
}

function clampConfidence(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return 0;
  const normalized = n > 1 ? n / 100 : n;
  return Math.min(Math.max(normalized, 0), 1);
}

/* ------------------------------------------------------------------ *
 * Endpoints (PRD 8.2)
 * ------------------------------------------------------------------ */

/**
 * POST /predict — single text sentiment prediction.
 * @param {string} text
 * @param {'bert'|'tfidf'|'both'} model
 */
export async function predictText(text, model = 'bert') {
  const data = await request(() => client.post('/predict', { text, model }));

  // `model: 'both'` returns the backend's ComparisonResponse:
  //   { text, predictions: { bert: {...}, tfidf: {...} }, agreement, unavailable }
  // Each inner ModelPrediction carries only label/label_id/confidence/
  // processing_time_ms — the text lives at the top level and the model name is
  // the map key, so both are injected here.
  if (data?.predictions && typeof data.predictions === 'object' && !Array.isArray(data.predictions)) {
    const entries = Object.entries(data.predictions);
    return {
      kind: 'comparison',
      agreement: data.agreement ?? null,
      unavailable: data.unavailable ?? [],
      predictions: entries.map(([key, value]) =>
        normalizePrediction(
          { ...value, model_used: value?.model_used ?? key, text: data.text ?? text },
          text,
        ),
      ),
    };
  }

  // Defensive fallbacks for alternative comparison shapes.
  if (Array.isArray(data?.results)) {
    return {
      kind: 'comparison',
      predictions: data.results.map((r) => normalizePrediction(r, text)),
    };
  }
  if (data?.bert || data?.tfidf) {
    const predictions = [];
    if (data.bert) predictions.push(normalizePrediction({ ...data.bert, model_used: 'bert' }, text));
    if (data.tfidf)
      predictions.push(normalizePrediction({ ...data.tfidf, model_used: 'tfidf' }, text));
    return { kind: 'comparison', predictions };
  }

  return { kind: 'single', predictions: [normalizePrediction(data, text)] };
}

/**
 * POST /batch — batch prediction for multiple texts.
 * Returns normalised results plus the server's summary (recomputed client-side
 * if the backend omits it, so the summary cards always have values).
 */
export async function predictBatch(texts, model = 'bert') {
  const data = await request(() => client.post('/batch', { texts, model }, { timeout: 180_000 }));

  // Per-row results omit `model_used` (it is reported once at the top level),
  // so stamp it onto each row — the CSV export and session history both show
  // which model produced a given verdict.
  const modelUsed = data?.model_used ?? model;
  const results = (data?.results ?? []).map((r, i) =>
    normalizePrediction({ model_used: modelUsed, ...r }, texts[i] ?? ''),
  );
  return {
    results,
    summary: data?.summary ?? computeSummary(results),
    modelUsed,
    totalProcessingTimeMs: data?.total_processing_time_ms ?? null,
  };
}

/** Derive the PRD's summary shape from a result list. */
export function computeSummary(results) {
  const total = results.length;
  const positive = results.filter((r) => r.label === 'Positive').length;
  const negative = total - positive;
  const pct = (n) => (total ? Number(((n / total) * 100).toFixed(1)) : 0);
  return {
    total,
    positive_count: positive,
    negative_count: negative,
    positive_percentage: pct(positive),
    negative_percentage: pct(negative),
  };
}

/**
 * POST /insights — summarize an already-classified batch into root-cause
 * themes and prioritized action items (see backend/insights.py). Takes the
 * same `results` a /batch call already produced — no re-inference, so this
 * is safe to call right after predictBatch() without re-sending raw text
 * through the model again.
 */
export async function getInsights(results) {
  const payload = results.map((r) => ({
    text: r.text,
    label: r.label,
    label_id: r.labelId ?? (r.label === 'Positive' ? 1 : 0),
    confidence: r.confidence,
  }));
  // Generous timeout: this runs once over the WHOLE classified batch (up to
  // thousands of rows) plus an optional LLM-polish round trip, unlike a
  // single /batch chunk.
  return request(() =>
    client.post('/insights', { results: payload }, { timeout: 120_000 }),
  );
}

/** GET /metrics — BERT vs TF-IDF evaluation report. */
export async function getMetrics() {
  return request(() => client.get('/metrics'));
}

/** GET /health — liveness + which models are loaded. */
export async function checkHealth() {
  return request(() => client.get('/health', { timeout: 5_000 }));
}

/**
 * POST /auth/login — returns { access_token, token_type }.
 * Persists the token so the request interceptor picks it up.
 */
export async function login(username, password) {
  const data = await request(() => client.post('/auth/login', { username, password }));
  if (data?.access_token) setToken(data.access_token);
  return data;
}

/**
 * POST /explain/attention — stretch goal S1. BERT-only: there is no `model`
 * field because TF-IDF has no attention mechanism to visualise.
 * Returns { label, label_id, confidence, tokens: [{ token, weight }] }.
 */
export async function explainAttention(text) {
  return request(() => client.post('/explain/attention', { text }));
}

/**
 * POST /explain/lime — stretch goal S2. Works for either model (LIME only
 * needs predict_proba, which both expose identically server-side).
 * Noticeably slower than a prediction — it reruns inference ~200 times to
 * fit the local explanation — so callers should show their own loading state.
 * Returns { label, label_id, confidence, top_features: [{ word, weight }] }.
 */
export async function explainLime(text, model = 'bert', numFeatures = 6) {
  return request(() =>
    client.post(
      '/explain/lime',
      { text, model, num_features: numFeatures },
      { timeout: 60_000 },
    ),
  );
}

export default {
  predictText,
  predictBatch,
  getInsights,
  getMetrics,
  checkHealth,
  login,
  getToken,
  setToken,
  clearToken,
  explainAttention,
  explainLime,
  API_BASE_URL,
};

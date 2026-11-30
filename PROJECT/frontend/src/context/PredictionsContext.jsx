/**
 * Session-wide prediction store.
 *
 * DATA-SOURCE DECISION (documented for the Dashboard):
 * The PRD specifies no history-listing endpoint — /predict and /batch return a
 * single response and nothing persists server-side. So rather than invent an
 * endpoint or fabricate "all-time" history, the Dashboard aggregates the
 * predictions actually made through this app and labels them honestly as
 * "this session". Model-quality figures (accuracy/F1) DO come from the real
 * GET /api/v1/metrics endpoint.
 *
 * Records are mirrored to localStorage so a page refresh mid-demo doesn't wipe
 * the dashboard. `clear()` resets it.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { dayKey } from '../lib/format';

const STORAGE_KEY = 'sentinel.predictions.v1';
const MAX_RECORDS = 500; // keep the store bounded

const PredictionsContext = createContext(null);

function loadInitial() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.slice(0, MAX_RECORDS) : [];
  } catch {
    return []; // corrupt or unavailable storage is non-fatal
  }
}

export function PredictionsProvider({ children }) {
  // Newest first.
  const [records, setRecords] = useState(loadInitial);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(records.slice(0, MAX_RECORDS)));
    } catch {
      /* storage full or blocked — the in-memory store still works */
    }
  }, [records]);

  const addRecords = useCallback((predictions, { source = 'single' } = {}) => {
    const stamped = predictions.map((p) => ({
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      text: p.text,
      label: p.label,
      confidence: p.confidence,
      modelUsed: p.modelUsed,
      processingTimeMs: p.processingTimeMs,
      source,
      at: new Date().toISOString(),
    }));
    setRecords((prev) => [...stamped.reverse(), ...prev].slice(0, MAX_RECORDS));
  }, []);

  const clear = useCallback(() => setRecords([]), []);

  const stats = useMemo(() => computeStats(records), [records]);

  const value = useMemo(
    () => ({ records, addRecords, clear, stats }),
    [records, addRecords, clear, stats],
  );

  return <PredictionsContext.Provider value={value}>{children}</PredictionsContext.Provider>;
}

export function usePredictions() {
  const ctx = useContext(PredictionsContext);
  if (!ctx) throw new Error('usePredictions must be used inside <PredictionsProvider>');
  return ctx;
}

/** Aggregates driven by the Dashboard. Exported for direct unit testing. */
export function computeStats(records) {
  const total = records.length;
  const positive = records.filter((r) => r.label === 'Positive').length;
  const negative = total - positive;

  const avgConfidence = total
    ? records.reduce((sum, r) => sum + (Number(r.confidence) || 0), 0) / total
    : 0;

  const timed = records.filter((r) => Number.isFinite(Number(r.processingTimeMs)));
  const avgLatencyMs = timed.length
    ? timed.reduce((sum, r) => sum + Number(r.processingTimeMs), 0) / timed.length
    : null;

  return {
    total,
    positive,
    negative,
    positivePct: total ? (positive / total) * 100 : 0,
    negativePct: total ? (negative / total) * 100 : 0,
    avgConfidence,
    avgLatencyMs,
    byDay: buildLast7Days(records),
  };
}

/**
 * Bucket records into the last 7 calendar days (oldest → newest).
 * Days with no activity stay at zero rather than being dropped, so the axis is
 * always a full week and the chart never silently changes shape.
 */
export function buildLast7Days(records) {
  const days = [];
  const today = new Date();

  for (let i = 6; i >= 0; i -= 1) {
    const d = new Date(today);
    d.setDate(today.getDate() - i);
    days.push({
      key: dayKey(d),
      date: d,
      label: d.toLocaleDateString([], { weekday: 'short' }),
      Positive: 0,
      Negative: 0,
    });
  }

  const index = new Map(days.map((d) => [d.key, d]));
  records.forEach((r) => {
    const bucket = index.get(dayKey(r.at));
    if (!bucket) return;
    if (r.label === 'Positive') bucket.Positive += 1;
    else if (r.label === 'Negative') bucket.Negative += 1;
  });

  return days;
}

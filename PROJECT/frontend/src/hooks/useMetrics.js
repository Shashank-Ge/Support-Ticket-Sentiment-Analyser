/**
 * Fetches GET /api/v1/metrics with a loading state, a friendly error, and a
 * clearly-flagged fallback.
 *
 * Used by both /dashboard and /report. When the backend is unreachable we fall
 * back to the PRD reference figures and set `isFallback`, which the UI must
 * surface as a badge — showing reference numbers silently as if they were this
 * project's measured results would be dishonest.
 */
import { useCallback, useEffect, useState } from 'react';
import { getMetrics } from '../services/api';
import { REFERENCE_METRICS } from '../lib/referenceMetrics';

export default function useMetrics() {
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isFallback, setIsFallback] = useState(false);
  // Which models the backend reports as not-yet-measured. The endpoint returns
  // 200 with `bert: null` while fine-tuning is still running (it takes ~1h on
  // CPU), which is a success, not an error — but the UI must say so rather
  // than rendering bare dashes that look like a bug.
  const [pending, setPending] = useState({ bert: false, tfidf: false });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getMetrics();
      setMetrics(data);
      setIsFallback(false);
      setPending({
        bert: !data?.bert,
        tfidf: !(data?.tfidf_baseline ?? data?.tfidf),
      });
    } catch (err) {
      // Keep the page useful: render reference values, flagged as such.
      setMetrics(REFERENCE_METRICS);
      setIsFallback(true);
      setPending({ bert: false, tfidf: false });
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return { metrics, loading, error, isFallback, pending, reload: load };
}

/** Parse a delta string like "+8.03%" into a number, tolerating a raw float. */
export function parseDelta(value) {
  if (typeof value === 'number') return value;
  const n = parseFloat(String(value ?? '').replace(/[^0-9.-]/g, ''));
  return Number.isFinite(n) ? n : null;
}

/**
 * Compute the BERT-over-TF-IDF delta in percentage points.
 * Prefers the server's own `improvement` block; falls back to deriving it.
 */
export function deltaFor(metrics, key) {
  const serverKey = key === 'f1_score' ? 'f1_delta' : `${key}_delta`;
  const fromServer = parseDelta(metrics?.improvement?.[serverKey]);
  if (fromServer != null) return fromServer;

  const norm = (v) => {
    const n = Number(v);
    if (!Number.isFinite(n)) return null;
    return (n > 1 ? n / 100 : n) * 100;
  };
  const b = norm(metrics?.bert?.[key]);
  const t = norm((metrics?.tfidf_baseline ?? metrics?.tfidf)?.[key]);
  if (b == null || t == null) return null;
  return Number((b - t).toFixed(2));
}

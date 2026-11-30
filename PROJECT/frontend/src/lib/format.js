/** Small formatting helpers, kept pure so they are trivially testable. */

/** 0.9762 → "97.6%" */
export function pct(value, digits = 1) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '—';
  const normalized = n > 1 ? n / 100 : n;
  return `${(normalized * 100).toFixed(digits)}%`;
}

/** 0.9289 → "92.89" (for metric tables, where the unit is in the header) */
export function metricNumber(value, digits = 2) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '—';
  const normalized = n > 1 ? n / 100 : n;
  return (normalized * 100).toFixed(digits);
}

/** 142 → "142 ms"; 1420 → "1.42 s" */
export function duration(ms) {
  const n = Number(ms);
  if (!Number.isFinite(n)) return '—';
  if (n < 1000) return `${Math.round(n)} ms`;
  return `${(n / 1000).toFixed(2)} s`;
}

/** Truncate for table previews; full text goes in a title tooltip. */
export function truncate(text, max = 80) {
  const s = String(text ?? '');
  if (s.length <= max) return s;
  return `${s.slice(0, max - 1).trimEnd()}…`;
}

/** Human label for a model key. */
export function modelLabel(key) {
  switch (String(key ?? '').toLowerCase()) {
    case 'bert':
      return 'BERT';
    case 'tfidf':
    case 'tfidf_baseline':
      return 'TF-IDF';
    case 'both':
      return 'Both models';
    default:
      return key ? String(key).toUpperCase() : '—';
  }
}

/** "14:32:07" — for the recent-predictions list. */
export function clockTime(timestamp) {
  const d = new Date(timestamp);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

/** "Mon 24" — short weekday + day-of-month, for the 7-day axis. */
export function shortDay(date) {
  return new Date(date).toLocaleDateString([], { weekday: 'short' });
}

/** Local YYYY-MM-DD key (NOT toISOString, which would shift across timezones). */
export function dayKey(date) {
  const d = new Date(date);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

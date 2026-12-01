/**
 * Live backend health indicator in the navbar (GET /health).
 *
 * Doubles as the app's honesty signal: if the API is down, the user sees it
 * here immediately rather than guessing why a page shows fallback data.
 */
import { useEffect, useState } from 'react';
import { checkHealth } from '../services/api';

const POLL_MS = 20_000;

export default function BackendStatus() {
  const [state, setState] = useState({ status: 'checking', detail: null });

  useEffect(() => {
    let cancelled = false;

    async function ping() {
      try {
        const data = await checkHealth();
        if (cancelled) return;
        const models = [];
        if (data?.bert_model_loaded) models.push('BERT');
        if (data?.tfidf_model_loaded) models.push('TF-IDF');
        setState({
          status: data?.status === 'healthy' ? 'online' : 'degraded',
          detail: models.length ? `${models.join(' + ')} loaded` : 'No models loaded',
          version: data?.version,
        });
      } catch {
        if (!cancelled) setState({ status: 'offline', detail: 'API unreachable' });
      }
    }

    ping();
    const id = setInterval(ping, POLL_MS);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  const config = {
    checking: { dot: 'bg-ink-faint', text: 'Checking…', cls: 'text-ink-muted' },
    online: { dot: 'bg-sentiment-positive', text: 'API online', cls: 'text-ink-muted' },
    degraded: { dot: 'bg-model-tfidf', text: 'Degraded', cls: 'text-model-tfidf' },
    offline: { dot: 'bg-sentiment-negative', text: 'API offline', cls: 'text-sentiment-negative-bright' },
  }[state.status];

  const title = [state.detail, state.version ? `v${state.version}` : null]
    .filter(Boolean)
    .join(' · ');

  return (
    <span
      className="hidden items-center gap-2 rounded-full border border-hairline bg-surface px-3 py-1.5 sm:inline-flex"
      title={title || undefined}
    >
      <span
        aria-hidden="true"
        className={`h-1.5 w-1.5 rounded-full ${config.dot} ${
          state.status === 'checking' ? 'animate-pulse-dot' : ''
        }`}
      />
      <span className={`text-[11px] font-medium ${config.cls}`}>{config.text}</span>
    </span>
  );
}

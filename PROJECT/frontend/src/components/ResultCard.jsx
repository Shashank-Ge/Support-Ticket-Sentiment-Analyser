/**
 * Reusable sentiment result display (PRD 9.2, Page 1).
 *
 * Shows: colour-coded sentiment label, confidence as an animated percentage
 * bar, and processing time in ms. Fades in on mount per PRD 9.4 — the parent
 * passes a changing `key` so each new result replays the animation.
 */
import { Clock, Cpu, Quote } from 'lucide-react';
import ExplainPanel from './ExplainPanel';
import { ConfidenceBar, SentimentPill } from './ui';
import { duration, modelLabel } from '../lib/format';

export default function ResultCard({
  prediction,
  showText = true,
  compact = false,
  explainable = true,
}) {
  if (!prediction) return null;

  const { text, label, confidence, modelUsed, processingTimeMs } = prediction;
  const isPositive = label === 'Positive';

  // A hairline accent in the sentiment colour, so the verdict is readable at a
  // glance from across a room (useful during a live demo).
  const accent = isPositive
    ? 'before:bg-sentiment-positive'
    : 'before:bg-sentiment-negative';

  return (
    <article
      className={`card card-pad animate-fade-in-up relative overflow-hidden
                  before:absolute before:inset-y-0 before:left-0 before:w-1 before:content-[''] ${accent}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <SentimentPill label={label} />
          {modelUsed ? (
            <span className="inline-flex items-center gap-1.5 font-mono text-xs text-ink-muted">
              <Cpu size={13} aria-hidden="true" />
              {modelLabel(modelUsed)}
            </span>
          ) : null}
        </div>
        {processingTimeMs != null ? (
          <span className="tabular inline-flex items-center gap-1.5 rounded-full border border-hairline bg-surface-sunken px-2.5 py-1 font-mono text-xs text-ink-muted">
            <Clock size={12} aria-hidden="true" />
            {duration(processingTimeMs)}
          </span>
        ) : null}
      </div>

      {showText && text ? (
        <div className="mt-4 flex gap-2.5 rounded-token border border-hairline bg-surface-sunken p-3">
          <Quote size={14} className="mt-0.5 shrink-0 text-ink-faint" aria-hidden="true" />
          <p className="line-clamp-3 text-sm leading-relaxed text-ink-muted">{text}</p>
        </div>
      ) : null}

      <ConfidenceBar value={confidence} label={label} className={compact ? 'mt-4' : 'mt-5'} />

      {explainable ? (
        <ExplainPanel text={text} label={label} modelUsed={modelUsed} />
      ) : null}
    </article>
  );
}

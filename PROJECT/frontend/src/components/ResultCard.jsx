/**
 * Reusable sentiment result display (PRD 9.2, Page 1).
 *
 * Shows: colour-coded sentiment label, confidence as an animated percentage
 * bar, and processing time in ms. Animates in on mount — the parent passes a
 * changing `key` so each new result replays the entrance.
 */
import { motion } from 'framer-motion';
import { Clock, Cpu, Quote } from 'lucide-react';
import ExplainPanel from './ExplainPanel';
import { ConfidenceBar, SentimentPill } from './ui';
import { EASE } from '../lib/motion';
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

  // A gradient accent in the sentiment colour along the top edge, so the
  // verdict is readable at a glance from across a room (useful during a demo).
  const accent = isPositive
    ? 'from-sentiment-positive via-sentiment-positive-bright to-transparent'
    : 'from-sentiment-negative via-sentiment-negative-bright to-transparent';

  return (
    <motion.article
      initial={{ opacity: 0, y: 14, scale: 0.99 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.4, ease: EASE }}
      className="card card-pad relative overflow-hidden"
    >
      <span
        aria-hidden="true"
        className={`absolute inset-x-0 top-0 h-[3px] bg-gradient-to-r ${accent}`}
      />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <SentimentPill label={label} />
          {modelUsed ? (
            <span className="inline-flex items-center gap-1.5 text-xs text-ink-muted">
              <Cpu size={13} aria-hidden="true" />
              {modelLabel(modelUsed)}
            </span>
          ) : null}
        </div>
        {processingTimeMs != null ? (
          <span className="tabular inline-flex items-center gap-1.5 rounded-full border border-hairline bg-surface-sunken px-2.5 py-1 text-xs text-ink-muted">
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
    </motion.article>
  );
}

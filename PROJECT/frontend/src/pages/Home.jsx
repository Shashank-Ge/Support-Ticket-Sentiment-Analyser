/**
 * Page 1 — Home / Analyzer (PRD 9.2).
 *
 * Single-text prediction: textarea → POST /predict → result card.
 * Keeps the last 5 analyses of the session in the shared prediction store
 * (which also backs the Dashboard aggregates).
 */
import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ArrowRight, History, Hourglass, Sparkles, Trash2, Wand2 } from 'lucide-react';
import GradientMesh from '../components/GradientMesh';
import ModelSelector from '../components/ModelSelector';
import ResultCard from '../components/ResultCard';
import {
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Kbd,
  SentimentPill,
  Spinner,
} from '../components/ui';
import { predictText } from '../services/api';
import { usePredictions } from '../context/PredictionsContext';
import { EASE } from '../lib/motion';
import { clockTime, duration, modelLabel, truncate } from '../lib/format';

const PLACEHOLDER =
  "e.g. I've been charged twice for my subscription this month and nobody from support has replied to my three emails. This is incredibly frustrating.";

const SAMPLES = [
  "Your app keeps crashing and I've lost my data twice!",
  'The new update fixed all my issues — support was fantastic.',
  "I can't log in and the password reset email never arrives.",
];

const MAX_CHARS = 5000;

export default function Home() {
  const [text, setText] = useState('');
  const [model, setModel] = useState('bert');
  const [predictions, setPredictions] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [resultKey, setResultKey] = useState(0);
  // Models the backend could not run (e.g. BERT while fine-tuning is unfinished).
  const [unavailable, setUnavailable] = useState([]);

  const { records, addRecords, clear } = usePredictions();
  const textareaRef = useRef(null);

  const recent = records.slice(0, 5);
  const trimmed = text.trim();
  const canSubmit = trimmed.length > 0 && !loading;

  async function handleAnalyze(event) {
    event?.preventDefault();
    if (!canSubmit) return;

    setLoading(true);
    setError(null);

    try {
      const response = await predictText(trimmed, model);
      setPredictions(response.predictions);
      setUnavailable(response.unavailable ?? []);
      addRecords(response.predictions, { source: 'single' });
      // Bump the key so the result card replays its entrance.
      setResultKey((k) => k + 1);
    } catch (err) {
      setError(err.message);
      setPredictions(null);
      setUnavailable([]);
    } finally {
      setLoading(false);
    }
  }

  function useSample(sample) {
    setText(sample);
    textareaRef.current?.focus();
  }

  return (
    <div>
      {/* ---- Hero ---- */}
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.45, ease: EASE }}
        className="relative mb-8 overflow-hidden rounded-token border border-hairline bg-surface px-6 py-8 shadow-token sm:px-8 sm:py-10"
      >
        <GradientMesh />
        <div className="relative max-w-2xl">
          <span className="inline-flex items-center gap-2 rounded-full border border-hairline bg-surface-sunken/80 px-3 py-1 text-[11px] font-medium text-ink-muted">
            <Sparkles size={12} className="text-brand-soft" aria-hidden="true" />
            Fine-tuned BERT · TF-IDF baseline · SST-2
          </span>
          <h1 className="mt-4 font-display text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
            Support-Ticket Sentiment Classifier
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-ink-muted sm:text-base">
            Paste a support ticket or product review and classify it as{' '}
            <span className="font-semibold text-sentiment-positive-bright">Positive</span> or{' '}
            <span className="font-semibold text-sentiment-negative-bright">Negative</span> in real
            time. Compare a fine-tuned transformer against a classical linear baseline on the same
            input.
          </p>
        </div>
      </motion.div>

      {/* ---- Analyzer + results ---- */}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
        <div className="space-y-6">
          <Card>
            <CardHeader
              title="Analyze a ticket"
              subtitle="Single prediction via POST /predict"
              icon={Wand2}
            />
            <form onSubmit={handleAnalyze} className="card-pad space-y-5">
              <div>
                <label htmlFor="ticket-text" className="label">
                  Ticket text
                </label>
                <textarea
                  id="ticket-text"
                  ref={textareaRef}
                  value={text}
                  onChange={(e) => setText(e.target.value.slice(0, MAX_CHARS))}
                  placeholder={PLACEHOLDER}
                  disabled={loading}
                  spellCheck="false"
                  // PRD: minimum 500x200px input area. The 500px floor only
                  // applies from `sm` up, so it can never overflow a phone.
                  className="field min-h-[200px] w-full resize-y leading-relaxed sm:min-w-[500px]"
                  // Submit with Ctrl/Cmd+Enter — expected in a text-first tool.
                  onKeyDown={(e) => {
                    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') handleAnalyze(e);
                  }}
                />
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-xs text-ink-faint">Try:</span>
                    {SAMPLES.map((s, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => useSample(s)}
                        disabled={loading}
                        className="rounded-full border border-hairline bg-surface-sunken px-2.5 py-1 text-[11px] text-ink-muted transition-colors hover:border-hairline-strong hover:text-ink disabled:opacity-50"
                      >
                        {truncate(s, 26)}
                      </button>
                    ))}
                  </div>
                  <span className="tabular text-xs text-ink-faint">
                    {trimmed.length.toLocaleString()} / {MAX_CHARS.toLocaleString()}
                  </span>
                </div>
              </div>

              <div className="flex flex-col gap-5 border-t border-hairline pt-5 sm:flex-row sm:items-start sm:justify-between">
                <ModelSelector value={model} onChange={setModel} disabled={loading} />
                <div className="flex flex-col items-start gap-1.5 sm:items-end sm:mt-7">
                  <button type="submit" disabled={!canSubmit} className="btn-primary">
                    {loading ? (
                      <>
                        <Spinner size={15} />
                        Analyzing…
                      </>
                    ) : (
                      <>
                        Analyze
                        <ArrowRight size={15} aria-hidden="true" />
                      </>
                    )}
                  </button>
                  <span className="hidden items-center gap-1 text-[11px] text-ink-faint sm:flex">
                    <Kbd>⌘</Kbd>
                    <Kbd>Enter</Kbd>
                    to submit
                  </span>
                </div>
              </div>
            </form>
          </Card>

          {/* ---- Result region: loading / error / results ---- */}
          <section aria-live="polite" aria-busy={loading} className="space-y-4">
            {error ? <ErrorState message={error} onRetry={handleAnalyze} /> : null}

            {loading ? <ResultSkeleton /> : null}

            {/* A requested model the server could not run — explain it rather
                than silently returning fewer cards than the user asked for. */}
            {!loading && unavailable.length ? (
              <p className="animate-fade-in flex items-start gap-2 rounded-token border border-model-tfidf/25 bg-model-tfidf/[0.07] p-3 text-xs leading-relaxed text-ink-muted">
                <Hourglass size={14} className="mt-0.5 shrink-0 text-model-tfidf" aria-hidden="true" />
                <span>
                  <strong className="text-ink">
                    {unavailable.map(modelLabel).join(' and ')}
                  </strong>{' '}
                  {unavailable.length > 1 ? 'are' : 'is'} not loaded on the server yet, so{' '}
                  {unavailable.length > 1 ? 'they were' : 'it was'} skipped. Fine-tuning runs on CPU
                  and takes about an hour.
                </span>
              </p>
            ) : null}

            {!loading && predictions?.length
              ? predictions.map((p, i) => (
                  <ResultCard
                    key={`${resultKey}-${p.modelUsed ?? i}`}
                    prediction={p}
                    showText={i === 0}
                  />
                ))
              : null}

            {!loading && !error && !predictions ? (
              <Card>
                <EmptyState
                  icon={Sparkles}
                  title="No analysis yet"
                  description="Enter some ticket text above and hit Analyze. The sentiment, confidence score and inference time will appear here."
                />
              </Card>
            ) : null}
          </section>
        </div>

        {/* ---- Recent predictions (last 5 this session) ---- */}
        <aside>
          <Card className="lg:sticky lg:top-24">
            <CardHeader
              title="Recent predictions"
              subtitle="Last 5 analyses this session"
              icon={History}
              action={
                records.length ? (
                  <button
                    type="button"
                    onClick={clear}
                    className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-[11px] font-medium text-ink-muted transition-colors hover:bg-surface-raised hover:text-sentiment-negative-bright"
                    title="Clear session history"
                  >
                    <Trash2 size={12} aria-hidden="true" />
                    Clear
                  </button>
                ) : null
              }
            />

            {recent.length ? (
              <>
                <ul className="divide-y divide-hairline">
                  {recent.map((r) => (
                    <li
                      key={r.id}
                      className="flex items-start gap-3 px-5 py-3.5 transition-colors hover:bg-surface-raised/60 sm:px-6"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm text-ink" title={r.text}>
                          {truncate(r.text, 58)}
                        </p>
                        <p className="tabular mt-1 flex items-center gap-1.5 text-[11px] text-ink-faint">
                          <span>{clockTime(r.at)}</span>
                          <span aria-hidden="true">·</span>
                          <span>{modelLabel(r.modelUsed)}</span>
                          {r.processingTimeMs != null ? (
                            <>
                              <span aria-hidden="true">·</span>
                              <span>{duration(r.processingTimeMs)}</span>
                            </>
                          ) : null}
                        </p>
                      </div>
                      <div className="flex flex-col items-end gap-1.5">
                        <SentimentPill label={r.label} size="sm" />
                        <span className="tabular text-[11px] font-semibold text-ink-muted">
                          {(r.confidence * 100).toFixed(1)}%
                        </span>
                      </div>
                    </li>
                  ))}
                </ul>
                <div className="border-t border-hairline px-5 py-3 sm:px-6">
                  <Link
                    to="/dashboard"
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-soft transition-colors hover:text-ink"
                  >
                    View session analytics
                    <ArrowRight size={13} aria-hidden="true" />
                  </Link>
                </div>
              </>
            ) : (
              <EmptyState
                icon={History}
                title="Nothing analysed yet"
                description="Your five most recent predictions will be listed here."
              />
            )}
          </Card>
        </aside>
      </div>
    </div>
  );
}

/** Skeleton shaped like a ResultCard, so there is no layout jump on load. */
function ResultSkeleton() {
  return (
    <div className="card card-pad animate-fade-in" data-testid="result-skeleton">
      <div className="flex items-center justify-between gap-3">
        <div className="h-6 w-28 animate-pulse rounded-full bg-surface-sunken" />
        <div className="h-6 w-20 animate-pulse rounded-full bg-surface-sunken" />
      </div>
      <div className="mt-4 h-[66px] animate-pulse rounded-token bg-surface-sunken" />
      <div className="mt-5 space-y-2">
        <div className="h-3 w-24 animate-pulse rounded bg-surface-sunken" />
        <div className="h-2 w-full animate-pulse rounded-full bg-surface-sunken" />
      </div>
      <p className="mt-4 flex items-center gap-2 text-xs text-ink-muted">
        <Spinner size={12} />
        Running inference…
      </p>
    </div>
  );
}

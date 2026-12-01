/**
 * Shared UI primitives.
 *
 * Grouped in one module deliberately: these are small, used on every page, and
 * keeping them together makes the visual language easy to keep consistent.
 */
import { motion, useReducedMotion } from 'framer-motion';
import { AlertTriangle, Inbox, Loader2, RefreshCw } from 'lucide-react';
import useCountUp from '../hooks/useCountUp';
import { EASE } from '../lib/motion';

/* ------------------------------------------------------------------ *
 * Layout
 * ------------------------------------------------------------------ */

export function Card({ className = '', interactive = false, children, ...rest }) {
  return (
    <div className={`card ${interactive ? 'card-interactive' : ''} ${className}`} {...rest}>
      {children}
    </div>
  );
}

/** Card header with a title, optional subtitle and right-aligned slot. */
export function CardHeader({ title, subtitle, icon: Icon, action }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-hairline px-5 py-4 sm:px-6">
      <div className="flex min-w-0 items-start gap-3">
        {Icon ? (
          <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-primary/15 text-brand-soft">
            <Icon size={16} aria-hidden="true" />
          </span>
        ) : null}
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-ink">{title}</h2>
          {subtitle ? <p className="mt-0.5 text-xs text-ink-muted">{subtitle}</p> : null}
        </div>
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}

/** Page title block, used at the top of every route. */
export function PageHeader({ eyebrow, title, description, action }) {
  return (
    <motion.header
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: EASE }}
      className="mb-6 flex flex-col gap-4 sm:mb-8 md:flex-row md:items-end md:justify-between"
    >
      <div className="max-w-2xl">
        {eyebrow ? <p className="eyebrow mb-2">{eyebrow}</p> : null}
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
          {title}
        </h1>
        {description ? (
          <p className="mt-2 text-sm leading-relaxed text-ink-muted">{description}</p>
        ) : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </motion.header>
  );
}

/* ------------------------------------------------------------------ *
 * Sentiment display
 * ------------------------------------------------------------------ */

/**
 * Sentiment pill. Colour AND a text label always travel together — the
 * green/red pair is the classic red-green colour-vision-deficiency clash, so
 * colour is never the only carrier of meaning.
 */
export function SentimentPill({ label, size = 'md' }) {
  const isPositive = label === 'Positive';
  const isUnknown = label !== 'Positive' && label !== 'Negative';

  const palette = isUnknown
    ? 'border-hairline-strong bg-surface-raised text-ink-muted'
    : isPositive
      ? 'border-sentiment-positive/30 bg-sentiment-positive/10 text-sentiment-positive-bright'
      : 'border-sentiment-negative/30 bg-sentiment-negative/10 text-sentiment-negative-bright';

  const sizing =
    size === 'sm' ? 'px-2 py-0.5 text-[11px] gap-1.5' : 'px-3 py-1 text-xs gap-2';

  return (
    <span
      className={`inline-flex shrink-0 items-center rounded-full border font-semibold ${palette} ${sizing}`}
    >
      <span
        aria-hidden="true"
        className={`h-1.5 w-1.5 rounded-full ${
          isUnknown
            ? 'bg-ink-faint'
            : isPositive
              ? 'bg-sentiment-positive'
              : 'bg-sentiment-negative'
        }`}
      />
      {label}
    </span>
  );
}

/**
 * Confidence bar with an animated fill.
 * The width transition is what produces the "fill" animation; keying the
 * component on a new result restarts it.
 */
export function ConfidenceBar({ value, label = 'Positive', showValue = true, className = '' }) {
  const safe = Math.min(Math.max(Number(value) || 0, 0), 1);
  const barColor = label === 'Positive' ? 'bg-sentiment-positive' : 'bg-sentiment-negative';
  const reduceMotion = useReducedMotion();
  const pct = Number((safe * 100).toFixed(1));

  return (
    <div className={className}>
      {showValue ? (
        <div className="mb-1.5 flex items-baseline justify-between">
          <span className="text-xs font-medium text-ink-muted">Confidence</span>
          <span className="tabular text-sm font-semibold text-ink">{pct}%</span>
        </div>
      ) : null}
      <div
        className="h-2 w-full overflow-hidden rounded-full bg-surface-sunken"
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={`Confidence: ${pct} percent`}
      >
        <motion.div
          className={`h-full rounded-full ${barColor}`}
          initial={{ width: reduceMotion ? `${pct}%` : 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: reduceMotion ? 0 : 0.7, ease: EASE }}
        />
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ *
 * Stats
 * ------------------------------------------------------------------ */

/**
 * Stat tile — a big number is the right form for a single headline value;
 * a chart would add nothing. Numeric values animate in via count-up when
 * they change, so the dashboard feels alive rather than static.
 */
export function StatTile({ label, value, unit, hint, icon: Icon, accent = 'default' }) {
  const accentClass = {
    default: 'text-ink',
    positive: 'text-sentiment-positive-bright',
    negative: 'text-sentiment-negative-bright',
    brand: 'text-brand-soft',
  }[accent];

  const iconBg = {
    default: 'bg-surface-sunken text-ink-muted',
    positive: 'bg-sentiment-positive/12 text-sentiment-positive-bright',
    negative: 'bg-sentiment-negative/12 text-sentiment-negative-bright',
    brand: 'bg-brand-primary/15 text-brand-soft',
  }[accent];

  const numericValue = typeof value === 'number' ? value : Number.parseFloat(value);
  const isAnimatable = Number.isFinite(numericValue) && String(value).trim() !== '';
  const animated = useCountUp(isAnimatable ? numericValue : 0);
  const decimals = typeof value === 'string' && value.includes('.') ? value.split('.')[1].length : 0;
  const display = isAnimatable ? animated.toFixed(decimals) : value;

  return (
    <div className="card card-pad card-interactive">
      <div className="flex items-start justify-between gap-3">
        <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">{label}</p>
        {Icon ? (
          <span className={`flex h-7 w-7 items-center justify-center rounded-lg ${iconBg}`}>
            <Icon size={14} aria-hidden="true" />
          </span>
        ) : null}
      </div>
      <p className={`tabular mt-3 text-3xl font-semibold leading-none ${accentClass}`}>
        {display}
        {unit ? <span className="ml-1 text-lg font-medium text-ink-muted">{unit}</span> : null}
      </p>
      {hint ? <p className="mt-2 text-xs text-ink-muted">{hint}</p> : null}
    </div>
  );
}

/* ------------------------------------------------------------------ *
 * States: loading / error / empty  (PRD 9.4)
 * ------------------------------------------------------------------ */

export function Spinner({ size = 16, className = '' }) {
  return (
    <Loader2
      size={size}
      className={`animate-spin ${className}`}
      aria-hidden="true"
      data-testid="spinner"
    />
  );
}

/** Shimmering placeholder block, for skeleton layouts. */
export function Skeleton({ className = '', ...rest }) {
  return (
    <div
      className={`relative overflow-hidden rounded-lg bg-surface-sunken ${className}`}
      data-testid="skeleton"
      {...rest}
    >
      <div className="absolute inset-0 -translate-x-full animate-shimmer bg-gradient-to-r from-transparent via-white/[0.05] to-transparent" />
    </div>
  );
}

/** Skeleton stand-in sized like a chart, to avoid layout shift while loading. */
export function ChartSkeleton({ height = 260 }) {
  return (
    <div className="flex items-end gap-3 px-2" style={{ height }} data-testid="chart-skeleton">
      {[55, 80, 40, 92, 65, 48, 74].map((h, i) => (
        <Skeleton key={i} className="flex-1" style={{ height: `${h}%` }} />
      ))}
    </div>
  );
}

/** Friendly error panel — never shows a raw stack or axios dump. */
export function ErrorState({ message, onRetry, compact = false }) {
  return (
    <div
      role="alert"
      className={`animate-fade-in rounded-token border border-sentiment-negative/25 bg-sentiment-negative/[0.07] ${
        compact ? 'p-3' : 'p-5'
      }`}
    >
      <div className="flex items-start gap-3">
        <AlertTriangle
          size={18}
          className="mt-0.5 shrink-0 text-sentiment-negative-bright"
          aria-hidden="true"
        />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-ink">Something went wrong</p>
          <p className="mt-1 text-sm leading-relaxed text-ink-muted">{message}</p>
          {onRetry ? (
            <button type="button" onClick={onRetry} className="btn-ghost mt-3 !py-1.5 !text-xs">
              <RefreshCw size={13} aria-hidden="true" />
              Try again
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

/** Empty state — a helpful prompt, not a blank panel. */
export function EmptyState({ icon: Icon = Inbox, title, description, action, className = '' }) {
  return (
    <div
      className={`flex flex-col items-center justify-center px-6 py-12 text-center ${className}`}
    >
      <span className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl border border-hairline bg-surface-sunken text-ink-faint">
        <Icon size={20} aria-hidden="true" />
      </span>
      <p className="text-sm font-semibold text-ink">{title}</p>
      {description ? (
        <p className="mt-1.5 max-w-sm text-sm leading-relaxed text-ink-muted">{description}</p>
      ) : null}
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}

/**
 * Badge marking data that is not live server-side truth, e.g. "this session"
 * aggregates or PRD reference metrics used while the backend is offline.
 * Being explicit about provenance matters more than looking impressive.
 */
export function ProvenanceBadge({ children, tone = 'neutral' }) {
  const toneClass =
    tone === 'warn'
      ? 'border-model-tfidf/30 bg-model-tfidf/10 text-model-tfidf'
      : 'border-hairline-strong bg-surface-sunken text-ink-muted';
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${toneClass}`}
    >
      {children}
    </span>
  );
}

/** Thin keycap, for keyboard-shortcut hints (⌘K, Ctrl+Enter, …). */
export function Kbd({ children }) {
  return (
    <kbd className="tabular inline-flex h-5 min-w-[1.25rem] items-center justify-center rounded border border-hairline-strong bg-surface-sunken px-1.5 text-[10px] font-medium text-ink-muted">
      {children}
    </kbd>
  );
}

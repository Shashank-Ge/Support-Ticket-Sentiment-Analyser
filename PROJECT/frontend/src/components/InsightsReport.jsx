/**
 * Actionable Insights report — the "what should the support team actually do
 * about it" layer on top of a raw batch's sentiment split.
 *
 * Issues are triaged on two INDEPENDENT axes (see backend/insights.py):
 * `critical` (business impact) and `urgent` (time-pressure). Crossing them
 * gives a literal 2x2 grid — critical+urgent needs action tonight,
 * critical-not-urgent can be scheduled, urgent-but-minor just needs someone
 * unblocked, and low-priority is everything else worth knowing about.
 *
 * Always shows real, deterministic theme data (counts, percentages, example
 * quotes — computed offline by backend/insights.py). The `ai_polished` flag
 * on the response only changes whether the wording was additionally
 * rewritten by an LLM (backend/llm_polish.py); the underlying facts are
 * identical either way, so this component never needs to branch on it
 * beyond the provenance badge.
 */
import { AlertOctagon, Clock3, Heart, Inbox, Sparkles, WifiOff, Zap } from 'lucide-react';
import { Card, CardHeader, EmptyState, ErrorState, ProvenanceBadge, Spinner } from './ui';

const QUADRANTS = [
  {
    key: 'critical_urgent',
    title: 'Critical & urgent',
    hint: 'Act now',
    icon: AlertOctagon,
    accent: 'border-sentiment-negative/30 bg-sentiment-negative/[0.06]',
    chip: 'bg-sentiment-negative/15 text-sentiment-negative-bright',
    pct: 'text-sentiment-negative-bright',
  },
  {
    key: 'critical_not_urgent',
    title: 'Critical, not urgent',
    hint: 'Schedule it',
    icon: Clock3,
    accent: 'border-model-tfidf/30 bg-model-tfidf/[0.06]',
    chip: 'bg-model-tfidf/15 text-model-tfidf',
    pct: 'text-model-tfidf',
  },
  {
    key: 'urgent_minor',
    title: 'Urgent, minor',
    hint: "Someone's blocked",
    icon: Zap,
    accent: 'border-brand-primary/30 bg-brand-primary/[0.06]',
    chip: 'bg-brand-primary/15 text-brand-soft',
    pct: 'text-brand-soft',
  },
  {
    key: 'low_priority',
    title: 'Low priority',
    hint: 'Keep an eye on it',
    icon: Inbox,
    accent: 'border-hairline-strong bg-surface-sunken',
    chip: 'bg-surface text-ink-muted',
    pct: 'text-ink-muted',
  },
];

function IssueCard({ theme, pctClass, showAction = true }) {
  return (
    <div className="rounded-token border border-hairline bg-surface p-3">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm font-semibold capitalize text-ink">{theme.label}</p>
        <span className={`tabular shrink-0 text-xs font-bold ${pctClass}`}>
          {(theme.pct_of_label * 100).toFixed(0)}%
        </span>
      </div>
      <p className="mt-1 text-[11px] text-ink-faint">
        {theme.count} ticket{theme.count === 1 ? '' : 's'} · {(theme.pct_of_total * 100).toFixed(1)}% of all
        reviews
      </p>
      <p className="mt-1.5 text-xs leading-relaxed text-ink-muted">{theme.summary}</p>
      {showAction && theme.action ? (
        <p className="mt-2 border-t border-hairline/60 pt-2 text-xs leading-relaxed text-ink">
          <span className="font-semibold">Suggested fix: </span>
          {theme.action}
        </p>
      ) : null}
      {theme.examples?.[0] ? (
        <p className="mt-2 truncate text-[11px] italic text-ink-faint" title={theme.examples[0]}>
          “{theme.examples[0]}”
        </p>
      ) : null}
    </div>
  );
}

function QuadrantPanel({ config, themes }) {
  const Icon = config.icon;
  return (
    <div className={`rounded-token border p-4 ${config.accent}`}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink">
          <Icon size={13} aria-hidden="true" />
          {config.title}
        </p>
        <span className={`tabular shrink-0 rounded-full px-2 py-0.5 text-[11px] font-bold ${config.chip}`}>
          {themes.length}
        </span>
      </div>
      <p className="mb-3 text-[11px] text-ink-faint">{config.hint}</p>
      {themes.length ? (
        <div className="max-h-[22rem] space-y-2 overflow-y-auto pr-0.5">
          {themes.map((theme) => (
            <IssueCard key={theme.id} theme={theme} pctClass={config.pct} />
          ))}
        </div>
      ) : (
        <p className="rounded-token border border-hairline bg-surface px-3 py-2.5 text-xs text-ink-faint">
          Nothing here.
        </p>
      )}
    </div>
  );
}

export default function InsightsReport({ insights, loading, error, onRetry }) {
  if (loading) {
    return (
      <Card className="mt-6">
        <CardHeader title="Actionable insights" subtitle="Reading through every review…" icon={Sparkles} />
        <div className="card-pad flex items-center gap-2.5 py-8 text-sm text-ink-muted">
          <Spinner size={15} />
          Clustering issues and building the priority grid…
        </div>
      </Card>
    );
  }

  if (error) {
    return (
      <Card className="mt-6">
        <CardHeader title="Actionable insights" icon={Sparkles} />
        <div className="card-pad">
          <ErrorState message={error} onRetry={onRetry} compact />
        </div>
      </Card>
    );
  }

  if (!insights) return null;

  const {
    negative_total: negativeTotal = 0,
    positive_total: positiveTotal = 0,
    appreciation_points: appreciationPoints = [],
    ai_polished: aiPolished = false,
  } = insights;

  if (!negativeTotal && !positiveTotal) return null;

  return (
    <Card className="mt-6">
      <CardHeader
        title="Actionable insights"
        subtitle={`Priority grid and what's working — ${negativeTotal} negative, ${positiveTotal} positive review(s)`}
        icon={Sparkles}
        action={
          aiPolished ? (
            <ProvenanceBadge>
              <Sparkles size={11} aria-hidden="true" />
              AI-enhanced
            </ProvenanceBadge>
          ) : (
            <ProvenanceBadge tone="warn">
              <WifiOff size={11} aria-hidden="true" />
              Offline themes
            </ProvenanceBadge>
          )
        }
      />

      <div className="card-pad space-y-6">
        {negativeTotal === 0 ? (
          <EmptyState
            icon={Heart}
            title="No negative reviews in this batch"
            description="Nothing to flag — see the appreciation points below for what's working."
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {QUADRANTS.map((config) => (
              <QuadrantPanel key={config.key} config={config} themes={insights[config.key] ?? []} />
            ))}
          </div>
        )}

        <div>
          <p className="mb-2.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink-muted">
            <Heart size={13} aria-hidden="true" />
            Appreciation points — what's working
            <span className="tabular text-ink-faint">({appreciationPoints.length})</span>
          </p>
          {appreciationPoints.length ? (
            <div className="grid gap-2.5 sm:grid-cols-2">
              {appreciationPoints.map((theme) => (
                <IssueCard
                  key={theme.id}
                  theme={theme}
                  pctClass="text-sentiment-positive-bright"
                  showAction={false}
                />
              ))}
            </div>
          ) : (
            <p className="rounded-token border border-hairline bg-surface-sunken px-4 py-3 text-xs text-ink-faint">
              No positive reviews in this batch yet.
            </p>
          )}
        </div>
      </div>
    </Card>
  );
}

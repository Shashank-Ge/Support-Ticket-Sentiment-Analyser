/**
 * Page 3 — Analytics Dashboard (PRD 9.2).
 *
 * DATA SOURCES (two, deliberately distinguished in the UI):
 *
 *  1. Activity analytics (distribution donut, 7-day bars, total counter,
 *     average confidence) are aggregated CLIENT-SIDE from predictions made
 *     through this app, and are labelled "this session". The PRD defines no
 *     history-listing endpoint — /predict and /batch are stateless — so there
 *     is no server-side all-time history to query. Aggregating locally and
 *     saying so is the honest option; inventing an endpoint or seeding fake
 *     history is not.
 *
 *  2. Model-quality figures (accuracy / F1) come from the real
 *     GET /api/v1/metrics endpoint, falling back to the PRD reference values
 *     with a visible badge if the backend is unreachable.
 */
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  ArrowRight,
  BarChart3,
  CalendarRange,
  Gauge,
  PieChart as PieIcon,
  ScanText,
  Timer,
  TrendingUp,
} from 'lucide-react';
import DailyBar from '../components/charts/DailyBar';
import SentimentPie from '../components/charts/SentimentPie';
import {
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  PageHeader,
  ProvenanceBadge,
  Skeleton,
  StatTile,
} from '../components/ui';
import { usePredictions } from '../context/PredictionsContext';
import useMetrics, { deltaFor } from '../hooks/useMetrics';
import { staggerContainer, staggerItem } from '../lib/motion';
import { metricNumber } from '../lib/format';

export default function Dashboard() {
  const { stats, records } = usePredictions();
  const { metrics, loading, error, isFallback, pending, reload } = useMetrics();

  const hasActivity = stats.total > 0;

  return (
    <div>
      <PageHeader
        eyebrow="Analytics"
        title="Dashboard"
        description="Prediction activity from this session, alongside live model-quality metrics from the evaluation endpoint."
        action={
          <Link to="/" className="btn-primary">
            <ScanText size={15} aria-hidden="true" />
            New analysis
          </Link>
        }
      />

      {/* ---- Headline stats ---- */}
      <motion.div
        variants={staggerContainer}
        initial="initial"
        animate="animate"
        className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
      >
        <motion.div variants={staggerItem}>
          <StatTile
            label="Total predictions"
            value={stats.total}
            icon={Activity}
            accent="brand"
            hint="This session"
          />
        </motion.div>
        <motion.div variants={staggerItem}>
          <StatTile
            label="Avg. confidence"
            value={hasActivity ? (stats.avgConfidence * 100).toFixed(1) : '—'}
            unit={hasActivity ? '%' : ''}
            icon={Gauge}
            hint={hasActivity ? `Across ${stats.total} predictions` : 'No data yet'}
          />
        </motion.div>
        <motion.div variants={staggerItem}>
          <StatTile
            label="Positive"
            value={hasActivity ? stats.positivePct.toFixed(1) : '—'}
            unit={hasActivity ? '%' : ''}
            icon={TrendingUp}
            accent="positive"
            hint={`${stats.positive} tickets`}
          />
        </motion.div>
        <motion.div variants={staggerItem}>
          <StatTile
            label="Avg. latency"
            value={stats.avgLatencyMs != null ? Math.round(stats.avgLatencyMs) : '—'}
            unit={stats.avgLatencyMs != null ? 'ms' : ''}
            icon={Timer}
            hint="Server-reported inference time"
          />
        </motion.div>
      </motion.div>

      {/* ---- Charts ---- */}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Sentiment distribution"
            subtitle="Positive vs Negative split"
            icon={PieIcon}
            action={<ProvenanceBadge>This session</ProvenanceBadge>}
          />
          <div className="card-pad">
            <SentimentPie positive={stats.positive} negative={stats.negative} height={250} />
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Activity by day"
            subtitle="Last 7 days"
            icon={CalendarRange}
            action={<ProvenanceBadge>This session</ProvenanceBadge>}
          />
          <div className="card-pad">
            <DailyBar data={stats.byDay} height={250} />
          </div>
        </Card>
      </div>

      {/* ---- Model comparison (live metrics) ---- */}
      <Card className="mt-6">
        <CardHeader
          title="Model comparison"
          subtitle="Evaluated on the GLUE SST-2 dev split"
          icon={BarChart3}
          action={
            isFallback ? (
              <ProvenanceBadge tone="warn">Reference values — API offline</ProvenanceBadge>
            ) : (
              <ProvenanceBadge>Live from /metrics</ProvenanceBadge>
            )
          }
        />
        <div className="card-pad">
          {loading ? (
            <div className="grid gap-4 sm:grid-cols-2" data-testid="metrics-loading">
              <Skeleton className="h-28" />
              <Skeleton className="h-28" />
            </div>
          ) : (
            <>
              {isFallback ? (
                <div className="mb-5">
                  <ErrorState
                    message={`${error} Showing the PRD's reference figures so the layout stays readable — these are not this run's measured results.`}
                    onRetry={reload}
                    compact
                  />
                </div>
              ) : null}

              <div className="grid gap-4 sm:grid-cols-2">
                <ModelCard
                  name="BERT"
                  subtitle="Fine-tuned bert-base-uncased"
                  data={metrics?.bert}
                  pending={pending.bert}
                  accuracyDelta={deltaFor(metrics, 'accuracy')}
                  colorClass="text-model-bert"
                  dotClass="bg-model-bert"
                  isLeader
                />
                <ModelCard
                  name="TF-IDF"
                  subtitle="Logistic regression baseline"
                  data={metrics?.tfidf_baseline ?? metrics?.tfidf}
                  pending={pending.tfidf}
                  colorClass="text-model-tfidf"
                  dotClass="bg-model-tfidf"
                />
              </div>

              <div className="mt-5 border-t border-hairline pt-4">
                <Link
                  to="/report"
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-soft transition-colors hover:text-ink"
                >
                  See the full evaluation report
                  <ArrowRight size={13} aria-hidden="true" />
                </Link>
              </div>
            </>
          )}
        </div>
      </Card>

      {/* ---- Empty-state nudge ---- */}
      {!hasActivity && !loading ? (
        <Card className="mt-6">
          <EmptyState
            icon={Activity}
            title="No prediction activity yet"
            description="The activity charts above populate as you analyse tickets. Run a single prediction or upload a CSV to see them fill in."
            action={
              <div className="flex flex-wrap justify-center gap-3">
                <Link to="/" className="btn-primary">
                  <ScanText size={15} aria-hidden="true" />
                  Analyze a ticket
                </Link>
                <Link to="/bulk" className="btn-ghost">
                  Upload a CSV
                </Link>
              </div>
            }
          />
        </Card>
      ) : null}

      {records.length ? (
        <p className="mt-6 text-center text-[11px] text-ink-faint">
          Activity figures are aggregated locally from predictions made in this browser. The app
          defines no server-side history endpoint, so they are scoped to your session rather than
          all-time.
        </p>
      ) : null}
    </div>
  );
}

function ModelCard({
  name,
  subtitle,
  data,
  pending,
  accuracyDelta,
  colorClass,
  dotClass,
  isLeader,
}) {
  return (
    <div className="rounded-token border border-hairline bg-surface-sunken p-5 transition-colors hover:border-hairline-strong">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${dotClass}`} />
          <div>
            <p className={`text-sm font-bold ${colorClass}`}>{name}</p>
            <p className="mt-0.5 text-[11px] text-ink-muted">{subtitle}</p>
          </div>
        </div>
        {pending ? (
          <span className="rounded-full border border-model-tfidf/30 bg-model-tfidf/10 px-2 py-0.5 text-[11px] font-semibold text-model-tfidf">
            Training
          </span>
        ) : isLeader && accuracyDelta != null ? (
          <span className="tabular rounded-full border border-sentiment-positive/30 bg-sentiment-positive/10 px-2 py-0.5 text-[11px] font-bold text-sentiment-positive">
            +{accuracyDelta}%
          </span>
        ) : null}
      </div>

      {pending ? (
        <p className="mt-4 text-sm leading-relaxed text-ink-muted">
          Not yet evaluated — metrics will appear here once training completes.
        </p>
      ) : (
        <dl className="mt-4 grid grid-cols-2 gap-4">
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              Accuracy
            </dt>
            <dd className="tabular mt-1 text-2xl font-bold leading-none text-ink">
              {metricNumber(data?.accuracy)}
              <span className="ml-0.5 text-sm font-semibold text-ink-muted">%</span>
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              F1 Score
            </dt>
            <dd className="tabular mt-1 text-2xl font-bold leading-none text-ink">
              {metricNumber(data?.f1_score)}
              <span className="ml-0.5 text-sm font-semibold text-ink-muted">%</span>
            </dd>
          </div>
        </dl>
      )}
    </div>
  );
}

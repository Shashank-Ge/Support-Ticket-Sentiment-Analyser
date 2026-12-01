/**
 * Page 4 — Evaluation Report (PRD 9.2).
 *
 * Side-by-side metrics table + grouped bar chart + improvement deltas +
 * methodology. All figures come from GET /api/v1/metrics; if that call fails
 * the page renders the PRD reference values behind a visible badge rather than
 * passing them off as measured results.
 */
import { motion } from 'framer-motion';
import { BarChart3, BookOpen, Hourglass, RefreshCw, Table2, TrendingUp } from 'lucide-react';
import MetricsGroupedBar from '../components/charts/MetricsGroupedBar';
import {
  Card,
  CardHeader,
  ErrorState,
  PageHeader,
  ProvenanceBadge,
  Skeleton,
  StatTile,
} from '../components/ui';
import useMetrics, { deltaFor } from '../hooks/useMetrics';
import { staggerContainer, staggerItem } from '../lib/motion';
import { METRIC_ROWS } from '../lib/referenceMetrics';
import { metricNumber } from '../lib/format';

export default function Report() {
  const { metrics, loading, error, isFallback, pending, reload } = useMetrics();

  const bert = metrics?.bert;
  const tfidf = metrics?.tfidf_baseline ?? metrics?.tfidf;
  const evaluationSet = bert?.evaluation_set ?? 'GLUE SST-2 dev split';

  const accuracyDelta = deltaFor(metrics, 'accuracy');
  const f1Delta = deltaFor(metrics, 'f1_score');

  return (
    <div>
      <PageHeader
        eyebrow="Evaluation"
        title="Model evaluation report"
        description="A formal comparison of the fine-tuned BERT classifier against the TF-IDF baseline, scored on an identical held-out evaluation set."
        action={
          isFallback ? (
            <ProvenanceBadge tone="warn">Reference values — API offline</ProvenanceBadge>
          ) : (
            <ProvenanceBadge>Live from /metrics</ProvenanceBadge>
          )
        }
      />

      {isFallback && !loading ? (
        <div className="mb-6">
          <ErrorState
            message={`${error} The figures below are the reference values from the project specification, shown so the report stays readable — they are not this training run's measured output.`}
            onRetry={reload}
          />
        </div>
      ) : null}

      {/* The API returns 200 with a null model block while that model is still
          being trained. That is a legitimate state, not an error — say so
          explicitly rather than showing unexplained dashes. */}
      {!loading && !isFallback && (pending.bert || pending.tfidf) ? (
        <div
          className="mb-6 flex items-start gap-3 rounded-token border border-model-tfidf/25 bg-model-tfidf/[0.07] p-4"
          role="status"
        >
          <Hourglass size={17} className="mt-0.5 shrink-0 text-model-tfidf" aria-hidden="true" />
          <div>
            <p className="text-sm font-semibold text-ink">Evaluation still in progress</p>
            <p className="mt-1 text-sm leading-relaxed text-ink-muted">
              {pending.bert && pending.tfidf
                ? 'Neither model has been evaluated yet.'
                : pending.bert
                  ? 'BERT fine-tuning has not finished, so its metrics are not yet available. Fine-tuning runs on CPU in this project and takes roughly an hour.'
                  : 'The TF-IDF baseline has not been trained yet.'}{' '}
              The comparison and improvement deltas will populate automatically once both models
              have been scored.
            </p>
            <button type="button" onClick={reload} className="btn-ghost mt-3 !py-1.5 !text-xs">
              <RefreshCw size={13} aria-hidden="true" />
              Check again
            </button>
          </div>
        </div>
      ) : null}

      {/* ---- Headline deltas ---- */}
      <motion.div
        variants={staggerContainer}
        initial="initial"
        animate="animate"
        className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
      >
        {loading ? (
          Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-[116px]" />)
        ) : (
          <>
            <motion.div variants={staggerItem}>
              <StatTile
                label="BERT accuracy"
                value={metricNumber(bert?.accuracy)}
                unit="%"
                accent="brand"
                hint={evaluationSet}
              />
            </motion.div>
            <motion.div variants={staggerItem}>
              <StatTile
                label="TF-IDF accuracy"
                value={metricNumber(tfidf?.accuracy)}
                unit="%"
                hint="Linear baseline"
              />
            </motion.div>
            <motion.div variants={staggerItem}>
              <StatTile
                label="Accuracy gain"
                value={accuracyDelta != null ? `+${accuracyDelta}` : '—'}
                unit={accuracyDelta != null ? '%' : ''}
                accent="positive"
                icon={TrendingUp}
                hint="BERT over baseline"
              />
            </motion.div>
            <motion.div variants={staggerItem}>
              <StatTile
                label="F1 gain"
                value={f1Delta != null ? `+${f1Delta}` : '—'}
                unit={f1Delta != null ? '%' : ''}
                accent="positive"
                icon={TrendingUp}
                hint="BERT over baseline"
              />
            </motion.div>
          </>
        )}
      </motion.div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        {/* ---- Metrics table ---- */}
        <Card>
          <CardHeader
            title="Side-by-side metrics"
            subtitle={evaluationSet}
            icon={Table2}
          />
          {loading ? (
            <div className="card-pad space-y-3">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-11" />
              ))}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[460px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-hairline">
                    <th
                      scope="col"
                      className="px-5 py-3 text-xs font-semibold uppercase tracking-wider text-ink-muted sm:px-6"
                    >
                      Metric
                    </th>
                    <th
                      scope="col"
                      className="px-3 py-3 text-right text-xs font-semibold uppercase tracking-wider text-model-bert"
                    >
                      BERT
                    </th>
                    <th
                      scope="col"
                      className="px-3 py-3 text-right text-xs font-semibold uppercase tracking-wider text-model-tfidf"
                    >
                      TF-IDF
                    </th>
                    <th
                      scope="col"
                      className="px-5 py-3 text-right text-xs font-semibold uppercase tracking-wider text-ink-muted sm:px-6"
                    >
                      Δ
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {METRIC_ROWS.map((row) => {
                    const delta = deltaFor(metrics, row.key);
                    return (
                      <tr
                        key={row.key}
                        className="border-b border-hairline/60 transition-colors last:border-0 hover:bg-surface-raised/50"
                      >
                        <th scope="row" className="px-5 py-3.5 font-medium sm:px-6">
                          <span className="block text-ink">{row.label}</span>
                          <span className="mt-0.5 block text-[11px] font-normal text-ink-faint">
                            {row.help}
                          </span>
                        </th>
                        <td className="tabular px-3 py-3.5 text-right font-semibold text-ink">
                          {metricNumber(bert?.[row.key])}%
                        </td>
                        <td className="tabular px-3 py-3.5 text-right text-ink-muted">
                          {metricNumber(tfidf?.[row.key])}%
                        </td>
                        <td className="px-5 py-3.5 text-right sm:px-6">
                          {delta != null ? (
                            // Improvement delta highlighted in green, per PRD.
                            <span
                              className={`tabular rounded-full px-2 py-0.5 text-xs font-bold ${
                                delta >= 0
                                  ? 'bg-sentiment-positive/12 text-sentiment-positive'
                                  : 'bg-sentiment-negative/12 text-sentiment-negative'
                              }`}
                            >
                              {delta >= 0 ? '+' : ''}
                              {delta}%
                            </span>
                          ) : (
                            <span className="text-ink-faint">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        {/* ---- Grouped bar chart ---- */}
        <Card>
          <CardHeader
            title="All metrics compared"
            subtitle="Both models, identical evaluation set"
            icon={BarChart3}
          />
          <div className="card-pad">
            {loading ? (
              <Skeleton className="h-[320px]" />
            ) : (
              <MetricsGroupedBar metrics={metrics} height={320} />
            )}
          </div>
        </Card>
      </div>

      {/* ---- Methodology ---- */}
      <Card className="mt-6">
        <CardHeader
          title="Methodology"
          subtitle="What was measured, and how"
          icon={BookOpen}
        />
        <div className="card-pad">
          <div className="max-w-3xl space-y-5 text-sm leading-relaxed text-ink-muted">
            <section>
              <h3 className="mb-1.5 text-sm font-semibold text-ink">The dataset: SST-2</h3>
              <p>
                Both models are trained and scored on <strong className="text-ink">SST-2</strong>,
                the Stanford Sentiment Treebank binary task, distributed as part of the{' '}
                <strong className="text-ink">GLUE</strong> benchmark — a standard suite of nine
                English language-understanding tasks used to compare models on common ground. SST-2
                consists of sentence-level excerpts from movie reviews, each labelled simply{' '}
                <em>positive</em> or <em>negative</em>. It ships with roughly 67k training
                sentences and an 872-sentence development split.
              </p>
              <p className="mt-2">
                All figures on this page are computed on that{' '}
                <strong className="text-ink">development split</strong>, which neither model saw
                during training. GLUE's official test split is distributed without public labels —
                scoring against it requires a submission to the benchmark leaderboard — so the dev
                split is the standard choice for local evaluation and is what both models are held
                to here.
              </p>
            </section>

            <section>
              <h3 className="mb-1.5 text-sm font-semibold text-ink">The two models</h3>
              <p>
                <strong className="text-model-bert">BERT</strong> starts from the pre-trained{' '}
                <code className="rounded bg-surface-sunken px-1.5 py-0.5 text-xs text-ink">
                  bert-base-uncased
                </code>{' '}
                checkpoint — a transformer already trained on a large general corpus — and is{' '}
                <em>fine-tuned</em> on SST-2: a classification head is attached and the whole
                network is trained for a small number of epochs at a low learning rate, so it
                adapts its existing language representations to this specific task rather than
                learning language from scratch.
              </p>
              <p className="mt-2">
                <strong className="text-model-tfidf">TF-IDF</strong> is the classical baseline. Each
                sentence is converted into a sparse vector of term frequencies weighted by inverse
                document frequency — common words count for little, distinctive words count for
                more — and a linear classifier is fitted on top. It has no notion of word order or
                context: <em>"not good at all"</em> and <em>"good"</em> look deceptively similar to
                it.
              </p>
            </section>

            <section>
              <h3 className="mb-1.5 text-sm font-semibold text-ink">What the comparison shows</h3>
              <p>
                The baseline exists to answer the question that makes the headline number
                meaningful: <em>how much did the transformer actually buy us?</em> A single accuracy
                figure in isolation says little. Both models are evaluated on identical data with
                identical metrics, so the gap between them isolates the contribution of contextual
                pre-training.
              </p>
              <p className="mt-2">
                Accuracy and F1 are both reported because they fail differently. Accuracy is the
                plain share of correct predictions, which can flatter a model on an imbalanced set.
                F1 — the harmonic mean of precision and recall — stays honest when one class
                dominates, which is why it is treated as the headline metric here. The gap in
                favour of BERT is consistent across all four metrics, which is the signal that it
                reflects a genuine capability difference rather than one lucky threshold.
              </p>
            </section>

            <section className="rounded-token border border-hairline bg-surface-sunken p-4">
              <h3 className="mb-1.5 text-sm font-semibold text-ink">Caveat worth stating</h3>
              <p className="text-[13px]">
                SST-2 is built from movie reviews, while this application is presented for support
                tickets. The sentiment task transfers reasonably — both are short, opinionated
                first-person text — but the vocabulary and phrasing of a billing complaint differ
                from those of a film critique, so real-world accuracy on support tickets should be
                expected to fall somewhat below the dev-split figures reported above. Closing that
                gap would mean fine-tuning on labelled in-domain ticket data.
              </p>
            </section>
          </div>
        </div>
      </Card>
    </div>
  );
}

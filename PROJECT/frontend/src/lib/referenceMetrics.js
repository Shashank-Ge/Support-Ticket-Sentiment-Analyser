/**
 * Fallback metrics, used ONLY when GET /api/v1/metrics cannot be reached.
 *
 * These are the reference figures from the PRD's own API example (section 8.2),
 * not measured results from this project's training run. Any screen that falls
 * back to them MUST render the "reference values — backend offline" badge, so
 * a reader is never shown placeholder numbers dressed up as real evaluation
 * output. `isReference: true` is what drives that badge.
 */
export const REFERENCE_METRICS = {
  bert: {
    accuracy: 0.9289,
    f1_score: 0.9291,
    precision: 0.9302,
    recall: 0.928,
    evaluation_set: 'GLUE SST-2 dev split',
  },
  tfidf_baseline: {
    accuracy: 0.8486,
    f1_score: 0.849,
    precision: 0.8501,
    recall: 0.8479,
    evaluation_set: 'GLUE SST-2 dev split',
  },
  improvement: {
    accuracy_delta: '+8.03%',
    f1_delta: '+8.01%',
  },
  isReference: true,
};

/** Metric rows rendered by the report table and the grouped bar chart. */
export const METRIC_ROWS = [
  { key: 'accuracy', label: 'Accuracy', help: 'Share of all predictions that were correct.' },
  {
    key: 'f1_score',
    label: 'F1 Score',
    help: 'Harmonic mean of precision and recall — the headline metric here.',
  },
  {
    key: 'precision',
    label: 'Precision',
    help: 'Of the tickets called Positive, how many really were.',
  },
  { key: 'recall', label: 'Recall', help: 'Of the truly Positive tickets, how many were found.' },
];

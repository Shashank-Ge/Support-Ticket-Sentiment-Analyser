/**
 * Grouped bar chart comparing Accuracy / F1 / Precision / Recall across both
 * models (PRD 9.2, Page 4).
 *
 * Series colours are the validated CVD-safe indigo/amber pair — deliberately
 * NOT the sentiment green/red, which are reserved status colours and would
 * wrongly imply "good model / bad model".
 *
 * One shared y-axis (0–100%) for all four metrics: they are all percentages on
 * the same scale, so a single axis is both correct and directly comparable.
 */
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { axisProps, chartColors, gridProps, legendProps } from '../../lib/chartTheme';
import { METRIC_ROWS } from '../../lib/referenceMetrics';

const toPct = (v) => {
  const n = Number(v);
  if (!Number.isFinite(n)) return 0;
  return Number(((n > 1 ? n / 100 : n) * 100).toFixed(2));
};

function MetricTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  const bert = payload.find((p) => p.dataKey === 'BERT')?.value;
  const tfidf = payload.find((p) => p.dataKey === 'TF-IDF')?.value;
  const delta =
    Number.isFinite(bert) && Number.isFinite(tfidf) ? (bert - tfidf).toFixed(2) : null;

  return (
    <div className="rounded-[0.625rem] border border-hairline-strong bg-surface-raised px-3 py-2 shadow-token-lg">
      <p className="text-xs font-semibold text-ink">{label}</p>
      <div className="mt-1.5 space-y-1">
        {payload.map((p) => (
          <div key={p.dataKey} className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className="h-2 w-2 rounded-full"
              style={{ background: p.fill }}
            />
            <span className="text-xs text-ink-muted">{p.dataKey}</span>
            <span className="tabular ml-auto text-xs font-semibold text-ink">
              {p.value?.toFixed(2)}%
            </span>
          </div>
        ))}
      </div>
      {delta ? (
        <p className="tabular mt-1.5 border-t border-hairline pt-1.5 text-[11px] font-semibold text-sentiment-positive">
          BERT +{delta} pts
        </p>
      ) : null}
    </div>
  );
}

export default function MetricsGroupedBar({ metrics, height = 320 }) {
  const bert = metrics?.bert ?? {};
  const tfidf = metrics?.tfidf_baseline ?? metrics?.tfidf ?? {};

  const data = METRIC_ROWS.map((row) => ({
    metric: row.label,
    BERT: toPct(bert[row.key]),
    'TF-IDF': toPct(tfidf[row.key]),
  }));

  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -14, bottom: 0 }} barGap={4}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="metric" {...axisProps} />
          <YAxis
            domain={[0, 100]}
            ticks={[0, 25, 50, 75, 100]}
            tickFormatter={(v) => `${v}%`}
            {...axisProps}
          />
          <Tooltip content={<MetricTooltip />} cursor={{ fill: 'rgba(248,250,252,0.04)' }} />
          <Legend {...legendProps} iconType="circle" iconSize={8} />
          <Bar dataKey="BERT" fill={chartColors.modelBert} radius={[4, 4, 0, 0]} maxBarSize={38} />
          <Bar
            dataKey="TF-IDF"
            fill={chartColors.modelTfidf}
            radius={[4, 4, 0, 0]}
            maxBarSize={38}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

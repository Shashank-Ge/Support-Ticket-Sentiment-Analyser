/**
 * Positive vs Negative distribution (donut).
 *
 * Form choice: two parts of one whole, and the question is "what's the mix?" —
 * a donut answers that directly, and the hole carries the total as a hero
 * number so the headline value is readable without reading the arcs.
 * Both slices are direct-labelled, so the red/green pair is never the sole
 * carrier of meaning.
 */
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { chartColors } from '../../lib/chartTheme';
import { EmptyState } from '../ui';
import { PieChart as PieIcon } from 'lucide-react';

function PieTooltip({ active, payload, total }) {
  if (!active || !payload?.length) return null;
  const { name, value } = payload[0];
  const share = total ? ((value / total) * 100).toFixed(1) : '0.0';
  return (
    <div className="rounded-[0.625rem] border border-hairline-strong bg-surface-raised px-3 py-2 shadow-token-lg">
      <div className="flex items-center gap-2">
        <span
          aria-hidden="true"
          className="h-2 w-2 rounded-full"
          style={{ background: payload[0].payload.fill }}
        />
        <span className="text-xs font-semibold text-ink">{name}</span>
      </div>
      <p className="tabular mt-1 text-xs text-ink-muted">
        {value} {value === 1 ? 'ticket' : 'tickets'} · {share}%
      </p>
    </div>
  );
}

export default function SentimentPie({ positive = 0, negative = 0, height = 260 }) {
  const total = positive + negative;

  if (!total) {
    return (
      <EmptyState
        icon={PieIcon}
        title="No predictions yet"
        description="Run an analysis and the sentiment split will appear here."
      />
    );
  }

  const data = [
    { name: 'Positive', value: positive, fill: chartColors.positive },
    { name: 'Negative', value: negative, fill: chartColors.negative },
  ].filter((d) => d.value > 0);

  const positivePct = ((positive / total) * 100).toFixed(0);

  return (
    <div>
      <div className="relative" style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              innerRadius="62%"
              outerRadius="88%"
              paddingAngle={2}
              startAngle={90}
              endAngle={-270}
              strokeWidth={2}
              stroke={chartColors.surface}
              isAnimationActive
              animationDuration={600}
            >
              {data.map((entry) => (
                <Cell key={entry.name} fill={entry.fill} />
              ))}
            </Pie>
            <Tooltip content={<PieTooltip total={total} />} />
          </PieChart>
        </ResponsiveContainer>

        {/* Hero number in the donut hole. */}
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="tabular text-3xl font-bold leading-none text-ink">{total}</span>
          <span className="mt-1 text-[11px] font-medium uppercase tracking-wider text-ink-muted">
            {total === 1 ? 'Ticket' : 'Tickets'}
          </span>
          <span className="tabular mt-1.5 text-xs font-semibold text-sentiment-positive">
            {positivePct}% positive
          </span>
        </div>
      </div>

      {/* Legend + direct labels: identity never depends on colour alone. */}
      <div className="mt-2 flex items-center justify-center gap-6">
        {[
          { name: 'Positive', value: positive, color: chartColors.positive },
          { name: 'Negative', value: negative, color: chartColors.negative },
        ].map((item) => (
          <div key={item.name} className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className="h-2 w-2 rounded-full"
              style={{ background: item.color }}
            />
            <span className="text-xs text-ink-muted">{item.name}</span>
            <span className="tabular text-xs font-semibold text-ink">{item.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

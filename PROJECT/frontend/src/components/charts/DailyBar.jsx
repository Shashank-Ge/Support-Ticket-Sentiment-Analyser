/**
 * Positive vs Negative count by day, last 7 days (PRD 9.2, Page 3).
 *
 * Form choice: grouped bars, not stacked — the question is "how did each
 * sentiment move?", and stacking would make the upper series impossible to
 * compare across days. Always renders a full 7-day axis, including zero days,
 * so the chart shape stays stable as data trickles in.
 *
 * No data is ever fabricated: with an empty session store this renders an
 * empty state instead of a plausible-looking fake week.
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
import { CalendarRange } from 'lucide-react';
import { axisProps, chartColors, gridProps, legendProps } from '../../lib/chartTheme';
import { EmptyState } from '../ui';

function DayTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  const total = payload.reduce((sum, p) => sum + (p.value ?? 0), 0);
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
            <span className="tabular ml-auto text-xs font-semibold text-ink">{p.value}</span>
          </div>
        ))}
      </div>
      <p className="tabular mt-1.5 border-t border-hairline pt-1.5 text-[11px] text-ink-muted">
        {total} total
      </p>
    </div>
  );
}

export default function DailyBar({ data = [], height = 280 }) {
  const hasData = data.some((d) => d.Positive > 0 || d.Negative > 0);

  if (!hasData) {
    return (
      <EmptyState
        icon={CalendarRange}
        title="No activity in the last 7 days"
        description="This chart plots predictions made through this app. Analyse a ticket and today's bar will appear."
      />
    );
  }

  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }} barGap={2}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="label" {...axisProps} />
          <YAxis allowDecimals={false} {...axisProps} />
          <Tooltip content={<DayTooltip />} cursor={{ fill: 'rgba(248,250,252,0.04)' }} />
          <Legend {...legendProps} iconType="circle" iconSize={8} />
          {/* 4px rounded data-ends, anchored to the baseline. */}
          <Bar
            dataKey="Positive"
            fill={chartColors.positive}
            radius={[4, 4, 0, 0]}
            maxBarSize={22}
          />
          <Bar
            dataKey="Negative"
            fill={chartColors.negative}
            radius={[4, 4, 0, 0]}
            maxBarSize={22}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/**
 * Shared Recharts styling, derived from the design tokens.
 *
 * Recharts needs literal colour/size props, so this is the bridge between the
 * token module and the chart components. Keeping it here means every chart in
 * the app has identical axis, grid and tooltip treatment — they read as one
 * system rather than three unrelated charts.
 */
import { colors } from '../design/tokens';

export const chartColors = colors;

/** Sentiment → colour. Always paired with a text label in the UI. */
export const sentimentColor = (label) =>
  label === 'Positive' ? colors.positive : colors.negative;

/** Model key → colour (validated CVD-safe categorical pair). */
export const modelColor = (key) => (key === 'bert' ? colors.modelBert : colors.modelTfidf);

/** Recessive axis styling — axes should never compete with the data. */
export const axisProps = {
  stroke: colors.hairlineStrong,
  tick: { fill: colors.inkMuted, fontSize: 12, fontFamily: 'Inter, ui-sans-serif, sans-serif' },
  tickLine: false,
  axisLine: false,
};

export const gridProps = {
  stroke: colors.grid,
  strokeDasharray: '3 3',
  vertical: false,
};

/** Container style for the custom tooltip body. */
export const tooltipSurface = {
  background: colors.surfaceRaised,
  border: `1px solid ${colors.hairlineStrong}`,
  borderRadius: '0.625rem',
  boxShadow: '0 12px 40px rgba(0,0,0,0.38)',
  padding: '10px 12px',
  fontSize: '12px',
  fontFamily: 'Inter, ui-sans-serif, sans-serif',
  color: colors.ink,
};

export const legendProps = {
  wrapperStyle: {
    fontSize: '12px',
    fontFamily: 'Inter, ui-sans-serif, sans-serif',
    color: colors.inkMuted,
    paddingTop: '8px',
  },
};

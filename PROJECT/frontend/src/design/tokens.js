/**
 * Design tokens — the single source of truth for the whole app.
 *
 * "Enterprise Intelligence" palette (Navy / Teal / White, restrained
 * semantic green/red), per the product redesign brief. This module is
 * imported by BOTH `tailwind.config.js` (so utility classes are generated
 * from it) and `lib/chartTheme.js` (Recharts takes literal colour props and
 * cannot read Tailwind classes). Change a value here and it changes
 * everywhere — every component below was written to reference these
 * semantic names (bg-surface, text-ink, bg-brand-primary, …), never a raw
 * hex code, specifically so a palette change like this one is a one-file edit.
 */

export const colors = {
  // Brand. Navy is the primary brand colour (sidebar, brand mark); teal is
  // used sparingly for primary actions and selected states, per the brief's
  // explicit colour rules.
  navy: '#172B4D',
  navyHover: '#102039',
  brandPrimary: '#168C83', // Accent Teal — primary actions, active nav, focus rings
  brandHover: '#126F68',
  brandSoft: '#1EA69B',

  // Sentiment — reserved semantic status colours, never reused as a chart
  // series. Restrained tones (not saturated/neon), so a result reads as
  // "calm and precise" rather than alarming. Sentiment is never colour-only:
  // every use in this app pairs the colour with a text label.
  positive: '#25845A',
  negative: '#C65353',

  // Model-comparison series: distinct from both the brand accent and the
  // sentiment pair, so "which model answered" is never visually confused
  // with "was the verdict good or bad".
  modelBert: '#172B4D', // navy
  modelTfidf: '#B45309', // muted amber

  // Surfaces
  canvas: '#F7F8FA', // page background
  surface: '#FFFFFF', // card background
  surfaceRaised: '#F4F6F8', // hover / subtly elevated
  surfaceSunken: '#EEF1F4', // inputs, recessed wells

  // Ink
  ink: '#202939', // primary text
  inkMuted: '#758195', // secondary text
  inkFaint: '#9BA5B4',

  // Hairlines / grid
  hairline: '#E5E9EF',
  hairlineStrong: '#D3D9E1',
  grid: '#EDF0F4',
};

export const radius = '0.625rem';
// Subtle, restrained elevation — enterprise SaaS, not glow/decoration.
export const shadow = '0 1px 2px rgba(23,43,77,0.06), 0 1px 1px rgba(23,43,77,0.04)';
export const fontFamily = 'Inter';
// Technical/numeric metadata (processing time, model identifiers, metric
// values) uses a monospace face so figures read as precise, measured data.
export const monoFontFamily = "'JetBrains Mono'";

export default { colors, radius, shadow, fontFamily, monoFontFamily };

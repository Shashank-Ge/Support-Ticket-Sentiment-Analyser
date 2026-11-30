/**
 * Design tokens — the single source of truth for the whole app.
 *
 * Values are PRD section 9.3. This module is imported by BOTH
 * `tailwind.config.js` (so utility classes are generated from it) and by
 * `lib/chartTheme.js` (because Recharts takes literal colour props and cannot
 * read Tailwind classes). Change a value here and it changes everywhere.
 */

export const colors = {
  // Brand
  brandPrimary: '#4F46E5', // PRD: Primary (Indigo)
  brandHover: '#4338CA',
  brandSoft: '#6366F1',

  // Sentiment — reserved semantic status colours.
  // Note: this green/red pair is mandated by the PRD. It is the classic
  // red-green CVD pair, so sentiment is NEVER encoded by colour alone —
  // every use is accompanied by a text label and/or a direct value label.
  positive: '#10B981', // PRD: Emerald Green
  negative: '#EF4444', // PRD: Red

  // Model-comparison series. Validated as a CVD-safe categorical pair against
  // the #1E293B card surface (adjacent ΔE 32.2 protan / 29.2 tritan).
  modelBert: '#6366F1',
  modelTfidf: '#D97706',

  // Surfaces
  canvas: '#0F172A', // PRD: Background (Dark Navy)
  surface: '#1E293B', // PRD: Card Background
  surfaceRaised: '#243449',
  surfaceSunken: '#172133',

  // Ink
  ink: '#F8FAFC', // PRD: Text Primary
  inkMuted: '#94A3B8', // PRD: Text Secondary
  inkFaint: '#64748B',

  // Hairlines / grid
  hairline: 'rgba(248, 250, 252, 0.08)',
  hairlineStrong: 'rgba(248, 250, 252, 0.16)',
  grid: 'rgba(248, 250, 252, 0.07)',
};

export const radius = '0.75rem'; // PRD: Border Radius
export const shadow = '0 4px 24px rgba(0,0,0,0.3)'; // PRD: Shadow
export const fontFamily = 'Inter'; // PRD: Font

export default { colors, radius, shadow, fontFamily };

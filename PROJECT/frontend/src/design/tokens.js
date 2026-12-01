/**
 * Design tokens v2 — the single source of truth for the whole app.
 *
 * This supersedes the PRD section 9.3 literal values with a refined, validated
 * dark palette ("Obsidian" — a premium, data-dense console aesthetic) chosen
 * after the PRD's own token set shipped and worked, but read as a generic dark
 * dashboard rather than a crafted product. See Challenges and Caveats/60.
 *
 * Every categorical/status colour pair below was run through the project's
 * colour-vision-deficiency validator before being chosen here — this is not
 * an aesthetic guess. See the validation notes beside each pair.
 *
 * This module is imported by BOTH `tailwind.config.js` (so utility classes are
 * generated from it) and by `lib/chartTheme.js` (because Recharts takes
 * literal colour props and cannot read Tailwind classes). Change a value here
 * and it changes everywhere.
 */

export const colors = {
  // Brand — indigo. Validated standalone (lightness band + contrast) against
  // the `surface` colour below.
  brandPrimary: '#6366F1',
  brandHover: '#4F46E5',
  brandSoft: '#818CF8',
  // Secondary brand hue, used only for hero/decorative gradients — never as a
  // semantic colour, so it carries no CVD obligation.
  brandSky: '#38BDF8',

  // Sentiment — reserved semantic status colours. Validated pair:
  // ΔE 8.3 deutan / 33.3 normal-vision (PASS at the floor — always shipped
  // with a text label, per the secondary-encoding rule this floor requires).
  positive: '#059669', // emerald-600
  negative: '#F43F5E', // rose-500
  // Brighter variants of the same hues, for glows/icons where CVD separation
  // from the other status colour isn't in play (nothing else is compared to it).
  positiveBright: '#10B981',
  negativeBright: '#FB7185',

  // Model-comparison series. Validated categorical pair:
  // ΔE 12.5 protan / 24.3 normal-vision (PASS). Deliberately NOT green/red —
  // those are reserved status colours and would wrongly imply "good/bad model".
  modelBert: '#0D9488', // teal-600
  modelTfidf: '#D97706', // amber-600

  // Surfaces — "Obsidian": near-black with a neutral (not navy-blue) base, so
  // depth reads from elevation and hairlines rather than from a colour cast.
  canvas: '#0A0A0C',
  surface: '#131316',
  surfaceRaised: '#1C1C20',
  surfaceSunken: '#08080A',

  // Ink — a soft off-white, not pure #FFFFFF: easier on the eyes at this
  // contrast level and reads less like a default browser dark-mode flip.
  ink: '#F5F5F7',
  inkMuted: '#9D9DA6',
  inkFaint: '#68686F',

  // Hairlines / grid
  hairline: 'rgba(245, 245, 247, 0.07)',
  hairlineStrong: 'rgba(245, 245, 247, 0.14)',
  grid: 'rgba(245, 245, 247, 0.06)',
};

export const radius = {
  sm: '0.5rem',
  DEFAULT: '0.875rem',
  lg: '1.25rem',
  full: '9999px',
};

export const shadow = {
  DEFAULT: '0 1px 2px rgba(0,0,0,0.4), 0 12px 32px -8px rgba(0,0,0,0.5)',
  lg: '0 24px 64px -16px rgba(0,0,0,0.6)',
  glow: '0 0 0 1px rgba(99,102,241,0.35), 0 8px 32px -4px rgba(99,102,241,0.35)',
};

export const font = {
  sans: 'Inter',
  display: 'Space Grotesk',
  mono: 'JetBrains Mono',
};

/** Shared motion timings — imported by both Tailwind config and framer-motion variants. */
export const motionTiming = {
  fast: 0.15,
  base: 0.25,
  slow: 0.42,
  ease: [0.22, 1, 0.36, 1],
};

export default { colors, radius, shadow, font, motionTiming };

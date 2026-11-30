/**
 * Tailwind configuration.
 *
 * Colour values are NOT written here — they are imported from
 * `src/design/tokens.js`, which is the single source of truth shared with the
 * Recharts theme. Components reference the semantic names below (bg-surface,
 * text-ink, text-sentiment-positive, …) and never a raw hex code — which is
 * exactly what made the full "Enterprise Intelligence" palette swap a
 * one-file change in tokens.js rather than a find-and-replace across every
 * component.
 */
import { colors as t, radius, shadow } from './src/design/tokens.js';

export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          DEFAULT: t.navy,
          hover: t.navyHover,
        },
        brand: {
          primary: t.brandPrimary,
          hover: t.brandHover,
          soft: t.brandSoft,
        },
        // Reserved semantic status colours — never reused as a chart series.
        sentiment: {
          positive: t.positive,
          negative: t.negative,
        },
        // Model-comparison series.
        model: {
          bert: t.modelBert,
          tfidf: t.modelTfidf,
        },
        canvas: t.canvas,
        surface: {
          DEFAULT: t.surface,
          raised: t.surfaceRaised,
          sunken: t.surfaceSunken,
        },
        ink: {
          DEFAULT: t.ink,
          muted: t.inkMuted,
          faint: t.inkFaint,
        },
        hairline: {
          DEFAULT: t.hairline,
          strong: t.hairlineStrong,
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'sans-serif'],
        // Technical/numeric metadata: processing time, model identifiers,
        // confidence figures. Applied selectively, not as the app's body font.
        mono: ["'JetBrains Mono'", 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      borderRadius: {
        token: radius,
      },
      boxShadow: {
        // Restrained elevation only — no glow, no decorative shadow.
        token: shadow,
        'token-lg': '0 4px 12px rgba(23,43,77,0.10), 0 2px 4px rgba(23,43,77,0.06)',
      },
      transitionTimingFunction: {
        token: 'cubic-bezier(0.22, 1, 0.36, 1)',
      },
      keyframes: {
        'fade-in-up': {
          from: { opacity: '0', transform: 'translateY(6px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        'fade-in': {
          from: { opacity: '0' },
          to: { opacity: '1' },
        },
        shimmer: {
          '100%': { transform: 'translateX(100%)' },
        },
        'pulse-dot': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.35' },
        },
      },
      animation: {
        // Subtle, ~200ms-class motion only — no bounce, nothing decorative.
        'fade-in-up': 'fade-in-up 0.2s cubic-bezier(0.22, 1, 0.36, 1) both',
        'fade-in': 'fade-in 0.18s ease-out both',
        shimmer: 'shimmer 1.6s infinite',
        'pulse-dot': 'pulse-dot 2s ease-in-out infinite',
      },
    },
  },
  plugins: [],
};

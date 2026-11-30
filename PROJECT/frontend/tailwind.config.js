/**
 * Tailwind configuration.
 *
 * Colour values are NOT written here — they are imported from
 * `src/design/tokens.js`, which is the single source of truth shared with the
 * Recharts theme. Token values themselves come from PRD section 9.3.
 * Components reference the semantic names below (bg-surface, text-ink,
 * text-sentiment-positive, …) and never a raw hex code.
 */
import { colors as t, radius, shadow } from './src/design/tokens.js';

export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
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
        // Model-comparison series (validated CVD-safe pair).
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
      },
      borderRadius: {
        token: radius,
      },
      boxShadow: {
        token: shadow,
        'token-lg': '0 12px 40px rgba(0,0,0,0.38)',
        'glow-primary': '0 0 0 1px rgba(99,102,241,0.4), 0 8px 28px rgba(79,70,229,0.28)',
      },
      transitionTimingFunction: {
        token: 'cubic-bezier(0.22, 1, 0.36, 1)',
      },
      keyframes: {
        'fade-in-up': {
          from: { opacity: '0', transform: 'translateY(8px)' },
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
        // PRD 9.4: smooth fade-in for result cards.
        'fade-in-up': 'fade-in-up 0.42s cubic-bezier(0.22, 1, 0.36, 1) both',
        'fade-in': 'fade-in 0.3s ease-out both',
        shimmer: 'shimmer 1.6s infinite',
        'pulse-dot': 'pulse-dot 2s ease-in-out infinite',
      },
    },
  },
  plugins: [],
};

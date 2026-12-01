/**
 * Tailwind configuration.
 *
 * Colour values are NOT written here — they are imported from
 * `src/design/tokens.js`, which is the single source of truth shared with the
 * Recharts theme. Components reference the semantic names below (bg-surface,
 * text-ink, text-sentiment-positive, …) and never a raw hex code.
 */
import { colors as t, radius, shadow, font } from './src/design/tokens.js';

export default {
  darkMode: ['class'],
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          primary: t.brandPrimary,
          hover: t.brandHover,
          soft: t.brandSoft,
          sky: t.brandSky,
        },
        // Reserved semantic status colours — never reused as a chart series.
        sentiment: {
          positive: t.positive,
          negative: t.negative,
          'positive-bright': t.positiveBright,
          'negative-bright': t.negativeBright,
        },
        // Model-comparison series (validated CVD-safe categorical pair).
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
        sans: [font.sans, 'ui-sans-serif', 'system-ui', 'Segoe UI', 'sans-serif'],
        display: [font.display, font.sans, 'ui-sans-serif', 'sans-serif'],
        mono: [font.mono, 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      borderRadius: {
        sm: radius.sm,
        token: radius.DEFAULT,
        lg: radius.lg,
      },
      boxShadow: {
        token: shadow.DEFAULT,
        'token-lg': shadow.lg,
        'glow-primary': shadow.glow,
      },
      backgroundImage: {
        'gradient-brand': `linear-gradient(135deg, ${t.brandPrimary} 0%, ${t.brandSky} 100%)`,
        'gradient-radial': 'radial-gradient(circle at center, var(--tw-gradient-stops))',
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
        'mesh-drift': {
          '0%, 100%': { transform: 'translate(0, 0) scale(1)' },
          '50%': { transform: 'translate(-2%, 2%) scale(1.05)' },
        },
      },
      animation: {
        'fade-in-up': 'fade-in-up 0.42s cubic-bezier(0.22, 1, 0.36, 1) both',
        'fade-in': 'fade-in 0.3s ease-out both',
        shimmer: 'shimmer 1.6s infinite',
        'pulse-dot': 'pulse-dot 2s ease-in-out infinite',
        'mesh-drift': 'mesh-drift 18s ease-in-out infinite',
      },
    },
  },
  plugins: [],
};

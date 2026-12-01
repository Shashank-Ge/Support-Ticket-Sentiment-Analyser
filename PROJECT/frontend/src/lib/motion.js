/**
 * Shared framer-motion variants and timing, derived from design/tokens.js.
 *
 * Centralised so every animated element in the app moves with the same
 * easing curve and duration vocabulary, rather than each component picking
 * its own numbers. `useReducedMotion` (framer-motion's own hook, re-exported
 * from components) already disables transform/opacity animation at the
 * animation-engine level when the OS requests reduced motion — this file's
 * durations are what gets zeroed out.
 */
import { motionTiming } from '../design/tokens';

export const EASE = motionTiming.ease;

/** Page-level enter animation — used by the route transition wrapper. */
export const pageVariants = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0, transition: { duration: motionTiming.slow, ease: EASE } },
  exit: { opacity: 0, y: -8, transition: { duration: motionTiming.fast, ease: EASE } },
};

/** Stagger a list of children in from below — hero sections, card grids. */
export const staggerContainer = {
  animate: {
    transition: { staggerChildren: 0.06, delayChildren: 0.04 },
  },
};

export const staggerItem = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0, transition: { duration: motionTiming.base, ease: EASE } },
};

/** A gentler fade-only variant, for elements where vertical motion is noise. */
export const fadeItem = {
  initial: { opacity: 0 },
  animate: { opacity: 1, transition: { duration: motionTiming.base, ease: EASE } },
};

/** Standard press feedback for clickable surfaces. */
export const tapScale = { scale: 0.97 };
export const hoverLift = { y: -2 };

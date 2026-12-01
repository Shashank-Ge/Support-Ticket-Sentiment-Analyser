/**
 * Animates a number counting up to its target whenever the target changes.
 *
 * Used by StatTile so headline numbers feel alive when a prediction lands
 * rather than just snapping. Respects prefers-reduced-motion by jumping
 * straight to the target instead of animating.
 */
import { useEffect, useRef, useState } from 'react';

const REDUCE_MOTION =
  typeof window !== 'undefined' && window.matchMedia
    ? window.matchMedia('(prefers-reduced-motion: reduce)').matches
    : false;

export default function useCountUp(target, { duration = 600 } = {}) {
  const numericTarget = Number(target);
  const [value, setValue] = useState(Number.isFinite(numericTarget) ? numericTarget : 0);
  const fromRef = useRef(value);
  const rafRef = useRef(null);

  useEffect(() => {
    if (!Number.isFinite(numericTarget)) return undefined;

    if (REDUCE_MOTION) {
      setValue(numericTarget);
      fromRef.current = numericTarget;
      return undefined;
    }

    const from = fromRef.current;
    const delta = numericTarget - from;
    if (delta === 0) return undefined;

    const start = performance.now();
    function tick(now) {
      const elapsed = now - start;
      const progress = Math.min(elapsed / duration, 1);
      // easeOutCubic — fast start, gentle settle.
      const eased = 1 - (1 - progress) ** 3;
      const current = from + delta * eased;
      setValue(current);
      if (progress < 1) {
        rafRef.current = requestAnimationFrame(tick);
      } else {
        fromRef.current = numericTarget;
      }
    }
    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [numericTarget, duration]);

  return value;
}

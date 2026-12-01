import '@testing-library/jest-dom/vitest';

// Tell React 18 it is running inside a test act() environment, so state
// updates driven by awaited user events don't emit act() warnings.
global.IS_REACT_ACT_ENVIRONMENT = true;

// Recharts' ResponsiveContainer measures its parent, which jsdom reports as
// 0x0. Stubbing ResizeObserver keeps chart-bearing components renderable in
// tests instead of throwing.
global.ResizeObserver =
  global.ResizeObserver ||
  class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };

// framer-motion's useReducedMotion() reads window.matchMedia, which jsdom does
// not implement. Stub it so motion-driven components (ConfidenceBar, page
// transitions, etc.) render in tests instead of throwing.
if (!window.matchMedia) {
  window.matchMedia = (query) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  });
}

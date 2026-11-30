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

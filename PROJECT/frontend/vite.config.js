import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    // PRD 9.1: frontend runs on port 3000 — the backend's CORSMiddleware
    // allow-list is configured for http://localhost:3000.
    port: 3000,
    strictPort: true,
  },
  preview: { port: 3000 },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: './src/setupTests.js',
    css: false,
  },
});

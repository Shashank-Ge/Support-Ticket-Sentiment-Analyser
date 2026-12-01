/**
 * App shell: routing (React Router v6) + the persistent layout.
 *
 * The prediction store wraps the router so session analytics survive
 * navigation between pages. Route changes fade/slide via AnimatePresence
 * rather than cutting instantly — a small thing, but it's the difference
 * between "a set of pages" and "a product".
 */
import { lazy, Suspense } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Route, Routes, useLocation } from 'react-router-dom';
import { Toaster } from 'sonner';
import CommandPalette from './components/CommandPalette';
import Navbar from './components/Navbar';
import { Spinner } from './components/ui';
import { PredictionsProvider } from './context/PredictionsContext';
import { pageVariants } from './lib/motion';
import Home from './pages/Home';
import { API_BASE_URL } from './services/api';

// Home loads eagerly (it's the landing page); everything else is route-split
// so a first visit downloads only what it needs — Recharts and the CSV parser
// in particular are heavy and only used on Bulk/Dashboard/Report.
const Bulk = lazy(() => import('./pages/Bulk'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Report = lazy(() => import('./pages/Report'));
const Login = lazy(() => import('./pages/Login'));
const NotFound = lazy(() => import('./pages/NotFound'));

function RouteFallback() {
  return (
    <div className="flex items-center justify-center py-24 text-ink-muted">
      <Spinner size={20} />
    </div>
  );
}

function AnimatedRoutes() {
  const location = useLocation();
  return (
    <AnimatePresence mode="wait">
      <Suspense fallback={<RouteFallback />}>
        <Routes location={location} key={location.pathname}>
          <Route path="/" element={<PageMotion><Home /></PageMotion>} />
          <Route path="/bulk" element={<PageMotion><Bulk /></PageMotion>} />
          <Route path="/dashboard" element={<PageMotion><Dashboard /></PageMotion>} />
          <Route path="/report" element={<PageMotion><Report /></PageMotion>} />
          <Route path="/login" element={<PageMotion><Login /></PageMotion>} />
          <Route path="*" element={<PageMotion><NotFound /></PageMotion>} />
        </Routes>
      </Suspense>
    </AnimatePresence>
  );
}

function PageMotion({ children }) {
  return (
    <motion.div
      variants={pageVariants}
      initial="initial"
      animate="animate"
      exit="exit"
    >
      {children}
    </motion.div>
  );
}

export default function App() {
  return (
    <PredictionsProvider>
      <div className="relative flex min-h-screen flex-col bg-canvas">
        <Navbar />
        <CommandPalette />
        <Toaster
          theme="dark"
          position="bottom-right"
          toastOptions={{
            style: {
              background: '#1C1C20',
              border: '1px solid rgba(245,245,247,0.14)',
              color: '#F5F5F7',
              fontSize: '13px',
            },
          }}
        />

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
          <AnimatedRoutes />
        </main>

        <footer className="border-t border-hairline px-4 py-5 sm:px-6 lg:px-8">
          <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-2 text-[11px] text-ink-faint sm:flex-row">
            <p>
              Support-Ticket Sentiment Classifier — fine-tuned BERT vs TF-IDF baseline, evaluated
              on GLUE SST-2.
            </p>
            <p className="tabular">API: {API_BASE_URL}</p>
          </div>
        </footer>
      </div>
    </PredictionsProvider>
  );
}

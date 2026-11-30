/**
 * App shell: routing (React Router v6) + the persistent layout.
 *
 * The prediction store wraps the router so session analytics survive
 * navigation between pages.
 */
import { Route, Routes } from 'react-router-dom';
import Navbar from './components/Navbar';
import { PredictionsProvider } from './context/PredictionsContext';
import Bulk from './pages/Bulk';
import Dashboard from './pages/Dashboard';
import Home from './pages/Home';
import Login from './pages/Login';
import NotFound from './pages/NotFound';
import Report from './pages/Report';
import { API_BASE_URL } from './services/api';

export default function App() {
  return (
    <PredictionsProvider>
      <div className="flex min-h-screen flex-col bg-canvas">
        <Navbar />

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/bulk" element={<Bulk />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/report" element={<Report />} />
            <Route path="/login" element={<Login />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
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

/**
 * App shell: routing (React Router v6) + the persistent layout.
 *
 * Layout is a fixed sidebar + a header/content column, the standard SaaS
 * dashboard shape — AppSidebar collapses to its own top bar + drawer below
 * the `lg` breakpoint, so this component does not need separate mobile logic.
 *
 * The prediction store wraps the router so session analytics survive
 * navigation between pages.
 */
import { Route, Routes } from 'react-router-dom';
import AppHeader from './components/AppHeader';
import AppSidebar from './components/AppSidebar';
import { PredictionsProvider } from './context/PredictionsContext';
import Bulk from './pages/Bulk';
import Dashboard from './pages/Dashboard';
import Home from './pages/Home';
import Login from './pages/Login';
import NotFound from './pages/NotFound';
import Report from './pages/Report';

export default function App() {
  return (
    <PredictionsProvider>
      <div className="flex min-h-screen bg-canvas lg:h-screen lg:overflow-hidden">
        <AppSidebar />

        <div className="flex min-w-0 flex-1 flex-col lg:overflow-hidden">
          <AppHeader />

          <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
            <div className="mx-auto w-full max-w-7xl">
              <Routes>
                <Route path="/" element={<Home />} />
                <Route path="/bulk" element={<Bulk />} />
                <Route path="/dashboard" element={<Dashboard />} />
                <Route path="/report" element={<Report />} />
                <Route path="/login" element={<Login />} />
                <Route path="*" element={<NotFound />} />
              </Routes>
            </div>
          </main>
        </div>
      </div>
    </PredictionsProvider>
  );
}

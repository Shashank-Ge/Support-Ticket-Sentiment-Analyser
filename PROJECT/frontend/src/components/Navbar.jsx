/**
 * Top navigation.
 *
 * Chose a top bar over a sidebar: there are only five destinations, and a
 * horizontal bar leaves the full page width for the analyser textarea and the
 * wide chart/table layouts, which is where this app's content actually lives.
 * Collapses to a slide-down menu on tablet and below. The active-link pill
 * slides between destinations via a shared layoutId instead of just swapping
 * background colour, which is what makes the nav read as one physical object.
 */
import { useEffect, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  BarChart3,
  FileText,
  LayoutDashboard,
  LogIn,
  Menu,
  ScanText,
  UploadCloud,
  X,
} from 'lucide-react';
import BackendStatus from './BackendStatus';
import { CommandPaletteTrigger } from './CommandPalette';

const NAV_ITEMS = [
  { to: '/', label: 'Analyzer', icon: ScanText },
  { to: '/bulk', label: 'Bulk', icon: UploadCloud },
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/report', label: 'Report', icon: FileText },
  { to: '/login', label: 'Login', icon: LogIn },
];

export default function Navbar() {
  const [open, setOpen] = useState(false);
  const location = useLocation();

  // Close the mobile menu whenever the route changes.
  useEffect(() => setOpen(false), [location.pathname]);

  return (
    <header className="glass sticky top-0 z-40 border-b">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        {/* Brand */}
        <Link to="/" className="flex shrink-0 items-center gap-3" aria-label="Sentinel home">
          <span className="flex h-9 w-9 items-center justify-center rounded-token bg-gradient-brand shadow-glow-primary">
            <BarChart3 size={18} className="text-white" aria-hidden="true" />
          </span>
          <span className="leading-tight">
            <span className="block font-display text-sm font-semibold tracking-tight text-ink">
              Sentinel
            </span>
            <span className="hidden text-[11px] text-ink-muted sm:block">
              Support-Ticket Sentiment
            </span>
          </span>
        </Link>

        {/* Desktop nav */}
        <nav className="hidden items-center gap-1 lg:flex" aria-label="Main navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
            const isActive = to === '/' ? location.pathname === '/' : location.pathname.startsWith(to);
            return (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className="relative flex items-center gap-2 rounded-token px-3 py-2 text-sm font-medium transition-colors duration-200"
              >
                {isActive ? (
                  <motion.span
                    layoutId="nav-active-pill"
                    className="absolute inset-0 rounded-token bg-brand-primary/15 shadow-[inset_0_0_0_1px_rgba(99,102,241,0.35)]"
                    transition={{ type: 'spring', stiffness: 500, damping: 36 }}
                  />
                ) : null}
                <Icon
                  size={15}
                  className={`relative ${isActive ? 'text-brand-soft' : 'text-ink-muted'}`}
                  aria-hidden="true"
                />
                <span className={`relative ${isActive ? 'text-ink' : 'text-ink-muted'}`}>
                  {label}
                </span>
              </NavLink>
            );
          })}
        </nav>

        <div className="flex items-center gap-3">
          <CommandPaletteTrigger className="hidden sm:inline-flex" />
          <BackendStatus />
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            className="btn-ghost !px-2.5 !py-2 lg:hidden"
            aria-expanded={open}
            aria-label={open ? 'Close menu' : 'Open menu'}
          >
            {open ? <X size={18} aria-hidden="true" /> : <Menu size={18} aria-hidden="true" />}
          </button>
        </div>
      </div>

      {/* Tablet / mobile nav */}
      {open ? (
        <nav
          className="animate-fade-in border-t border-hairline bg-surface px-4 py-3 lg:hidden"
          aria-label="Main navigation"
        >
          <div className="grid gap-1 sm:grid-cols-2">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  [
                    'flex items-center gap-2 rounded-token px-3 py-2 text-sm font-medium transition-all duration-200',
                    isActive
                      ? 'bg-brand-primary/15 text-ink shadow-[inset_0_0_0_1px_rgba(99,102,241,0.3)]'
                      : 'text-ink-muted hover:bg-surface-raised hover:text-ink',
                  ].join(' ')
                }
              >
                <Icon size={15} aria-hidden="true" />
                {label}
              </NavLink>
            ))}
          </div>
        </nav>
      ) : null}
    </header>
  );
}

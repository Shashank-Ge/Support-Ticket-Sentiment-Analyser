/**
 * Primary navigation — fixed-width desktop sidebar, collapsing to a top bar
 * with a slide-down drawer on tablet/mobile.
 *
 * Nav mapping note: the app has four real content routes (Analyzer, Bulk,
 * Dashboard, Report) plus Login. Login is deliberately placed in the bottom
 * account section rather than the primary nav list — it is account/auth
 * surface, not a content destination, which is exactly the distinction the
 * redesign brief itself draws between primary navigation and the bottom
 * sidebar's account area.
 */
import { useEffect, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import {
  BarChart3,
  FileBarChart2,
  LayoutGrid,
  LogIn,
  Menu,
  ScanText,
  UploadCloud,
  X,
} from 'lucide-react';
import BackendStatus from './BackendStatus';
import { getToken } from '../services/api';

const NAV_ITEMS = [
  { to: '/', label: 'Analyze', icon: ScanText, end: true },
  { to: '/bulk', label: 'Bulk Analysis', icon: UploadCloud },
  { to: '/dashboard', label: 'Analytics', icon: LayoutGrid },
  { to: '/report', label: 'Model Evaluation', icon: FileBarChart2 },
];

function linkClass({ isActive }) {
  return [
    'group flex items-center gap-2.5 rounded-token px-3 py-2 text-sm font-medium transition-colors duration-150',
    isActive
      ? 'bg-brand-primary/10 text-navy'
      : 'text-ink-muted hover:bg-surface-raised hover:text-ink',
  ].join(' ');
}

function NavList({ onNavigate }) {
  return (
    <nav className="space-y-0.5" aria-label="Main navigation">
      {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end} className={linkClass} onClick={onNavigate}>
          {({ isActive }) => (
            <>
              {/* Active indicator: a 2px teal bar, not a glow or heavy fill —
                  the brief's "clear active state, subtle hover" read literally. */}
              <span
                aria-hidden="true"
                className={`h-4 w-0.5 shrink-0 rounded-full transition-colors ${
                  isActive ? 'bg-brand-primary' : 'bg-transparent'
                }`}
              />
              <Icon
                size={16}
                className={isActive ? 'text-brand-primary' : 'text-ink-faint group-hover:text-ink-muted'}
                aria-hidden="true"
              />
              {label}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

function BrandMark() {
  return (
    <Link to="/" className="flex items-center gap-2.5" aria-label="Sentiment Intelligence home">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-navy">
        <BarChart3 size={16} className="text-brand-primary" aria-hidden="true" />
      </span>
      <span className="leading-tight">
        <span className="block text-[13px] font-bold tracking-tight text-ink">
          Sentiment Intelligence
        </span>
        <span className="block text-[11px] text-ink-muted">Customer Experience Analytics</span>
      </span>
    </Link>
  );
}

function AccountSection() {
  const signedIn = Boolean(getToken());
  return (
    <div className="space-y-3 border-t border-hairline px-3 pt-3">
      <BackendStatus variant="sidebar" />
      <NavLink
        to="/login"
        className="flex items-center gap-2.5 rounded-token px-3 py-2 text-xs font-medium text-ink-muted transition-colors duration-150 hover:bg-surface-raised hover:text-ink"
      >
        <LogIn size={14} className="text-ink-faint" aria-hidden="true" />
        {signedIn ? 'Signed in · admin' : 'Sign in'}
      </NavLink>
      <p className="px-3 text-[10px] text-ink-faint">v1.0.0 · GLUE SST-2</p>
    </div>
  );
}

export default function AppSidebar() {
  const [open, setOpen] = useState(false);
  const location = useLocation();

  useEffect(() => setOpen(false), [location.pathname]);

  return (
    <>
      {/* ---- Desktop: fixed sidebar ---- */}
      <aside className="hidden h-screen w-60 shrink-0 flex-col border-r border-hairline bg-surface lg:flex">
        <div className="px-4 py-5">
          <BrandMark />
        </div>
        <div className="flex-1 overflow-y-auto px-3">
          <NavList />
        </div>
        <div className="py-3">
          <AccountSection />
        </div>
      </aside>

      {/* ---- Mobile / tablet: top bar + drawer ---- */}
      <header className="sticky top-0 z-40 flex items-center justify-between border-b border-hairline bg-surface px-4 py-3 lg:hidden">
        <BrandMark />
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="btn-ghost !px-2.5 !py-2"
          aria-expanded={open}
          aria-label={open ? 'Close menu' : 'Open menu'}
        >
          {open ? <X size={18} aria-hidden="true" /> : <Menu size={18} aria-hidden="true" />}
        </button>
      </header>
      {open ? (
        <nav
          className="animate-fade-in border-b border-hairline bg-surface px-3 py-3 lg:hidden"
          aria-label="Main navigation"
        >
          <NavList onNavigate={() => setOpen(false)} />
          <div className="mt-2">
            <AccountSection />
          </div>
        </nav>
      ) : null}
    </>
  );
}

// Re-exported so AppHeader can derive the current page's title from the same
// list that defines the nav — one source of truth for route metadata.
export { NAV_ITEMS };

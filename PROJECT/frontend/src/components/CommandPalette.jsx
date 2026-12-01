/**
 * Command palette (⌘K / Ctrl+K) — a power-user shortcut to jump anywhere in
 * the app without touching the mouse. Not a PRD requirement; added because a
 * quick-switcher is the single highest-leverage "this feels like a real
 * product" detail a data console can have (Linear, Raycast, Vercel all ship
 * one), and the five real routes here make a textbook case for it.
 */
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Command } from 'cmdk';
import {
  BarChart3,
  FileText,
  LayoutDashboard,
  LogIn,
  ScanText,
  Search,
  UploadCloud,
} from 'lucide-react';

const DESTINATIONS = [
  { to: '/', label: 'Analyzer', hint: 'Analyze a single ticket', icon: ScanText },
  { to: '/bulk', label: 'Bulk analysis', hint: 'Upload a CSV of tickets', icon: UploadCloud },
  { to: '/dashboard', label: 'Dashboard', hint: 'Session activity + live metrics', icon: LayoutDashboard },
  { to: '/report', label: 'Evaluation report', hint: 'BERT vs TF-IDF, formally', icon: BarChart3 },
  { to: '/login', label: 'Login', hint: 'Demo JWT auth', icon: LogIn },
];

export default function CommandPalette() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    function onKeyDown(e) {
      const isK = e.key?.toLowerCase() === 'k';
      if (isK && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setOpen((v) => !v);
      }
      if (e.key === 'Escape') setOpen(false);
    }
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, []);

  function go(to) {
    navigate(to);
    setOpen(false);
  }

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[100] flex items-start justify-center bg-black/60 px-4 pt-[14vh] backdrop-blur-sm animate-fade-in"
      onClick={() => setOpen(false)}
      role="presentation"
    >
      <Command
        label="Command palette"
        className="w-full max-w-lg overflow-hidden rounded-lg border border-hairline-strong bg-surface-raised shadow-token-lg animate-fade-in-up"
        onClick={(e) => e.stopPropagation()}
        shouldFilter
      >
        <div className="flex items-center gap-2.5 border-b border-hairline px-4 py-3">
          <Search size={15} className="shrink-0 text-ink-faint" aria-hidden="true" />
          <Command.Input
            autoFocus
            placeholder="Jump to a page…"
            className="w-full bg-transparent text-sm text-ink placeholder:text-ink-faint focus:outline-none"
          />
        </div>
        <Command.List className="max-h-80 overflow-y-auto p-2">
          <Command.Empty className="px-3 py-6 text-center text-xs text-ink-muted">
            No matching page.
          </Command.Empty>
          {DESTINATIONS.map(({ to, label, hint, icon: Icon }) => (
            <Command.Item
              key={to}
              value={label}
              onSelect={() => go(to)}
              className="flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-ink data-[selected=true]:bg-brand-primary/15"
            >
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-surface-sunken text-ink-muted">
                <Icon size={14} aria-hidden="true" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">{label}</span>
                <span className="block truncate text-xs text-ink-muted">{hint}</span>
              </span>
            </Command.Item>
          ))}
        </Command.List>
        <div className="flex items-center justify-between border-t border-hairline px-4 py-2.5 text-[11px] text-ink-faint">
          <span>Navigate</span>
          <span className="flex items-center gap-1">
            <kbd className="rounded border border-hairline-strong bg-surface-sunken px-1.5 py-0.5">
              esc
            </kbd>
            to close
          </span>
        </div>
      </Command>
    </div>
  );
}

/** Trigger button shown in the navbar — opens the palette via a synthetic ⌘K. */
export function CommandPaletteTrigger({ className = '' }) {
  function openPalette() {
    document.dispatchEvent(
      new KeyboardEvent('keydown', { key: 'k', metaKey: true, bubbles: true }),
    );
  }

  return (
    <button
      type="button"
      onClick={openPalette}
      className={`inline-flex items-center gap-2 rounded-token border border-hairline bg-surface-sunken px-3 py-1.5 text-xs text-ink-muted transition-colors hover:border-hairline-strong hover:text-ink ${className}`}
      aria-label="Open command palette"
    >
      <Search size={13} aria-hidden="true" />
      <span className="hidden sm:inline">Search</span>
      <kbd className="tabular hidden rounded border border-hairline-strong bg-surface px-1.5 py-0.5 text-[10px] sm:inline">
        ⌘K
      </kbd>
    </button>
  );
}

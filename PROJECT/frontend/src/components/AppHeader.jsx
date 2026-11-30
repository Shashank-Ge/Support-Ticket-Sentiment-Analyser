/**
 * Top header: current page title + a one-line description. Kept restrained
 * per the brief — no duplicate nav, no duplicate backend indicator (that
 * lives once, in the sidebar's bottom account section).
 */
import { useLocation } from 'react-router-dom';

const PAGE_META = {
  '/': {
    title: 'Sentiment Analysis',
    description: 'Understand the emotional direction of customer feedback.',
  },
  '/bulk': {
    title: 'Bulk Analysis',
    description: 'Classify a CSV of tickets in a single pass.',
  },
  '/dashboard': {
    title: 'Analytics Overview',
    description: 'Monitor customer sentiment and model performance.',
  },
  '/report': {
    title: 'Model Evaluation',
    description: 'Comparative performance analysis of BERT and TF-IDF.',
  },
  '/login': {
    title: 'Account',
    description: 'Authenticate against the API to obtain a bearer token.',
  },
};

export default function AppHeader() {
  const { pathname } = useLocation();
  const meta = PAGE_META[pathname] ?? { title: 'Not found', description: '' };

  return (
    <header className="hidden border-b border-hairline bg-surface px-6 py-4 lg:block">
      <h1 className="text-base font-semibold tracking-tight text-ink">{meta.title}</h1>
      {meta.description ? (
        <p className="mt-0.5 text-[13px] text-ink-muted">{meta.description}</p>
      ) : null}
    </header>
  );
}

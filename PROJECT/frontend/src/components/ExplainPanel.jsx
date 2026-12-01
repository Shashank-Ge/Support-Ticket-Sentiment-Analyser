/**
 * "Why this result?" panel — PRD stretch goal S1 (attention) and S2 (LIME).
 *
 * Collapsed by default under a ResultCard: explanations are genuinely useful
 * but cost something real to compute (LIME reruns inference ~200 times), so
 * nothing fires until the user actually asks for it. Each tab fetches and
 * caches independently, so switching back and forth never re-requests.
 *
 * Attention is BERT-only (TF-IDF has no attention mechanism); LIME works for
 * either model, since it only needs predict_proba. Showing both, not just
 * one, is the point — see backend/explain.py's module docstring for why they
 * measure genuinely different things.
 */
import { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { AlertTriangle, Brain, ChevronDown, Sparkles } from 'lucide-react';
import { Spinner } from './ui';
import { EASE } from '../lib/motion';
import { explainAttention, explainLime } from '../services/api';

const TABS = [
  { id: 'attention', label: 'Attention', icon: Brain, bertOnly: true },
  { id: 'lime', label: 'LIME', icon: Sparkles, bertOnly: false },
];

export default function ExplainPanel({ text, label, modelUsed }) {
  const [open, setOpen] = useState(false);
  const [activeTab, setActiveTab] = useState(modelUsed === 'bert' ? 'attention' : 'lime');
  // Cache per tab so re-opening or switching back never re-fetches:
  // { attention: {status, data|error}, lime: {...} }
  const [cache, setCache] = useState({});

  const availableTabs = TABS.filter((t) => !t.bertOnly || modelUsed === 'bert');

  async function loadTab(tabId) {
    const existing = cache[tabId];
    if (existing && existing.status !== 'error') return;

    setCache((c) => ({ ...c, [tabId]: { status: 'loading' } }));
    try {
      const data =
        tabId === 'attention' ? await explainAttention(text) : await explainLime(text, modelUsed);
      setCache((c) => ({ ...c, [tabId]: { status: 'done', data } }));
    } catch (err) {
      setCache((c) => ({ ...c, [tabId]: { status: 'error', message: err.message } }));
    }
  }

  function handleOpen() {
    const next = !open;
    setOpen(next);
    if (next) loadTab(activeTab);
  }

  function handleTabClick(tabId) {
    setActiveTab(tabId);
    loadTab(tabId);
  }

  if (!text) return null;

  return (
    <div className="mt-4 border-t border-hairline pt-4">
      <button
        type="button"
        onClick={handleOpen}
        className="flex w-full items-center justify-between text-left text-xs font-semibold text-ink-muted transition-colors hover:text-ink"
        aria-expanded={open}
      >
        <span className="inline-flex items-center gap-1.5">
          <Sparkles size={13} className="text-brand-soft" aria-hidden="true" />
          Why this result?
        </span>
        <ChevronDown
          size={14}
          className={`transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>

      <AnimatePresence initial={false}>
        {open ? (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.25, ease: EASE }}
            className="overflow-hidden"
          >
            <div className="mt-3">
              {availableTabs.length > 1 ? (
                <div className="mb-3 flex gap-1.5">
                  {availableTabs.map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => handleTabClick(t.id)}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                        activeTab === t.id
                          ? 'border-brand-primary/40 bg-brand-primary/15 text-brand-soft'
                          : 'border-hairline bg-surface-sunken text-ink-muted hover:text-ink'
                      }`}
                    >
                      <t.icon size={12} aria-hidden="true" />
                      {t.label}
                    </button>
                  ))}
                </div>
              ) : null}

              <ExplainTabContent
                tab={activeTab}
                state={cache[activeTab]}
                label={label}
                onRetry={() => loadTab(activeTab)}
              />
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}

function ExplainTabContent({ tab, state, label, onRetry }) {
  if (!state || state.status === 'loading') {
    return (
      <p className="flex items-center gap-2 text-xs text-ink-muted">
        <Spinner size={13} />
        {tab === 'lime'
          ? 'Perturbing the input and refitting a local explanation… (~200 extra inference passes, a few seconds)'
          : 'Reading the attention layer…'}
      </p>
    );
  }

  if (state.status === 'error') {
    return (
      <p className="flex items-start gap-2 text-xs leading-relaxed text-sentiment-negative">
        <AlertTriangle size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
        <span>
          {state.message}{' '}
          <button type="button" onClick={onRetry} className="font-semibold underline underline-offset-2">
            Retry
          </button>
        </span>
      </p>
    );
  }

  if (tab === 'attention') return <AttentionView tokens={state.data.tokens} />;
  return <LimeView features={state.data.top_features} label={label} />;
}

/** Highlights each WordPiece token by how much the [CLS] position attended to it. */
function AttentionView({ tokens }) {
  if (!tokens?.length) return <p className="text-xs text-ink-muted">No tokens returned.</p>;

  return (
    <div>
      <p className="mb-2.5 text-[11px] leading-relaxed text-ink-faint">
        Darker highlight = more attention from BERT's final layer toward that token when forming
        its decision. A heuristic, not proof of causal importance — see the LIME tab for a
        measurement of what the prediction actually does when a word is removed.
      </p>
      <div className="rounded-token border border-hairline bg-surface-sunken p-3 text-sm leading-[2]">
        {tokens.map((t, i) => (
          <AttentionToken key={i} token={t.token} weight={t.weight} />
        ))}
      </div>
    </div>
  );
}

function AttentionToken({ token, weight }) {
  const isSpecial = token === '[CLS]' || token === '[SEP]';
  const isSubword = token.startsWith('##');
  const display = isSubword ? token.slice(2) : token;

  if (isSpecial) {
    return (
      <span className="mx-0.5 rounded border border-hairline-strong px-1 py-0.5 text-[10px] font-medium text-ink-faint">
        {token}
      </span>
    );
  }

  return (
    <span
      className="rounded px-0.5 py-0.5 text-ink"
      style={{
        marginLeft: isSubword ? 0 : '0.2rem',
        // Brand indigo tint scaled by attention weight (0-1). Inline style
        // because the opacity is a continuous value, not one of a fixed set
        // of Tailwind classes.
        backgroundColor: `rgba(99, 102, 241, ${0.08 + weight * 0.55})`,
      }}
      title={`attention weight: ${weight.toFixed(3)}`}
    >
      {display}
    </span>
  );
}

/** Top contributing words, as signed bars relative to the predicted label. */
function LimeView({ features, label }) {
  if (!features?.length) return <p className="text-xs text-ink-muted">No features returned.</p>;

  const maxAbs = Math.max(...features.map((f) => Math.abs(f.weight)), 1e-6);
  const supportColor = label === 'Positive' ? 'positive' : 'negative';
  const opposeColor = label === 'Positive' ? 'negative' : 'positive';

  return (
    <div>
      <p className="mb-2.5 text-[11px] leading-relaxed text-ink-faint">
        Each word's real, measured effect: the model was re-run with that word perturbed out, and
        the bar shows how much the prediction moved.{' '}
        <span className="font-medium text-ink-muted">Longer bar = bigger effect.</span>
      </p>
      <ul className="space-y-1.5">
        {features.map((f, i) => {
          const supports = f.weight >= 0;
          const tone = supports ? supportColor : opposeColor;
          const widthPct = (Math.abs(f.weight) / maxAbs) * 100;
          return (
            <li key={i} className="flex items-center gap-2.5">
              <span className="w-24 shrink-0 truncate text-xs font-medium text-ink" title={f.word}>
                {f.word}
              </span>
              <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-sunken">
                <div
                  className={`h-full rounded-full ${
                    tone === 'positive' ? 'bg-sentiment-positive' : 'bg-sentiment-negative'
                  }`}
                  style={{ width: `${widthPct}%` }}
                />
              </div>
              <span className="tabular w-14 shrink-0 text-right text-[11px] text-ink-faint">
                {supports ? 'toward' : 'against'}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

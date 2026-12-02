/**
 * Model selector (PRD 9.2 F2).
 *
 * A segmented control rather than a <select>: there are only three options,
 * all are visible at once, and it reads as a deliberate product control.
 * A real radiogroup underneath, so it is keyboard- and screen-reader-navigable.
 * The active pill slides between options via a shared layoutId rather than
 * just swapping background colour.
 */
import { motion } from 'framer-motion';

const OPTIONS = [
  { value: 'bert', label: 'BERT', hint: 'Fine-tuned transformer — highest accuracy' },
  { value: 'tfidf', label: 'TF-IDF', hint: 'Linear baseline — fastest' },
  { value: 'both', label: 'Both', hint: 'Run both and compare side by side' },
];

export default function ModelSelector({ value, onChange, disabled = false, allowBoth = true }) {
  const options = allowBoth ? OPTIONS : OPTIONS.filter((o) => o.value !== 'both');
  const active = options.find((o) => o.value === value) ?? options[0];

  return (
    <div>
      <span className="label" id="model-selector-label">
        Model
      </span>
      <div
        role="radiogroup"
        aria-labelledby="model-selector-label"
        className="inline-flex w-full rounded-token border border-hairline bg-surface-sunken p-1 sm:w-auto"
      >
        {options.map((opt) => {
          const isActive = opt.value === value;
          return (
            <button
              key={opt.value}
              type="button"
              role="radio"
              aria-checked={isActive}
              disabled={disabled}
              onClick={() => onChange(opt.value)}
              title={opt.hint}
              className={[
                'relative flex-1 rounded-[0.5rem] px-4 py-2 text-sm font-semibold transition-colors duration-200 sm:flex-none',
                'disabled:cursor-not-allowed disabled:opacity-50',
                isActive ? 'text-white' : 'text-ink-muted hover:text-ink',
              ].join(' ')}
            >
              {isActive ? (
                <motion.span
                  layoutId="model-selector-pill"
                  className="absolute inset-0 rounded-[0.5rem] bg-brand-primary shadow-token"
                  transition={{ type: 'spring', stiffness: 500, damping: 34 }}
                />
              ) : null}
              <span className="relative">{opt.label}</span>
            </button>
          );
        })}
      </div>
      <p className="mt-2 text-xs text-ink-muted">{active.hint}</p>
    </div>
  );
}

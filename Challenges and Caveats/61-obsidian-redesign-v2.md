# Caveat 61 — "Obsidian" frontend redesign v2, after the light-theme revert

**Severity:** Informational
**Hit at:** Revisiting the frontend after caveat 57's "Enterprise Intelligence" redesign was reverted
**Status:** Shipped

## Context

Caveat 57 documented a full light-theme (Navy/Teal/White) redesign that was
then reverted — explicit feedback was that the light palette did not look
good. That revert restored the original dark Indigo/Navy theme (the PRD's
literal section 9.3 tokens) and the top navbar layout. This entry documents
the second attempt: staying dark, but no longer treating the PRD's literal
hex values as the ceiling of what "done" looks like.

## What changed

The whole visual layer is new — `design/tokens.js` is the only file that
defines colour, and everything else (Tailwind config, every component)
already routed through it, so this was a systemic change, not a
component-by-component reskin:

- **Palette ("Obsidian"):** replaced the PRD's navy-blue base (`#0F172A`)
  with a neutral near-black (`#0A0A0C`) so depth reads from elevation and
  hairlines rather than a blue colour cast. Sentiment and model-comparison
  colours were re-picked and **run through the project's own CVD validator**
  (`node validate_palette.js`) rather than reused as-is: emerald `#059669` /
  rose `#F43F5E` for positive/negative (ΔE 8.3 deutan — passes at the
  secondary-encoding floor, same as before), teal `#0D9488` / amber `#D97706`
  for the BERT/TF-IDF comparison pair (ΔE 12.5 protan — clean pass).
- **Typography:** added Space Grotesk for display headings and JetBrains
  Mono for all tabular/numeric figures, alongside the existing Inter for body
  text — three purposeful typefaces instead of one doing every job.
- **Motion:** added `framer-motion` — route transitions, a staggered
  entrance for stat-tile grids, a sliding active-link pill in the navbar and
  the model selector (shared `layoutId`, not just a colour swap), an
  animated confidence-bar fill, and count-up animation on headline numbers
  (`hooks/useCountUp.js`). Every animation respects `prefers-reduced-motion`
  (`useReducedMotion`, plus the existing CSS media-query override).
- **New surface-level pieces:** a command palette (`cmdk`, ⌘K) for jumping
  between the five routes without the mouse; toasts (`sonner`) for bulk-export
  and login feedback; a decorative ambient gradient-mesh background
  (`GradientMesh.jsx`) behind the Home and Login heroes.
- **Performance:** routes beyond Home are now `React.lazy`-loaded. Recharts
  alone is ~360KB, and it (plus the CSV parser, the explain-panel code) was
  previously in the single initial bundle whether or not the visitor ever
  left the analyzer page. The initial JS chunk dropped from 994KB to 516KB
  minified (170KB gzipped) with no behaviour change.

## What was deliberately kept unchanged

The entire business-logic layer — `services/api.js`, `context/
PredictionsContext.jsx`, `hooks/useMetrics.js`, the `lib/` helpers, and every
data-fetching/state-management decision in each page — is untouched. This was
a visual and interaction-polish pass on a component tree whose behaviour was
already correct and already covered by the existing Vitest suite (28 tests),
not a rewrite. The suite was run after every structural change and stayed
green throughout; two tests' DOM assertions (`.bg-sentiment-positive` /
`.bg-sentiment-negative` on the confidence bar) were specifically preserved
by keeping those exact utility classes on that element even as the rest of
`ResultCard`'s markup changed.

## What I learned

**"Pick your own palette" is a much larger design obligation than "keep the
PRD's palette," and skipping the validator here would have been the same
mistake caveat 57 warned about avoiding under time pressure — except self-
inflicted instead of deadline-inflicted.** The PRD's original green/red/
indigo tokens came with no stated CVD justification; re-deriving the palette
from scratch meant that justification had to be built this time, which is
exactly what the `validate_palette.js` step in the project's own dataviz
skill exists for. Changing the aesthetic is not license to change the
accessibility bar.

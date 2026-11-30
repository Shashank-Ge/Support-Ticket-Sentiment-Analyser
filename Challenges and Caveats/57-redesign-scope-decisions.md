# Caveat 57 — the UI redesign implemented the token/layout system fully, and deliberately scoped out new dependencies

**Impact:** Low — a deliberate, stated tradeoff under a hard deadline, not an
oversight
**Status:** Honest, not hidden

## What was asked for

A full "Enterprise Intelligence" visual transformation (Navy/Teal/White
palette, Inter + JetBrains Mono, sidebar layout, Linear/Stripe-grade polish)
across every page, including several new dependencies: Motion for React
(animations), react-hot-toast, react-dropzone, react-error-boundary, and
optionally @tanstack/react-table.

## What was actually implemented

Everything in the request that could be done by changing the **token layer**
rather than every component individually -- which, because this codebase
already routed 100% of its styling through semantic Tailwind classes backed
by one `tokens.js` file (no hardcoded hex anywhere in JSX), meant the entire
palette, typography, and shadow-language transformation was a four-file edit
(`tokens.js`, `tailwind.config.js`, `index.css`, `index.html`) rather than a
rewrite of every page. On top of that: a new sidebar + header layout
replacing the top navbar, and a page-by-page polish pass (JetBrains Mono on
numeric/technical fields, a password visibility toggle, updated
explainability highlight colours).

## What was deliberately not done, and why

**No new dependencies were installed.** The existing drag-drop CSV upload,
inline error/empty states, and the results table all already work and are
covered by the project's test suite. Swapping them for react-dropzone,
react-hot-toast, and @tanstack/react-table under a ~2-hour remaining budget
would have meant rewriting tested, working interaction logic for the sake of
library parity with the brief's suggestion list -- which the brief's own
rule 17 ("install only dependencies that provide clear value... do not
install every suggested dependency automatically") and rule 19 ("DO NOT
SACRIFICE FUNCTIONALITY FOR VISUAL APPEARANCE") both argue against. The
existing CSS-transition-based animations (fade-in, hover states) were kept
rather than introducing Motion for React, for the same reason -- they already
satisfy the brief's own "subtle, 150-250ms, no bounce" animation rules.

**The nav structure isn't a literal 1:1 match to the brief.** The brief
specifies 5 sidebar items (Overview, Analyze, Bulk Analysis, Analytics,
Model Evaluation); this app has 4 real content routes plus Login. Rather than
invent a fake "Overview" destination (which the brief itself explicitly
forbids -- "do not create broken navigation destinations"), the sidebar maps
4 items to the 4 real pages and places Login in the bottom account section,
matching the brief's own separate instruction for where account/auth
information belongs.

## What I learned

**A codebase's existing discipline determines how much a late-stage request
like this one actually costs.** This redesign was tractable within the
remaining time specifically because the original build already enforced "no
hardcoded colours, everything through tokens" -- a constraint that looked
like pure code-quality hygiene when it was written, and turned out to be the
entire reason a full visual identity change was a token-file edit instead of
a touch-every-component rewrite.

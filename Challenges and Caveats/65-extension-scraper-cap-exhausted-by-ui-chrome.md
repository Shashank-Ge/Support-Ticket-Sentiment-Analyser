# Caveat 65 — The extension's scrape cap was being exhausted by checkout/legal UI text before it ever reached reviews

**Impact:** High (extension was producing results with no connection to the page's actual reviews)
**Status:** Partially fixed (scraper ranking rewritten); a residual gap remains and is honestly attributed below

## What happened

A user pointed the Chrome extension at a real Amazon product page rated **4.5 out of 5
stars** and the extension reported only **23% positive** — a result with no plausible
connection to a near-universally-liked product. This was investigated empirically, not
guessed at: a real, publicly accessible, high-rated Amazon listing (AmazonBasics 48-Pack
AA batteries, **4.7 out of 5 stars**, ~965k ratings) was loaded with Playwright and the
*exact* `scanPageForReviewLikeText()` from `extension/scraper.js` was injected and run
against its real DOM, the same technique `content/video/record_extension.py` already
uses for this extension.

## Why it happened

`scraper.js`'s heuristic takes any `p`/`div`/`span`/`li` with 30–1000 trimmed characters
(excluding nav/header/footer/etc. subtrees, deduped), capped at the **first 60 matches
in DOM order**. On a real, content-heavy product page, that cap never reached the
review section at all. The first 60 matches on the test page were pricing tables,
quantity pickers, shipping/return legal text, gift-option boilerplate, "secure
transaction" notices, and wishlist error strings — **zero of the 60 were review
content**. Classifying exactly that set of 60 via the live `/api/v1/batch` endpoint
(model `bert`) returned **25.0% positive (15/60)** — almost exactly the user's reported
23%, confirming this as the primary cause, not a guess.

A second question was whether the model itself is also part of the problem. Full
individual review cards (reviewer name/date/stars/"Verified Purchase") were gated
behind a sign-in wall during automated testing, but the page's "Customers say" AI
summary section still quoted 18 genuine, verbatim customer-review excerpts. Classifying
those 18 separately gave **38.9% positive (7/18)** — still far below what a 4.7-star
rating implies. Several were plainly-worded, hedged, feature-describing sentences
("Great price and they do work, but I notice... they die quicker than the name
brand...") that the model called Negative on the strength of a trailing clause — the
exact domain-mismatch failure mode documented in **Caveat 51**. So the problem is real
on both axes: almost entirely scraping noise (0/60 real reviews at baseline), with a
secondary, genuine contribution from the model's known weakness on hedged, non-emotive
review prose.

## The fix, and two dead ends found along the way

`extension/scraper.js` keeps the same base filters (tag, length, excluded-ancestor/
descendant, dedup) and the same cap of 60, but no longer takes a naive DOM-order
prefix. Two generic, non-site-specific refinements were tried, tested against the real
page, and **rejected** when they backfired — reporting them matters as much as the fix
that was kept:

1. **Scoring by raw sibling-cluster size** (how many near-identical siblings — same
   parent, tag, class — a candidate belongs to) successfully pulled real review text
   into the result on the Amazon page, but badly **regressed prose pages**: re-run
   against a Wikipedia article, the entire top 60 became citation/footnote `<li>`
   entries, because a several-hundred-item reference list is *also* a tight sibling
   cluster and its sheer size swamped the smaller-but-earlier article paragraphs.
   Verified empirically (0 of 60 were article prose) and reverted.
2. **A bonus for sitting near star-rating text** ("4 out of 5 stars", star glyphs)
   sounded like a strong, generic "this is a review" signal, but re-tested against the
   live Amazon page it mostly fired on **sponsored "related products" carousel
   cards** — an ordinary shelf-of-products UI pattern shows a star rating next to
   *every* item, not just genuine reviews — and pulled unrelated product ads into the
   result (0 of the resulting 60 were genuine review quotes, down from a prior run's
   partial success). Dropped for being empirically unreliable, not for being
   Amazon-specific (it wasn't).

What was kept: **binary sibling clustering** — does a candidate belong to a run of 2+
near-identical siblings, yes/no — plus a cheap pre-filter dropping candidates shaped
like UI chrome (mostly non-letter characters, e.g. pricing tables/JSON blobs, or an
unresolved template placeholder like `${...}`/`%foo%`). DOM order is the tiebreaker
within each score tier, which is what keeps this safe on prose pages: a page's lead
content precedes its footnotes/citations in DOM order, so once isolated one-off chrome
is deprioritized below any clustered content, ties among clustered content still
resolve in the page's own natural reading order. No Amazon selectors, class names, or
site-specific logic were added anywhere.

## Result after the fix

Re-running the *actual* production `scraper.js` live against the same Amazon page:
**41.7% positive (25/60)**, up from the pre-fix **25.0% (15/60)** — real review-quote
excerpts now appear among the scraped candidates (13 of 60, versus 0 of 60 before),
alongside product description bullets and aggregated "customers mention X, N positive /
M negative" summary sentences, instead of a result made entirely of checkout/legal
chrome. A second real Wikipedia-article run confirmed no regression: the top 60 is
still ordinary lead-article prose, not citations.

## Why a gap to the 4.7-star rating still remains (honest, not papered over)

41.7% is a real, meaningful improvement but still well short of what a 4.7-star rating
would suggest. Two things remain, independently confirmed above:

1. **Residual scraping noise.** Legal/shipping/certification boilerplate also renders
   as repeated sibling blocks (e.g. multiple "Nordic Swan Ecolabel"/"Manufacturing
   practices" certification blurbs), so binary clustering alone doesn't fully separate
   "a list of UGC entries" from "a list of anything else that happens to repeat." A
   fully generic heuristic cannot perfectly distinguish these by structure alone
   without peeking at content in a site-specific way, which was deliberately avoided.
2. **Genuine model domain mismatch (Caveat 51).** The 18 verified-genuine review quotes
   classified at only 38.9% positive against a 4.7-star rating — not a scraping
   problem. This is the SST-2-trained model under-reading plainly-worded, hedged,
   feature-describing positive reviews, exactly as Caveat 51 predicts. No scraper
   change fixes this; it is a model limitation, stated honestly rather than claimed
   fixed.

## What I learned

A generic heuristic's failure mode is invisible until it meets a real page with a lot
of *other* paragraph-shaped content competing for the same budget — and a fix that
looks right from one real page can break on another real page in a different genre.
Both of the refinements dropped here were individually plausible, generic, and
non-site-specific in design, and both still failed in practice until tested against a
second real page type. The lesson generalizes past this one scraper: a heuristic should
be validated against more than one representative real page before being trusted, and
"generic" is a design property, not a guarantee of correctness — it still has to be
checked, not just argued for.

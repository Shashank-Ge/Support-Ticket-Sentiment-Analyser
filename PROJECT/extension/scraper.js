/**
 * Page-context scraper, injected on demand via chrome.scripting.executeScript
 * (never a persistent content script -- it only runs when the user clicks
 * "Scan this page" in the popup).
 *
 * `scanPageForReviewLikeText` is referenced by name as the `func` passed to
 * executeScript (see popup.js), so it must stay a free-standing, serializable
 * function with no closures over anything outside itself.
 *
 * Heuristic: any p/div/span/li whose own trimmed text is 30-1000 characters,
 * skipping nav/header/footer/script/style/noscript subtrees, deduped by exact
 * text. This is a generic "review-like text" filter, not a site-specific
 * scraper -- it is meant to work reasonably on product review pages, forums,
 * article prose, etc.
 *
 * "Inside" an excluded tag is checked both ways: a candidate is skipped if
 * an ANCESTOR is nav/header/footer/script/style/noscript (the obvious case),
 * and also if a DESCENDANT is one of those tags -- real pages (Wikipedia's
 * Vector skin among them) often wrap a <nav> in a plain <div>, and without
 * the descendant check that wrapper div's own .textContent would silently
 * absorb the whole navigation menu's text as if it were a candidate itself.
 *
 * RANKING (added after real-world testing against a live Amazon product
 * page turned up a serious bug -- see Challenges and Caveats/65 for the
 * full writeup, including the two dead ends below): a content-heavy
 * e-commerce page can easily have hundreds of 30-1000 char p/div/span/li
 * matches before the DOM even reaches the review section -- buy-box
 * pricing, shipping/returns legal text, gift options, "secure transaction"
 * boilerplate, etc. Taking the first CAP matches in raw DOM order meant
 * that chrome, not reviews, filled the entire 60-item cap on the real test
 * page, and 100% of what got classified was non-review text.
 *
 * The fix keeps the cap (still needed -- a very long page can have hundreds
 * of valid matches) but SCORES candidates instead of taking a naive
 * DOM-order prefix, on one generic, non-site-specific signal:
 *
 *   Sibling clustering (binary, not magnitude): does this element belong to
 *   a run of 2+ near-identical siblings (same parent, same tag, same
 *   class)? A one-off legal notice or buy-box widget renders alone;
 *   review/comment entries, product bullets, and a long article's own
 *   paragraphs all render as part of such a run.
 *
 * Two refinements that sounded reasonable were tried against the real test
 * page and empirically backfired, so they were deliberately left out:
 *
 *   - Weighting by cluster SIZE (not just membership) pulled real review
 *     text into the result, but badly regressed prose pages like Wikipedia
 *     articles: a several-hundred-item reference/citation list is *also* a
 *     tight sibling cluster, and its raw size swamped the (smaller, but
 *     earlier) article paragraphs for the CAP slots. Binary clustering
 *     avoids this: it still deprioritizes isolated one-off chrome below any
 *     clustered content, without letting one giant list outrank every other
 *     clustered list purely by size.
 *   - A bonus for sitting near star-rating text ("4 out of 5 stars", star
 *     glyphs) sounded like a strong, generic "this is a review" signal, but
 *     on the real Amazon page it mostly fired on sponsored "related
 *     products" carousel cards -- a completely ordinary shelf-of-products
 *     UI pattern shows a star rating next to *every* item, not just actual
 *     reviews -- which pulled unrelated product ads into the result instead
 *     of suppressing them. Dropped for being unreliable on real pages, not
 *     merely because it was Amazon-specific (it isn't).
 *
 * DOM order remains the tiebreaker within each score tier, which is what
 * keeps this safe for non-review pages (prose articles, forums): the lead
 * content of a page overwhelmingly precedes its footnotes/citations/footer
 * links in DOM order, so once isolated chrome is deprioritized, ties within
 * "clustered content" still resolve in the page's own natural reading order.
 *
 * A second, cheap filter runs before scoring: candidates that are either
 * mostly non-letter characters (pricing tables, quantity pickers, raw JSON
 * blobs) or contain an unresolved template placeholder ("${...}", "%foo%")
 * are dropped outright -- these are UI chrome shapes, not prose, on any
 * JS-heavy site, not just Amazon.
 *
 * None of this is Amazon-specific or tied to any other single site's
 * markup -- no class names or selectors from any particular site are
 * referenced anywhere below.
 */
function scanPageForReviewLikeText() {
  const EXCLUDED_SELECTOR = "nav, header, footer, script, style, noscript";
  const CANDIDATE_TAGS = ["p", "div", "span", "li"];
  const MIN_LEN = 30;
  const MAX_LEN = 1000;
  const CAP = 60;
  const MIN_LETTER_RATIO = 0.6;
  const TEMPLATE_ARTIFACT_RE = /\$\{|%[A-Za-z]\w*%/;

  function letterRatio(text) {
    let letters = 0;
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if ((ch >= "a" && ch <= "z") || (ch >= "A" && ch <= "Z") || ch === " ") {
        letters++;
      }
    }
    return text.length ? letters / text.length : 0;
  }

  function looksLikeUiChrome(text) {
    return TEMPLATE_ARTIFACT_RE.test(text) || letterRatio(text) < MIN_LETTER_RATIO;
  }

  // Sibling-cluster signature: same parent element + same tag + same class
  // list. Scoped to the parent (via a per-page counter, not the class name
  // alone) so that two unrelated one-off elements that both happen to lack
  // a class don't get mistaken for a repeated list.
  let nextParentId = 1;
  const parentIds = new WeakMap();
  function siblingSignature(el) {
    const parent = el.parentElement;
    const parentId = parent ? (parentIds.get(parent) || (parentIds.set(parent, nextParentId), nextParentId++)) : 0;
    return `${parentId}|${el.tagName}.${(el.className || "").toString().trim()}`;
  }

  const seen = new Set();
  const rawCandidates = [];
  const clusterSizes = new Map();

  const elements = document.querySelectorAll(CANDIDATE_TAGS.join(","));
  let domOrder = 0;
  for (const el of elements) {
    const text = (el.textContent || "").trim().replace(/\s+/g, " ");
    if (text.length < MIN_LEN || text.length > MAX_LEN) continue;
    if (seen.has(text)) continue;
    if (el.closest(EXCLUDED_SELECTOR)) continue;
    if (el.querySelector(EXCLUDED_SELECTOR)) continue;
    if (looksLikeUiChrome(text)) continue;

    seen.add(text);
    const sig = siblingSignature(el);
    clusterSizes.set(sig, (clusterSizes.get(sig) || 0) + 1);
    rawCandidates.push({ text, sig, domOrder: domOrder++ });
  }

  if (rawCandidates.length > CAP) {
    // Only worth ranking once there's more than CAP to choose from --
    // below that everything is kept anyway and order doesn't matter.
    // Binary membership in a sibling cluster (>=2) is the only score
    // component -- see the big comment above for why a bonus proportional
    // to cluster size, and a nearby-star-rating bonus, were both tried and
    // dropped after real-page testing.
    for (const c of rawCandidates) {
      c.score = clusterSizes.get(c.sig) >= 2 ? 1 : 0;
    }
    rawCandidates.sort((a, b) => (b.score !== a.score ? b.score - a.score : a.domOrder - b.domOrder));
  }

  return rawCandidates.slice(0, CAP).map((c) => c.text);
}

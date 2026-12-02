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
 * full writeup): a content-heavy e-commerce page can easily have hundreds
 * of 30-1000 char p/div/span/li matches before the DOM even reaches the
 * review section -- buy-box pricing, shipping/returns legal text, gift
 * options, "secure transaction" boilerplate, etc. Taking the first CAP
 * matches in raw DOM order meant that chrome, not reviews, filled the
 * entire 60-item cap on a real test page, and 100% of what got classified
 * was non-review text. The fix keeps the cap (still needed -- a very long
 * page can have hundreds of valid matches) but SCORES candidates instead of
 * taking a naive DOM-order prefix, using two generic, non-site-specific
 * signals before truncating to CAP:
 *
 *   1. Sibling-cluster size: real review/comment lists render as a run of
 *      near-identical siblings (same parent, same tag, same class) repeated
 *      many times; a one-off legal notice or buy-box widget does not. This
 *      is the single strongest signal and is what pulled real review text
 *      into the result on the Amazon test page for the first time.
 *   2. Nearby star-rating text: a review/comment entry is very often
 *      rendered right next to a rating readout ("4 out of 5 stars",
 *      "4.5/5", star glyphs); a product blurb or legal notice almost never
 *      is. Checked on the candidate and a couple of ancestor levels.
 *
 * A third, cheap filter runs before scoring: candidates that are either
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
  // "4 out of 5 stars", "4.5/5", "4.5 out of 5", star glyphs, etc.
  const STAR_RATING_RE = /\b[0-5](?:\.\d)?\s*(?:\/\s*5\b|out of\s*5\b)|[★☆]/i;
  const RATING_PROXIMITY_HOPS = 2; // self + this many ancestor levels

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

  function hasNearbyRatingSignal(el) {
    let node = el;
    for (let hop = 0; hop <= RATING_PROXIMITY_HOPS && node; hop++) {
      if (STAR_RATING_RE.test(node.textContent || "")) return true;
      node = node.parentElement;
    }
    return false;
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
    rawCandidates.push({
      text,
      sig,
      domOrder: domOrder++,
      ratingSignal: hasNearbyRatingSignal(el),
    });
  }

  if (rawCandidates.length > CAP) {
    // Only worth ranking once there's more than CAP to choose from --
    // below that everything is kept anyway and order doesn't matter.
    for (const c of rawCandidates) {
      // The rating-proximity bonus dominates (reviews/comments rendered
      // next to a star readout are about as strong a signal as this
      // heuristic can get); sibling-cluster size is the tiebreaker that
      // separates "a list of UGC entries" from "a one-off blurb" when no
      // rating text is nearby.
      c.score = (c.ratingSignal ? 1000 : 0) + clusterSizes.get(c.sig);
    }
    rawCandidates.sort((a, b) => (b.score !== a.score ? b.score - a.score : a.domOrder - b.domOrder));
  }

  return rawCandidates.slice(0, CAP).map((c) => c.text);
}

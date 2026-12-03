"""Theme extraction for the Insights report (CSV/bulk -> issues -> a 2x2
priority grid -> appreciation points).

Pure functions, no FastAPI/pydantic here on purpose: this module is the
deterministic, free, always-available half of the Insights feature (see
backend/llm_polish.py for the optional AI-polish half). It never calls the
network and never raises for a "nothing to report" batch -- it degrades to
an empty list, which the caller (backend/routers/insights.py) turns into an
explicit "nothing flagged" message rather than a blank panel.

Clustering approach: cluster each label's texts by pairwise TF-IDF cosine
similarity (union-find over a similarity threshold) for batches small enough
for that to be cheap, and fall back to MiniBatchKMeans for very large ones
(see SIMILARITY_CLUSTER_MAX_DOCS) so a CSV of thousands of rows doesn't
blow up memory computing an all-pairs similarity matrix. Either way:
  - unlike "assign each doc to its own top term" (which fragments into one
    theme per ticket the instant two tickets phrase the same complaint with
    different leading words), two tickets end up in the same theme whenever
    they actually share meaningful vocabulary -- which is the definition of
    "same root cause" this feature needs;
  - the theme's label is the term with the highest total TF-IDF weight
    *within that cluster*, so "why is this ticket in this theme" stays
    directly inspectable, matching the explainability bar the project
    already holds itself to with LIME/attention (see backend/explain.py).

Priority model: every negative theme is scored on two INDEPENDENT axes --
`critical` (how much it matters: fraud, data loss, security, or simply a
pattern repeated by a real share of customers) and `urgent` (how much it
can't wait: an active outage, nobody logging in, no response from support).
Crossing them gives the four quadrants a support team actually triages by:
critical+urgent needs a page tonight; critical-not-urgent is real but can go
in next sprint; urgent-but-minor is "someone's blocked, help them"; and
low-priority is everything else worth knowing about but not acting on today.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from sklearn.cluster import MiniBatchKMeans
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

_WORD_RE = re.compile(r"[a-zA-Z']+")
_SENTENCE_SPLIT_RE = re.compile(r"[.!?]+")
_STOP_WORDS = frozenset(ENGLISH_STOP_WORDS)


def _stem(word: str) -> str:
    """Crude suffix-stripping, deliberately not a real Porter stemmer.

    Good enough (and no new dependency) for its one job: making "crash",
    "crashed", "crashes" and "crashing" collide into the same token so
    tickets about the same root cause actually share vocabulary. Without
    this, two tickets that both describe a crash in different verb tenses
    have ZERO token overlap and can never cluster together -- verified
    empirically while building this (the un-stemmed vectorizer scored
    "the app crashed" vs "checkout keeps crashing" at ~0.09 cosine
    similarity, below any reasonable clustering threshold).
    """
    word = word.lower()
    if word.endswith("'s"):
        word = word[:-2]
    if len(word) > 6 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 5 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 5 and word.endswith("ed"):
        word = word[:-2]
    elif len(word) > 5 and word.endswith("es"):
        word = word[:-2]
    elif len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    return word


def _sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]


def _tokenize_and_stem(text: str) -> list[str]:
    """Tokenize, stem, drop stopwords, and pair survivors into bigrams --
    all scoped to ONE sentence at a time, then flattened.

    Bigrams are built here by hand rather than left to TfidfVectorizer's own
    `ngram_range` for a subtle but important reason, found empirically: a
    custom tokenizer only supplies the TOKEN LIST; sklearn's own
    `_word_ngrams` step still runs afterward, and it filters stopwords OUT
    of that list *before* pairing adjacent survivors into bigrams. An
    inserted sentence-boundary marker (tried first) gets filtered out as a
    "stopword" by that same step, which deletes the very separator meant to
    keep two sentences from pairing -- "...never arrives. Extremely
    frustrating" ends up producing "arrives extremely" regardless. Doing the
    filter-then-pair ourselves, per sentence, is what actually stops a
    bigram from splicing across a sentence break.
    """
    tokens: list[str] = []
    for sentence in _sentences(text):
        stems = [_stem(w) for w in _WORD_RE.findall(sentence)]
        kept = [s for s in stems if s not in _STOP_WORDS]
        tokens.extend(kept)
        for i in range(len(kept) - 1):
            tokens.append(f"{kept[i]} {kept[i + 1]}")
    return tokens


def _surface_label_map(texts: list[str]) -> dict[str, Counter]:
    """Map each stemmed uni/bigram to a count of the real surface words that
    stemmed to it, across `texts`. Used to turn a clustering-internal stem
    like "crash" back into whichever real word ("crashed"/"crashing"/
    "crashes") the tickets actually used, for display. Filters stopwords and
    builds bigrams the same way _tokenize_and_stem does (per sentence, on
    the stopword-filtered survivors) so every vocabulary term the vectorizer
    can produce has a matching entry here.
    """
    mapping: dict[str, Counter] = {}
    for text in texts:
        for sentence in _sentences(text):
            words = _WORD_RE.findall(sentence.lower())
            pairs = [(w, _stem(w)) for w in words]
            kept = [(w, s) for w, s in pairs if s not in _STOP_WORDS]
            for word, stem in kept:
                mapping.setdefault(stem, Counter())[word] += 1
            for i in range(len(kept) - 1):
                word_i, stem_i = kept[i]
                word_j, stem_j = kept[i + 1]
                mapping.setdefault(f"{stem_i} {stem_j}", Counter())[f"{word_i} {word_j}"] += 1
    return mapping


def _display_label(term: str, surface_map: dict[str, Counter]) -> str:
    counter = surface_map.get(term)
    if counter:
        return counter.most_common(1)[0][0]
    return term


NEGATIVE_LABEL = "Negative"
POSITIVE_LABEL = "Positive"

QUADRANT_CRITICAL_URGENT = "critical_urgent"
QUADRANT_CRITICAL_NOT_URGENT = "critical_not_urgent"
QUADRANT_URGENT_MINOR = "urgent_minor"
QUADRANT_LOW_PRIORITY = "low_priority"

# How many distinct negative issues are extracted before bucketing into the
# 2x2 grid. Higher than a typical "top 10" list on purpose: with thousands
# of tickets there can legitimately be two dozen+ distinct real issues, and
# every one of them needs a chance to land in its correct quadrant rather
# than being discarded before the bucketing step ever sees it.
MAX_NEGATIVE_THEMES = 40
MAX_POSITIVE_THEMES = 10
# Cap per quadrant/section for display -- a support team triaging "what to
# work on" wants the top handful per bucket, not an unscannable wall.
MAX_PER_SECTION = 8
MAX_EXAMPLES_PER_THEME = 3
QUOTE_MAX_CHARS = 140

# Severity: how much it matters if this goes unresolved. Curated, not
# exhaustive -- these are the classes of complaint a support team cannot
# treat as routine regardless of how many tickets mention them.
CRITICAL_KEYWORDS = frozenset(
    {
        "refund", "refunds", "fraud", "scam", "scammed", "overcharged",
        "charged twice", "double charged", "double charge",
        "security", "breach", "hacked", "hack", "stolen", "steal",
        "data loss", "lost my data", "leaked", "leak", "privacy",
        "lawsuit", "legal", "sue", "unsafe", "danger", "dangerous",
        "injury", "injured",
    }
)

# Time-pressure: how much it can't wait. Independent of severity -- a crash
# is both urgent AND critical, while slow shipping is neither; "no
# response" is urgent (someone is actively waiting right now) even when the
# underlying issue is minor.
URGENT_KEYWORDS = frozenset(
    {
        "down", "outage", "crash", "crashed", "crashes", "crashing",
        "broken", "can't log in", "cannot log in", "cant log in",
        "locked out", "no response", "unresponsive", "ignored",
        "still waiting", "urgent", "immediately", "right now", "asap",
    }
)

# Share of a label's tickets a theme must cover to count as critical on
# frequency alone, even without a critical keyword -- a complaint repeated
# by a fifth of all negative tickets is a business-impacting pattern, not
# noise. Frequency does NOT escalate urgency -- how common something is
# says nothing about whether any one instance needs a response *right now*.
CRITICAL_FREQUENCY_THRESHOLD = 0.20

# Two tickets join the same theme once their TF-IDF vectors' cosine
# similarity reaches this. Low on purpose: tickets are short (a handful of
# non-stopword tokens each), so even sharing just one distinctive word
# already produces a similarity in this range -- and sharing one real word
# ("checkout", "refund", "crash") is exactly what "same root cause" means
# for short support-ticket text.
SIMILARITY_THRESHOLD = 0.12

# Above this many documents for one label, an all-pairs cosine-similarity
# matrix (O(n^2) memory: n=10,000 -> a 10,000x10,000 float matrix, ~800MB)
# stops being safe on a free-tier host. MiniBatchKMeans below this line
# clusters directly off the n x vocab TF-IDF matrix instead, which stays
# small (n x max_features) regardless of how large n gets.
SIMILARITY_CLUSTER_MAX_DOCS = 3000


@dataclass
class Theme:
    id: int
    label: str
    count: int
    pct_of_label: float
    pct_of_total: float
    avg_confidence: float
    examples: list[str] = field(default_factory=list)
    critical: bool = False
    urgent: bool = False
    quadrant: str | None = None  # one of the QUADRANT_* constants, or None for appreciation themes
    summary: str = ""
    action: str | None = None
    # EVERY text actually in this cluster, not just the 2-3 truncated
    # `examples` shown in the UI -- backend/llm_polish.py reads through all
    # of these (capped for safety, see MAX_REVIEWS_PER_POLISH_CALL) so its
    # summary reflects the whole category, not a couple of samples. Never
    # serialized to the API (ThemeOut has no such field) -- internal only.
    all_texts: list[str] = field(default_factory=list)


@dataclass
class InsightsFacts:
    """Deliberately NOT pre-bucketed into the four quadrant sections: when
    `backend/llm_polish.py` is configured, it can override a theme's
    `critical`/`urgent` flags after reading the real quotes (the rule-based
    keyword lists below are tuned for SaaS support tickets and have no idea
    what to do with, say, movie reviews). Bucketing happens once, in
    backend/routers/insights.py, AFTER any such override -- see
    `bucket_by_quadrant` below.
    """

    negative_themes: list[Theme]
    appreciation_points: list[Theme]
    negative_total: int
    positive_total: int


def _truncate(text: str, limit: int = QUOTE_MAX_CHARS) -> str:
    text = " ".join(text.split())  # collapse whitespace/newlines for display
    return text if len(text) <= limit else text[: limit].rstrip() + "…"


def _matches_any(haystack: str, keywords: frozenset[str]) -> bool:
    return any(keyword in haystack for keyword in keywords)


def classify_quadrant(critical: bool, urgent: bool) -> str:
    if critical and urgent:
        return QUADRANT_CRITICAL_URGENT
    if critical:
        return QUADRANT_CRITICAL_NOT_URGENT
    if urgent:
        return QUADRANT_URGENT_MINOR
    return QUADRANT_LOW_PRIORITY


def _score_priority(term: str, count: int, pct_of_label: float, cluster_text: str = "") -> tuple[bool, bool]:
    """Returns (critical, urgent) for a negative theme.

    The frequency-based critical escalation requires `count >= 2`: a single
    ticket's "share" of a small batch (e.g. 1/4 = 25%) would otherwise
    trivially clear the threshold and mark every singleton theme critical,
    which defeats the point of having a threshold at all -- verified
    empirically on a 4-negative-ticket batch where every theme came back
    "immediate" before this guard existed.
    """
    haystack = f"{term} {cluster_text}"
    critical = _matches_any(haystack, CRITICAL_KEYWORDS) or (
        count >= 2 and pct_of_label >= CRITICAL_FREQUENCY_THRESHOLD
    )
    urgent = _matches_any(haystack, URGENT_KEYWORDS)
    return critical, urgent


def _fallback_summary(term: str, count: int, pct: float, label: str) -> str:
    plural = "ticket" if count == 1 else "tickets"
    verb = "mention" if label == NEGATIVE_LABEL else "praise"
    return f"{count} {plural} ({pct:.0%} of {label.lower()} feedback) {verb} '{term}'."


def _fallback_action(term: str, count: int, pct: float) -> str:
    # No "Suggested fix:" prefix here -- the frontend/extension UI already
    # labels this field that way; embedding it in the string too would
    # double it up only for the un-polished fallback path (the AI-polished
    # `action` from backend/llm_polish.py is a bare sentence, so the two
    # paths would otherwise read inconsistently).
    plural = "ticket" if count == 1 else "tickets"
    return f"Investigate and resolve the '{term}' issue -- affects {pct:.0%} of negative tickets ({count} {plural} so far)."


def _cluster_by_similarity(matrix, threshold: float = SIMILARITY_THRESHOLD) -> list[list[int]]:
    """Group document indices into clusters via union-find over pairwise
    cosine similarity. O(n^2) similarity computation -- only used below
    SIMILARITY_CLUSTER_MAX_DOCS; see _cluster_large for bigger batches.
    """
    n = matrix.shape[0]
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        root_x, root_y = find(x), find(y)
        if root_x != root_y:
            parent[root_x] = root_y

    similarity = cosine_similarity(matrix)
    for i in range(n):
        for j in range(i + 1, n):
            if similarity[i, j] >= threshold:
                union(i, j)

    clusters: dict[int, list[int]] = {}
    for i in range(n):
        clusters.setdefault(find(i), []).append(i)
    return list(clusters.values())


def _cluster_large(matrix) -> list[list[int]]:
    """MiniBatchKMeans clustering for batches too large for an all-pairs
    similarity matrix. k scales with n (capped) rather than being fixed,
    since a few hundred tickets and fifty thousand tickets do not plausibly
    contain the same number of distinct issues.
    """
    n = matrix.shape[0]
    k = max(5, min(60, n // 50))
    model = MiniBatchKMeans(n_clusters=k, random_state=42, n_init=3, batch_size=256)
    labels = model.fit_predict(matrix)

    clusters: dict[int, list[int]] = {}
    for doc_idx, cluster_idx in enumerate(labels):
        clusters.setdefault(int(cluster_idx), []).append(doc_idx)
    return list(clusters.values())


def extract_themes(items: list[dict], label: str, max_themes: int, start_id: int = 0) -> list[Theme]:
    """Cluster `items` whose `label` matches into themes by dominant TF-IDF term.

    `items` entries are plain dicts: {"text": str, "label": str, "confidence": float}.
    `start_id` lets callers keep theme ids unique across multiple extract_themes()
    calls (negative + positive) so an LLM-polish response can reference any
    theme by a single flat id. `pct_of_total` is left at 0.0 here -- the
    caller (build_insights) fills it in once it knows the grand total across
    both labels.
    """
    subset = [item for item in items if item.get("label") == label]
    total = len(subset)
    if total == 0:
        return []

    texts = [str(item.get("text", "")) for item in subset]

    if total == 1:
        text = texts[0]
        confidence = float(subset[0].get("confidence", 0.0))
        term = _truncate(text, 40)
        critical, urgent = (
            (_matches_any(f"{term} {text.lower()}", CRITICAL_KEYWORDS), _matches_any(f"{term} {text.lower()}", URGENT_KEYWORDS))
            if label == NEGATIVE_LABEL
            else (False, False)
        )
        theme = Theme(
            id=start_id,
            label=term,
            count=1,
            pct_of_label=1.0,
            pct_of_total=0.0,
            avg_confidence=round(confidence, 4),
            examples=[_truncate(text)],
            critical=critical,
            urgent=urgent,
            quadrant=classify_quadrant(critical, urgent) if label == NEGATIVE_LABEL else None,
            summary=_fallback_summary(term, 1, 1.0, label),
            all_texts=[text],
        )
        if label == NEGATIVE_LABEL:
            theme.action = _fallback_action(term, 1, 1.0)
        return [theme]

    # ngram_range intentionally left at its (1, 1) default: _tokenize_and_stem
    # already emits pre-paired, sentence-scoped bigrams as individual list
    # entries (see its docstring for why), so asking the vectorizer to pair
    # adjacent tokens itself would re-introduce cross-sentence bigrams. No
    # `stop_words` either, for the same reason -- already filtered upstream.
    vectorizer = TfidfVectorizer(
        min_df=1,
        max_features=1000,
        tokenizer=_tokenize_and_stem,
        token_pattern=None,
    )
    try:
        matrix = vectorizer.fit_transform(texts)
    except ValueError:
        # Empty vocabulary after stopword removal (e.g. every text is just
        # punctuation/stopwords) -- nothing meaningful to cluster on.
        return []

    terms = vectorizer.get_feature_names_out()
    if len(terms) == 0:
        return []

    dense = matrix.toarray()
    doc_clusters = (
        _cluster_by_similarity(dense) if total <= SIMILARITY_CLUSTER_MAX_DOCS else _cluster_large(dense)
    )
    surface_map = _surface_label_map(texts)

    raw_themes = []
    for doc_indices in doc_clusters:
        # Label the cluster with whichever term carries the most combined
        # TF-IDF weight across every document actually in it -- not any
        # single document's own top term, which could be an outlier. The
        # stemmed vocabulary term is what clustering used internally; map it
        # back to a real surface word for display (see _display_label).
        combined_weights = dense[doc_indices].sum(axis=0)
        stemmed_term = terms[int(combined_weights.argmax())]
        term = _display_label(stemmed_term, surface_map)

        count = len(doc_indices)
        confidences = [float(subset[i].get("confidence", 0.0)) for i in doc_indices]
        examples = [_truncate(subset[i]["text"]) for i in doc_indices[:MAX_EXAMPLES_PER_THEME]]
        all_cluster_texts = [subset[i]["text"] for i in doc_indices]
        cluster_text = " ".join(subset[i]["text"].lower() for i in doc_indices)
        pct = count / total
        raw_themes.append((term, count, pct, confidences, examples, cluster_text, all_cluster_texts))

    raw_themes.sort(key=lambda t: t[1], reverse=True)
    raw_themes = raw_themes[:max_themes]

    themes = []
    for offset, (term, count, pct, confidences, examples, cluster_text, all_cluster_texts) in enumerate(raw_themes):
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        critical = urgent = False
        if label == NEGATIVE_LABEL:
            critical, urgent = _score_priority(term, count, pct, cluster_text)
        theme = Theme(
            id=start_id + offset,
            label=term,
            count=count,
            pct_of_label=round(pct, 4),
            pct_of_total=0.0,
            avg_confidence=round(avg_conf, 4),
            examples=examples,
            critical=critical,
            urgent=urgent,
            quadrant=classify_quadrant(critical, urgent) if label == NEGATIVE_LABEL else None,
            summary=_fallback_summary(term, count, pct, label),
            all_texts=all_cluster_texts,
        )
        if label == NEGATIVE_LABEL:
            theme.action = _fallback_action(term, count, pct)
        themes.append(theme)

    return themes


def build_insights(items: list[dict]) -> InsightsFacts:
    """Orchestrate theme extraction into the full Insights fact-sheet.

    `items` must already carry a normalised "Positive"/"Negative" label --
    this module does no classification itself, it only summarises results a
    caller already has (from /batch or an extension scan).
    """
    negative_themes = extract_themes(items, NEGATIVE_LABEL, MAX_NEGATIVE_THEMES, start_id=0)
    appreciation_points = extract_themes(
        items, POSITIVE_LABEL, MAX_POSITIVE_THEMES, start_id=len(negative_themes)
    )

    negative_total = sum(1 for i in items if i.get("label") == NEGATIVE_LABEL)
    positive_total = sum(1 for i in items if i.get("label") == POSITIVE_LABEL)
    grand_total = negative_total + positive_total

    if grand_total:
        for theme in (*negative_themes, *appreciation_points):
            theme.pct_of_total = round(theme.count / grand_total, 4)

    return InsightsFacts(
        negative_themes=negative_themes,
        appreciation_points=appreciation_points[:MAX_PER_SECTION],
        negative_total=negative_total,
        positive_total=positive_total,
    )


def bucket_by_quadrant(negative_themes: list[Theme]) -> dict[str, list[Theme]]:
    """Split `negative_themes` into the four display sections by their
    CURRENT `.quadrant` field. Called once, in backend/routers/insights.py,
    AFTER any AI polish has had a chance to override a theme's
    `critical`/`urgent` flags (and therefore its quadrant) -- never baked
    into `build_insights` itself, so a theme relabelled by the LLM lands in
    its corrected section rather than the rule-based keyword guess's one.
    """

    def _section(quadrant: str) -> list[Theme]:
        matching = [t for t in negative_themes if t.quadrant == quadrant]
        matching.sort(key=lambda t: t.count, reverse=True)
        return matching[:MAX_PER_SECTION]

    return {
        QUADRANT_CRITICAL_URGENT: _section(QUADRANT_CRITICAL_URGENT),
        QUADRANT_CRITICAL_NOT_URGENT: _section(QUADRANT_CRITICAL_NOT_URGENT),
        QUADRANT_URGENT_MINOR: _section(QUADRANT_URGENT_MINOR),
        QUADRANT_LOW_PRIORITY: _section(QUADRANT_LOW_PRIORITY),
    }

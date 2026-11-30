# Caveat 51 — The model is trained on movie reviews, not support tickets

**Impact:** Medium — the system works, but is weaker on its actual target domain
**Status:** Accepted limitation, documented and quantified

## The limitation

The product is a **support-ticket** sentiment classifier. The training data, SST-2,
is **movie review snippets from Rotten Tomatoes**. These are different kinds of
English:

| | Training data (SST-2) | Real target data (support tickets) |
|---|---|---|
| Example | *"the acting, costumes, music and cinematography are all astounding"* | *"I can't log in, getting a 500 error on submit"* |
| Vocabulary | Cinematic, literary, evaluative | Technical, product-specific, procedural |
| Style | Critic's prose, full of adjectives | Terse, often ungrammatical, urgent |
| Length | ~9 words (fragments) | Frequently a paragraph or more |
| Sentiment cues | Explicit aesthetic judgement | Often *implied* by a problem being reported |

This gap is called **domain mismatch** (or distribution shift): the data the model
learned from does not come from the same distribution as the data it is asked to
predict on. Accuracy measured on SST-2's dev split (~92%) is therefore an
**optimistic** estimate of real-world performance on tickets.

## Why it still works reasonably well

The transfer is imperfect but far from useless, for two reasons:

1. **BERT was pre-trained on general English** (Wikipedia + BooksCorpus) long before
   it ever saw SST-2. Fine-tuning teaches it the *task* — "map text to a sentiment
   label" — on top of a general-purpose understanding of the language. Much of what
   it uses to make the decision is not movie-specific.
2. **Negative affect in English is expressed similarly across topics.** Frustration,
   disappointment and complaint share grammatical and lexical patterns whether the
   subject is a film or a checkout page.

The specific weak spot is the *implied* negative: a ticket like
*"the export button opens a blank page"* states a fact with no emotive words at all.
A human reads that as a frustrated customer; a model trained on explicit aesthetic
judgement has much less signal to work from.

## What the honest fix would be

Not achievable in this project's timeframe, but this is the correct answer if asked:

1. **Collect and label real support tickets** — even 2,000 labelled in-domain
   examples would likely beat 67,000 out-of-domain ones for this task.
2. **Fine-tune in two stages**: SST-2 first (cheap, abundant), then a small
   in-domain ticket set second. This is standard practice and gets most of the
   benefit for a fraction of the labelling cost.
3. **Re-frame the labels.** "Positive/Negative" is arguably the wrong schema for
   tickets. What Priya (the Support Team Lead persona) actually needs is *urgency*
   or *churn risk*, which is not the same axis as sentiment — a politely-worded
   ticket can be the most urgent one in the queue.

## What I learned

**A benchmark score is a measurement under specific conditions, not a property of
the model.** "92% accurate" is only meaningful with "...on the SST-2 dev split"
attached. Quoting a benchmark number as though it describes real-world performance
is the most common way ML results get oversold — including by people who are not
trying to mislead anyone.

Stating this limitation up front is deliberate. It is the difference between
reporting a result and understanding one.

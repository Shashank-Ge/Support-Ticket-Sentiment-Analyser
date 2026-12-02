# Demo / pitch video — narration script

Structure: Problem -> alternatives considered -> how it was solved -> how it works ->
live demo (single/bulk, actionable insights, dashboard/report, extension) -> light
technical explanation -> close. Each section below is one narration "segment" (used
for ElevenLabs request-stitching and as a video-assembly cut point).
Target total runtime: ~5:39 (measured from the actual rendered narration, content/video/final/demo_video.mp4).

---

## 1. Problem (0:00–0:35)

Every company that sells something online ends up buried in the same problem: a flood
of customer tickets, reviews, and messages, and no fast way to know which ones are
actually upset. Support teams read these one at a time. That doesn't scale, it's slow,
and two people reading the same message can tag it differently. By the time the angriest
customers get noticed, they've often already left.

## 2. Alternatives considered (0:35–1:15)

There are three common ways teams try to fix this today. Keyword-based rules — flag a
ticket if it contains words like "terrible" or "refund" — are fast, but they miss
sarcasm, negation, and anything phrased unusually, and they need constant manual tuning.
Generic, off-the-shelf sentiment APIs solve the scaling problem, but they're a black
box: no visibility into why a prediction was made, no control over the domain, and an
ongoing per-call cost. And the third option — just hiring more people to read
everything by hand — doesn't scale at all. None of these actually solve the problem.

## 3. How I solved it (1:15–1:45)

So I built a sentiment classifier from the ground up, instead of wrapping someone
else's model. Two models, trained and compared honestly: a classic TF-IDF plus
logistic regression baseline, and a fine-tuned BERT transformer. BERT wins by close to
ten accuracy points. But the real goal wasn't just the best number — it was a system I
could actually explain, actually deploy, and actually use somewhere other than a
dashboard. That's three deliverables, not one: a web app, a model that shows its
reasoning, and a browser extension that brings the same classifier to any website.

## 4. How it works — architecture (1:45–2:25)

[VISUAL: architecture diagram]

The frontend is a React app talking to a FastAPI backend over a REST API. The backend
serves two models behind the same endpoints: the TF-IDF baseline, and BERT exported to
quantized ONNX — quantization shrinks it enough to run on a free-tier server without a
GPU. Both models were trained and evaluated on the same benchmark dataset so the
comparison is apples-to-apples. Every prediction also carries an explanation: attention
weights show which words the model actually focused on, and a LIME analysis shows which
words would flip the prediction if they were removed. The whole thing is deployed live
— not running on my laptop for this video, running on real servers right now.

## 5. Live demo — single prediction & bulk upload (2:25–3:15)

[VISUAL: screen recording — Home page, then Bulk page]

Here's the live app. I'll type a message in directly — the model classifies it in
real time, with a confidence score, and this "why this result" panel underneath shows
exactly which words drove that decision. Now the other direction — bulk mode. I upload
a CSV with a batch of messages, it classifies all of them in one pass, and gives me a
breakdown of how many came back positive versus negative, which I can export straight
back out as a CSV.

## 6. Live demo — actionable insights (3:15–3:50)

[VISUAL: screen recording — Bulk page, scrolled down to the Actionable Insights panel]

A percentage split only tells you that something's wrong, not what to do about it. So
right after the bulk upload finishes, the app reads through every negative review,
clusters the ones describing the same problem together, and drops them into a two-by-two
priority grid — critical and urgent, critical but it can wait, urgent but minor, and low
priority — each one with a real percentage share and a suggested fix. The positive side
gets the same treatment: what's actually working, summarized instead of buried in a wall
of five-star reviews.

## 7. Live demo — dashboard, report, explainability (3:50–4:25)

[VISUAL: screen recording — Dashboard, then Report page]

The dashboard tracks activity over time and pulls the model's real evaluation metrics
live from the backend, not hand-typed numbers. The report page goes one level deeper —
full methodology, the metrics table for both models side by side, and the exact
improvement BERT gives over the baseline.

## 8. Live demo — browser extension (4:25–4:55)

[VISUAL: screen recording — Chrome extension popup on a real page with reviews]

And this is the part that takes it outside the dashboard entirely. This is a Chrome
extension, built on the same backend. I open it on any page with review-style text —
no special setup for this specific site — it scans the page, sends the text to the
same classifier, and comes back with a sentiment breakdown for everything it found, in
a few seconds.

## 9. Light technical explanation + honest limitations (4:55–5:40)

The reason BERT beats the TF-IDF baseline isn't a bigger number of features — it's
context. TF-IDF sees a bag of words with no order; BERT reads the sentence and
understands that "not bad" and "bad" point in opposite directions. That's also why it
needs real training time rather than a quick fit — this one was fine-tuned on the
project's own hardware, with no GPU, which is a real constraint, not a hidden one.
I'll be upfront about the other limitation too: the training data here is a public
benchmark of movie reviews, used as a stand-in for support tickets, because a
labeled dataset of that scale doesn't exist for this domain publicly. The honest
engineering log for this project — every real bug, every wrong assumption, every
limitation — is published alongside the code, not cleaned up after the fact.

## 10. Results & close (5:40–6:05)

[VISUAL: results table / slide]

Both models, benchmarked on the same held-out data: TF-IDF around eighty-two percent
accuracy, BERT above ninety-one — a meaningful, measured gap, not a marketing number.
Everything you just saw is live right now: the web app, the API, and the browser
extension, all built, deployed, and running. Thanks for watching.

"""Build the semester-viva presentation deck (.pptx) for the Support-Ticket
Sentiment Classifier. Native, editable slides (not baked-in images) styled to
match the app's "Obsidian" dark theme, using fonts that ship on Windows by
default (Segoe UI / Consolas) rather than the web-only Space Grotesk /
JetBrains Mono, so it renders correctly on any machine without font embedding.

Re-run this any time the model numbers change (e.g. after the full BERT
retrain finishes) -- it's the single source for both the pptx and the
Artifact deck's content (see deck_content.py).
"""
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn

from deck_content import METRICS

HERE = Path(__file__).resolve().parent
STILLS = HERE / "stills"
VIDEO_STILLS = HERE.parent / "video" / "stills"
DOCS = HERE.parents[1] / "docs"
OUT = HERE / "Support_Ticket_Sentiment_Classifier.pptx"

# --- Obsidian palette ---
CANVAS = RGBColor(0x0A, 0x0A, 0x0C)
SURFACE = RGBColor(0x13, 0x13, 0x16)
RAISED = RGBColor(0x1C, 0x1C, 0x20)
INK = RGBColor(0xF5, 0xF5, 0xF7)
MUTED = RGBColor(0x9D, 0x9D, 0xA6)
FAINT = RGBColor(0x68, 0x68, 0x6F)
BRAND = RGBColor(0x63, 0x66, 0xF1)
BRAND_SOFT = RGBColor(0x81, 0x8C, 0xF8)
POSITIVE = RGBColor(0x10, 0xB9, 0x81)
NEGATIVE = RGBColor(0xFB, 0x71, 0x85)
TEAL = RGBColor(0x0D, 0x94, 0x88)
AMBER = RGBColor(0xD9, 0x77, 0x06)

DISPLAY_FONT = "Segoe UI Semibold"
BODY_FONT = "Segoe UI"
MONO_FONT = "Consolas"

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)


def new_deck():
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    return prs


def blank_slide(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank layout
    bg = slide.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = CANVAS
    return slide


def add_text(slide, left, top, width, height, text, size=18, color=INK, bold=False,
             font=BODY_FONT, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.15):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.name = font
        r.font.color.rgb = color
    return box


def add_kicker(slide, text, top=Inches(0.55)):
    add_text(slide, Inches(0.7), top, Inches(10), Inches(0.4), text.upper(),
              size=13, color=BRAND_SOFT, bold=True, font=MONO_FONT)


def add_title(slide, text, top=Inches(0.95), size=34):
    add_text(slide, Inches(0.7), top, Inches(11.8), Inches(1.3), text,
              size=size, color=INK, bold=True, font=DISPLAY_FONT)


def add_card(slide, left, top, width, height, fill=SURFACE, line_color=RAISED, radius=0.12):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    shape.adjustments[0] = radius
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = line_color
    shape.line.width = Pt(1)
    shape.shadow.inherit = False
    return shape


def add_picture_contain(slide, path, left, top, max_w, max_h):
    from PIL import Image
    with Image.open(path) as im:
        iw, ih = im.size
    ratio = min(max_w / iw, max_h / ih)
    w, h = int(iw * ratio), int(ih * ratio)
    x = left + (max_w - w) // 2
    y = top + (max_h - h) // 2
    slide.shapes.add_picture(str(path), x, y, width=w, height=h)


def footer(slide, text="Support-Ticket Sentiment Classifier"):
    add_text(slide, Inches(0.7), Inches(7.05), Inches(8), Inches(0.35), text,
              size=10, color=FAINT, font=MONO_FONT)


# ---------------------------------------------------------------- slides ---

def slide_title(prs):
    s = blank_slide(prs)
    add_text(s, Inches(0.9), Inches(2.6), Inches(11.5), Inches(1.5),
              "Support-Ticket Sentiment Classifier",
              size=46, color=INK, bold=True, font=DISPLAY_FONT)
    add_text(s, Inches(0.95), Inches(3.75), Inches(11), Inches(0.6),
              "Fine-tuned BERT vs. a TF-IDF baseline, benchmarked, explained, and deployed",
              size=18, color=MUTED, font=BODY_FONT)
    add_text(s, Inches(0.95), Inches(6.6), Inches(11), Inches(0.5),
              "support-ticket-sentiment.vercel.app   ·   sentiment-classifier-api-ubgz.onrender.com",
              size=13, color=BRAND_SOFT, font=MONO_FONT)
    return s


def slide_problem(prs):
    s = blank_slide(prs)
    add_kicker(s, "The Problem")
    add_title(s, "Support teams can't read everything by hand")
    add_text(s, Inches(0.7), Inches(2.2), Inches(10.8), Inches(2.2),
              "A flood of tickets and reviews arrives faster than any team can read them "
              "one at a time. Manual tagging is slow, and the same message read by two "
              "people can get two different sentiment labels. By the time the angriest "
              "customers are noticed, they've often already left.",
              size=19, color=MUTED)
    footer(s)
    return s


def slide_alternatives(prs):
    s = blank_slide(prs)
    add_kicker(s, "What's Already Out There")
    add_title(s, "Three common fixes, and why none hold up")
    cards = [
        ("Keyword rules", "Flag messages containing words like “terrible” or “refund.”",
         "Misses sarcasm & negation"),
        ("Generic sentiment APIs", "Scales, but it's a black box — no visibility into why, no domain control.",
         "Opaque & ongoing cost"),
        ("Fully manual review", "Humans read everything, one message at a time.",
         "Doesn't scale at all"),
    ]
    card_w = Inches(3.7)
    gap = Inches(0.35)
    x0 = Inches(0.7)
    y0 = Inches(2.5)
    card_h = Inches(3.4)
    for i, (title, body, tag) in enumerate(cards):
        x = x0 + i * (card_w + gap)
        add_card(s, x, y0, card_w, card_h)
        add_text(s, x + Inches(0.3), y0 + Inches(0.3), card_w - Inches(0.6), Inches(0.6),
                  title, size=20, bold=True, font=DISPLAY_FONT)
        add_text(s, x + Inches(0.3), y0 + Inches(1.0), card_w - Inches(0.6), Inches(1.6),
                  body, size=15, color=MUTED)
        add_text(s, x + Inches(0.3), y0 + Inches(2.75), card_w - Inches(0.6), Inches(0.5),
                  tag.upper(), size=12, bold=True, color=NEGATIVE, font=MONO_FONT)
    footer(s)
    return s


def slide_solution(prs):
    s = blank_slide(prs)
    add_kicker(s, "How I Solved It")
    add_title(s, "Built from the ground up, not a wrapper")
    items = [
        ("Two models, compared honestly",
         "TF-IDF + Logistic Regression baseline vs. a fine-tuned BERT transformer, on the same evaluation set."),
        ("Every prediction explains itself",
         "Attention weights + LIME — not a black box."),
        ("Deployed, and extended beyond a dashboard",
         "A live web app, a REST API, and a Chrome extension that works on any site."),
    ]
    y = Inches(2.3)
    for title, body in items:
        dot = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.75), y + Inches(0.12), Inches(0.18), Inches(0.18))
        dot.fill.solid(); dot.fill.fore_color.rgb = BRAND; dot.line.fill.background()
        add_text(s, Inches(1.15), y, Inches(10.8), Inches(0.5), title, size=21, bold=True, font=DISPLAY_FONT)
        add_text(s, Inches(1.15), y + Inches(0.5), Inches(10.5), Inches(0.6), body, size=15, color=MUTED)
        y += Inches(1.45)
    footer(s)
    return s


def slide_architecture(prs):
    s = blank_slide(prs)
    add_kicker(s, "Under The Hood")
    add_title(s, "System architecture", size=30)
    add_picture_contain(s, VIDEO_STILLS / "architecture.png",
                         Inches(0.5), Inches(1.75), Inches(12.3), Inches(5.3))
    footer(s)
    return s


def slide_tech_stack(prs):
    s = blank_slide(prs)
    add_kicker(s, "Tech Stack")
    add_title(s, "What it's built with", size=32)
    cols = [
        ("Frontend", ["React 18 + Vite", "Tailwind CSS", "Framer Motion", "Recharts", "React Router v6"]),
        ("Backend", ["FastAPI (Uvicorn ASGI)", "PyTorch (CPU) + Transformers", "ONNX Runtime", "scikit-learn", "Pydantic"]),
        ("Deployment", ["Vercel (frontend)", "Render (API)", "Hugging Face Hub (weights)", "Chrome Extension (MV3)"]),
    ]
    col_w = Inches(3.9)
    x0 = Inches(0.7)
    y0 = Inches(2.2)
    for i, (heading, items) in enumerate(cols):
        x = x0 + i * (col_w + Inches(0.25))
        add_text(s, x, y0, col_w, Inches(0.5), heading, size=18, bold=True, color=BRAND_SOFT, font=DISPLAY_FONT)
        body = "\n".join(f"•  {it}" for it in items)
        add_text(s, x, y0 + Inches(0.65), col_w, Inches(3.2), body, size=15, color=MUTED, line_spacing=1.4)
    footer(s)
    return s


def slide_results(prs):
    s = blank_slide(prs)
    add_kicker(s, "Measured Results")
    add_title(s, "Benchmarked on the same held-out data", size=30)

    rows = [("Metric", "TF-IDF", "BERT", "Δ")]
    for m in METRICS["rows"]:
        rows.append(m)

    left, top = Inches(0.7), Inches(2.1)
    rw, rh = Inches(11.9), Inches(0.62)
    for r, row in enumerate(rows):
        is_header = r == 0
        for c, val in enumerate(row):
            cw = [Inches(4.4), Inches(2.5), Inches(2.5), Inches(2.5)][c]
            cx = left + sum([Inches(4.4), Inches(2.5), Inches(2.5)][:c]) if c else left
            color = MUTED if is_header else (INK if c == 0 else (AMBER if c == 1 else (TEAL if c == 2 else POSITIVE)))
            size = 13 if is_header else 18
            bold = c == 0 and not is_header
            box_font = MONO_FONT if (not is_header and c > 0) else (DISPLAY_FONT if bold else BODY_FONT)
            add_text(s, cx, top + r * rh, cw, rh, val, size=size, color=color, bold=is_header or bold, font=box_font)
        if r > 0:
            line = s.shapes.add_connector(1, left, top + r * rh, left + rw, top + r * rh)
            line.line.color.rgb = RAISED

    add_text(s, Inches(0.7), top + len(rows) * rh + Inches(0.3), Inches(11), Inches(0.6),
              f"+{METRICS['acc_gain']} points accuracy · +{METRICS['f1_gain']} points F1",
              size=24, bold=True, color=POSITIVE, font=DISPLAY_FONT)
    footer(s)
    return s


def slide_explainability(prs):
    s = blank_slide(prs)
    add_kicker(s, "Explainability")
    add_title(s, "Every prediction shows its reasoning", size=30)
    add_picture_contain(s, STILLS / "home_explain_crop.png",
                         Inches(1.6), Inches(1.75), Inches(10.1), Inches(5.3))
    footer(s)
    return s


def slide_extension(prs):
    s = blank_slide(prs)
    add_kicker(s, "Beyond The Dashboard")
    add_title(s, "A Chrome extension — works on any site", size=30)
    add_picture_contain(s, HERE.parent / "video" / "stills" / "check_ext_final.png",
                         Inches(0.6), Inches(1.75), Inches(5.8), Inches(5.3))
    add_text(s, Inches(6.8), Inches(2.2), Inches(5.8), Inches(4.5),
              "Scans any webpage's visible text for review-like paragraphs, "
              "sends them to the same live API, and renders an aggregate "
              "sentiment breakdown — no site-specific setup.\n\n"
              "Manifest V3, host-permission-based API access, built-in "
              "cold-start handling for the free-tier backend.",
              size=16, color=MUTED, line_spacing=1.4)
    footer(s)
    return s


def slide_insights(prs):
    s = blank_slide(prs)
    add_kicker(s, "Beyond The Dashboard")
    add_title(s, "Actionable insights, not just a percentage", size=28)
    items = [
        ("Negative reviews -> root-cause clusters",
         "TF-IDF + cosine-similarity clustering (MiniBatchKMeans at larger scale) groups "
         "differently-worded complaints about the SAME issue together — no manual tagging, "
         "and it scales to a company's real review volume, not just a handful of tickets."),
        ("A 2x2 priority grid, not just \"negative\"",
         "Every issue is scored on two independent axes — critical (business impact) and "
         "urgent (time-pressure) — crossing into Critical & Urgent, Critical-not-Urgent, "
         "Urgent-but-Minor, and Low Priority, each with a real percentage share and a "
         "suggested fix."),
        ("Appreciation points, and an optional AI polish",
         "Positive reviews are summarized into what's actually working. An optional "
         "free-tier Groq key rewrites the wording into sharper prose and fixes — grounded "
         "in the same extracted facts, never inventing a new one."),
    ]
    y = Inches(2.15)
    for title, body in items:
        add_text(s, Inches(0.7), y, Inches(11.9), Inches(0.45), title, size=19, bold=True, color=INK, font=DISPLAY_FONT)
        add_text(s, Inches(0.7), y + Inches(0.48), Inches(11.9), Inches(0.8), body, size=14.5, color=MUTED)
        y += Inches(1.55)
    footer(s)
    return s


def slide_live_demo(prs):
    s = blank_slide(prs)
    add_kicker(s, "Live Demo")
    add_title(s, "The real, deployed app", size=30)
    imgs = [STILLS / "bulk.png", STILLS / "dashboard.png", STILLS / "report.png"]
    w = Inches(3.95)
    x0 = Inches(0.6)
    y0 = Inches(1.9)
    for i, img in enumerate(imgs):
        add_picture_contain(s, img, x0 + i * (w + Inches(0.15)), y0, w, Inches(4.9))
    footer(s)
    return s


def slide_caveats(prs):
    s = blank_slide(prs)
    add_kicker(s, "Honest Engineering")
    add_title(s, "Challenges & caveats — documented, not hidden", size=28)
    items = [
        ("CPU-only training, no GPU",
         "Full-spec fine-tuning (67k rows × 3 epochs) measured at ~12h on this machine, not a guess."),
        ("Free-tier hosting forced a pivot",
         "Hugging Face made free CPU Spaces PRO-only mid-project; fixed by quantizing BERT to ONNX "
         "and serving it directly from Render instead."),
        ("Domain-mismatch caveat, stated plainly",
         "Trained on a public movie-review benchmark (GLUE SST-2) as a sentiment-task proxy — "
         "no support-ticket dataset this size exists publicly."),
    ]
    y = Inches(2.15)
    for title, body in items:
        add_text(s, Inches(0.7), y, Inches(11.5), Inches(0.45), title, size=19, bold=True, color=INK, font=DISPLAY_FONT)
        add_text(s, Inches(0.7), y + Inches(0.48), Inches(11.5), Inches(0.7), body, size=14.5, color=MUTED)
        y += Inches(1.5)
    footer(s)
    return s


def slide_deployment(prs):
    s = blank_slide(prs)
    add_kicker(s, "Deployment")
    add_title(s, "Live right now", size=32)
    rows = [
        ("Frontend", "Vercel", "support-ticket-sentiment.vercel.app"),
        ("Backend API", "Render", "sentiment-classifier-api-ubgz.onrender.com"),
        ("Model weights", "Hugging Face Hub", "fallback storage — GitHub's 100MB limit can't hold them"),
    ]
    y = Inches(2.3)
    for label, host, detail in rows:
        add_card(s, Inches(0.7), y, Inches(11.9), Inches(1.15))
        add_text(s, Inches(1.0), y + Inches(0.15), Inches(2.8), Inches(0.5), label, size=16, bold=True, font=DISPLAY_FONT)
        add_text(s, Inches(1.0), y + Inches(0.6), Inches(2.8), Inches(0.4), host, size=13, color=BRAND_SOFT, font=MONO_FONT)
        add_text(s, Inches(4.0), y + Inches(0.35), Inches(8.3), Inches(0.5), detail, size=14, color=MUTED, font=MONO_FONT)
        y += Inches(1.35)
    footer(s)
    return s


def slide_close(prs):
    s = blank_slide(prs)
    add_text(s, Inches(0.9), Inches(2.9), Inches(11.5), Inches(1.2),
              "Thank you", size=44, bold=True, color=INK, font=DISPLAY_FONT)
    add_text(s, Inches(0.95), Inches(4.0), Inches(11), Inches(0.6),
              "Questions?", size=20, color=MUTED)
    add_text(s, Inches(0.95), Inches(6.6), Inches(11), Inches(0.5),
              "support-ticket-sentiment.vercel.app   ·   sentiment-classifier-api-ubgz.onrender.com",
              size=13, color=BRAND_SOFT, font=MONO_FONT)
    return s


def main():
    from PIL import Image
    # Crop the explainability still down to just the result+panel region.
    src = STILLS / "home_explain.png"
    if src.exists():
        with Image.open(src) as im:
            crop = im.crop((190, 930, 910, im.height - 60))
            crop.save(STILLS / "home_explain_crop.png")

    prs = new_deck()
    slide_title(prs)
    slide_problem(prs)
    slide_alternatives(prs)
    slide_solution(prs)
    slide_architecture(prs)
    slide_tech_stack(prs)
    slide_results(prs)
    slide_explainability(prs)
    slide_extension(prs)
    slide_insights(prs)
    slide_live_demo(prs)
    slide_caveats(prs)
    slide_deployment(prs)
    slide_close(prs)

    prs.save(str(OUT))
    print(f"wrote {OUT} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    main()

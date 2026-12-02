"""Generate ElevenLabs narration audio for each segment of script.md.

Run from PROJECT/content/video/. Reads ELEVENLABS_API_KEY from PROJECT/.env
(the key never gets printed or read into a variable we display).

Pass one or more segment slugs (e.g. `python generate_narration.py
06_live_demo_actionable_insights`) to regenerate ONLY those segments rather
than the whole script -- previous_text/next_text context for the untouched
neighbours still comes from script.md, so the one new segment's narration
still flows naturally into what's before/after it. No arguments regenerates
everything (the original behaviour), which re-bills ElevenLabs for every
segment even unchanged ones -- avoid that when only one segment's text
actually changed.
"""
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from elevenlabs import ElevenLabs, VoiceSettings

ROOT = Path(__file__).resolve().parents[2]  # PROJECT/
load_dotenv(ROOT / ".env")

VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"  # George -- premade, works on free plan
MODEL_ID = "eleven_v4"
OUT_DIR = Path(__file__).resolve().parent / "audio"
OUT_DIR.mkdir(exist_ok=True)

SCRIPT_PATH = Path(__file__).resolve().parent / "script.md"


def parse_segments(text: str):
    """Split script.md into (slug, spoken_text) pairs, one per '## N. Title (...)' section."""
    pattern = re.compile(r"^## (\d+)\. (.+?) \(.+?\)\s*$", re.MULTILINE)
    matches = list(pattern.finditer(text))
    segments = []
    for i, m in enumerate(matches):
        num, title = m.group(1), m.group(2)
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end]
        body = re.sub(r"\[VISUAL:.*?\]\n*", "", body)  # strip visual-cue lines
        body = body.strip()
        slug = f"{int(num):02d}_" + re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
        segments.append((slug, body))
    return segments


def main():
    only = set(sys.argv[1:]) or None

    client = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
    text = SCRIPT_PATH.read_text(encoding="utf-8")
    segments = parse_segments(text)
    print(f"Found {len(segments)} segments" + (f"; generating only {sorted(only)}" if only else ""))

    total_chars = 0
    for i, (slug, body) in enumerate(segments):
        if only and slug not in only:
            continue
        out_path = OUT_DIR / f"{slug}.mp3"
        prev_text = segments[i - 1][1] if i > 0 else None
        next_text = segments[i + 1][1] if i + 1 < len(segments) else None

        audio = client.text_to_speech.convert(
            text=body,
            voice_id=VOICE_ID,
            model_id=MODEL_ID,
            voice_settings=VoiceSettings(stability=0.45, similarity_boost=0.8),
            previous_text=prev_text,
            next_text=next_text,
        )
        with open(out_path, "wb") as f:
            for chunk in audio:
                f.write(chunk)

        total_chars += len(body)
        print(f"  [{i+1}/{len(segments)}] {slug}: {len(body)} chars -> {out_path.name}")

    print(f"Done. Approx characters billed: {total_chars}")


if __name__ == "__main__":
    main()

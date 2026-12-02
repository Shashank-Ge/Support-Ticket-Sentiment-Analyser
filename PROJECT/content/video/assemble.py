"""Assemble narration + visuals into the final demo video.

Each segment's final clip duration is forced to match its narration audio
exactly, so segments concatenate cleanly without drift: an image is held for
the audio's length; a screen-recording shorter than the audio is padded with
its own frozen last frame; one longer than the audio is trimmed.
"""
from pathlib import Path

from moviepy import (
    AudioFileClip,
    ImageClip,
    VideoFileClip,
    CompositeVideoClip,
    concatenate_videoclips,
)

HERE = Path(__file__).resolve().parent
AUDIO = HERE / "audio"
STILLS = HERE / "stills"
VIDEOS = HERE / "videos"
OUT_DIR = HERE / "final"
OUT_DIR.mkdir(exist_ok=True)

SIZE = (1920, 1080)

# (segment slug, kind, asset path, optional label-badge png)
SEGMENTS = [
    ("01_problem", "image", STILLS / "s1.png", None),
    ("02_alternatives_considered", "image", STILLS / "s2.png", None),
    ("03_how_i_solved_it", "image", STILLS / "s3.png", None),
    ("04_how_it_works_architecture", "image", STILLS / "architecture.png", None),
    ("05_live_demo_single_prediction_bulk_upload", "video", VIDEOS / "05_home_bulk.webm", HERE / "label_05.png"),
    ("06_live_demo_actionable_insights", "video", VIDEOS / "06_insights.webm", HERE / "label_06.png"),
    ("07_live_demo_dashboard_report_explainability", "video", VIDEOS / "07_dashboard_report.webm", HERE / "label_07.png"),
    ("08_live_demo_browser_extension", "video", VIDEOS / "08_extension.mp4", HERE / "label_08.png"),
    ("09_light_technical_explanation_honest_limitations", "image", STILLS / "s4.png", None),
    ("10_results_close", "image", STILLS / "s5.png", None),
]


def freeze_pad(clip, target_duration):
    """Pad a video clip to target_duration by holding its last frame."""
    if clip.duration >= target_duration:
        return clip.subclipped(0, target_duration)
    pad = target_duration - clip.duration
    last_frame = clip.get_frame(max(clip.duration - 0.04, 0))
    freeze = ImageClip(last_frame).with_duration(pad)
    return concatenate_videoclips([clip, freeze])


def build_segment(slug, kind, asset_path, label_path):
    audio_path = AUDIO / f"{slug}.mp3"
    audio = AudioFileClip(str(audio_path))
    duration = audio.duration

    if kind == "image":
        visual = ImageClip(str(asset_path)).with_duration(duration)
    else:
        raw = VideoFileClip(str(asset_path))
        visual = freeze_pad(raw, duration)
        if visual.size != list(SIZE):
            visual = visual.resized(new_size=SIZE)
        if label_path and Path(label_path).exists():
            badge = ImageClip(str(label_path)).with_duration(duration).with_position((48, 48))
            visual = CompositeVideoClip([visual, badge], size=SIZE)

    return visual.with_audio(audio)


def main():
    clips = []
    skipped = []
    for slug, kind, asset_path, label_path in SEGMENTS:
        if kind == "video" and not Path(asset_path).exists():
            print(f"SKIP {slug}: missing {asset_path.name} (not recorded yet)")
            skipped.append(slug)
            continue
        print(f"building {slug} ...")
        clips.append(build_segment(slug, kind, asset_path, label_path))

    final = concatenate_videoclips(clips, method="compose")
    out_path = OUT_DIR / "demo_video.mp4"
    final.write_videofile(
        str(out_path),
        fps=24,
        codec="libx264",
        audio_codec="aac",
        preset="medium",
        threads=4,
    )
    print(f"\nWrote {out_path} -- duration {final.duration:.1f}s")
    if skipped:
        print(f"NOTE: still missing visuals for: {', '.join(skipped)} -- re-run once available.")


if __name__ == "__main__":
    main()

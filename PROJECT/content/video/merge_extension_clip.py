"""Edit the two raw extension recordings down into one polished 08_extension.webm.

Raw footage is long because it includes the real Render cold-start / batch
classification wait (honest, but dead air for a demo cut): this trims to
establishing shot -> idle -> a loading glimpse -> the settled results, and
crops+scales the popup (recorded at full 1920x1080 with mostly empty canvas
around a ~380px-wide popup) so it reads as a deliberate close-up instead of a
tiny corner of a mostly black frame.
"""
from pathlib import Path

from moviepy import VideoFileClip, CompositeVideoClip, ColorClip, concatenate_videoclips

HERE = Path(__file__).resolve().parent
VIDEOS = HERE / "videos"
SIZE = (1920, 1080)

CROP_BOX = (0, 0, 440, 650)  # popup content safely fits inside this


def zoomed_popup(clip):
    cropped = clip.cropped(x1=CROP_BOX[0], y1=CROP_BOX[1], x2=CROP_BOX[2], y2=CROP_BOX[3])
    scale = SIZE[1] / cropped.h
    resized = cropped.resized(scale)
    bg = ColorClip(SIZE, color=(10, 10, 12)).with_duration(resized.duration)
    x = (SIZE[0] - resized.w) / 2
    return CompositeVideoClip([bg, resized.with_position((x, 0))], size=SIZE)


def main():
    page = VideoFileClip(str(VIDEOS / "08a_extension_page.webm"))
    popup = VideoFileClip(str(VIDEOS / "08b_extension_popup.webm"))

    establishing = page.subclipped(0, min(3.0, page.duration))

    idle = popup.subclipped(0, 2.3)
    loading_start = 9.5
    loading = popup.subclipped(loading_start, min(loading_start + 2.0, popup.duration))
    results_hold = 5.5
    results = popup.subclipped(max(popup.duration - results_hold, 0), popup.duration)

    popup_edit = concatenate_videoclips([idle, loading, results])
    popup_edit = zoomed_popup(popup_edit)

    final = concatenate_videoclips([establishing, popup_edit])
    out_path = VIDEOS / "08_extension.mp4"
    final.write_videofile(
        str(out_path), fps=24, codec="libx264", audio=False, threads=4, pixel_format="yuv420p"
    )
    print(f"wrote {out_path.name} -- {final.duration:.1f}s")


if __name__ == "__main__":
    main()

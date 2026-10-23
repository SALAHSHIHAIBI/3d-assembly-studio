"""Pull evenly spaced frames out of animation.mp4 (or video.mp4) into one contact sheet, so it
can be reviewed as a single image (no ffmpeg needed: uses Blender's video decoder).

    python pipeline/frames.py <project> [count] [animation|video]   -> build/<movie>_frames.png
"""
import math
import sys
import warnings
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from common import Project  # noqa: E402


def main():
    project = Project(sys.argv[1]).require()
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    stem = sys.argv[3] if len(sys.argv) > 3 else "animation"
    movie = project.build / f"{stem}.mp4"
    if not movie.exists():
        raise SystemExit(f"No {stem}.mp4 yet. Run: asm render <name> --only {'anim' if stem == 'animation' else stem}")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.view_settings.view_transform = "Standard"
    ed = scene.sequence_editor_create()
    strips = ed.strips if hasattr(ed, "strips") else ed.sequences
    strip = strips.new_movie("anim", str(movie), 1, 1, fit_method="FIT")
    with warnings.catch_warnings():  # renamed in newer Blender; still works in 5.x
        warnings.simplefilter("ignore", DeprecationWarning)
        total = strip.frame_final_duration
    scene.frame_start, scene.frame_end = 1, total
    elem = strip.elements[0]  # sample at the movie's own size, so nothing is cropped or rescaled
    scene.render.resolution_x, scene.render.resolution_y = elem.orig_width or 1280, elem.orig_height or 720
    scene.render.resolution_percentage = 100
    # FIT scaled the strip to the scene's size when it was added (1920x1080 by default); undo that now
    # the scene is the movie's own size, or a 1280x720 movie comes out zoomed in 1.5x.
    strip.transform.scale_x = strip.transform.scale_y = 1.0
    scene.render.image_settings.file_format = "PNG"
    picks = [max(1, round(1 + (total - 1) * i / (count - 1))) for i in range(count)]
    tiles = []
    with tempfile.TemporaryDirectory() as tmp:
        for f in picks:
            scene.frame_set(f)
            scene.render.filepath = str(Path(tmp) / f"f{f:04d}.png")
            bpy.ops.render.render(write_still=True)
            tiles.append((f, Image.open(scene.render.filepath).convert("RGB").resize((480, 270))))
    cols = 4
    rows = math.ceil(len(tiles) / cols)
    sheet = Image.new("RGB", (cols * 480, rows * 290), "white")
    d = ImageDraw.Draw(sheet)
    for i, (f, im) in enumerate(tiles):
        x, y = (i % cols) * 480, (i // cols) * 290
        sheet.paste(im, (x, y))
        d.rectangle((x, y, x + 479, y + 269), outline=(200, 200, 200))
        d.text((x + 6, y + 272), f"frame {f}/{total}  ({(f - 1) / scene.render.fps:.1f}s)", fill=(30, 30, 30))
    out = project.build / f"{stem}_frames.png"
    sheet.save(out)
    print(f"Wrote {out.relative_to(project.dir.parent.parent)}")


if __name__ == "__main__":
    main()

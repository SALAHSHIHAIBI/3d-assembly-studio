"""Shared paths and helpers for the pipeline."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECTS = ROOT / "projects"


class Project:
    def __init__(self, name: str):
        self.name = name
        self.dir = PROJECTS / name
        self.input = self.dir / "input"
        self.build = self.dir / "build"
        self.steps_yaml = self.dir / "steps.yaml"
        self.parts_json = self.build / "parts.json"
        self.model_glb = self.build / "model.glb"
        self.resolved_json = self.build / "steps_resolved.json"
        self.parts_dir = self.build / "parts"
        self.steps_dir = self.build / "steps"

    def exists(self):
        return self.dir.is_dir()

    def step_files(self):
        return sorted(p for p in self.input.iterdir() if p.suffix.lower() in (".step", ".stp"))

    def require(self):
        if not self.exists():
            raise SystemExit(f"No project '{self.name}'. Create it with: asm new {self.name}")
        return self


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return s or "part"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


FONT_FILES = {
    # Arial on macOS and Windows (also what the slides use, so text measured here fits there)
    True: ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    False: ("/System/Library/Fonts/Supplemental/Arial.ttf", "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
}


def font(size, bold=True):
    """A Pillow font: Arial where available, DejaVu on Linux."""
    from PIL import ImageFont

    for f in FONT_FILES[bold]:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def wrap(text, fnt, width):
    """Split text into lines no wider than `width` pixels in `fnt`."""
    lines = []
    for para in str(text or "").split("\n"):
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if fnt.getlength(trial) <= width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def to_gltf(v):
    """CAD frame (Z-up, mm) -> glTF frame (Y-up, m)."""
    x, y, z = v
    return [x / 1000.0, z / 1000.0, -y / 1000.0]

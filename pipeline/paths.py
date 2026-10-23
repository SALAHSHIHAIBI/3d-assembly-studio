"""Find installed desktop apps (Blender, Unity) on macOS, Windows and Linux."""
import glob
import os
import platform
import shutil
from pathlib import Path


def find_blender():
    exe = shutil.which("blender")
    if exe:
        return Path(exe)
    system = platform.system()
    if system == "Darwin":
        candidates = ["/Applications/Blender.app/Contents/MacOS/Blender",
                      str(Path.home() / "Applications/Blender.app/Contents/MacOS/Blender")]
    elif system == "Windows":
        roots = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("LOCALAPPDATA", "")]
        candidates = sorted(
            (p for r in roots if r for p in glob.glob(os.path.join(r, "Blender Foundation", "Blender*", "blender.exe"))),
            reverse=True,
        )
    else:
        candidates = ["/usr/bin/blender", "/snap/bin/blender"]
    for c in candidates:
        if Path(c).exists():
            return Path(c)
    return None


def find_unity_hub():
    system = platform.system()
    if system == "Darwin":
        p = Path("/Applications/Unity Hub.app")
    elif system == "Windows":
        p = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Unity Hub" / "Unity Hub.exe"
    else:
        return shutil.which("unityhub")
    return p if p.exists() else None

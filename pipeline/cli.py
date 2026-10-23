"""asm: the assembly studio command line.

    asm doctor                 check the tools are installed and working
    asm new <name> [file.step] create a project (optionally copying a STEP file in)
    asm build <name>           run everything: convert, steps (if missing), render, viewer, instructions, slides
    asm convert <name>         STEP -> model.glb + parts.json
    asm steps <name> [--force] draft steps.yaml from parts.json (won't overwrite unless --force)
    asm render <name> [--only parts|steps|anim|overview|video] [--quality draft|high]
                               (video.mp4 is only made with --only video, never by build)
    asm viewer <name>          build the interactive 3D viewer (single HTML file)
    asm instructions <name>    build the printable instructions page (single HTML file)
    asm slides <name>          build slides.pptx (editable) + slides.pdf from the rendered images
    asm narrate <name>         record the narration (Piper voice, offline) into build/narration/
    asm presentation <name>    build presentation.html: animated slides with the recorded narration
    asm operation <name>       build operation.html: the machine running live in 3D, narrated (from operation.yaml)
    asm frames <name> [count] [--video]  contact sheet of animation.mp4 / video.mp4 frames
    asm open <name>            open the viewer and instructions
    asm unity <name>           load the project into the Unity VR viewer (unity/AssemblyViewerVR)
    asm list                   list projects
"""
import argparse
import platform
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PROJECTS, ROOT, Project  # noqa: E402


def cmd_new(a):
    p = Project(a.name)
    p.input.mkdir(parents=True, exist_ok=True)
    p.build.mkdir(parents=True, exist_ok=True)
    for f in a.files:
        shutil.copy2(f, p.input / Path(f).name)
    print(f"Project ready: {p.dir.relative_to(ROOT)}")
    print(f"Put STEP files in {p.input.relative_to(ROOT)}, then run: asm build {a.name}")


def cmd_list(a):
    PROJECTS.mkdir(exist_ok=True)
    for d in sorted(PROJECTS.iterdir()):
        if d.is_dir() and not d.name.startswith("."):
            built = "built" if (d / "build" / "instructions.html").exists() else "not built"
            print(f"{d.name:30} {built}")


def cmd_convert(a):
    from convert import convert

    convert(Project(a.name).require())


def cmd_steps(a):
    from steps import draft_steps

    draft_steps(Project(a.name).require(), force=a.force)


def run_render(name, only=None, quality="draft"):
    """Rendering runs in its own process so Blender and OpenCASCADE never share one."""
    cmd = [sys.executable, str(ROOT / "pipeline" / "render.py"), name, "--quality", quality]
    if only:
        cmd += ["--only", only]
    _run_quiet(cmd)


def _run_quiet(cmd):
    """Run a Blender subprocess, hiding its per-frame log lines but keeping errors and our messages."""
    noise = ("| Saved:", "Video append frame", "Fra:", "Time:", "Remaining:", "Mem:")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    tail = []
    for line in proc.stdout:
        tail = (tail + [line])[-40:]
        if line.strip() and not any(n in line for n in noise) and " | " not in line[:40]:
            print(line, end="")
    if proc.wait():
        print("".join(tail), end="")
        raise SystemExit(f"Render failed (exit {proc.returncode})")


def cmd_render(a):
    from steps import resolve

    resolve(Project(a.name).require())
    run_render(a.name, a.only, a.quality)


def cmd_viewer(a):
    from steps import resolve
    from viewer import build_viewer

    p = Project(a.name).require()
    resolve(p)
    build_viewer(p)


def cmd_instructions(a):
    from instructions import build_instructions

    build_instructions(Project(a.name).require())


def cmd_build(a):
    from convert import convert
    from instructions import build_instructions
    from presentation import build_presentation
    from slides import build_slides
    from steps import draft_steps, resolve
    from viewer import build_viewer

    p = Project(a.name).require()
    convert(p)
    draft_steps(p, force=False)
    resolve(p)
    run_narrate(a.name)  # the presentation embeds the recordings
    run_render(a.name, None, a.quality)  # no video.mp4: only on request (asm render <name> --only video)
    build_viewer(p)
    build_slides(p)
    build_presentation(p)
    build_instructions(p)  # last: it links to the video, slides and presentation
    print(f"\nDone. Outputs in {p.build.relative_to(ROOT)}")


def cmd_frames(a):
    Project(a.name).require()
    _run_quiet([sys.executable, str(ROOT / "pipeline" / "frames.py"), a.name, str(a.count),
                "video" if a.video else "animation"])


def cmd_slides(a):
    from slides import build_slides
    from steps import resolve

    p = Project(a.name).require()
    resolve(p)
    build_slides(p)


def run_narrate(name):
    """Record the narration (Piper voice) in its own process; skipped with a hint if the voice isn't installed."""
    from narrate import VOICE

    if not VOICE.exists():
        print(f"  (no recorded narration: voice model {VOICE.name} not in voices/; the presentation uses the browser's voice)")
        return
    _run_quiet([sys.executable, str(ROOT / "pipeline" / "narrate.py"), name])


def cmd_narrate(a):
    from steps import resolve

    resolve(Project(a.name).require())
    run_narrate(a.name)


def cmd_presentation(a):
    from presentation import build_presentation
    from steps import resolve

    p = Project(a.name).require()
    resolve(p)
    build_presentation(p)


def cmd_operation(a):
    from narrate import VOICE
    from operation import build_operation, resolve_operation

    p = Project(a.name).require()
    resolve_operation(p)
    if VOICE.exists():
        _run_quiet([sys.executable, str(ROOT / "pipeline" / "narrate.py"), a.name, "--operation"])
    else:
        print(f"  (no recorded narration: voice model {VOICE.name} not in voices/; the page uses the browser's voice)")
    build_operation(p)


def cmd_unity(a):
    """Copy a built project into the Unity VR viewer (unity/AssemblyViewerVR) as its current model."""
    from steps import resolve

    p = Project(a.name).require()
    if not (p.build / "model.glb").exists():
        raise SystemExit(f"{a.name} isn't built yet. Run: asm build {a.name}")
    resolve(p)
    dest = ROOT / "unity" / "AssemblyViewerVR" / "Assets" / "StreamingAssets"
    dest.mkdir(parents=True, exist_ok=True)
    for f in ("model.glb", "steps_resolved.json"):
        shutil.copy2(p.build / f, dest / f)
    print(f"Unity viewer now shows {a.name} ({dest.relative_to(ROOT)})")


def cmd_open(a):
    p = Project(a.name).require()
    for f in ("instructions.html", "viewer.html"):
        path = p.build / f
        if path.exists():
            webbrowser.open(path.as_uri())


def cmd_doctor(a):
    ok = True

    def check(label, fn):
        nonlocal ok
        try:
            detail = fn()
            print(f"  ok    {label}{' - ' + detail if detail else ''}")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"  FAIL  {label} - {e}")

    print(f"Assembly Studio doctor ({platform.system()} {platform.machine()}, Python {platform.python_version()})")
    check("OpenCASCADE (STEP reading)", lambda: __import__("OCP.STEPCAFControl") and "")
    check("trimesh", lambda: __import__("trimesh").__version__)
    check("Blender (bpy)", lambda: __import__("bpy").app.version_string)
    check("git (optional, for GitHub)", lambda: subprocess.run(["git", "--version"], capture_output=True, text=True, check=True).stdout.strip())

    def lfs():
        r = subprocess.run(["git", "lfs", "version"], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("git-lfs not installed (needed only to push big files to GitHub)")
        return r.stdout.split()[0]

    check("git-lfs (optional, for GitHub)", lfs)

    def blender_app():
        from paths import find_blender

        b = find_blender()
        if not b:
            raise RuntimeError("Blender app not found (optional: only needed for live Blender control)")
        return str(b)

    check("Blender app (optional)", blender_app)

    def narration_voice():
        from narrate import VOICE

        if not VOICE.exists():
            raise RuntimeError(f"voices/{VOICE.name} missing (optional: recorded narration; the installer downloads it)")
        __import__("piper")
        return VOICE.name

    check("Narration voice (optional)", narration_voice)
    print("All good." if ok else "Some checks failed. Optional items are fine to skip.")


def main():
    ap = argparse.ArgumentParser(prog="asm", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("new"); s.add_argument("name"); s.add_argument("files", nargs="*"); s.set_defaults(fn=cmd_new)
    s = sub.add_parser("list"); s.set_defaults(fn=cmd_list)
    s = sub.add_parser("doctor"); s.set_defaults(fn=cmd_doctor)
    s = sub.add_parser("convert"); s.add_argument("name"); s.set_defaults(fn=cmd_convert)
    s = sub.add_parser("steps"); s.add_argument("name"); s.add_argument("--force", action="store_true"); s.set_defaults(fn=cmd_steps)
    s = sub.add_parser("render"); s.add_argument("name")
    s.add_argument("--only", choices=["parts", "steps", "anim", "overview", "video"])
    s.add_argument("--quality", choices=["draft", "high"], default="draft"); s.set_defaults(fn=cmd_render)
    s = sub.add_parser("viewer"); s.add_argument("name"); s.set_defaults(fn=cmd_viewer)
    s = sub.add_parser("instructions"); s.add_argument("name"); s.set_defaults(fn=cmd_instructions)
    s = sub.add_parser("build"); s.add_argument("name")
    s.add_argument("--quality", choices=["draft", "high"], default="draft"); s.set_defaults(fn=cmd_build)
    s = sub.add_parser("frames"); s.add_argument("name"); s.add_argument("count", nargs="?", type=int, default=8)
    s.add_argument("--video", action="store_true"); s.set_defaults(fn=cmd_frames)
    s = sub.add_parser("open"); s.add_argument("name"); s.set_defaults(fn=cmd_open)
    s = sub.add_parser("unity"); s.add_argument("name"); s.set_defaults(fn=cmd_unity)
    s = sub.add_parser("slides"); s.add_argument("name"); s.set_defaults(fn=cmd_slides)
    s = sub.add_parser("presentation"); s.add_argument("name"); s.set_defaults(fn=cmd_presentation)
    s = sub.add_parser("operation"); s.add_argument("name"); s.set_defaults(fn=cmd_operation)
    s = sub.add_parser("narrate"); s.add_argument("name"); s.set_defaults(fn=cmd_narrate)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()

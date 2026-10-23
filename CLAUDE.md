# Assembly Studio: Claude's operating manual

This workspace turns CAD assemblies (STEP files exported from SolidWorks, Creo, Inventor,
Fusion, etc.) into assembly instructions: step images, an animation, an interactive 3D
viewer and a printable instructions page.

**Claude runs the whole pipeline.** The people using this only do CAD design. They drop a STEP
file in and ask in plain words. Never ask them to run commands, edit YAML or learn a
tool; do it yourself and show them the result. Ask them only about things that need
their knowledge (e.g. "does the cover go on before or after the wiring?").

## The pipeline

```
projects/<name>/input/*.step ─► ./asm convert ─► build/model.glb + build/parts.json
                                  ./asm steps   ─► steps.yaml            (draft order, YOU refine it)
                                  ./asm render  ─► build/parts/ steps/ overview/ animation.mp4
                                  ./asm viewer  ─► build/viewer.html      (self-contained 3D viewer)
                                  ./asm instructions ─► build/instructions.html (printable)
                                  ./asm slides  ─► build/slides.pptx + slides.pdf + slides/slide_NN.png
                                  ./asm presentation ─► build/presentation.html (narrated, animated)
./asm build <name> does all of it (keeps an existing steps.yaml).

**The narrated presentation video (build/video.mp4) is NOT part of any build.** Make it only when
the user explicitly asks for a video: `./asm render <name> --only video` (1080p: title card,
captioned steps, end card). It is slow: it renders in parallel slices that are then joined (up to
4 processes, 1-2 GB of memory each; `ASM_VIDEO_WORKERS=1` forces one) and a 10-minute video still
takes ~30-40 min. The narrated `presentation.html` is the default deliverable instead.
```

Windows: use `asm.cmd` (or just `asm` in cmd/PowerShell) instead of `./asm`.

| Command | What it does |
|---|---|
| `./asm doctor` | Check the tools are installed |
| `./asm new <name> [file.step]` | Create a project, optionally copying a STEP file in |
| `./asm build <name> [--quality high]` | Run everything |
| `./asm steps <name> --force` | Redraft steps.yaml from scratch (overwrites your edits!) |
| `./asm render <name> --only parts\|steps\|overview\|anim\|video` | Re-render one thing |
| `./asm frames <name> [--video]` | `build/animation_frames.png` / `video_frames.png`: contact sheet for reviewing a video |
| `./asm slides <name>` | Rebuild the slide deck (fast; uses the rendered images) |
| `./asm narrate <name>` | Record the narration with the Piper voice (offline) into `build/narration/` (cached per line) |
| `./asm presentation <name>` | Rebuild the narrated presentation (`viewer/presentation.html` template). Check it in the browser pane with `window.__asm.state()`; use a background tab if the user may be using the pane |

## Narration

- The words are written once, in `pipeline/narration.py` (`script()`): title, overview, parts, each step
  (title, text sentences, note, tools), done. Change wording there, then `asm narrate` (only changed
  lines are re-recorded) and rebuild the presentation/video.
- Voice: Piper (`piper-tts`, offline neural TTS) with `voices/en_GB-cori-high.onnx` (British female,
  trained on public-domain LibriVox recordings, so fine for anything shared). Not in git; the installers
  download it (sha256 checked). `LENGTH_SCALE` in `narrate.py` sets the pace.
- `build/narration.json` stores each line's text: the presentation and video only use recordings that
  match the current steps (otherwise they fall back to the browser's voice / a silent video and say so).
- `build/video.mp4` (only when asked for) is narrated when recordings exist: each step lasts as long as its narration.
- The presentation embeds the MP3s, so it sounds the same everywhere; browser voices are still
  offered in its voice menu.
| `./asm list` / `./asm open <name>` | List projects / open outputs in the browser |
| `./asm operation <name>` | `build/operation.html`: the machine *running* (not being assembled), live three.js on the real model, narrated. Motion script: `projects/<name>/operation.yaml` (format at the top of `pipeline/operation.py`). Check with `window.__op.state()` / `__op.seek(t)` / `__op.machine(t)` |
| `./asm unity <name>` | Load a built project into the Unity VR viewer (see `unity/README.md`) |

`--quality high` uses Cycles (slower, nicer stills); the default Workbench look is clean and fast.

## Files you read and edit

- `build/parts.json`: every part instance: `id`, `name`, `proto` (part file name), `kind`
  (`part` or `fastener`), `family` + `family_count` (identical parts), `size`, `volume_mm3`,
  `bbox_min/max`, `center`, `contacts` (ids of touching parts), `long_axis`. Units mm, Z up.
- `build/parts/sheet.png`: one image of every distinct part with its id. **Look at it.**
- `build/parts/<id>_ctx.png`: that part highlighted orange inside the full assembly.
- `steps.yaml`: **the assembly plan; this is your main lever.** Format is documented at the
  top of `pipeline/steps.py`. Per step: `title`, `parts`, `text`, `direction`
  (`auto`, `+x`…`-z`, or `[x,y,z]`, the direction the part comes *from*), `directions`
  (per-part overrides), `distance` (travel multiplier), `tools`, `note`.
  Top-level `camera: {azimuth, elevation}` sets the default view; a step's own `camera:` overrides it
  (e.g. `{elevation: -30}` to show work on the underside).
- `build/steps_resolved.json`: steps.yaml after resolution (actual direction and offset per part)
  plus `problems` (collisions, unknown ids, parts not placed). Read the warnings.
- `build/steps/sheet.png`: all step images on one sheet. `build/animation_frames.png`: the video at a glance.
- `build/slides/slide_NN.png`: every slide as an image (same layout as the .pptx). **Look at them**:
  long step text or notes get shrunk to fit, and `asm slides` warns if something still doesn't.
- `usage:` (top level of steps.yaml, optional) adds a "How to use it" slide before the closing slide (deck and
  narrated presentation, read aloud) and a section at the end of instructions.html: numbered
  `steps`, a safety `note`, and a picture of the finished assembly framed on `focus` parts from its own `camera`
  (rendered as `overview/usage.png` by `asm render --only overview`).
- `projects/<name>/how-to-use.html` (optional, hand-written): a demonstration of someone using the finished thing
  (e.g. three.js loading `model.glb` plus a mannequin). `asm instructions` copies it into `build/` and links it.
- `credit:` (top level of steps.yaml, optional) is printed on the title slide, overview and video title card.
  Use it for licensed models (e.g. CC BY-SA needs the author and licence).

## How directions and collisions are checked

- A part counts as having a clear path if it can slide along the direction for about 3× its own size
  (5–25% of the model) without *entering* a placed part. Rays that start inside a part (threads in a
  tapped hole, small modelled overlaps) don't count; fasteners get a little extra slack.
- Exploded distance = what the part must back off to clear the parts it sits among (parts further
  along its path don't count) + a gap scaled to the step's biggest part.
- No warnings, by design, for drop-in **T-slot nuts** (they're tilted in and twisted) and **flexible
  parts** (belts, cables, hoses, chains: threaded or routed). Their directions are shown, not checked.
- A `would collide` / `no collision-free path` warning on a rigid part usually means a real design
  issue (a missing hole, a part in the way, a wrong order). Check it before explaining it away.
- `zoom: true` (or a number > 1 for more context) on a step frames the new parts instead of the whole
  machine: use it for small parts on big models.
- See-through parts: give them transparency in CAD (STEP surface colour with alpha). The pipeline
  carries `opacity` through to the images, viewer, presentation and Unity.

## How the draft order is made (so you know what to double-check)

`./asm steps` starts with the biggest part, then repeatedly adds the biggest part touching what's
already placed that can slide in on a straight, collision-free path (ray-cast check) without
trapping another part. Identical parts are grouped. Fasteners (by name and size) get their own
step right after the part they fasten, inserted head-first. Arrival direction: the side a part
rests against, else away from the assembly's centre.

It **cannot** know about: flexible parts (cables, hoses, belts, springs), parts that need to
be held while something else goes in, threads, press-fits, orientation tricks, adhesives,
torque values, or human ergonomics. That's your job. Use the images and common sense.

## Rules

- Never modify files in `projects/*/input/`: they are the designer's originals.
- `build/` is generated; don't hand-edit it. Change `steps.yaml` (or the pipeline) and rebuild.
- Part ids in steps.yaml must exist in parts.json; every part should appear in exactly one step.
- Always **look at the rendered images** before saying you're done (see the skill checklist).
- Ask before downloading files from the internet, before pushing to GitHub, and before
  anything outside this folder.
- Improving the pipeline itself (`pipeline/*.py`, `viewer/template.html`) is welcome when a
  model exposes a limitation. Keep it cross-platform (macOS + Windows): pathlib, no shell-only tricks.

## Live Blender control (optional)

`.mcp.json` registers the `blender` MCP server (mcp-for-blender 2.1.9, telemetry disabled). It only
works while the Blender app is open (the add-on auto-starts its server on localhost:9876).
Use it for one-off shots the pipeline can't make: polished hero renders, close-ups, custom motion.
Load the project's model with `bpy.ops.import_scene.gltf(filepath=".../build/model.glb")`.
Online asset/AI-generation tools are deliberately denied in `.claude/settings.json`.
Running code in Blender asks the user first.

## Where things live

- `pipeline/`: Python code (run through `uv`; Python 3.13 pinned for `bpy`)
- `viewer/template.html`: three.js viewer template (the model and steps get embedded at build time)
- `prompts/`: house style for instruction text and the review checklist
- `samples/`: generators for test assemblies: `make_sample.py` (11-part pillow block) and
  `make_sorting_cell.py` (525-part sorting cell: frame, conveyor, pick-and-place axis, pneumatics,
  control enclosure, guarding, console), built on `samples/cad.py` (OCP helpers + XCAF assembly writer)
- `unity/AssemblyViewerVR/`: Unity 6 VR viewer for Meta Quest, with a desktop fallback (loads
  `model.glb` + `steps_resolved.json`). `unity/README.md` covers controls, batch-mode builds and the
  `-asmCapture` screenshot check.
- `docker/`: optional Linux container for the pipeline. On Apple Silicon only convert/steps are
  practical (rendering under x86 emulation is far too slow). On x86 PCs it runs natively (untested).
- `.claude/skills/assembly-instructions/`: the step-by-step playbook. Follow it for every request.

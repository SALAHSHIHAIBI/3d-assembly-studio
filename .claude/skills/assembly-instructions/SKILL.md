---
name: assembly-instructions
description: Turn a STEP/CAD assembly into assembly instructions (step images, animation, 3D viewer, printable page). Use whenever someone shares a STEP/STP file, asks to "make instructions", "show how it goes together", "animate the assembly", or asks to change an existing project's steps, order, wording, camera or animation.
---

# Making assembly instructions

The person you're helping designs in CAD and nothing else. You own everything from the STEP
file onwards. Work through these phases; don't stop at the first draft.

## 1. Set up
- Find the STEP file(s): attached path, `projects/*/input/`, or ask where it is.
- Project name: short kebab-case from the assembly or file name.
- `./asm new <name> <path/to/file.step>` (copies it into `projects/<name>/input/`).
  Several STEP files for one product can go in the same input folder.

## 2. Understand the assembly
- `./asm convert <name>` then `./asm steps <name>` then `./asm render <name> --only parts`
- Read `projects/<name>/build/parts.json` (skim names, kinds, contacts, family counts).
- **Look at** `build/parts/sheet.png`. For anything unclear, look at `build/parts/<id>_ctx.png`.
- Work out what the product is and how a person would actually build it. Note sub-assemblies
  (the `path` field shows the CAD hierarchy), fasteners, parts that must be held/aligned.
- Check classification: bolts named oddly may be `part`; fix by putting them in a fastener step.

## 3. Plan the steps (edit `steps.yaml`)
Start from the draft and make it right:
- Order: base first, then inside-out / bottom-up. Nothing may be trapped or blocked.
  Sub-assemblies are built first, then fitted as a unit (one step listing all its parts).
- Group sensibly: identical parts in one step ("4× M6 bolt"); 1–3 new things per step;
  split steps that do too much; merge trivial ones.
- Directions: the side a part arrives *from*. Use `directions:` for per-part overrides.
  Use `distance:` (e.g. 0.6 or 1.5) when parts fly in too far or overlap others.
- Write `text` per step following `prompts/style-guide.md`. Fill `tools` and `note`
  (warnings, orientation hints) where useful. Keep titles short and imperative.
- Pick a `camera` azimuth/elevation that shows the important side (default 35/25).

## 4. Render and review (**required**: look at every image yourself)
- `./asm render <name> --only steps` then **look at** `build/steps/sheet.png`
  (and individual `build/steps/step_NN.png` when something looks off).
- Read the `problems` list printed by the command (also in `build/steps_resolved.json`).
- Go through `prompts/review-checklist.md`. Fix steps.yaml and re-render until it passes.
  Typical fixes: wrong direction, part hidden behind another (change camera or direction),
  arrows/parts overlapping (adjust `distance`), step too busy (split it).

## 5. Produce everything
- `./asm build <name>` (add `--quality high` for final stills if asked or if it's for print).
- `./asm frames <name>` then **look at** `build/animation_frames.png` to check the animation.
- **No presentation video unless the person asks for one.** Only then: `./asm render <name> --only video`
  (slow: ~30-40 min for a big model), `./asm frames <name> 12 --video` and **look at**
  `build/video_frames.png` (captions readable, model not hidden behind the caption band).
- **Look at** the slides: tile `build/slides/slide_NN.png` or open a few. Check text fits, notes
  show, and part thumbnails match the step.
- Optionally open `build/viewer.html` and `build/instructions.html` in the browser pane
  to check them (serve `projects/` with `python3 -m http.server 8917 --bind 127.0.0.1 --directory projects`).

## 6. Hand over
Tell the person, in plain words:
- What the product is and how many steps/parts, plus any assumptions you made or questions
  only they can answer (e.g. "I assumed the gasket goes on before the lid").
- Links to `projects/<name>/build/instructions.html` (printable; save as PDF from the browser),
  `presentation.html` (narrated slideshow), `viewer.html` (interactive 3D), `slides.pptx` /
  `slides.pdf` and `animation.mp4` (plus `video.mp4` only if they asked for a video).
- Show the step sheet image (send it as a file) so they can see it without opening anything.

## Revisions
When they say things like "do the motor before the cover" or "the bolts should come from below":
edit `steps.yaml`, re-render only what's needed (`--only steps`, then `./asm build`), review the
images again, and show the result. Never redraft with `--force` unless they want to start over;
it throws away your edits.

## When the pipeline isn't enough
- Can't read the STEP file: check it's an assembly export (AP214/AP242), not a single part
  or a 2D file. Ask the designer to re-export as "STEP AP214, assembly" if needed.
- Huge assemblies (500+ parts): group by sub-assembly; consider splitting into several projects.
- Something the code can't do (e.g. rotations, cables, a special shot): improve the pipeline,
  or, if the Blender app and blender-mcp are set up, use the Blender tools directly for that shot.

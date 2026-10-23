# Assembly Studio

Turn a CAD assembly into step-by-step assembly instructions automatically.
**You do the CAD. Claude does the rest.**

What you get for each assembly:
- **Instructions page**: parts list, tools and numbered steps with pictures. Print it or save it as a PDF.
- **3D viewer**: a single web page. Click through the steps, explode the model, click any part to see its name.
- **Animation**: an MP4 of the parts going together, step by step.
- **Presentation video** (only if you ask for one, it takes a while): a 1080p MP4 of the narrated
  presentation, for YouTube, a TV or a phone.
- **Narrated presentation**: one web page that plays itself: animated slides, each step's 3D clip, and
  the same voice reading every step aloud with the words highlighted. Speed and voice are in the bar at
  the bottom.
- **Slides**: a PowerPoint deck (title, what you're building, parts, one slide per step, done) that you
  can edit, plus the same slides as a PDF.
- **VR viewer** (optional): the assembly on a virtual workbench for a Meta Quest. See `unity/README.md`.

## First time on a new computer
| Mac | Windows |
|---|---|
| Open Terminal in this folder and run `setup/install-mac.sh` | Open PowerShell in this folder and run `powershell -ExecutionPolicy Bypass -File setup\install-windows.ps1` |

It takes 5–10 minutes and ends with a list of ✓ checks. Everything it installs is free.

## Every time
1. In your CAD software, export the assembly as **STEP** (AP214 or AP242, "assembly", keep colours).
   - SolidWorks: *File → Save As → STEP AP214*
   - Creo: *File → Save a Copy → STEP*, with "assembly" structure
2. Open this folder in Claude and say, for example:
   > Make assembly instructions for `~/Desktop/gearbox.step`

   or type **`/assemble ~/Desktop/gearbox.step`**.
3. Claude builds everything, checks its own pictures, and sends you links.
4. Want changes? Just say so, e.g. *"fit the motor before the cover"*, *"the bolts go in from underneath"*,
   *"show it from the other side"*, or use **`/revise gearbox …`**.

Your results are in `projects/<name>/build/`: `instructions.html`, `presentation.html`, `viewer.html`,
`animation.mp4`, `slides.pptx` and `slides.pdf` (and `video.mp4` if you asked for one).

## Good to know
- Your STEP files are never changed. They're copied into `projects/<name>/input/`.
- Fasteners (bolts, screws, nuts and washers) are recognised by name, so standard part names help.
- Flexible parts (cables, hoses, belts) can't be animated realistically. Claude will mention them in the text.
- Everything runs on your own computer. Nothing is uploaded unless you ask Claude to push to GitHub.
- Something not working? Type **`/doctor`**.

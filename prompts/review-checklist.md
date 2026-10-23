# Review checklist (look at the images, then tick every line)

Order and logic
- [ ] Every part appears in exactly one step (no `parts not in any step` warning).
- [ ] No `would collide` / `no collision-free straight path` warnings, or each one is explained.
- [ ] Nothing gets trapped: a part never has to pass through something already fitted.
- [ ] Fasteners come right after the parts they hold. Hidden fasteners go in before they're covered.
- [ ] Sub-assemblies are built first, then fitted as one unit.
- [ ] Order is how a person would really do it (base first, inside-out, heavy before delicate).

Each step image
- [ ] The new parts are clearly visible, not hidden behind earlier parts.
- [ ] The arrows point the way the parts travel, and arrive where they should.
- [ ] New parts don't overlap other geometry in their exploded position.
- [ ] The view isn't so zoomed out that small parts vanish (split the step or change camera if so).
- [ ] 1–3 new kinds of thing per step.

Text
- [ ] Every step has text that follows `prompts/style-guide.md`.
- [ ] Real part names, not ids. Tools listed where needed. Notes only where useful.

Outputs
- [ ] `animation_frames.png` shows parts arriving one step at a time, all in frame.
- [ ] Viewer and instructions page open, and step through without errors.

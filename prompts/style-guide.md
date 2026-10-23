# Instruction writing style

The reader is holding the parts and has never seen the product. Write for them.

- **Titles:** imperative, 2–6 words: "Fit the pillow blocks", "Fasten with 4 bolts".
- **Text:** 1–3 short sentences. Say *what* goes *where*, then any *how* that matters.
  - Good: "Place both pillow blocks on the base plate so the bores line up. Align the flange holes with the holes in the plate."
  - Bad: "Pillow_block_1 and pillow_block_2 are now positioned in the +z direction."
- Use the parts' real names (the `proto` field), never internal ids like `m6x20_socket_bolt_3`.
- Quantities as "4×" in chips; in text write "four bolts" or "the 4 bolts".
- Name the reference: "on the base plate", "through the left bearing", "flush with the end of the shaft".
- Orientation hints when it can go in wrong: "flat side facing up", "with the label towards you".
- Left/right/front/back are relative to the camera view in the image. Say "as shown" if in doubt.
- `tools`: plain names with sizes when known: "5 mm hex key", "Phillips #2 screwdriver".
- `note`: only for things that can go wrong or hurt: "Don't fully tighten yet: align the shaft first."
  Leave empty otherwise.
- No marketing, no filler ("Now", "Simply", "Easily"), no exclamation marks.
- UK spelling unless the person asks otherwise.
